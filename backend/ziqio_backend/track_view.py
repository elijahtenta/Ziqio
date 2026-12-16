"""Everything Ziqio can say about one tracked song, compiled into the analysis the app shows.

The centre is one row per streaming platform: its real stream count where one is published or
imported, where that number came from and when, or a plain statement that it is not published.
Money is the user's real royalty figures where a report was imported, and otherwise an estimate
range, always labelled as one, and only where there is a real stream count to base it on.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

import numpy as np

from ziqio_ml.features import MIN_DAYS, compute_features
from ziqio_ml.model import TakeoffModel

from . import suggestions
from .analyze import DEFAULT_MONEY_FLOOR, MODEL_NOTE, _call_block, analyze_song
from .imports import royalties_for
from .ingest import read_dataset
from .tracking import MIN_TRACKED_DAYS, Store, daily_counts, day_totals
from .tracks import PLATFORM_NAMES, PLATFORM_ORDER, PUBLIC_COUNTERS

# Dollars per stream, low and high, for the platforms where a real stream count can exist. These
# are typical ranges reported in the industry press, not any platform's official rates: no
# platform pays a fixed amount per stream. They can be changed in the app. "youtube" is a view of
# a video; "youtube_music" is a play of the audio track, which pays very differently depending on
# whether the listener subscribes, hence the wide range.
DEFAULT_RATES = {
    "spotify": [0.003, 0.005],
    "youtube": [0.0007, 0.002],
    "youtube_music": [0.001, 0.008],
    "soundcloud": [0.0025, 0.004],
}

NOT_PUBLISHED = {
    "spotify": "Not published. Spotify shows play counts inside its own app but does not offer them outside it. "
               "Import your Spotify for Artists export to fill this row with your real numbers.",
    "apple": "Not published. Apple Music shows no stream count for a song.",
    "deezer": "Not published. Deezer shows no stream count for a song.",
    "amazon": "Not published. Amazon Music shows no stream count for a song.",
    "tidal": "Not published. Tidal shows no stream count for a song.",
}
NOT_FOUND = {
    "youtube": "Not found. I could not find this song's video on YouTube. If it has one, paste its link.",
    "youtube_music": "Not found. I could not find this song's audio track on YouTube Music. If it is there, paste its link.",
    "soundcloud": "Not looked up. SoundCloud has no public search I can use. Paste the song's SoundCloud link to read its plays.",
    "apple": "Not found in Apple Music's public search. If it is there, paste its link.",
    "deezer": "Not found in Deezer's public search. If it is there, paste its link.",
}
MATCH_WORDS = {"link": "Your link", "confirmed": "Confirmed by you", "match": "Match", "possible": "Possible match"}
COUNTER_WORDS = {"views": "views", "plays": "plays"}


def get_rates(store: Store) -> dict[str, list[float]]:
    saved = store.get_setting("rates", {}) or {}
    return {name: [float(x) for x in saved.get(name, default)] for name, default in DEFAULT_RATES.items()}


def set_rates(store: Store, changes: dict[str, list[float]]) -> None:
    rates = get_rates(store)
    for name, pair in changes.items():
        if name not in DEFAULT_RATES:
            raise ValueError(f"There is no platform called {name!r}.")
        low, high = sorted(float(x) for x in pair)
        if not (0 <= low <= high <= 1):
            raise ValueError("A rate per stream has to be between 0 and 1 dollar.")
        rates[name] = [low, high]
    store.set_setting("rates", rates)


def when_words(when: datetime, now: datetime) -> str:
    clock = when.strftime("%H:%M")
    days = (now.date() - when.date()).days
    if days == 0:
        return f"today at {clock}"
    if days == 1:
        return f"yesterday at {clock}"
    return f"{when.strftime('%b')} {when.day} at {clock}"


def _month_words(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%b %Y")


def _dollars(value: float) -> str:
    return f"${value:,.0f}" if abs(value) >= 100 else f"${value:,.2f}"


def store_platform(store_name: str) -> str:
    """Which platform row a store named in a royalty report belongs to."""
    name = store_name.lower()
    if "spotify" in name:
        return "spotify"
    if "apple" in name or "itunes" in name:
        return "apple"
    if "youtube" in name or "google" in name:
        return "youtube_music" if any(w in name for w in ("music", "red", "premium", "subscription")) else "youtube"
    for key in ("amazon", "tidal", "deezer", "soundcloud"):
        if key in name:
            return key
    return "other"


def _spotify_block(payload: dict, title: str, artist: str | None, model: TakeoffModel) -> dict:
    """The user's Spotify for Artists export, read like any other daily series."""
    rows = [{"song": title, "artist": artist, **row} for row in payload["rows"]]
    series = read_dataset(rows).songs[0]
    block = analyze_song(series, model, DEFAULT_MONEY_FLOOR)
    followers = [row["followers"] for row in payload["rows"] if row.get("followers") is not None]
    block["followers"] = followers[-1] if followers else None
    block["total_streams"] = float(series.streams.sum())
    block["imported_at"] = payload.get("imported_at")
    return block


def build(store: Store, track_id: int, model: TakeoffModel, now: datetime, problems: list[str] | None = None) -> dict:
    track = store.get_track(track_id)
    pages = store.platforms(track_id)
    latest = store.latest(track_id)
    imported = store.imports(track_id)
    rates = get_rates(store)
    today = now.date()

    spotify = _spotify_block(imported["s4a"], track["title"], track["artist"], model) if "s4a" in imported else None
    royalties = royalties_for(imported["royalties"], track["title"], DEFAULT_MONEY_FLOOR) if "royalties" in imported else None

    # What the royalty report says each platform paid for this song.
    def months_words(first: str, last: str) -> str:
        return _month_words(first) if first == last else f"{_month_words(first)} to {_month_words(last)}"

    actual: dict[str, float] = {}
    paid_months: dict[str, tuple[str, str]] = {}  # the first and last month each platform has a line for
    if royalties:
        for line in royalties["stores"]:
            key = store_platform(line["store"])
            actual[key] = actual.get(key, 0.0) + line["amount"]
            first, last = paid_months.get(key, (line["first"], line["last"]))
            paid_months[key] = (min(first, line["first"]), max(last, line["last"]))
    period = ""
    if royalties and royalties["months"]:
        period = months_words(royalties["months"][0]["month"], royalties["months"][-1]["month"])
    symbol = "$" if not royalties or royalties["currency"] in (None, "USD") else royalties["currency"] + " "

    def money_for(platform: str, streams: float | None, basis: str) -> tuple[dict | None, str]:
        if platform in actual:
            amount, months = round(actual[platform], 2), months_words(*paid_months[platform])
            return ({"kind": "actual", "amount": amount, "period": months},
                    f"Actual: {symbol}{amount:,.2f}, {months}, from your royalty report")
        if streams is not None and platform in rates:
            low, high = streams * rates[platform][0], streams * rates[platform][1]
            return ({"kind": "estimate", "low": round(low, 2), "high": round(high, 2), "rate_low": rates[platform][0],
                     "rate_high": rates[platform][1], "streams": streams, "basis": basis},
                    f"Estimate: {_dollars(low)} to {_dollars(high)} for {basis}")
        if royalties and royalties["matched"] != "none":
            return None, "No money figure. Your royalty report has no line for this platform."
        return None, "No money figure. There is no stream count to base one on."

    rows: dict[str, dict] = {}
    for platform in PLATFORM_ORDER:
        page = pages.get(platform)
        row = {
            "platform": platform, "name": PLATFORM_NAMES[platform], "found": page is not None,
            "url": page["url"] if page else "", "match": page["match"] if page else "",
            "match_words": MATCH_WORDS[page["match"]] if page else "",
            "item_title": (page["title"] or "") if page else "", "item_by": (page["by"] or "") if page else "",
            "streams": None, "streams_label": "", "streams_kind": "", "source_words": "", "status": "", "extra": [],
            "money": None, "money_words": "",
        }
        counter = PUBLIC_COUNTERS.get(platform)
        if counter and page and (platform, counter) in latest:
            value, fetched = latest[(platform, counter)]
            row.update(streams=value, streams_label=COUNTER_WORDS[counter], streams_kind="live",
                       source_words=f"Live from {row['name']}, fetched {when_words(fetched, now)}")
            for metric in ("likes", "comments", "reposts"):
                if (platform, metric) in latest:
                    row["extra"].append({"name": metric.capitalize(), "value": latest[(platform, metric)][0]})
            if page.get("published"):
                age = max(1, (today - date.fromisoformat(page["published"])).days)
                row["published"] = page["published"]
                row["average_per_day"] = round(value / age, 1)
            row["money"], row["money_words"] = money_for(platform, value, f"all {value:,.0f} {COUNTER_WORDS[counter]}")
        elif platform == "spotify" and spotify:
            row.update(found=True, streams=spotify["total_streams"], streams_label="streams", streams_kind="export",
                       source_words=f"From your Spotify for Artists export, {spotify['first_date']} to {spotify['last_date']}")
            row["money"], row["money_words"] = money_for(
                platform, spotify["total_streams"], f"the {spotify['total_streams']:,.0f} streams in your export")
        else:
            if platform in NOT_PUBLISHED and (page or platform not in NOT_FOUND):
                row["status"] = NOT_PUBLISHED[platform]
            elif page:  # a page with a counter that could not be read this time
                row["status"] = f"The {row['name']} page could not be read just now."
            else:
                row["status"] = NOT_FOUND.get(platform, NOT_PUBLISHED.get(platform, ""))
            row["money"], row["money_words"] = money_for(platform, None, "")
        if platform == "deezer" and ("deezer", "rank") in latest:
            rank, fetched = latest[("deezer", "rank")]
            row["extra"].append({"name": "Deezer rank", "value": rank})
            row["status"] += (f" Its Deezer rank is {rank:,.0f} out of 1,000,000: a popularity score, not streams "
                              f"(fetched {when_words(fetched, now)}).")
        rows[platform] = row
    table = [rows[p] for p in PLATFORM_ORDER]
    if actual.get("other"):
        other, words = money_for("other", None, "")
        table.append({"platform": "other", "name": "Other stores", "found": True, "url": "", "match": "", "match_words": "",
                      "item_title": "", "item_by": "", "streams": None, "streams_label": "", "streams_kind": "",
                      "source_words": "", "status": "Stores in your royalty report that are not listed above.", "extra": [],
                      "money": other, "money_words": words})

    estimated = [r for r in table if r["money"] and r["money"]["kind"] == "estimate"]
    paid = [r for r in table if r["money"] and r["money"]["kind"] == "actual"]
    money = {
        "actual_total": round(sum(r["money"]["amount"] for r in paid), 2) if paid else None,
        "actual_period": period,
        "currency": royalties["currency"] if royalties else None,
        "estimate_low": round(sum(r["money"]["low"] for r in estimated), 2) if estimated else None,
        "estimate_high": round(sum(r["money"]["high"] for r in estimated), 2) if estimated else None,
        "estimate_platforms": [r["name"] for r in estimated],
        "actual_platforms": [r["name"] for r in paid],
        "royalties": royalties,
        "note": "Estimates are stream counts multiplied by a typical per-stream range. They are what the platform "
                "may have paid out in total for those plays, before your distributor's cut and any splits.",
    }

    # Plays per day, from the readings of each public counter.
    series = []
    for platform, counter in PUBLIC_COUNTERS.items():
        readings = store.readings(track_id, platform, counter)
        if platform not in pages or not readings:
            continue
        daily, so_far = daily_counts(day_totals(readings), today)
        series.append({"platform": platform, "name": f"{PLATFORM_NAMES[platform]} {COUNTER_WORDS[counter]}",
                       "started": readings[0][0].date().isoformat(), "days": len(daily),
                       "measured_days": sum(1 for d in daily if not d["averaged"]),
                       "daily": daily[-56:], "today_so_far": so_far, "total": readings[-1][1]})
    main = max(series, key=lambda s: s["total"]) if series else None
    tracking = {"need_days": MIN_TRACKED_DAYS, "series": series, "days": main["days"] if main else 0,
                "started": main["started"] if main else None, "name": main["name"] if main else None,
                "last_7": None, "prev_7": None}
    if main and main["days"] >= 14:
        values = [d["value"] for d in main["daily"]]
        tracking["last_7"], tracking["prev_7"] = float(np.mean(values[-7:])), float(np.mean(values[-14:-7]))
    if not main:
        tracking["message"] = ("No public play counter was found for this song, so there is nothing to track day by day.")
    elif main["days"] == 0:
        began = "today" if main["started"] == today.isoformat() else f"on {main['started']}"
        tracking["message"] = (f"Tracking started {began}. Day-by-day numbers begin the day after: a counter only shows "
                               "its running total, so a day's plays are the difference between two days' readings.")
    else:
        tracking["message"] = (f"{main['days']} day{'s' if main['days'] != 1 else ''} of day-by-day {main['name']} so far, "
                               f"tracked since {main['started']}.")

    # The take-off call needs real daily history: the Spotify export, or enough tracked days.
    call, basis = None, ""
    if spotify and spotify["call"]:
        call, basis = dict(spotify["call"]), "your Spotify for Artists export"
    elif main and main["days"] >= MIN_TRACKED_DAYS:
        values = [d["value"] for d in main["daily"]]
        features = compute_features(values)
        noun = main["name"].split()[-1]
        call = _call_block(model.call(features), features, {"days": len(values), "social": {}})
        call["reasons"] = [text.replace("streams", noun) for text in call["reasons"]]
        call["against"] = [text.replace("streams", noun) for text in call["against"]]
        basis = f"{main['days']} tracked days of {main['name']}"
    have = max(spotify["days"] if spotify else 0, main["days"] if main else 0)
    if call:
        status = f"Made from {basis}."
    else:
        status = (f"Not enough days yet. A take-off or stagnate call needs {MIN_DAYS} days of real day-by-day numbers, "
                  f"and there {'is' if have == 1 else 'are'} {have} so far. It will come from tracking once the days "
                  "add up, or straight away from your Spotify for Artists export.")
    call_status = {"ready": call is not None, "have_days": have, "need_days": MIN_DAYS, "basis": basis, "message": status}

    song = {"title": track["title"], "artist": track["artist"], "release_date": track["release_date"]}
    ideas = suggestions.build(song, rows, spotify, royalties, tracking, rates, today, actual)

    unavailable = []
    if not spotify:
        unavailable.append({"what": "Spotify streams and daily listeners",
                            "why": "Spotify does not offer them outside its own app. They are in your Spotify for Artists "
                                   "export: import it on the Data tab."})
    unavailable.append({"what": "Apple Music, Amazon Music, Tidal and Deezer streams",
                        "why": "These services publish no stream count for a song, so nothing is shown for them, "
                               "not even an estimate."})
    if not royalties:
        unavailable.append({"what": "What the song really earned",
                            "why": "Earnings are private. They are in your distributor's royalty report: import it on the "
                                   "Data tab. Until then, money figures are estimates from public play counts."})
    unavailable.append({"what": "Social posts",
                        "why": "TikTok and Instagram do not publish how many posts use a song. That needs a paid data "
                               "provider, which is your decision."})
    if rows["youtube"]["found"] or rows["youtube_music"]["found"]:
        unavailable.append({"what": "YouTube comments", "why": "The comment count is not on YouTube's public page."})

    by = f" by {track['artist']}" if track["artist"] else ""
    return {
        "id": uuid.uuid4().hex[:12],
        "dataset": {"name": f"{track['title']}{by}", "is_sample": False, "kind": "link", "songs": 1,
                    "first_date": "", "last_date": "", "notes": [], "ignored_columns": []},
        "money_floor": DEFAULT_MONEY_FLOOR,
        "totals": {},
        "songs": [],
        "model": {"note": MODEL_NOTE, **{k: model.metrics.get(k) for k in
                                          ("trained_on", "accuracy", "roc_auc", "songs_test", "label")}},
        "track": {
            "track_id": track_id, "title": track["title"], "artist": track["artist"] or "",
            "release_date": track["release_date"] or "", "duration": track["duration"], "isrc": track["isrc"] or "",
            "service": track["service"], "service_name": PLATFORM_NAMES.get(track["service"], track["service"]),
            "url": track["url"], "checked_words": when_words(now, now),
            "platforms": table, "money": money,
            "rates": [{"platform": p, "name": PLATFORM_NAMES[p], "low": rates[p][0], "high": rates[p][1]} for p in DEFAULT_RATES],
            "tracking": tracking, "spotify": spotify, "call": call, "call_status": call_status,
            "suggestions": ideas, "unavailable": unavailable, "problems": list(problems or []),
        },
    }
