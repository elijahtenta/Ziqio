import pytest

from ziqio_backend import imports
from ziqio_backend.ingest import DataError

S4A = "date,listeners,streams,followers\n2026-11-01,800,1200,5000\n2026-11-02,850,1300,5004\n"
DISTROKID = (
    "Reporting Date,Sale Month,Store,Artist,Title,ISRC,UPC,Quantity,Team Percentage,Song/Album,Country Of Sale,"
    "Songwriter Royalties Withheld,Earnings (USD)\n"
    "2026-11-15,2026-09,Spotify,Me,My Song,X,1,1000,100,Song,US,0,3.50\n"
    "2026-11-15,2026-09,Apple Music,Me,My Song,X,1,200,100,Song,US,0,1.60\n"
    "2026-12-15,2026-10,Spotify,Me,My Song,X,1,40000,100,Song,US,0,140.25\n"
    "2026-12-15,2026-10,YouTube Music,Me,My Song,X,1,500,100,Song,US,0,0.90\n"
    "2026-12-15,2026-10,Spotify,Me,Another Song,Y,2,9000,100,Song,US,0,31.00\n"
)
TUNECORE = (
    "Sales Period,Posted Date,Store Name,Country Of Sale,Artist,Release Type,Release Title,Song Title,Label,UPC,"
    "Optional UPC,TC Song ID,Optional ISRC,Sales Type,# Units Sold,Per Unit Price,Net Sales,Net Sales Currency,"
    "Exchange Rate,Total Earned,Currency\n"
    "2026-10-01,2026-12-01,Spotify,US,Me,Single,My Song,My Song,Me,1,,9,,Stream,1000,0.004,4.00,USD,1,3.60,USD\n"
)
DAILY = "song,date,streams,revenue\nA,2026-11-01,10,0.04\n"


def test_each_kind_of_file_is_told_from_its_headings():
    assert imports.detect(S4A) == "s4a"
    assert imports.detect(DISTROKID) == "royalties"
    assert imports.detect(TUNECORE) == "royalties"
    assert imports.detect(DAILY) == "daily"
    assert imports.detect('[{"song": "A", "date": "2026-11-01", "streams": 3}]') == "daily"


def test_an_unknown_file_says_what_is_expected_and_what_it_saw():
    with pytest.raises(DataError) as err:
        imports.detect("name,colour\nx,blue\n")
    text = str(err.value)
    assert "don't recognise" in text and "Spotify for Artists timeline" in text and "royalty report" in text
    assert "name, colour" in text


def test_a_spotify_for_artists_timeline_becomes_daily_rows():
    rows = imports.read_s4a(S4A)["rows"]
    assert rows[0] == {"date": "2026-11-01", "streams": 1200.0, "listeners": 800.0, "followers": 5000.0}
    assert len(rows) == 2


def test_a_royalty_report_is_read_by_month_title_and_store():
    report = imports.read_royalties(DISTROKID)
    assert report["currency"] == "USD" and report["has_titles"] is True
    assert report["rows"][0] == {"month": "2026-09", "title": "My Song", "store": "Spotify", "amount": 3.5}
    other = imports.read_royalties(TUNECORE)
    assert other["rows"] == [{"month": "2026-10", "title": "My Song", "store": "Spotify", "amount": 3.6}]
    assert other["columns"]["earnings"] == "Total Earned" and other["currency"] == "USD"


def test_only_this_songs_rows_are_summed_and_other_titles_are_listed():
    mine = imports.royalties_for(imports.read_royalties(DISTROKID), "My Song", money_floor=100)
    assert mine["matched"] == "title" and mine["rows"] == 4
    assert mine["total"] == 146.25
    assert mine["months"] == [{"month": "2026-09", "amount": 5.1}, {"month": "2026-10", "amount": 141.15}]
    assert mine["stores"][0] == {"store": "Spotify", "amount": 143.75, "first": "2026-09", "last": "2026-10"}
    assert mine["status"] == "earning"  # the latest month is over the floor
    assert mine["other_titles"] == [{"title": "Another Song", "amount": 31.0}]


def test_a_video_title_still_finds_the_songs_rows():
    mine = imports.royalties_for(imports.read_royalties(DISTROKID), "Me - My Song (Official Video)", money_floor=100)
    assert mine["matched"] == "title" and mine["total"] == 146.25


def test_a_report_without_this_song_says_none_matched():
    mine = imports.royalties_for(imports.read_royalties(DISTROKID), "A Song Not In The Report", money_floor=100)
    assert mine["matched"] == "none" and mine["total"] == 0 and mine["status"] == "unknown"
    assert {t["title"] for t in mine["other_titles"]} == {"My Song", "Another Song"}
