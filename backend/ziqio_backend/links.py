"""Recognises a song link and says which service and which song it points at."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

SERVICE_NAMES = {
    "youtube": "YouTube",
    "spotify": "Spotify",
    "apple": "Apple Music",
    "soundcloud": "SoundCloud",
    "deezer": "Deezer",
}
SUPPORTED = "YouTube, YouTube Music, Spotify, Apple Music, SoundCloud or Deezer"

# Share links that only redirect to the real one.
SHORT_HOSTS = {"spotify.link", "spotify.app.link", "on.soundcloud.com", "link.deezer.com",
               "deezer.page.link", "dzr.page.link"}

URL_IN_TEXT = re.compile(r"(?:https?://|www\.|open\.spotify\.com|music\.apple\.com|youtu\.be/|soundcloud\.com/|"
                         r"music\.youtube\.com|youtube\.com/|deezer\.com/|spotify\.link/)[^\s<>\"']+", re.I)
SPOTIFY_URI = re.compile(r"spotify:track:([A-Za-z0-9]+)")
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


class LinkError(ValueError):
    """The text is not a song link Ziqio can read; the message says what to paste instead."""


@dataclass(frozen=True)
class SongLink:
    service: str  # a key of SERVICE_NAMES
    id: str  # the service's own id for the song
    url: str  # the link in its plainest form

    @property
    def key(self) -> str:
        return f"{self.service}:{self.id}"

    @property
    def service_name(self) -> str:
        return SERVICE_NAMES[self.service]


def find_link(text: str) -> str | None:
    """The first thing in a message that looks like a link, or None."""
    uri = SPOTIFY_URI.search(text or "")
    if uri:
        return uri.group(0)
    found = URL_IN_TEXT.search(text or "")
    return found.group(0).rstrip(".,;)!?") if found else None


def is_short_link(url: str) -> bool:
    return _host(url) in SHORT_HOSTS


def _host(url: str) -> str:
    host = (urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def parse_link(url: str) -> SongLink:
    """Which song a link points at. Raises LinkError for anything that is not one song's link."""
    url = (url or "").strip()
    uri = SPOTIFY_URI.fullmatch(url)
    if uri:
        return SongLink("spotify", uri.group(1), f"https://open.spotify.com/track/{uri.group(1)}")
    if not url:
        raise LinkError("Paste a song link.")
    parsed = urlparse(url if "://" in url else "https://" + url)
    host = _host(url)
    parts = [p for p in parsed.path.split("/") if p]
    query = parse_qs(parsed.query)

    if host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "youtube-nocookie.com"):
        video = None
        if host == "youtu.be" and parts:
            video = parts[0]
        elif parts and parts[0] == "watch":
            video = (query.get("v") or [None])[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            video = parts[1]
        if video and YOUTUBE_ID.match(video):
            return SongLink("youtube", video, f"https://www.youtube.com/watch?v={video}")
        if parts and parts[0] in ("playlist", "channel", "c") or (parts and parts[0].startswith("@")):
            raise LinkError("That is a YouTube channel or playlist link. Paste the link of one video.")
        raise LinkError("I can't find a video in that YouTube link. Paste the link of one video.")

    if host == "open.spotify.com":
        if parts and parts[0].startswith("intl-"):
            parts = parts[1:]
        if parts and parts[0] == "embed":
            parts = parts[1:]
        if len(parts) >= 2 and parts[0] == "track":
            return SongLink("spotify", parts[1], f"https://open.spotify.com/track/{parts[1]}")
        kind = parts[0] if parts else "page"
        raise LinkError(f"That is a Spotify {kind} link. Paste the link of one song (Share, then Copy Song Link).")

    if host == "music.apple.com":
        track = (query.get("i") or [None])[0]
        if track and track.isdigit():
            return SongLink("apple", track, url.split("&")[0] if "?i=" in url else url)
        if len(parts) >= 3 and parts[1] == "song" and parts[-1].isdigit():
            return SongLink("apple", parts[-1], f"https://music.apple.com/{parts[0]}/song/{parts[-2]}/{parts[-1]}")
        if len(parts) >= 2 and parts[1] == "album":
            raise LinkError("That is an Apple Music album link. Open the song's menu and choose Share, then Copy Link.")
        raise LinkError("I can't find a song in that Apple Music link. Paste the link of one song.")

    if host in ("soundcloud.com", "m.soundcloud.com"):
        reserved = {"discover", "you", "stream", "search", "upload", "charts", "pages", "tags", "people", "feed"}
        if len(parts) == 2 and parts[0] not in reserved and parts[1] not in ("sets", "tracks", "albums", "likes",
                                                                                 "reposts", "comments", "popular-tracks"):
            return SongLink("soundcloud", f"{parts[0]}/{parts[1]}", f"https://soundcloud.com/{parts[0]}/{parts[1]}")
        raise LinkError("That is not a SoundCloud track link. Paste the link of one track.")

    if host == "deezer.com":
        if "track" in parts and parts.index("track") + 1 < len(parts) and parts[parts.index("track") + 1].isdigit():
            track = parts[parts.index("track") + 1]
            return SongLink("deezer", track, f"https://www.deezer.com/track/{track}")
        raise LinkError("That is not a Deezer track link. Paste the link of one track.")

    if host in SHORT_HOSTS:
        raise LinkError("That share link has to be opened first.")  # callers resolve short links before parsing
    raise LinkError(f"I can't read links from {host or 'that site'}. Paste a {SUPPORTED} link to one song.")
