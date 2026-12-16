"""Keeping the thread of a conversation.

The app sends back what the last answer was about (its subject and its songs). With that, a
follow-up such as "and the money?", "what about Night Drive?" or a bare "why?" is read against
what was just said, instead of as a question out of nowhere.
"""
from __future__ import annotations

import re

FOLLOW = re.compile(r"^\s*(and|what about|how about|same for|also|ok and|okay and|but|then|now|so)\b", re.I)
POINTS_BACK = re.compile(r"\b(it|its|it's|that|this|that one|this one|them|those|the same|that song|this song)\b", re.I)
BARE_WHY = {"why", "why is that", "why's that", "how come", "explain", "explain that", "why so", "how so", "why not",
            "why though", "based on what", "what makes you say that", "what makes you say so", "why exactly",
            "tell me why", "reasons please", "what's the reason", "so why", "and why is that"}
MORE = {"more", "tell me more", "go on", "anything else", "what else", "and", "continue", "keep going"}


def _plain(question: str) -> str:
    return re.sub(r"[^a-z' ]+", " ", question.lower()).strip()


def follows_on(question: str) -> bool:
    """A short question that leans on what was just said."""
    words = _plain(question).split()
    return 0 < len(words) <= 7 and bool(FOLLOW.search(question) or POINTS_BACK.search(question))


def bare_why(question: str) -> bool:
    return _plain(question) in BARE_WHY


def wants_more(question: str) -> bool:
    return _plain(question) in MORE


# What to offer next, by what was just answered. Each entry is (subject it leads to, the question).
TRACK_NEXT = {
    "streams": [("money", "How much money has it made?"), ("daily", "How do its plays move day by day?"), ("promotion", "How do I promote it?")],
    "money": [("growth", "How can it earn more?"), ("source", "Which numbers are real and which are estimates?"), ("streams", "How many streams on each platform?")],
    "daily": [("call", "Will it take off?"), ("promotion", "How do I promote it?"), ("money", "How much money has it made?")],
    "call": [("model", "How does the take-off call work?"), ("daily", "How do its plays move day by day?"), ("promotion", "How do I promote it?")],
    "growth": [("promotion", "How do I promote it?"), ("money", "How much money has it made?"), ("missing", "What can't you see for this song?")],
    "promotion": [("growth", "How can it earn more?"), ("streams", "How many streams on each platform?"), ("call", "Will it take off?")],
    "missing": [("source", "Where do these numbers come from?"), ("growth", "How can it earn more?"), ("streams", "How many streams on each platform?")],
    "source": [("missing", "What can't you see for this song?"), ("streams", "How many streams on each platform?"), ("money", "How much money has it made?")],
    "model": [("call", "Will it take off?"), ("daily", "How do its plays move day by day?"), ("source", "Where do these numbers come from?")],
    "match": [("streams", "How many streams on each platform?"), ("source", "Where do these numbers come from?")],
}
TRACK_DEFAULT = [("streams", "How many streams on each platform?"), ("money", "How much money has it made?"),
                 ("growth", "How can it earn more?"), ("promotion", "How do I promote it?")]
DATA_NEXT = {
    "money": [("listeners", "How many people listen every day?"), ("call", "Which song will take off?"), ("social", "How is the social engagement?")],
    "listeners": [("call", "Which song will take off?"), ("money", "Which songs make money?"), ("social", "How is the social engagement?")],
    "social": [("call", "Which song will take off?"), ("listeners", "How many people listen every day?"), ("money", "Which songs make money?")],
    "call": [("model", "How does the take-off call work?"), ("money", "Which songs make money?"), ("listeners", "How many people listen every day?")],
    "model": [("call", "Which song will take off?"), ("data", "What data do you have?")],
}
DATA_DEFAULT = [("money", "Which songs make money?"), ("listeners", "How many people listen every day?"),
                ("call", "Which song will take off?"), ("social", "How is the social engagement?")]


def next_questions(analysis: dict | None, intent: str, asked: list[str]) -> list[str]:
    """Up to three questions worth asking next: related to the last answer, not yet asked."""
    if analysis is None:
        return []
    by_link = bool(analysis.get("track"))
    options = (TRACK_NEXT if by_link else DATA_NEXT).get(intent) or (TRACK_DEFAULT if by_link else DATA_DEFAULT)
    seen = set(asked) | {intent}
    fresh = [q for subject, q in options if subject not in seen]
    if len(fresh) < 2:
        fresh += [q for subject, q in (TRACK_DEFAULT if by_link else DATA_DEFAULT) if subject not in seen and q not in fresh]
    if not by_link and intent in ("call", "listeners", "money") and analysis.get("songs"):
        named = analysis["songs"][0]["title"]
        fresh.append(f"Tell me about {named}")
    return fresh[:3]
