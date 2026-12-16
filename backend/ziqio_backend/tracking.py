"""Remembers the songs whose links were pasted, and every reading taken of their public counters.

A public counter (YouTube views, SoundCloud plays) only ever shows its running total. Plays per
day come from the difference between one day's last reading and the next day's, so a song needs
to be tracked for a while before it has a day-by-day history. Nothing here fills in days that
were not measured, other than sharing a gap's total evenly across the missing days and saying so.

Everything is kept in one SQLite file, by default data/ziqio.sqlite3 next to this project.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIN_TRACKED_DAYS = 14  # day-by-day values needed before a take-off call is made from tracking

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY,
    key TEXT UNIQUE NOT NULL,          -- the pasted link's song: "spotify:<id>", "youtube:<id>", ...
    service TEXT NOT NULL,             -- the service that link was from
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    artist TEXT,
    release_date TEXT,
    duration REAL,                     -- seconds
    isrc TEXT,
    created_at TEXT NOT NULL,
    opened_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS platforms (  -- the same song on each service
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,            -- spotify, apple, youtube, youtube_music, soundcloud, deezer
    ext_id TEXT NOT NULL,              -- that service's own id for it
    url TEXT NOT NULL,
    title TEXT,
    by TEXT,
    duration REAL,
    published TEXT,                    -- when that page went up, YYYY-MM-DD
    match TEXT NOT NULL,               -- link: the pasted link; match / possible: found by search; confirmed: given by the user
    PRIMARY KEY (track_id, platform)
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY,
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    source TEXT NOT NULL,              -- the platform the reading is from
    metric TEXT NOT NULL,              -- views, likes, plays, comments, reposts, rank
    value REAL NOT NULL,
    fetched_at TEXT NOT NULL           -- local time with its UTC offset
);
CREATE INDEX IF NOT EXISTS snapshots_by_track ON snapshots (track_id, source, metric, fetched_at);
CREATE TABLE IF NOT EXISTS imports (
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                -- s4a, royalties
    payload TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    PRIMARY KEY (track_id, kind)
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def default_path() -> Path:
    return Path(os.environ.get("ZIQIO_DB") or ROOT / "data" / "ziqio.sqlite3")


def now_local() -> datetime:
    return datetime.now().astimezone()


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # ----- songs -----

    def upsert_track(self, key: str, service: str, url: str, title: str, artist: str | None,
                     release_date: str | None, duration: float | None = None, isrc: str | None = None,
                     when: datetime | None = None) -> int:
        stamp = (when or now_local()).isoformat(timespec="seconds")
        with self.lock, self.db:
            row = self.db.execute("SELECT id FROM tracks WHERE key = ?", (key,)).fetchone()
            if row:
                self.db.execute(
                    "UPDATE tracks SET title = ?, artist = COALESCE(?, artist), release_date = COALESCE(?, release_date), "
                    "duration = COALESCE(?, duration), isrc = COALESCE(?, isrc), opened_at = ? WHERE id = ?",
                    (title, artist, release_date, duration, isrc, stamp, row["id"]))
                return int(row["id"])
            cursor = self.db.execute(
                "INSERT INTO tracks (key, service, url, title, artist, release_date, duration, isrc, created_at, opened_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, service, url, title, artist, release_date, duration, isrc, stamp, stamp))
            return int(cursor.lastrowid)

    def get_track(self, track_id: int) -> dict | None:
        row = self.db.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
        return dict(row) if row else None

    def list_tracks(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT t.*, (SELECT MAX(fetched_at) FROM snapshots s WHERE s.track_id = t.id) AS last_checked "
            "FROM tracks t ORDER BY t.opened_at DESC, t.id DESC").fetchall()
        return [dict(row) for row in rows]

    def remove_track(self, track_id: int) -> None:
        """Forgets a song, with its readings and imported exports."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM tracks WHERE id = ?", (track_id,))

    def touch(self, track_id: int, when: datetime | None = None) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE tracks SET opened_at = ? WHERE id = ?",
                            ((when or now_local()).isoformat(timespec="seconds"), track_id))

    def set_isrc(self, track_id: int, isrc: str | None) -> None:
        if isrc:
            with self.lock, self.db:
                self.db.execute("UPDATE tracks SET isrc = COALESCE(isrc, ?) WHERE id = ?", (isrc, track_id))

    # ----- the song on each service -----

    def set_platform(self, track_id: int, platform: str, ext_id: str, url: str, title: str | None, by: str | None,
                     duration: float | None, match: str, published: str | None = None) -> None:
        """Which page stands for the song on one service. Readings taken from a different page
        are dropped, since one page's counter says nothing about another's."""
        with self.lock, self.db:
            row = self.db.execute("SELECT ext_id FROM platforms WHERE track_id = ? AND platform = ?",
                                  (track_id, platform)).fetchone()
            if row and row["ext_id"] != ext_id:
                self.db.execute("DELETE FROM snapshots WHERE track_id = ? AND source = ?", (track_id, platform))
            self.db.execute(
                "INSERT OR REPLACE INTO platforms (track_id, platform, ext_id, url, title, by, duration, published, match) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (track_id, platform, ext_id, url, title, by, duration, published, match))

    def platforms(self, track_id: int) -> dict[str, dict]:
        rows = self.db.execute("SELECT * FROM platforms WHERE track_id = ?", (track_id,)).fetchall()
        return {row["platform"]: dict(row) for row in rows}

    # ----- readings -----

    def add_snapshot(self, track_id: int, source: str, counters: dict[str, float], when: datetime | None = None) -> None:
        stamp = (when or now_local()).isoformat(timespec="seconds")
        with self.lock, self.db:
            self.db.executemany(
                "INSERT INTO snapshots (track_id, source, metric, value, fetched_at) VALUES (?, ?, ?, ?, ?)",
                [(track_id, source, metric, float(value), stamp) for metric, value in counters.items() if value is not None])

    def readings(self, track_id: int, source: str, metric: str) -> list[tuple[datetime, float]]:
        rows = self.db.execute("SELECT fetched_at, value FROM snapshots WHERE track_id = ? AND source = ? AND metric = ? "
                               "ORDER BY fetched_at, id", (track_id, source, metric)).fetchall()
        return [(datetime.fromisoformat(row["fetched_at"]), row["value"]) for row in rows]

    def latest(self, track_id: int) -> dict[tuple[str, str], tuple[float, datetime]]:
        """The newest reading of each counter: {(source, metric): (value, when)}."""
        rows = self.db.execute(
            "SELECT source, metric, value, fetched_at FROM snapshots s WHERE track_id = ? AND id = "
            "(SELECT id FROM snapshots x WHERE x.track_id = s.track_id AND x.source = s.source AND x.metric = s.metric "
            " ORDER BY fetched_at DESC, id DESC LIMIT 1)", (track_id,)).fetchall()
        return {(row["source"], row["metric"]): (row["value"], datetime.fromisoformat(row["fetched_at"])) for row in rows}

    # ----- the user's own exports -----

    def save_import(self, track_id: int, kind: str, payload: dict, when: datetime | None = None) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO imports (track_id, kind, payload, imported_at) VALUES (?, ?, ?, ?)",
                            (track_id, kind, json.dumps(payload), (when or now_local()).isoformat(timespec="seconds")))

    def imports(self, track_id: int) -> dict[str, dict]:
        rows = self.db.execute("SELECT kind, payload, imported_at FROM imports WHERE track_id = ?", (track_id,)).fetchall()
        return {row["kind"]: {**json.loads(row["payload"]), "imported_at": row["imported_at"]} for row in rows}

    # ----- settings -----

    def get_setting(self, key: str, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set_setting(self, key: str, value) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))


def day_totals(readings: list[tuple[datetime, float]]) -> list[tuple[date, float]]:
    """The last reading of each calendar day, oldest day first."""
    last: dict[date, float] = {}
    for when, value in sorted(readings, key=lambda item: item[0]):
        last[when.date()] = value
    return sorted(last.items())


def daily_counts(totals: list[tuple[date, float]], today: date) -> tuple[list[dict], float | None]:
    """Plays per day from a running total's day-end readings.

    Returns the finished days, oldest first, and the count so far today (None when there is no
    reading from yesterday to measure it from). A day's count is that day's last reading minus
    the day before's. Where days were missed, the gap's total is shared evenly across them and
    each is marked `averaged`. A total that went down (a service removing plays) counts as zero.
    """
    days: list[dict] = []
    so_far = None
    for (before, low), (after, high) in zip(totals, totals[1:]):
        gap = (after - before).days
        gained = max(0.0, high - low)
        if after >= today:  # today is still running, so it is not a finished day
            if gap == 1:
                so_far = gained
            continue
        if gap == 1:
            days.append({"day": after.isoformat(), "value": gained, "averaged": False})
        else:
            for step in range(1, gap + 1):
                days.append({"day": (before + timedelta(days=step)).isoformat(), "value": gained / gap, "averaged": True})
    return days, so_far
