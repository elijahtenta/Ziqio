"""Reads the exports a song's owner can download, for what no public page shows.

Three kinds of file are recognised from their column headings:
  - a Spotify for Artists timeline: date, streams, listeners, followers
  - a distributor's royalty report: a month or date, an earnings amount, usually a title and a store
  - daily rows per song in Ziqio's own layout (see ingest.py)
"""
from __future__ import annotations

import io
import re

import pandas as pd

from .ingest import ALIASES, DataError, _norm

S4A_COLUMNS = {"date", "streams", "listeners", "followers"}

EARNINGS = ["earnings_(usd)", "earnings_usd", "earnings", "total_earned", "your_earnings", "net_revenue", "royalty",
            "royalties", "royalty_amount", "payable", "amount_due", "net_amount", "amount", "net_sales", "revenue",
            "net_income"]
PERIOD = ["sale_month", "sales_month", "sales_period", "reporting_month", "statement_period", "period", "month",
          "reporting_date", "posted_date", "transaction_date", "date"]
TITLE = ["song_title", "track_title", "track_name", "title", "track", "song", "release_title"]
STORE = ["store", "store_name", "platform", "dsp", "service", "retailer"]

EXPECTED = ("I can read three kinds of file:\n"
            "A Spotify for Artists timeline, with the columns date, streams, listeners, followers.\n"
            "A distributor royalty report, with a month or date column, an earnings column, and usually a title "
            "and a store column.\n"
            "Daily rows per song, with date and streams, and optionally song, listeners, revenue, posts, likes, "
            "comments, shares.")


def _pick(columns: dict[str, str], names: list[str], containing: tuple[str, ...] = ()) -> str | None:
    for name in names:
        if name in columns:
            return columns[name]
    for normalized, original in columns.items():
        if any(part in normalized for part in containing):
            return original
    return None


def read_table(text: str) -> pd.DataFrame:
    text = (text or "").strip().lstrip("﻿")
    if not text:
        raise DataError("No data was given.")
    try:
        return pd.read_csv(io.StringIO(text), sep=None, engine="python")
    except Exception as err:
        raise DataError(f"Could not read that as CSV: {err}") from err


def detect(text: str) -> str:
    """Which kind of file this is: "s4a", "royalties" or "daily". Raises DataError otherwise."""
    stripped = (text or "").strip()
    if stripped[:1] in ("[", "{"):
        return "daily"  # JSON is only used for Ziqio's own layout
    frame = read_table(stripped)
    columns = {_norm(c): c for c in frame.columns}
    names = set(columns)
    if "date" in names and names <= S4A_COLUMNS and names & {"streams", "listeners"}:
        return "s4a"
    has_date = any(a in names for a in ALIASES["date"])
    has_streams = any(a in names for a in ALIASES["streams"])
    if has_date and has_streams:
        return "daily"
    if _pick(columns, EARNINGS, ("earn", "royalt")) and _pick(columns, PERIOD):
        return "royalties"
    seen = ", ".join(str(c) for c in frame.columns)
    raise DataError(f"I don't recognise this file. {EXPECTED}\nColumns in this file: {seen}.")


def read_s4a(text: str) -> dict:
    """A Spotify for Artists timeline as plain daily rows."""
    frame = read_table(text)
    frame.columns = [_norm(c) for c in frame.columns]
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    if frame.empty:
        raise DataError("None of the dates in the Spotify for Artists file could be read.")
    rows = []
    for _, row in frame.iterrows():
        entry = {"date": row["date"].strftime("%Y-%m-%d")}
        for column in ("streams", "listeners", "followers"):
            if column in frame.columns and pd.notna(row[column]):
                entry[column] = float(str(row[column]).replace(",", ""))
        rows.append(entry)
    return {"rows": rows}


def _title_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def read_royalties(text: str) -> dict:
    """A royalty report as rows of (month, title, store, amount), with its currency if stated."""
    frame = read_table(text)
    columns = {_norm(c): c for c in frame.columns}
    earnings = _pick(columns, EARNINGS, ("earn", "royalt"))
    period = _pick(columns, PERIOD)
    title = _pick(columns, TITLE)
    store = _pick(columns, STORE)
    amounts = pd.to_numeric(frame[earnings].astype(str).str.replace(r"[^0-9.\-eE]", "", regex=True), errors="coerce")
    months = pd.to_datetime(frame[period].astype(str), errors="coerce", format="mixed")
    keep = amounts.notna() & months.notna()
    if not keep.any():
        raise DataError(f"No row of the royalty report has both a readable {period} and a readable {earnings}.")

    currency = None
    found = re.search(r"\((usd|eur|gbp|cad|aud)\)", earnings, re.I) or re.search(r"_(usd|eur|gbp|cad|aud)$", _norm(earnings))
    if found:
        currency = found.group(1).upper()
    elif "currency" in columns:
        seen = frame[columns["currency"]].dropna().astype(str).str.upper()
        if len(seen):
            currency = seen.mode().iloc[0]

    rows = []
    for index in frame.index[keep]:
        rows.append({
            "month": months[index].strftime("%Y-%m"),
            "title": str(frame.at[index, title]).strip() if title and pd.notna(frame.at[index, title]) else None,
            "store": str(frame.at[index, store]).strip() if store and pd.notna(frame.at[index, store]) else None,
            "amount": round(float(amounts[index]), 6),
        })
    return {"rows": rows, "currency": currency, "has_titles": title is not None,
            "skipped": int((~keep).sum()), "columns": {"earnings": earnings, "period": period, "title": title, "store": store}}


def royalties_for(payload: dict, song_title: str, money_floor: float) -> dict:
    """The part of a royalty report that belongs to one song, summed by month and by store."""
    rows = payload["rows"]
    wanted = _title_key(song_title)

    def is_this_song(title: str | None) -> bool:
        key = _title_key(title or "")
        return bool(key) and (key == wanted or key in wanted or wanted in key)

    if payload.get("has_titles"):
        mine = [r for r in rows if is_this_song(r["title"])]
        matched = "title" if mine else "none"
    else:
        mine, matched = rows, "all"

    by_month: dict[str, float] = {}
    by_store: dict[str, float] = {}
    store_months: dict[str, list[str]] = {}
    for row in mine:
        by_month[row["month"]] = by_month.get(row["month"], 0.0) + row["amount"]
        if row["store"]:
            by_store[row["store"]] = by_store.get(row["store"], 0.0) + row["amount"]
            store_months.setdefault(row["store"], []).append(row["month"])
    others: dict[str, float] = {}
    for row in rows:
        if row["title"] and not is_this_song(row["title"]):
            others[row["title"]] = others.get(row["title"], 0.0) + row["amount"]

    months = [{"month": m, "amount": round(a, 2)} for m, a in sorted(by_month.items())]
    latest = months[-1] if months else None
    if latest is None:
        status = "unknown"
    elif latest["amount"] >= money_floor:
        status = "earning"
    elif latest["amount"] >= money_floor / 10.0:
        status = "small"
    else:
        status = "not_earning"
    return {
        "currency": payload.get("currency"),
        "matched": matched,
        "total": round(sum(by_month.values()), 2),
        "months": months,
        "latest_month": latest,
        "status": status,
        "stores": [{"store": s, "amount": round(a, 2), "first": min(store_months[s]), "last": max(store_months[s])}
                   for s, a in sorted(by_store.items(), key=lambda kv: -kv[1])],
        "other_titles": [{"title": t, "amount": round(a, 2)} for t, a in sorted(others.items(), key=lambda kv: -kv[1])[:8]],
        "rows": len(mine),
        "imported_at": payload.get("imported_at"),
    }
