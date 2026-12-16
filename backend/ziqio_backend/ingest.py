"""Reads the data a user gives Ziqio: per-song daily rows, as CSV or JSON.

One row is one song on one day. Only a date and streams are required; everything else is used
when present. Column names are matched loosely ("plays" counts as streams, "earnings" as
revenue), and the columns Ziqio did not recognise are reported back.
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ALIASES = {
    "song": ["song", "title", "track", "track_name", "song_title", "song_name", "name"],
    "artist": ["artist", "artist_name", "act"],
    "date": ["date", "day", "report_date", "timestamp"],
    "streams": ["streams", "plays", "stream_count", "total_streams", "play_count"],
    "listeners": ["listeners", "daily_listeners", "unique_listeners", "listener_count", "audience"],
    "revenue": ["revenue", "earnings", "royalties", "income", "payout", "revenue_usd", "net_revenue"],
    "spend": ["spend", "cost", "costs", "ad_spend", "marketing_spend", "expenses"],
    "posts": ["posts", "social_posts", "videos", "creations", "post_count", "ugc"],
    "likes": ["likes", "hearts", "reactions"],
    "comments": ["comments", "replies"],
    "shares": ["shares", "reposts", "retweets"],
    "engagement": ["engagement", "engagements", "interactions", "total_engagement"],
}
NUMERIC = ["streams", "listeners", "revenue", "spend", "posts", "likes", "comments", "shares", "engagement"]


class DataError(ValueError):
    """The data could not be read; the message says what to fix."""


@dataclass
class SongSeries:
    title: str
    artist: str | None
    dates: list[str]  # ISO dates, oldest first, one per day with no gaps
    streams: np.ndarray
    listeners: np.ndarray | None = None
    revenue: np.ndarray | None = None
    spend: np.ndarray | None = None
    posts: np.ndarray | None = None
    likes: np.ndarray | None = None
    comments: np.ndarray | None = None
    shares: np.ndarray | None = None
    engagement: np.ndarray | None = None  # likes + comments + shares, or the total as given
    filled_days: int = 0  # days missing from the data, counted as zero


@dataclass
class Dataset:
    songs: list[SongSeries]
    ignored_columns: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _norm(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def _to_frame(data) -> pd.DataFrame:
    """A table of rows from CSV text, JSON text, a list of row objects, or {"songs": [...]}."""
    if isinstance(data, str):
        text = data.strip()
        if not text:
            raise DataError("No data was given.")
        if text[0] in "[{":
            try:
                data = json.loads(text)
            except json.JSONDecodeError as err:
                raise DataError(f"That looks like JSON but does not parse: {err.msg} at line {err.lineno}.") from err
        else:
            try:
                return pd.read_csv(io.StringIO(text), sep=None, engine="python")
            except Exception as err:  # pandas raises several kinds of parse error
                raise DataError(f"Could not read that as CSV: {err}") from err
    if isinstance(data, dict):
        songs = data.get("songs")
        if not isinstance(songs, list):
            raise DataError('JSON data should be a list of daily rows, or {"songs": [{"title": ..., "daily": [...]}]}.')
        rows = []
        for song in songs:
            daily = song.get("daily") or song.get("days") or song.get("rows") or []
            for day in daily:
                rows.append({"song": song.get("title") or song.get("song") or song.get("name"),
                             "artist": song.get("artist"), **day})
        data = rows
    if isinstance(data, list):
        if not data:
            raise DataError("The data has no rows.")
        return pd.DataFrame(data)
    raise DataError("Data should be CSV text, JSON text or a list of daily rows.")


def read_dataset(data) -> Dataset:
    frame = _to_frame(data)
    if frame.empty:
        raise DataError("The data has no rows.")

    seen = {_norm(c): c for c in frame.columns}
    chosen: dict[str, str] = {}
    for key, names in ALIASES.items():
        for name in names:
            if name in seen:
                chosen[key] = seen[name]
                break
    columns = ", ".join(str(c) for c in frame.columns)
    if "date" not in chosen:
        raise DataError(f"No date column found. Each row needs a date. Columns seen: {columns}.")
    if "streams" not in chosen:
        raise DataError(f"No streams column found. Each row needs a streams (or plays) number. Columns seen: {columns}.")

    ignored = [str(c) for c in frame.columns if c not in chosen.values()]
    table = frame[list(chosen.values())].rename(columns={v: k for k, v in chosen.items()})
    table["date"] = pd.to_datetime(table["date"], errors="coerce")
    bad_dates = int(table["date"].isna().sum())
    if bad_dates == len(table):
        raise DataError("None of the dates could be read. Use dates like 2026-03-01.")
    table = table.dropna(subset=["date"])
    table["date"] = table["date"].dt.normalize()
    for col in NUMERIC:
        if col in table:
            cleaned = table[col].astype(str).str.replace(r"[$,\s]", "", regex=True)
            table[col] = pd.to_numeric(cleaned, errors="coerce")
    if "song" not in table:
        table["song"] = "Untitled song"
    table["song"] = table["song"].fillna("Untitled song").astype(str).str.strip()
    if "artist" not in table:
        table["artist"] = None

    notes = []
    if bad_dates:
        notes.append(f"{bad_dates} row{'s' if bad_dates != 1 else ''} had a date that could not be read and "
                     f"{'were' if bad_dates != 1 else 'was'} skipped.")

    songs: list[SongSeries] = []
    present = [c for c in NUMERIC if c in table]
    for title, rows in table.groupby("song", sort=False):
        # Several rows for one day (one per platform, say) are added together.
        daily = rows.groupby("date")[present].sum(min_count=1).sort_index()
        full = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
        filled = len(full) - len(daily)
        daily = daily.reindex(full)
        if daily["streams"].isna().all():
            continue
        artist_values = rows["artist"].dropna()
        series = SongSeries(
            title=str(title),
            artist=str(artist_values.iloc[0]) if len(artist_values) else None,
            dates=[d.strftime("%Y-%m-%d") for d in full],
            streams=daily["streams"].fillna(0).to_numpy(dtype=float),
            filled_days=int(filled),
        )
        for col in present:
            if col != "streams" and not daily[col].isna().all():
                setattr(series, col, daily[col].fillna(0).to_numpy(dtype=float))
        parts = [p for p in (series.likes, series.comments, series.shares) if p is not None]
        if parts:
            series.engagement = np.sum(parts, axis=0)
        songs.append(series)

    if not songs:
        raise DataError("No song in the data has any stream numbers.")
    gaps = sum(s.filled_days for s in songs)
    if gaps:
        notes.append(f"{gaps} missing day{'s' if gaps != 1 else ''} inside the date ranges "
                     f"{'were' if gaps != 1 else 'was'} counted as zero.")
    return Dataset(songs=songs, ignored_columns=ignored, notes=notes)
