"""Turns a dataset into Ziqio's analysis: for each song, the money, the daily listeners, the
social numbers, and the model's call on whether it will take off or stagnate."""
from __future__ import annotations

import math
import uuid

import numpy as np

from ziqio_ml.features import MIN_DAYS, WINDOW, compute_features
from ziqio_ml.model import Call, TakeoffModel

from .ingest import Dataset, SongSeries

DEFAULT_MONEY_FLOOR = 100.0  # dollars over 28 days at or above which a song counts as earning
MODEL_NOTE = ("The take-off call comes from a model trained on simulated songs, not on real release "
              "histories, so treat it as provisional.")


def _num(value, digits: int = 2):
    """A plain number for JSON, or None for anything that is not finite."""
    if value is None:
        return None
    value = float(value)
    return round(value, digits) if math.isfinite(value) else None


def _change_pct(now: float, before: float):
    return None if before <= 0 else _num((now - before) / before * 100.0, 1)


UP, DOWN, PLAIN = 1, -1, 0  # which way a fact points: towards taking off, towards stagnating, neither


def _versus(log_ratio: float) -> tuple[str, int]:
    pct = (math.exp(log_ratio) - 1.0) * 100.0
    if abs(pct) < 3:
        return "level with", DOWN
    return (f"up {pct:.0f}% on", UP) if pct > 0 else (f"down {abs(pct):.0f}% on", DOWN)


def _phrase(feature: str, value: float, song: dict) -> tuple[str, int] | None:
    """One feature of a song said in plain words, and which way it points. None when there is
    nothing useful to say."""
    if value is None or not math.isfinite(value):
        return None
    social = song["social"]
    if feature == "growth_7":
        words, way = _versus(value)
        return f"streams this week are {words} the week before", way
    if feature == "growth_14":
        words, way = _versus(value)
        return f"the last two weeks of streams are {words} the two before", way
    if feature == "listener_growth_7":
        words, way = _versus(value)
        return f"daily listeners are {words} the week before", way
    if feature == "accel":
        if value > 0.03:
            return "growth is speeding up", UP
        return ("growth is slowing down", DOWN) if value < -0.03 else ("growth is holding its pace", PLAIN)
    if feature == "slope_14":
        daily = (math.exp(value) - 1.0) * 100.0
        if abs(daily) < 0.5:
            return "streams have been level for two weeks", DOWN
        if daily > 0:
            return f"streams have climbed about {daily:.1f}% a day for two weeks", UP
        return f"streams have slid about {abs(daily):.1f}% a day for two weeks", DOWN
    if feature == "volatility":
        return ("daily numbers are jumpy, as after a one-off spike", DOWN) if value > 0.2 else ("daily numbers are steady", PLAIN)
    if feature == "streams_per_listener":
        if value >= 1.6:
            return f"listeners come back to it ({value:.1f} streams per listener)", UP
        if value < 1.35:
            return f"most listeners play it once ({value:.1f} streams per listener)", DOWN
        return f"listeners play it {value:.1f} times each", PLAIN
    if feature == "spl_change":
        if abs(value) < 0.03:
            return "repeat listening is unchanged", DOWN
        return ("repeat listening is rising", UP) if value > 0 else ("repeat listening is falling", DOWN)
    if feature == "posts_7":
        count = social["posts_7"] or 0
        return f"{count:,.0f} post{'s' if count != 1 else ''} about it this week", PLAIN
    if feature == "post_growth":
        now, before = social["posts_7"] or 0, social["posts_prev_7"] or 0
        if now == before:
            return f"posts are level at {now:,.0f} a week", DOWN
        if now > before:
            return f"posts went up from {before:,.0f} to {now:,.0f} this week", UP
        return f"posts went down from {before:,.0f} to {now:,.0f} this week", DOWN
    if feature == "eng_per_post":
        return f"each post draws about {math.expm1(value):,.0f} reactions", PLAIN
    if feature == "eng_per_post_change":
        now, before = social["per_post_7"], social["per_post_prev_7"]
        if now is None or before is None or abs(value) < 0.05:
            return "reactions per post are unchanged", DOWN
        if value > 0:
            return f"each post is drawing more reactions than last week ({now:,.0f} against {before:,.0f})", UP
        return f"each post is drawing fewer reactions than last week ({now:,.0f} against {before:,.0f})", DOWN
    if feature == "eng_per_listener":
        return f"{math.expm1(value):,.0f} reactions per 1,000 listeners this week", PLAIN
    if feature == "peak_ratio":
        if value >= 0.97:
            return "it is at its best level in the data", UP
        return f"it is at {value * 100:.0f}% of its best week", DOWN
    if feature == "days_since_peak":
        days = round(value * min(song["days"], WINDOW))
        if days <= 3:
            return "its best day was in the last few days", UP
        return f"its best day was {days} days ago", DOWN
    if feature == "level":
        return f"it averages {10 ** value - 1:,.0f} streams a day", PLAIN
    return None


def _call_block(call: Call, features: dict, song: dict) -> dict:
    """The call with its reasons. A reason is a feature that pushed the model towards the call
    and also reads that way in plain words; "against" is the strongest sign the other way."""
    towards = UP if call.label == "take_off" else DOWN
    reasons, against = [], []
    for feature, push in call.pushes:
        said = _phrase(feature, features.get(feature), song)
        if not said or said[1] == PLAIN:
            continue
        text, way = said
        pushed = UP if push > 0 else DOWN
        if way == towards and pushed == towards and abs(push) >= 0.1 and len(reasons) < 3:
            reasons.append(text)
        elif way == -towards and pushed == -towards and abs(push) >= 0.25 and len(against) < 1:
            against.append(text)
    if not reasons:
        reasons.append("its mix of growth, repeat listening and social activity looks like songs that "
                       + ("took off" if towards == UP else "stayed flat or fell") + " in training")
    if call.label == "take_off":
        headline = "Likely to take off" if call.confidence == "clear" else "Leaning towards taking off"
    else:
        headline = "Likely to stagnate" if call.confidence == "clear" else "Leaning towards stagnating"
    return {
        "label": call.label,
        "probability": _num(call.probability, 3),
        "confidence": call.confidence,
        "headline": headline,
        "reasons": reasons,
        "against": against,
    }


def analyze_song(series: SongSeries, model: TakeoffModel, money_floor: float) -> dict:
    s = series.streams
    days = len(s)
    week, before = s[-7:], s[-14:-7]
    song: dict = {
        "title": series.title, "artist": series.artist, "days": days,
        "first_date": series.dates[0], "last_date": series.dates[-1],
    }

    song["streams"] = {
        "avg_7": _num(week.mean(), 0),
        "prev_avg_7": _num(before.mean(), 0) if days >= 14 else None,
        "change_pct": _change_pct(week.mean(), before.mean()) if days >= 14 else None,
        "total": _num(s.sum(), 0),
    }

    li = series.listeners
    basis = li if li is not None else s
    peak = int(np.argmax(basis))
    song["listeners"] = {
        "has_listeners": li is not None,
        "basis": "listeners" if li is not None else "streams",
        "avg_7": _num(basis[-7:].mean(), 0),
        "prev_avg_7": _num(basis[-14:-7].mean(), 0) if days >= 14 else None,
        "change_pct": _change_pct(basis[-7:].mean(), basis[-14:-7].mean()) if days >= 14 else None,
        "latest": _num(basis[-1], 0),
        "peak": _num(basis[peak], 0),
        "peak_date": series.dates[peak],
    }

    span = min(28, days)
    rev, spend = series.revenue, series.spend
    money: dict = {"has_revenue": rev is not None, "span_days": span, "share": None}
    if rev is not None:
        revenue_span = float(rev[-span:].sum())
        floor = money_floor * span / 28.0
        money.update({
            "revenue_total": _num(rev.sum()),
            "revenue_28": _num(revenue_span),
            "revenue_prev_28": _num(rev[-56:-28].sum()) if days >= 56 else None,
            "revenue_7": _num(rev[-7:].sum()),
            "per_1k_streams": _num(1000.0 * rev.sum() / s.sum()) if s.sum() > 0 else None,
            "spend_28": _num(spend[-span:].sum()) if spend is not None else None,
            "net_28": _num(revenue_span - spend[-span:].sum()) if spend is not None else None,
        })
        if spend is not None:
            money["status"] = "profit" if money["net_28"] > 0 else "loss"
        elif revenue_span >= floor:
            money["status"] = "earning"
        elif revenue_span >= floor / 10.0:
            money["status"] = "small"
        else:
            money["status"] = "not_earning"
    else:
        money["status"] = "unknown"
    song["money"] = money

    po, en = series.posts, series.engagement
    social: dict = {"has_posts": po is not None, "has_engagement": en is not None,
                    "posts_7": None, "posts_prev_7": None, "posts_total": None, "engagement_7": None,
                    "engagement_prev_7": None, "per_post_7": None, "per_post_prev_7": None, "per_1k_listeners": None}
    if po is not None:
        social.update({"posts_7": _num(po[-7:].sum(), 0), "posts_total": _num(po.sum(), 0),
                       "posts_prev_7": _num(po[-14:-7].sum(), 0) if days >= 14 else None})
    if en is not None:
        social.update({"engagement_7": _num(en[-7:].sum(), 0),
                       "engagement_prev_7": _num(en[-14:-7].sum(), 0) if days >= 14 else None})
        if po is not None:
            social["per_post_7"] = _num(en[-7:].sum() / max(po[-7:].sum(), 1.0), 0)
            social["per_post_prev_7"] = _num(en[-14:-7].sum() / max(po[-14:-7].sum(), 1.0), 0) if days >= 14 else None
        if li is not None and li[-7:].sum() > 0:
            social["per_1k_listeners"] = _num(1000.0 * en[-7:].sum() / li[-7:].sum(), 1)
    song["social"] = social

    song["spark"] = [_num(v, 0) for v in basis[-WINDOW:]]

    if days >= MIN_DAYS:
        features = compute_features(s, li, po, en)
        song["call"] = _call_block(model.call(features), features, song)
        song["no_call_reason"] = None
    else:
        song["call"] = None
        song["no_call_reason"] = (f"Needs at least {MIN_DAYS} days of data to make a call; "
                                  f"this song has {days}.")
    return song


def analyze(dataset: Dataset, model: TakeoffModel, name: str = "Your data", is_sample: bool = False,
            money_floor: float = DEFAULT_MONEY_FLOOR) -> dict:
    songs = [analyze_song(series, model, money_floor) for series in dataset.songs]

    total_28 = sum(song["money"].get("revenue_28") or 0.0 for song in songs)
    for song in songs:
        if song["money"]["has_revenue"] and total_28 > 0:
            song["money"]["share"] = _num(song["money"]["revenue_28"] / total_28, 3)

    return {
        "id": uuid.uuid4().hex[:12],
        "dataset": {
            "name": name,
            "is_sample": is_sample,
            "songs": len(songs),
            "first_date": min(song["first_date"] for song in songs),
            "last_date": max(song["last_date"] for song in songs),
            "notes": dataset.notes,
            "ignored_columns": dataset.ignored_columns,
        },
        "money_floor": money_floor,
        "totals": {
            "revenue_28": _num(total_28),
            "listeners_7_avg": _num(sum(song["listeners"]["avg_7"] or 0 for song in songs), 0),
            "listeners_basis": "listeners" if all(song["listeners"]["has_listeners"] for song in songs) else "streams",
            "posts_7": _num(sum(song["social"]["posts_7"] or 0 for song in songs), 0),
        },
        "songs": songs,
        "model": {"note": MODEL_NOTE, **{k: model.metrics.get(k) for k in
                                          ("trained_on", "accuracy", "roc_auc", "songs_test", "label")}},
    }
