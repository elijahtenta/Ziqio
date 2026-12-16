import json

import pytest

from ziqio_backend.ingest import DataError, read_dataset


def csv(*lines):
    return "\n".join(lines) + "\n"


def test_loose_column_names_and_money_signs_are_understood():
    data = csv("Track,Day,Plays,Unique Listeners,Earnings",
               "Song A,2026-03-01,\"1,200\",800,$3.50",
               "Song A,2026-03-02,1300,850,$4.00")
    ds = read_dataset(data)
    song = ds.songs[0]
    assert song.title == "Song A"
    assert song.dates == ["2026-03-01", "2026-03-02"]
    assert list(song.streams) == [1200.0, 1300.0]
    assert list(song.listeners) == [800.0, 850.0]
    assert list(song.revenue) == [3.5, 4.0]
    assert song.posts is None and song.engagement is None


def test_rows_for_the_same_day_are_added_and_missing_days_are_zero():
    data = csv("song,date,streams", "A,2026-03-01,10", "A,2026-03-01,5", "A,2026-03-04,7")
    ds = read_dataset(data)
    song = ds.songs[0]
    assert song.dates == ["2026-03-01", "2026-03-02", "2026-03-03", "2026-03-04"]
    assert list(song.streams) == [15.0, 0.0, 0.0, 7.0]
    assert song.filled_days == 2
    assert any("2 missing days" in note for note in ds.notes)


def test_engagement_is_likes_comments_and_shares_added_up():
    data = csv("song,date,streams,posts,likes,comments,shares", "A,2026-03-01,10,2,30,4,6")
    song = read_dataset(data).songs[0]
    assert list(song.engagement) == [40.0]


def test_json_rows_and_the_songs_shape_both_load():
    rows = [{"song": "A", "date": "2026-03-01", "streams": 5}, {"song": "B", "date": "2026-03-01", "streams": 9}]
    assert [s.title for s in read_dataset(json.dumps(rows)).songs] == ["A", "B"]
    nested = {"songs": [{"title": "C", "artist": "Someone", "daily": [{"date": "2026-03-01", "streams": 3}]}]}
    song = read_dataset(nested).songs[0]
    assert (song.title, song.artist, list(song.streams)) == ("C", "Someone", [3.0])


def test_a_single_song_needs_no_song_column_and_unknown_columns_are_reported():
    ds = read_dataset(csv("date,streams,mood", "2026-03-01,5,happy"))
    assert ds.songs[0].title == "Untitled song"
    assert ds.ignored_columns == ["mood"]


@pytest.mark.parametrize("data, says", [
    ("", "No data"),
    (csv("song,streams", "A,5"), "No date column"),
    (csv("song,date", "A,2026-03-01"), "No streams column"),
    (csv("song,date,streams", "A,not a date,5"), "None of the dates"),
    ("[{]", "does not parse"),
])
def test_unreadable_data_says_what_is_wrong(data, says):
    with pytest.raises(DataError) as err:
        read_dataset(data)
    assert says in str(err.value)
