from datetime import date, datetime, timedelta, timezone

import pytest

from ziqio_backend.tracking import Store, daily_counts, day_totals


def at(day, hour=12):
    return datetime(2026, 12, day, hour, tzinfo=timezone.utc)


def test_a_days_total_is_its_last_reading():
    readings = [(at(1, 9), 100.0), (at(1, 21), 130.0), (at(2, 8), 150.0)]
    assert day_totals(readings) == [(date(2026, 12, 1), 130.0), (date(2026, 12, 2), 150.0)]


def test_plays_per_day_are_the_differences_between_day_totals():
    totals = [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 160.0), (date(2026, 12, 3), 250.0)]
    days, so_far = daily_counts(totals, today=date(2026, 12, 4))
    assert days == [{"day": "2026-12-02", "value": 60.0, "averaged": False},
                    {"day": "2026-12-03", "value": 90.0, "averaged": False}]
    assert so_far is None


def test_the_first_day_has_nothing_to_compare_with():
    assert daily_counts([(date(2026, 12, 1), 100.0)], today=date(2026, 12, 1)) == ([], None)


def test_today_is_counted_so_far_and_not_as_a_finished_day():
    totals = [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 140.0)]
    assert daily_counts(totals, today=date(2026, 12, 2)) == ([], 40.0)


def test_missed_days_share_the_gap_evenly_and_are_marked():
    totals = [(date(2026, 12, 1), 100.0), (date(2026, 12, 4), 400.0)]
    days, _ = daily_counts(totals, today=date(2026, 12, 10))
    assert [d["day"] for d in days] == ["2026-12-02", "2026-12-03", "2026-12-04"]
    assert all(d["value"] == 100.0 and d["averaged"] for d in days)


def test_a_total_that_went_down_counts_as_no_plays():
    totals = [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 90.0)]
    assert daily_counts(totals, today=date(2026, 12, 5))[0][0]["value"] == 0.0


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite3")
    yield s
    s.close()


def test_a_song_is_kept_once_however_often_its_link_is_pasted(store):
    first = store.upsert_track("spotify:abc", "spotify", "https://x", "Song", "Artist", "2026-01-01", 200.0)
    again = store.upsert_track("spotify:abc", "spotify", "https://x", "Song", None, None)
    assert first == again
    track = store.get_track(first)
    assert (track["artist"], track["release_date"], track["duration"]) == ("Artist", "2026-01-01", 200.0)
    assert [t["id"] for t in store.list_tracks()] == [first]


def test_readings_are_kept_per_counter_and_the_newest_is_found(store):
    song = store.upsert_track("youtube:abc", "youtube", "https://x", "Song", "Artist", None)
    store.set_platform(song, "youtube", "abc", "https://x", "Song", "Artist", 200.0, "link", "2026-01-01")
    store.add_snapshot(song, "youtube", {"views": 10, "likes": 2, "comments": None}, at(1))
    store.add_snapshot(song, "youtube", {"views": 25, "likes": 3}, at(2))
    assert [v for _, v in store.readings(song, "youtube", "views")] == [10.0, 25.0]
    latest = store.latest(song)
    assert latest[("youtube", "views")][0] == 25.0 and latest[("youtube", "likes")][0] == 3.0
    assert ("youtube", "comments") not in latest
    assert store.platforms(song)["youtube"]["published"] == "2026-01-01"


def test_changing_which_video_is_the_song_drops_the_old_videos_readings(store):
    song = store.upsert_track("spotify:abc", "spotify", "https://x", "Song", "Artist", None)
    store.set_platform(song, "youtube", "wrong", "https://a", "Other", "Someone", 200.0, "possible")
    store.add_snapshot(song, "youtube", {"views": 999}, at(1))
    store.set_platform(song, "youtube", "wrong", "https://a", "Other", "Someone", 200.0, "possible")
    assert len(store.readings(song, "youtube", "views")) == 1  # same video: readings stay
    store.set_platform(song, "youtube", "right", "https://b", "Song", "Artist", 201.0, "confirmed")
    assert store.readings(song, "youtube", "views") == []
    assert store.platforms(song)["youtube"]["match"] == "confirmed"


def test_exports_and_settings_are_kept(store):
    song = store.upsert_track("spotify:abc", "spotify", "https://x", "Song", "Artist", None)
    store.save_import(song, "s4a", {"rows": [{"date": "2026-12-01", "streams": 5}]})
    assert store.imports(song)["s4a"]["rows"][0]["streams"] == 5
    assert store.get_setting("rates", {}) == {}
    store.set_setting("rates", {"spotify": [0.002, 0.004]})
    assert store.get_setting("rates")["spotify"] == [0.002, 0.004]
