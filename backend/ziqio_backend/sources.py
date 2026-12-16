"""Reads what the music services publish about a song on their public pages.

No accounts and no keys: only what anyone sees by opening the link. Each `parse_` function takes
the text of a page and is tested against saved pages; `http_get` is the one place that touches
the network.

What exists publicly:
  YouTube        views, likes, publish date of a video (the comment count is not in the page)
  YouTube Music  the same, for the song's auto-generated "Topic" track
  SoundCloud     plays, likes, comments, reposts
  Deezer         a "rank": Deezer's own popularity score, not a play count; also the song's ISRC
  Spotify        title, artist, length, release date only; plays and listeners are not published
  Apple Music    title, artist, length, release date only; no play counts

The same song is looked for on the other services through their public search: Deezer's API,
Apple's iTunes Search API and YouTube's search page. Spotify and SoundCloud have no search that
works without an account, so those are only read when their own link is given.
"""
from __future__ import annotations

import html as html_lib
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import quote

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 20


class SourceError(RuntimeError):
    """A page could not be fetched or did not contain what was expected."""


def http_get(url: str) -> tuple[str, str]:
    """Fetches a page as a browser would. Returns (the address it ended at, its text)."""
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": "SOCS=CAI; CONSENT=YES+1",  # skips YouTube's cookie-consent page
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.geturl(), response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        raise SourceError(f"{_site(url)} answered with an error ({err.code}).") from err
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise SourceError(f"{_site(url)} could not be reached ({getattr(err, 'reason', err)}).") from err


def _site(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url).split("/")[0]


@dataclass
class SongInfo:
    """What a song's own page says about it."""
    title: str
    artist: str | None = None
    release_date: str | None = None  # YYYY-MM-DD
    duration: float | None = None  # seconds
    isrc: str | None = None
    counters: dict[str, float] = field(default_factory=dict)  # public counters on that page, if any
    url: str | None = None
    ext_id: str | None = None  # the service's own id for the song


@dataclass
class YouTubeVideo:
    video_id: str
    title: str
    channel: str
    views: int | None
    likes: int | None
    published: str | None  # YYYY-MM-DD
    duration: float | None = None  # seconds
    art_track: bool = False  # the auto-generated "Topic" track, which is what YouTube Music plays

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"


@dataclass
class Candidate:
    video_id: str
    title: str
    channel: str
    duration: float | None = None


def _json_after(text: str, marker: str):
    """The JSON value that follows `marker` in a page, or None."""
    at = text.find(marker)
    if at < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text[at + len(marker):].lstrip())
        return value
    except json.JSONDecodeError:
        return None


def _meta(text: str, name: str) -> str | None:
    found = re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(name), text)
    return html_lib.unescape(found.group(1)) if found else None


def _int(value) -> int | None:
    try:
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _day(value) -> str | None:
    found = re.match(r"\d{4}-\d{2}-\d{2}", str(value or ""))
    return found.group(0) if found else None


def _clock(text) -> float | None:
    """Seconds from a length written as 3:34 or 1:02:03."""
    if not text or not re.fullmatch(r"\d+(:\d{1,2}){1,2}", str(text)):
        return None
    seconds = 0
    for part in str(text).split(":"):
        seconds = seconds * 60 + int(part)
    return float(seconds)


def _iso_length(text) -> float | None:
    """Seconds from an ISO 8601 length such as PT3M33S."""
    found = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", str(text or ""))
    if not found or not any(found.groups()):
        return None
    hours, minutes, seconds = (float(g) if g else 0.0 for g in found.groups())
    return hours * 3600 + minutes * 60 + seconds


# ---------- YouTube ----------

def youtube_watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def youtube_search_url(query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote(query)


def parse_youtube_watch(text: str) -> YouTubeVideo:
    player = _json_after(text, "var ytInitialPlayerResponse = ")
    details = (player or {}).get("videoDetails") or {}
    if not details.get("videoId"):
        status = ((player or {}).get("playabilityStatus") or {}).get("reason")
        raise SourceError("YouTube did not return that video" + (f": {status}." if status else
                          ". It may be private, removed or blocked in this country."))
    micro = ((player.get("microformat") or {}).get("playerMicroformatRenderer")) or {}
    channel = details.get("author") or micro.get("ownerChannelName") or ""
    # YouTube makes a "Topic" track for every delivered song: channel "<Artist> - Topic",
    # description opening "Provided to YouTube by <label>".
    art_track = channel.endswith(" - Topic") or (details.get("shortDescription") or "").startswith("Provided to YouTube by")
    return YouTubeVideo(
        video_id=details["videoId"],
        title=details.get("title") or "",
        channel=re.sub(r" - Topic$", "", channel),
        views=_int(details.get("viewCount") or micro.get("viewCount")),
        likes=_int(micro.get("likeCount")),
        published=_day(micro.get("publishDate") or micro.get("uploadDate")),
        duration=float(details["lengthSeconds"]) if str(details.get("lengthSeconds") or "").isdigit() else None,
        art_track=art_track,
    )


def parse_youtube_search(text: str) -> list[Candidate]:
    data = _json_after(text, "var ytInitialData = ") or {}
    found: list[Candidate] = []

    def walk(node):
        if isinstance(node, dict):
            video = node.get("videoRenderer")
            if isinstance(video, dict) and video.get("videoId"):
                title = "".join(run.get("text", "") for run in (video.get("title") or {}).get("runs", []))
                owner = "".join(run.get("text", "") for run in (video.get("ownerText") or {}).get("runs", []))
                found.append(Candidate(video["videoId"], title, re.sub(r" - Topic$", "", owner),
                                       _clock((video.get("lengthText") or {}).get("simpleText"))))
                return
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    return found


def youtube_topic_search_url(title: str, artist: str) -> str:
    """A search that brings up the song's auto-generated Topic track."""
    return youtube_search_url(f'"{artist} - Topic" {title}')


# ---------- Spotify ----------

def spotify_embed_url(track_id: str) -> str:
    return f"https://open.spotify.com/embed/track/{track_id}"


def parse_spotify_embed(text: str) -> SongInfo:
    found = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', text, re.S)
    try:
        entity = json.loads(found.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except (AttributeError, KeyError, TypeError, json.JSONDecodeError) as err:
        raise SourceError("Spotify did not return that song. Check the link opens a song.") from err
    artists = ", ".join(a.get("name", "") for a in entity.get("artists") or [] if a.get("name"))
    length = entity.get("duration")
    return SongInfo(title=entity.get("name") or entity.get("title") or "", artist=artists or None,
                    release_date=_day((entity.get("releaseDate") or {}).get("isoString")),
                    duration=length / 1000.0 if isinstance(length, (int, float)) else None)


# ---------- Apple Music ----------

def parse_apple_page(text: str) -> SongInfo:
    headline = _meta(text, "og:title") or ""
    found = re.match(r"(?P<title>.+) by (?P<artist>.+) on Apple\xa0?\s?Music$", headline)
    release = length = name = None
    for block in re.finditer(r'<script[^>]*type="?application/ld\+json"?[^>]*>(.*?)</script>', text, re.S):
        try:
            data = json.loads(block.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("datePublished"):
            release, name = _day(data["datePublished"]), data.get("name")
            length = _iso_length(data.get("timeRequired") or (data.get("audio") or {}).get("duration"))
            break
    if found:
        return SongInfo(title=found["title"].strip(), artist=found["artist"].strip(), release_date=release, duration=length)
    if name:
        return SongInfo(title=name, release_date=release, duration=length)
    raise SourceError("Apple Music did not return that song. Check the link opens a song.")


def itunes_search_urls(title: str, artist: str | None) -> list[str]:
    """Searches to try in turn. Apple's search misses some songs when asked for artist and title
    together, so the artist's songs and the songs of that title are also looked through."""
    base = "https://itunes.apple.com/search?entity=song"
    urls = [f"{base}&limit=10&term=" + quote(f"{artist or ''} {title}".strip())]
    if artist:
        urls.append(f"{base}&limit=50&attribute=artistTerm&term=" + quote(artist))
        urls.append(f"{base}&limit=50&attribute=songTerm&term=" + quote(title))
    return urls


def parse_itunes_search(text: str) -> list[SongInfo]:
    """Songs from Apple's public search, each with its Apple Music link."""
    try:
        results = json.loads(text).get("results") or []
    except (json.JSONDecodeError, AttributeError):
        return []
    songs = []
    for r in results:
        if r.get("trackName") and r.get("trackViewUrl"):
            millis = r.get("trackTimeMillis")
            songs.append(SongInfo(title=r["trackName"], artist=r.get("artistName"), release_date=_day(r.get("releaseDate")),
                                  duration=millis / 1000.0 if isinstance(millis, (int, float)) else None,
                                  url=r["trackViewUrl"].split("&uo=")[0], ext_id=str(r.get("trackId"))))
    return songs


# ---------- SoundCloud ----------

def parse_soundcloud_page(text: str) -> SongInfo:
    sound = None
    for item in _json_after(text, "window.__sc_hydration = ") or []:
        if isinstance(item, dict) and item.get("hydratable") == "sound":
            sound = item.get("data") or {}
    if sound and sound.get("kind") == "track":
        artist = (sound.get("publisher_metadata") or {}).get("artist") or (sound.get("user") or {}).get("username")
        counters = {name: sound.get(key) for name, key in (("plays", "playback_count"), ("likes", "likes_count"),
                    ("comments", "comment_count"), ("reposts", "reposts_count")) if sound.get(key) is not None}
        length = sound.get("full_duration") or sound.get("duration")
        return SongInfo(title=sound.get("title") or "", artist=artist,
                        release_date=_day(sound.get("release_date") or sound.get("display_date") or sound.get("created_at")),
                        duration=length / 1000.0 if isinstance(length, (int, float)) else None,
                        counters=counters, url=sound.get("permalink_url"))
    plays = _int(_meta(text, "soundcloud:play_count"))
    title = _meta(text, "og:title")
    if title is None or plays is None:
        raise SourceError("SoundCloud did not return that track. It may be private or removed.")
    counters = {"plays": plays}
    for name, key in (("likes", "soundcloud:like_count"), ("comments", "soundcloud:comments_count")):
        value = _int(_meta(text, key))
        if value is not None:
            counters[name] = value
    return SongInfo(title=title, counters=counters)


# ---------- Deezer ----------

def deezer_track_url(track_id: str) -> str:
    return f"https://api.deezer.com/track/{track_id}"


def deezer_search_urls(title: str, artist: str | None) -> list[str]:
    """Searches to try in turn: Deezer's exact artist-and-track search first, then a plain one,
    which finds songs the exact search does not return."""
    base = "https://api.deezer.com/search?limit=10&q="
    if not artist:
        return [base + quote(f'track:"{title}"')]
    return [base + quote(f'artist:"{artist}" track:"{title}"'), base + quote(f"{artist} {title}")]


def _deezer_song(data: dict) -> SongInfo:
    counters = {"rank": data["rank"]} if data.get("rank") is not None else {}
    return SongInfo(title=data["title"], artist=(data.get("artist") or {}).get("name"),
                    release_date=_day(data.get("release_date")),
                    duration=float(data["duration"]) if data.get("duration") else None,
                    isrc=data.get("isrc"), counters=counters,
                    url=f"https://www.deezer.com/track/{data['id']}", ext_id=str(data["id"]))


def parse_deezer_track(text: str) -> SongInfo:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise SourceError("Deezer's reply could not be read.") from err
    if not isinstance(data, dict) or data.get("error") or not data.get("title"):
        raise SourceError("Deezer did not return that track. Check the link opens a track.")
    return _deezer_song(data)


def parse_deezer_search(text: str) -> list[SongInfo]:
    try:
        results = json.loads(text).get("data") or []
    except (json.JSONDecodeError, AttributeError):
        return []
    return [_deezer_song(r) for r in results if r.get("title") and r.get("id")]


# ---------- is it the same song? ----------

def _words(text: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).split() if w]


def _base_title(text: str) -> list[str]:
    """A title without what follows in brackets or after a dash: "Song (Remaster)" -> song."""
    return _words(re.split(r"\s[-–]\s|\(|\[", text or "", maxsplit=1)[0])


def _same_artist(wanted: str | None, got: str | None) -> bool:
    a, b = _words(wanted or ""), _words(got or "")
    if not a or not b:
        return False
    first = _words(re.split(r",|&| feat| ft\.? | x ", (wanted or "").lower())[0])  # the lead artist
    return a == b or all(w in b for w in first) or all(w in a for w in b)


def match_strength(title: str, artist: str | None, duration: float | None, got: SongInfo, slack: float = 3.0) -> str | None:
    """How sure it is that `got` is the same recording: "match", "possible" or None.

    A match has the same title and artist and a length within a few seconds. The same title and
    artist with an unknown or slightly different length, or a title that only matches once
    bracketed extras are dropped, is a possible match. Anything else is a different song.
    """
    if not _same_artist(artist, got.artist):
        return None
    exact = _words(title) == _words(got.title)
    loose = _base_title(title) == _base_title(got.title) and bool(_base_title(title))
    if not exact and not loose:
        return None
    if duration is None or got.duration is None:
        return "possible"
    off = abs(duration - got.duration)
    if off <= slack:
        return "match" if exact else "possible"
    return "possible" if exact and off <= 4 * slack else None


def best_match(title: str, artist: str | None, duration: float | None, found: list[SongInfo]) -> tuple[SongInfo, str] | None:
    """The best of a search's results: a sure match if there is one, else the first possible one.
    Among equals the most popular wins (Deezer's rank), then the search's own order."""
    graded = [(song, match_strength(title, artist, duration, song)) for song in found]
    for strength in ("match", "possible"):
        same = [song for song, grade in graded if grade == strength]
        if same:
            return max(same, key=lambda song: song.counters.get("rank", 0)), strength
    return None


_OTHER_VERSIONS = ("cover", "karaoke", "reaction", "remix", "slowed", "sped up", "nightcore", "8d", "instrumental",
                   "live", "tutorial", "lesson", "parody", "bass boosted", "1 hour", "10 hours", "lyrics", "lyric")


def pick_video(candidates: list[Candidate], title: str, artist: str | None, duration: float | None,
               skip: set[str] = frozenset()) -> tuple[Candidate, str] | None:
    """The search result most likely to be the song's own video, and how sure that is.

    The video's title has to contain the song's title. A video on the artist's own channel is a
    match; one that only names the artist in its title is a possible match. Covers, remixes,
    live versions and lyric uploads are passed over unless the song itself is one.
    """
    wanted = _words(title)
    artist_words = _words(re.split(r",|&| feat| ft\.? ", (artist or "").lower())[0])
    best, best_score, best_grade = None, 0.0, "possible"
    for position, cand in enumerate(candidates[:12]):
        if cand.video_id in skip:
            continue
        cand_title, cand_channel = _words(cand.title), _words(cand.channel)
        if not wanted or not all(w in cand_title for w in wanted):
            continue
        joined = " ".join(cand_title)
        if any(label in joined and label not in " ".join(wanted) for label in _OTHER_VERSIONS):
            continue
        score = 2.0 - position * 0.05  # earlier results are YouTube's own best guesses
        own_channel = bool(artist_words) and all(w in cand_channel for w in artist_words)
        if own_channel:
            score += 2.0
        elif artist_words and all(w in cand_title for w in artist_words):
            score += 1.0
        elif artist_words:
            continue
        if "official" in cand_title:
            score += 0.3
        if duration and cand.duration and abs(duration - cand.duration) > 90:
            score -= 1.0  # a video can run longer than the song, but not by this much
        if score > best_score:
            best, best_score, best_grade = cand, score, ("match" if own_channel else "possible")
    return (best, best_grade) if best else None
