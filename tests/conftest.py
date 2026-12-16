"""Test set-up: a throwaway database, no background refreshing, and no real network."""
import os
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ziqio-tests-")
os.environ["ZIQIO_DB"] = str(Path(_TMP) / "ziqio.sqlite3")
os.environ["ZIQIO_REFRESH"] = "0"

FIXTURES = Path(__file__).parent / "fixtures"

# Which saved page stands in for which address. The first match wins.
ROUTES = [
    ("open.spotify.com/embed/track/", "spotify_embed.html"),
    ("api.deezer.com/search", "deezer_search.json"),
    ("api.deezer.com/track/", "deezer_track.json"),
    ("itunes.apple.com/search", "itunes_search.json"),
    ("youtube.com/results?search_query=%22", "youtube_search_topic.html"),
    ("youtube.com/results", "youtube_search.html"),
    ("youtube.com/watch?v=lYBUbBu4W08", "youtube_watch_topic.html"),
    ("youtube.com/watch?v=dQw4w9WgXcQ", "youtube_watch.html"),
    ("music.apple.com/", "apple_song.html"),
    ("soundcloud.com/", "soundcloud_track.html"),
]


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any test that reaches for the network without saved pages fails loudly."""
    def refuse(url):
        raise AssertionError(f"a test tried to fetch {url}")
    monkeypatch.setattr("ziqio_backend.sources.http_get", refuse)


@pytest.fixture
def pages(monkeypatch):
    """Serves the saved pages in place of the network. Returns the list of addresses asked for."""
    asked: list[str] = []

    def saved(url):
        asked.append(url)
        for part, name in ROUTES:
            if part in url:
                return url, fixture_text(name)
        raise AssertionError(f"no saved page for {url}")

    monkeypatch.setattr("ziqio_backend.sources.http_get", saved)
    return asked
