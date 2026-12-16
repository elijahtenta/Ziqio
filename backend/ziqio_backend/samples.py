"""Built-in sample datasets, so Ziqio has something to read before any real data is loaded.

Every number in them is simulated. The titles and the artist are made up.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from ziqio_ml.simulate import simulate_song

LAST_DAY = date(2026, 12, 13)

# (title, shape of the song's history, days of history, typical daily listeners, seed)
CATALOG = [
    ("Glass Harbor", "breakout", 60, 2400, 11),
    ("Low Tide Radio", "steady", 75, 9000, 5),
    ("Ninth Floor", "decay", 80, 5200, 3),
    ("Amber Static", "spike_fade", 45, 1500, 8),
    ("Cold Coffee Sunday", "flat", 70, 420, 2),
    ("Paper Lanterns Out", "breakout", 40, 700, 21),
]
SINGLE = [("First Light (demo)", "breakout", 30, 900, 34)]

SAMPLES = {
    "catalog": {
        "name": "Sample catalog (simulated)",
        "description": "Six made-up songs by one made-up artist, with simulated daily numbers.",
        "songs": CATALOG,
    },
    "single": {
        "name": "Sample single (simulated)",
        "description": "One made-up song, 30 days after release, with simulated daily numbers.",
        "songs": SINGLE,
    },
}


def sample_rows(sample_id: str) -> list[dict]:
    """Daily rows for a sample, in the same shape a user's data would have."""
    rows: list[dict] = []
    for title, regime, days, base, seed in SAMPLES[sample_id]["songs"]:
        song = simulate_song(np.random.default_rng(seed), regime=regime, days_observed=days, base_listeners=base)
        seen = song.observed()
        for i in range(days):
            day = LAST_DAY - timedelta(days=days - 1 - i)
            rows.append({
                "song": title, "artist": "Sample Artist", "date": day.isoformat(),
                "streams": int(seen["streams"][i]), "listeners": int(seen["listeners"][i]),
                "revenue": float(seen["revenue"][i]), "posts": int(seen["posts"][i]),
                "likes": int(seen["likes"][i]), "comments": int(seen["comments"][i]),
                "shares": int(seen["shares"][i]),
            })
    return rows


def sample_csv(sample_id: str) -> str:
    rows = sample_rows(sample_id)
    head = list(rows[0].keys())
    lines = [",".join(head)] + [",".join(str(row[k]) for k in head) for row in rows]
    return "\n".join(lines) + "\n"
