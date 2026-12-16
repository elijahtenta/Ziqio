"""From a pasted song link to a tracked song: who it is, where else it lives, and its counters.

`add_link` identifies the song from the link's own public page, looks for the same song on the
other services, and takes a first reading of every public counter. `refresh` takes another
reading. Every network call goes through `sources.http_get`, so tests can stand in saved pages.
"""
from __future__ import annotations

import re
from datetime import datetime

from . import sources
from .links import LinkError, SongLink, is_short_link, parse_link
from .sources import SongInfo, SourceError
from .tracking import Store

PLATFORM_NAMES = {
    "spotify": "Spotify", "apple": "Apple Music", "youtube": "YouTube", "youtube_music": "YouTube Music",
    "soundcloud": "SoundCloud", "deezer": "Deezer", "amazon": "Amazon Music", "tidal": "Tidal",
}
PLATFORM_ORDER = list(PLATFORM_NAMES)
PUBLIC_COUNTERS = {"youtube": "views", "youtube_music": "views", "soundcloud": "plays"}  # the play counter of each

_VIDEO_EXTRAS = re.compile(r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|visuali[sz]er|remaster|hd|4k|mv|explicit|clean)"
                           r"[^\)\]]*[\)\]]", re.I)


def resolve(url: str) -> SongLink:
    """The song a link points at, following a share link to the real one first."""
    url = (url or "").strip()
    if is_short_link(url):
        final, _ = sources.http_get(url if "://" in url else "https://" + url)
        url = final
    return parse_link(url)


def song_from_video(video: sources.YouTubeVideo) -> SongInfo:
    """The song a YouTube video is of. A Topic track is titled with the song's own name; a music
    video is usually "Artist - Song (Official Video)", which is taken apart here."""
    title, artist = video.title, video.channel
    if not video.art_track:
        title = _VIDEO_EXTRAS.sub("", title).strip()
        if " - " in title:
            left, right = (part.strip() for part in title.split(" - ", 1))
            if right:
                artist, title = left, right
    return SongInfo(title=title or video.title, artist=artist or None, release_date=video.published,
                    duration=video.duration, url=video.url, ext_id=video.video_id)


def _video_counters(video: sources.YouTubeVideo) -> dict:
    return {"views": video.views, "likes": video.likes}


def identify(link: SongLink) -> tuple[SongInfo, str, dict]:
    """What the link's own page says: the song, which platform row it fills, and its counters."""
    if link.service == "youtube":
        _, page = sources.http_get(sources.youtube_watch_url(link.id))
        video = sources.parse_youtube_watch(page)
        info = song_from_video(video)
        info.url, info.ext_id = link.url, link.id
        info.counters = _video_counters(video)
        return info, ("youtube_music" if video.art_track else "youtube"), {"title": video.title, "by": video.channel,
                                                                              "published": video.published}
    if link.service == "spotify":
        _, page = sources.http_get(sources.spotify_embed_url(link.id))
        info = sources.parse_spotify_embed(page)
    elif link.service == "apple":
        _, page = sources.http_get(link.url)
        info = sources.parse_apple_page(page)
    elif link.service == "soundcloud":
        _, page = sources.http_get(link.url)
        info = sources.parse_soundcloud_page(page)
    elif link.service == "deezer":
        _, page = sources.http_get(sources.deezer_track_url(link.id))
        info = sources.parse_deezer_track(page)
    else:  # parse_link only returns the services above
        raise LinkError("I can't read that link.")
    if not info.title:
        raise SourceError(f"{link.service_name} returned a page with no song title on it.")
    info.url, info.ext_id = link.url, link.id
    return info, link.service, {"title": info.title, "by": info.artist, "published": info.release_date}


def find_elsewhere(store: Store, track_id: int, info: SongInfo, when: datetime) -> list[str]:
    """Looks for the same song on the services it is not attached to yet. Returns what went wrong."""
    problems: list[str] = []
    have = store.platforms(track_id)
    title, artist, duration = info.title, info.artist, info.duration

    def attempt(what: str, work) -> None:
        try:
            work()
        except SourceError as err:
            problems.append(f"{what}: {err}")

    def first_match(urls: list[str], parse):
        """The best match from the first search that has one."""
        for url in urls:
            _, page = sources.http_get(url)
            found = sources.best_match(title, artist, duration, parse(page))
            if found:
                return found
        return None

    def deezer() -> None:
        found = first_match(sources.deezer_search_urls(title, artist), sources.parse_deezer_search)
        if not found:
            return
        song, strength = found
        _, detail = sources.http_get(sources.deezer_track_url(song.ext_id))  # the search leaves out the ISRC
        full = sources.parse_deezer_track(detail)
        store.set_platform(track_id, "deezer", song.ext_id, song.url, full.title, full.artist, full.duration, strength)
        store.set_isrc(track_id, full.isrc)
        store.add_snapshot(track_id, "deezer", full.counters, when)

    def apple() -> None:
        found = first_match(sources.itunes_search_urls(title, artist), sources.parse_itunes_search)
        if found:
            song, strength = found
            store.set_platform(track_id, "apple", song.ext_id, song.url, song.title, song.artist, song.duration, strength)

    def attach_video(platform: str, video: sources.YouTubeVideo, strength: str) -> None:
        store.set_platform(track_id, platform, video.video_id, video.url, video.title, video.channel, video.duration,
                           strength, video.published)
        store.add_snapshot(track_id, platform, _video_counters(video), when)

    def youtube_music() -> None:
        _, page = sources.http_get(sources.youtube_topic_search_url(title, artist or ""))
        checked = 0
        for cand in sources.parse_youtube_search(page):
            as_song = SongInfo(title=cand.title, artist=cand.channel, duration=cand.duration)
            if sources.match_strength(title, artist, duration, as_song) != "match" or checked >= 3:
                continue
            checked += 1
            _, watch = sources.http_get(sources.youtube_watch_url(cand.video_id))
            video = sources.parse_youtube_watch(watch)
            if video.art_track:
                attach_video("youtube_music", video, "match")
                return

    def youtube() -> None:
        _, page = sources.http_get(sources.youtube_search_url(f"{artist or ''} {title}".strip()))
        candidates = sources.parse_youtube_search(page)
        skip = {p["ext_id"] for name, p in store.platforms(track_id).items() if name == "youtube_music"}
        for _ in range(3):
            picked = sources.pick_video(candidates, title, artist, duration, skip)
            if not picked:
                return
            cand, strength = picked
            _, watch = sources.http_get(sources.youtube_watch_url(cand.video_id))
            video = sources.parse_youtube_watch(watch)
            if not video.art_track:
                attach_video("youtube", video, strength)
                return
            if "youtube_music" not in store.platforms(track_id):  # the search found the audio track first
                attach_video("youtube_music", video, "match")
            skip.add(cand.video_id)

    if "deezer" not in have:
        attempt("Deezer search", deezer)
    if "apple" not in have:
        attempt("Apple Music search", apple)
    if artist and "youtube_music" not in have:
        attempt("YouTube Music search", youtube_music)
    if "youtube" not in have:
        attempt("YouTube search", youtube)
    return problems


def refresh(store: Store, track_id: int, when: datetime, skip: set[str] = frozenset()) -> list[str]:
    """Takes a new reading of every public counter of a song. Returns what went wrong."""
    problems: list[str] = []
    for platform, page in store.platforms(track_id).items():
        if platform in skip:
            continue
        try:
            if platform in ("youtube", "youtube_music"):
                _, text = sources.http_get(sources.youtube_watch_url(page["ext_id"]))
                store.add_snapshot(track_id, platform, _video_counters(sources.parse_youtube_watch(text)), when)
            elif platform == "soundcloud":
                _, text = sources.http_get(page["url"])
                store.add_snapshot(track_id, platform, sources.parse_soundcloud_page(text).counters, when)
            elif platform == "deezer":
                _, text = sources.http_get(sources.deezer_track_url(page["ext_id"]))
                store.add_snapshot(track_id, platform, sources.parse_deezer_track(text).counters, when)
        except SourceError as err:
            problems.append(f"{PLATFORM_NAMES[platform]}: {err}")
    return problems


def add_link(store: Store, url: str, when: datetime) -> tuple[int, list[str]]:
    """Identifies the song behind a link, finds it elsewhere and reads its counters.
    Returns the song's id and anything that went wrong along the way."""
    link = resolve(url)
    info, platform, shown = identify(link)
    track_id = store.upsert_track(link.key, link.service, link.url, info.title, info.artist, info.release_date,
                                  info.duration, info.isrc, when)
    store.set_platform(track_id, platform, link.id, link.url, shown["title"], shown["by"], info.duration, "link",
                       shown["published"])
    store.add_snapshot(track_id, platform, info.counters, when)
    before = set(store.platforms(track_id))
    problems = find_elsewhere(store, track_id, info, when)
    fresh = set(store.platforms(track_id)) - before | {platform}
    problems += refresh(store, track_id, when, skip=fresh)
    return track_id, problems


def set_platform_link(store: Store, track_id: int, url: str, when: datetime) -> str:
    """Attaches the page the user says is this song on one service. Returns the platform set."""
    link = resolve(url)
    info, platform, shown = identify(link)
    store.set_platform(track_id, platform, link.id, link.url, shown["title"], shown["by"], info.duration, "confirmed",
                       shown["published"])
    store.add_snapshot(track_id, platform, info.counters, when)
    store.set_isrc(track_id, info.isrc)
    return platform
