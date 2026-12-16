"""What the take-off model looks at: a song's most recent daily numbers boiled down to a few figures.

Every feature compares the last 7 days with the days before, so a song needs at least
MIN_DAYS of history. Listeners and social numbers are optional; a feature that needs a missing
column is NaN, which the model accepts.
"""
from __future__ import annotations

import numpy as np

MIN_DAYS = 14  # fewer days than this and no call is made
WINDOW = 56  # the model looks at this many most recent days at most

FEATURES = [
    "level",
    "growth_7",
    "growth_14",
    "accel",
    "slope_14",
    "volatility",
    "streams_per_listener",
    "spl_change",
    "listener_growth_7",
    "posts_7",
    "post_growth",
    "eng_per_post",
    "eng_per_post_change",
    "eng_per_listener",
    "peak_ratio",
    "days_since_peak",
]

NAN = float("nan")


def _log_ratio(a: float, b: float) -> float:
    return float(np.log((a + 1.0) / (b + 1.0)))


def _clean(values, n: int | None = None):
    """A float array of the last WINDOW values, or None if the column is absent."""
    if values is None:
        return None
    arr = np.asarray(values, dtype=float)
    if arr.size == 0 or np.all(np.isnan(arr)):
        return None
    arr = np.nan_to_num(arr, nan=0.0)
    arr = arr[-WINDOW:]
    if n is not None and arr.size != n:
        return None
    return arr


def compute_features(streams, listeners=None, posts=None, engagement=None) -> dict[str, float]:
    """Features of one song. Each argument is a daily series, oldest first; `engagement` is
    likes + comments + shares per day. Raises ValueError with fewer than MIN_DAYS days."""
    s = _clean(streams)
    if s is None or s.size < MIN_DAYS:
        raise ValueError(f"need at least {MIN_DAYS} days of streams")
    n = s.size
    li = _clean(listeners, n)
    po = _clean(posts, n)
    en = _clean(engagement, n)

    last7, prev7 = s[-7:], s[-14:-7]
    f: dict[str, float] = {}
    f["level"] = float(np.log10(last7.mean() + 1.0))
    f["growth_7"] = _log_ratio(last7.mean(), prev7.mean())
    f["growth_14"] = _log_ratio(s[-14:].mean(), s[-28:-14].mean()) if n >= 28 else NAN
    f["accel"] = f["growth_7"] - _log_ratio(prev7.mean(), s[-21:-14].mean()) if n >= 21 else NAN

    logs = np.log(s[-14:] + 1.0)
    f["slope_14"] = float(np.polyfit(np.arange(14.0), logs, 1)[0])
    f["volatility"] = float(np.diff(logs).std())

    if li is not None and li[-7:].sum() > 0:
        spl_last = last7.sum() / li[-7:].sum()
        f["streams_per_listener"] = float(spl_last)
        f["spl_change"] = float(spl_last - prev7.sum() / li[-14:-7].sum()) if li[-14:-7].sum() > 0 else NAN
        f["listener_growth_7"] = _log_ratio(li[-7:].mean(), li[-14:-7].mean())
    else:
        f["streams_per_listener"] = f["spl_change"] = f["listener_growth_7"] = NAN

    if po is not None:
        posts_last, posts_prev = po[-7:].sum(), po[-14:-7].sum()
        f["posts_7"] = float(np.log1p(posts_last))
        f["post_growth"] = _log_ratio(posts_last, posts_prev)
    else:
        posts_last = posts_prev = None
        f["posts_7"] = f["post_growth"] = NAN

    if en is not None and po is not None:
        epp_last = en[-7:].sum() / max(posts_last, 1.0)
        epp_prev = en[-14:-7].sum() / max(posts_prev, 1.0)
        f["eng_per_post"] = float(np.log1p(epp_last))
        f["eng_per_post_change"] = _log_ratio(epp_last, epp_prev)
    else:
        f["eng_per_post"] = f["eng_per_post_change"] = NAN

    if en is not None and li is not None and li[-7:].sum() > 0:
        f["eng_per_listener"] = float(np.log1p(1000.0 * en[-7:].sum() / li[-7:].sum()))
    else:
        f["eng_per_listener"] = NAN

    weekly = np.convolve(s, np.ones(7) / 7.0, mode="valid")  # 7-day averages across the window
    f["peak_ratio"] = float(last7.mean() / weekly.max()) if weekly.max() > 0 else NAN
    f["days_since_peak"] = float((n - 1 - int(np.argmax(s))) / n)
    return f


def feature_vector(features: dict[str, float]) -> np.ndarray:
    return np.array([features[name] for name in FEATURES], dtype=float)
