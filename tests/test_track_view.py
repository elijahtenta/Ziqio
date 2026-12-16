from datetime import datetime, timedelta, timezone

import pytest

from ziqio_ml.model import TakeoffModel
from ziqio_backend import imports, track_view, tracks
from ziqio_backend.tracking import Store

MODEL = TakeoffModel.load()
NOW = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)
SPOTIFY_LINK = "https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8?si=abc"
DISTROKID = (
    "Sale Month,Store,Title,Earnings (USD)\n"
    "2026-09,Spotify,Never Gonna Give You Up,120.00\n"
    "2026-10,Spotify,Never Gonna Give You Up,150.00\n"
    "2026-10,Apple Music,Never Gonna Give You Up,40.00\n"
    "2026-10,Pandora,Never Gonna Give You Up,5.00\n"
)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite3")
    yield s
    s.close()


@pytest.fixture
def song(store, pages):
    track_id, problems = tracks.add_link(store, SPOTIFY_LINK, NOW)
    assert problems == []
    return track_id


def rows_of(analysis):
    return {row["platform"]: row for row in analysis["track"]["platforms"]}


def test_a_spotify_link_is_identified_and_found_on_the_other_platforms(store, song, pages):
    track = store.get_track(song)
    assert (track["title"], track["artist"], track["release_date"]) == ("Never Gonna Give You Up", "Rick Astley", "1987-11-16")
    assert track["isrc"] == "GBARL9300135"  # from Deezer's public track data
    found = store.platforms(song)
    assert {name: page["match"] for name, page in found.items()} == {
        "spotify": "link", "apple": "match", "deezer": "match", "youtube": "match", "youtube_music": "match"}
    assert found["youtube"]["ext_id"] == "dQw4w9WgXcQ" and found["youtube_music"]["ext_id"] == "lYBUbBu4W08"
    assert not any("soundcloud" in url for url in pages)  # SoundCloud has no public search to use


def test_the_table_has_real_counts_where_they_are_published_and_says_so_where_not(store, song):
    table = rows_of(track_view.build(store, song, MODEL, NOW))
    assert list(table) == ["spotify", "apple", "youtube", "youtube_music", "soundcloud", "deezer", "amazon", "tidal"]
    assert table["youtube"]["streams"] == 1847094203 and table["youtube"]["streams_label"] == "views"
    assert table["youtube"]["source_words"] == "Live from YouTube, fetched today at 13:00"
    assert table["youtube_music"]["streams"] == 147478919
    for name in ("spotify", "apple", "deezer", "amazon", "tidal"):
        assert table[name]["streams"] is None and table[name]["status"].startswith("Not published"), name
    assert table["soundcloud"]["status"].startswith("Not looked up")
    assert "rank is 697,800" in table["deezer"]["status"] and "not streams" in table["deezer"]["status"]


def test_money_is_an_estimate_range_only_where_there_is_a_real_count(store, song):
    analysis = track_view.build(store, song, MODEL, NOW)
    table = rows_of(analysis)
    money = table["youtube"]["money"]
    assert money["kind"] == "estimate"
    assert money["low"] == pytest.approx(1847094203 * 0.0007, abs=0.01)
    assert money["high"] == pytest.approx(1847094203 * 0.002, abs=0.01)
    assert table["youtube"]["money_words"].startswith("Estimate: ")
    for name in ("spotify", "apple", "soundcloud", "deezer", "amazon", "tidal"):
        assert table[name]["money"] is None and table[name]["money_words"].startswith("No money figure"), name
    total = analysis["track"]["money"]
    assert total["actual_total"] is None
    assert total["estimate_low"] == pytest.approx(1847094203 * 0.0007 + 147478919 * 0.001, abs=0.02)
    assert total["estimate_platforms"] == ["YouTube", "YouTube Music"]


def test_changing_a_rate_changes_the_estimate(store, song):
    track_view.set_rates(store, {"youtube": [0.001, 0.003]})
    money = rows_of(track_view.build(store, song, MODEL, NOW))["youtube"]["money"]
    assert money["low"] == pytest.approx(1847094203 * 0.001, abs=0.01) and money["rate_high"] == 0.003
    with pytest.raises(ValueError):
        track_view.set_rates(store, {"youtube": [0.5, 7]})
    with pytest.raises(ValueError):
        track_view.set_rates(store, {"myspace": [0.001, 0.002]})


def test_a_royalty_report_gives_actual_money_per_platform(store, song):
    store.save_import(song, "royalties", imports.read_royalties(DISTROKID), NOW)
    analysis = track_view.build(store, song, MODEL, NOW)
    table = rows_of(analysis)
    assert table["spotify"]["money"] == {"kind": "actual", "amount": 270.0, "period": "Sep 2026 to Oct 2026"}
    assert table["spotify"]["money_words"] == "Actual: $270.00, Sep 2026 to Oct 2026, from your royalty report"
    assert table["apple"]["money"] == {"kind": "actual", "amount": 40.0, "period": "Oct 2026"}  # its own months only
    assert table["other"]["money"]["amount"] == 5.0  # a store with no row of its own
    assert table["youtube"]["money"]["kind"] == "estimate"  # nothing reported for it, so the estimate stays
    assert table["tidal"]["money_words"] == "No money figure. Your royalty report has no line for this platform."
    assert analysis["track"]["money"]["actual_total"] == 315.0


def test_actual_money_replaces_the_estimate_for_that_platform(store, song):
    report = DISTROKID + "2026-10,YouTube,Never Gonna Give You Up,60.00\n"
    store.save_import(song, "royalties", imports.read_royalties(report), NOW)
    money = rows_of(track_view.build(store, song, MODEL, NOW))["youtube"]["money"]
    assert money["kind"] == "actual" and money["amount"] == 60.0


def test_stores_in_a_report_land_on_the_right_row():
    assert track_view.store_platform("Spotify") == "spotify"
    assert track_view.store_platform("iTunes/Apple") == "apple"
    assert track_view.store_platform("YouTube (Ads)") == "youtube"
    assert track_view.store_platform("YouTube Music") == "youtube_music"
    assert track_view.store_platform("Amazon Unlimited (Streaming)") == "amazon"
    assert track_view.store_platform("Pandora") == "other"


def test_day_one_says_tracking_has_started_and_gives_no_daily_numbers(store, song):
    track = track_view.build(store, song, MODEL, NOW)["track"]
    tracking = track["tracking"]
    assert tracking["days"] == 0 and tracking["message"].startswith("Tracking started today.")
    assert all(s["daily"] == [] for s in tracking["series"])
    youtube = rows_of({"track": track})["youtube"]
    assert youtube["published"] == "2009-10-24"
    assert youtube["average_per_day"] == pytest.approx(1847094203 / 6261, rel=1e-3)  # a lifetime average
    assert track["call"] is None
    status = track["call_status"]
    assert status["ready"] is False and status["have_days"] == 0 and status["need_days"] == 14
    assert status["message"].startswith("Not enough days yet.")


def test_enough_tracked_days_give_plays_per_day_and_a_call(store, song):
    total = 1847094203.0
    for day in range(1, 17):  # one reading a day for sixteen more days, growing faster each day
        total += 100000 * 1.2 ** day
        store.add_snapshot(song, "youtube", {"views": total}, NOW + timedelta(days=day))
    track = track_view.build(store, song, MODEL, NOW + timedelta(days=16, hours=1))["track"]
    youtube = next(s for s in track["tracking"]["series"] if s["platform"] == "youtube")
    assert youtube["days"] == 15  # day 16 is today and still running
    assert youtube["daily"][0] == {"day": "2026-12-16", "value": pytest.approx(120000.0), "averaged": False}
    assert youtube["today_so_far"] == pytest.approx(100000 * 1.2 ** 16)
    assert track["tracking"]["last_7"] > track["tracking"]["prev_7"]
    call = track["call"]
    assert call["label"] in ("take_off", "stagnate") and 0.01 <= call["probability"] <= 0.99
    assert track["call_status"]["ready"] and "15 tracked days of YouTube views" in track["call_status"]["message"]
    assert not any("streams" in reason for reason in call["reasons"])  # it speaks of views here


def test_a_spotify_export_fills_the_spotify_row_and_allows_a_call(store, song):
    lines = ["date,listeners,streams,followers"]
    for i in range(30):
        lines.append(f"2026-11-{i + 1:02d},{800 + 10 * i},{1200 + 20 * i},{5000 + i}")
    store.save_import(song, "s4a", imports.read_s4a("\n".join(lines)), NOW)
    analysis = track_view.build(store, song, MODEL, NOW)
    spotify_row = rows_of(analysis)["spotify"]
    assert spotify_row["streams"] == sum(1200 + 20 * i for i in range(30))
    assert spotify_row["streams_kind"] == "export"
    assert spotify_row["source_words"] == "From your Spotify for Artists export, 2026-11-01 to 2026-11-30"
    assert spotify_row["money"]["kind"] == "estimate" and "streams in your export" in spotify_row["money_words"]
    track = analysis["track"]
    assert track["spotify"]["listeners"]["has_listeners"] and track["spotify"]["followers"] == 5029
    assert track["call_status"]["ready"] and track["call_status"]["basis"] == "your Spotify for Artists export"
    assert not any(u["what"].startswith("Spotify streams") for u in track["unavailable"])


def test_what_cannot_be_had_is_listed_in_plain_words(store, song):
    listed = {u["what"]: u["why"] for u in track_view.build(store, song, MODEL, NOW)["track"]["unavailable"]}
    assert "Spotify for Artists" in listed["Spotify streams and daily listeners"]
    assert "royalty report" in listed["What the song really earned"]
    assert "paid data provider" in listed["Social posts"]
    assert "no stream count" in listed["Apple Music, Amazon Music, Tidal and Deezer streams"]


def test_a_youtube_link_is_read_as_the_song_it_is_a_video_of(store, pages):
    track_id, _ = tracks.add_link(store, "https://youtu.be/dQw4w9WgXcQ", NOW)
    track = store.get_track(track_id)
    assert (track["title"], track["artist"]) == ("Never Gonna Give You Up", "Rick Astley")  # not the video's long title
    found = store.platforms(track_id)
    assert found["youtube"]["match"] == "link" and found["youtube_music"]["match"] == "match"
    assert "spotify" not in found  # Spotify has no public search, so it is not guessed at


def test_pasting_a_platforms_link_corrects_that_row(store, song, pages):
    platform = tracks.set_platform_link(store, song, "https://soundcloud.com/rick-astley-official/cry-for-help-reimagined-3", NOW)
    assert platform == "soundcloud"
    row = rows_of(track_view.build(store, song, MODEL, NOW))["soundcloud"]
    assert row["match_words"] == "Confirmed by you" and row["streams"] == 453 and row["streams_label"] == "plays"
    assert {x["name"]: x["value"] for x in row["extra"]} == {"Likes": 40, "Comments": 0, "Reposts": 1}
    assert row["money"]["kind"] == "estimate"


def test_suggestions_each_say_which_number_prompted_them(store, song):
    ideas = track_view.build(store, song, MODEL, NOW)["track"]["suggestions"]
    assert ideas["growth"] and ideas["promotion"]
    for idea in ideas["growth"] + ideas["promotion"]:
        assert idea["title"] and idea["text"] and any(ch.isdigit() for ch in idea["because"]), idea
    titles = [idea["title"] for idea in ideas["growth"]]
    assert "Make sure YouTube plays are monetised" in titles  # many plays, no report loaded to confirm they pay


def test_a_report_with_no_youtube_money_prompts_a_check(store, song):
    store.save_import(song, "royalties", imports.read_royalties(DISTROKID), NOW)
    growth = track_view.build(store, song, MODEL, NOW)["track"]["suggestions"]["growth"]
    check = next(idea for idea in growth if idea["title"] == "Check that YouTube is paying you")
    assert "no YouTube earnings in the royalty report" in check["because"]
    lean = next(idea for idea in growth if idea["title"].startswith("Earnings lean on"))
    assert "86%" in lean["because"] and "Spotify" in lean["because"]


def test_a_second_search_is_tried_when_the_first_finds_nothing(store, monkeypatch):
    from conftest import ROUTES, fixture_text
    asked = []

    def saved(url):
        asked.append(url)
        if "api.deezer.com/search" in url and "artist%3A" in url:
            return url, '{"data": [], "total": 0}'  # the exact artist-and-track search comes back empty
        if "itunes.apple.com/search" in url and "attribute" not in url:
            return url, '{"resultCount": 0, "results": []}'
        for part, name in ROUTES:
            if part in url:
                return url, fixture_text(name)
        raise AssertionError(url)

    monkeypatch.setattr("ziqio_backend.sources.http_get", saved)
    track_id, problems = tracks.add_link(store, SPOTIFY_LINK, NOW)
    found = store.platforms(track_id)
    assert problems == [] and found["deezer"]["match"] == "match" and found["apple"]["match"] == "match"
    assert sum("api.deezer.com/search" in url for url in asked) == 2
    assert sum("itunes.apple.com/search" in url for url in asked) == 2


def test_a_song_with_no_numbers_gets_no_suggestions(store):
    from ziqio_backend import suggestions
    from datetime import date
    empty = {key: {"name": name, "found": False, "streams": None, "extra": [], "money": None}
             for key, name in tracks.PLATFORM_NAMES.items()}
    empty["apple"]["found"] = empty["deezer"]["found"] = True
    ideas = suggestions.build({"title": "X", "artist": "Y", "release_date": "2020-01-01"}, empty, None, None,
                              {"last_7": None, "prev_7": None}, track_view.DEFAULT_RATES, date(2026, 12, 15))
    assert ideas["growth"] == []  # nothing counted, and nothing missing from the searches
    assert [i["title"] for i in ideas["promotion"]] == ["Put the song on YouTube"]  # based on the search finding nothing
    empty["apple"]["found"] = False
    empty["spotify"]["found"] = True
    ideas = suggestions.build({"title": "X", "artist": "Y", "release_date": "2020-01-01"}, empty, None, None,
                              {"last_7": None, "prev_7": None}, track_view.DEFAULT_RATES, date(2026, 12, 15))
    assert [i["title"] for i in ideas["growth"]] == ["Not found on Apple Music", "See what each platform really pays"]
    assert ideas["growth"][0]["because"].startswith("0 matches")
