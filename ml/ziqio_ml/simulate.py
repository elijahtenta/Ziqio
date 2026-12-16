"""Simulated song trajectories, used to train the take-off model and to make the sample data.

There is no real labelled history of songs behind Ziqio yet, so this module invents plausible
ones: each song follows one of a few shapes (fading, flat, steady growth, a breakout, a spike
that fades), with daily listeners, streams, revenue, social posts and engagement that hang
together the way the shape implies. Nothing here is real artist data.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

HORIZON = 28  # days after the cutoff that decide the label
TAKEOFF_MULTIPLE = 1.5  # "took off": the next 28 days average at least this many times the last 7

REGIMES = ["decay", "flat", "steady", "breakout", "spike_fade"]
REGIME_WEIGHTS = [0.22, 0.22, 0.16, 0.22, 0.18]


@dataclass
class SimSong:
    regime: str
    cutoff: int  # days observed; the rest of each series is the future
    listeners: np.ndarray
    streams: np.ndarray
    revenue: np.ndarray
    posts: np.ndarray
    likes: np.ndarray
    comments: np.ndarray
    shares: np.ndarray

    @property
    def engagement(self) -> np.ndarray:
        return self.likes + self.comments + self.shares

    @property
    def took_off(self) -> bool:
        return took_off(self.streams, self.cutoff)

    def observed(self) -> dict[str, np.ndarray]:
        c = self.cutoff
        return {
            "listeners": self.listeners[:c], "streams": self.streams[:c], "revenue": self.revenue[:c],
            "posts": self.posts[:c], "likes": self.likes[:c], "comments": self.comments[:c],
            "shares": self.shares[:c],
        }


def took_off(streams: np.ndarray, cutoff: int) -> bool:
    """The label: did the 28 days after the cutoff average at least 1.5x the last 7 before it?"""
    before = streams[cutoff - 7:cutoff].mean()
    after = streams[cutoff:cutoff + HORIZON].mean()
    return bool(after >= TAKEOFF_MULTIPLE * max(before, 1.0))


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def simulate_song(rng: np.random.Generator, regime: str | None = None, days_observed: int | None = None,
                  base_listeners: float | None = None) -> SimSong:
    if regime is None:
        regime = str(rng.choice(REGIMES, p=REGIME_WEIGHTS))
    cutoff = int(days_observed if days_observed is not None else rng.integers(21, 91))
    n = cutoff + HORIZON
    t = np.arange(n, dtype=float)
    base = float(base_listeners if base_listeners is not None else np.exp(rng.uniform(np.log(60), np.log(60000))))

    quality = rng.beta(2, 2)  # how much listeners come back to the song
    trend = np.zeros(n)
    buzz = np.zeros(n)  # social heat that runs ahead of a breakout
    passive = np.zeros(n)  # share of listeners who arrive in a spike and do not replay

    if regime == "decay":
        trend = -rng.uniform(0.004, 0.03) * t
    elif regime == "flat":
        trend = np.cumsum(rng.normal(0, 0.006, n))
    elif regime == "steady":
        trend = rng.uniform(0.002, 0.014) * t
    elif regime == "breakout":
        quality = rng.beta(4, 2)
        factor = np.exp(rng.uniform(np.log(2.5), np.log(30)))
        centre = cutoff + rng.uniform(-25, 25)
        width = rng.uniform(4, 10)
        trend = np.log(factor) * _sigmoid((t - centre) / width)
        trend -= rng.uniform(0.0, 0.012) * np.clip(t - centre - 2 * width, 0, None)  # eases off after the peak
        # Most breakouts are talked about first; some (a playlist add) arrive with little social lead.
        strength = rng.uniform(0.0, 0.2) if rng.random() < 0.15 else rng.uniform(0.6, 1.0)
        lead = rng.uniform(3, 8)
        buzz = strength * _sigmoid((t - (centre - lead)) / width)
    elif regime == "spike_fade":
        quality = rng.beta(2, 4)
        start = cutoff - rng.uniform(2, 12)
        jump = np.log(rng.uniform(2, 6))
        half_life = rng.uniform(4, 10)
        since = np.clip(t - start, 0, None)
        on = (t >= start).astype(float)
        trend = on * jump * np.exp(-np.log(2) * since / half_life)
        buzz = on * rng.uniform(0.0, 0.3) * np.exp(-np.log(2) * since / half_life)
        passive = on * rng.uniform(0.5, 1.0) * np.exp(-np.log(2) * since / half_life)
    else:
        raise ValueError(f"unknown regime {regime!r}")

    # Day-to-day noise that carries over, and a weekly rhythm.
    noise = np.zeros(n)
    sigma = rng.uniform(0.04, 0.13)
    for i in range(1, n):
        noise[i] = 0.6 * noise[i - 1] + rng.normal(0, sigma)
    weekly = rng.uniform(0.0, 0.12) * np.sin(2 * np.pi * (t + rng.integers(0, 7)) / 7.0)

    listeners = np.maximum(np.round(base * np.exp(trend + noise + weekly)), 0.0)
    spl = 1.1 + 0.8 * quality + 0.45 * buzz - 0.35 * quality * passive - 0.1 * passive + rng.normal(0, 0.03, n)
    spl = np.clip(spl, 1.0, None)
    streams = np.maximum(np.round(listeners * spl), 0.0)
    rate = rng.uniform(0.0025, 0.0045)  # payout per stream
    revenue = np.round(streams * rate * np.exp(rng.normal(0, 0.05, n)), 2)

    # Social: posts follow the buzz. Some flat or fading songs get a burst of posts that nobody
    # engages with (a paid push, say), so a rise in posts alone does not mean a take-off.
    hype = np.ones(n)
    hollow = np.ones(n)
    if regime in ("decay", "flat") and rng.random() < 0.2:
        begin = cutoff - rng.integers(3, 12)
        hype[begin:] = rng.uniform(2.5, 6)
        hollow[begin:] = rng.uniform(0.25, 0.5)
    post_rate = np.exp(rng.normal(np.log(1.5), 0.6)) * (base / 1000.0) ** 0.3
    posts = rng.poisson(post_rate * (1 + 6 * buzz) * hype).astype(float)
    per_post = (np.exp(rng.normal(np.log(40), 0.5)) * (base / 1000.0) ** 0.5
                * (0.6 + 1.6 * quality) * (1 + 2.5 * buzz) * hollow)
    engagement = np.round(posts * per_post * np.exp(rng.normal(0, 0.4, n)))
    comment_share = rng.uniform(0.04, 0.12)
    share_share = rng.uniform(0.03, 0.10)
    comments = np.round(engagement * comment_share)
    shares = np.round(engagement * share_share)
    likes = engagement - comments - shares

    return SimSong(regime, cutoff, listeners, streams, revenue, posts, likes, comments, shares)
