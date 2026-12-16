"""Ziqio's words about a song loaded from its link: the read it opens with, and its answers.

Like language.py, this is rules and templates over the compiled numbers, with no outside
language model. Every figure it says is in the analysis; anything not there is said to be
unavailable.
"""
from __future__ import annotations

import re

from . import thread, understand

from .language import model_section

SUGGESTIONS = [
    "How many streams on each platform?",
    "How much money has it made?",
    "How can it earn more?",
    "How do I promote it?",
]

CAN_ANSWER = ("I can tell you this song's streams on each platform, what it has earned or an estimate of it, "
              "how its plays move day by day, whether it looks set to take off, and what could grow its "
              "revenue and its reach.")

TOPICS = {
    "growth": ["growth", "grow", "more money", "earn more", "make more", "more revenue", "increase", "opportunit",
               "monetis", "monetiz", "boost", "maximis", "maximiz", "generate more"],
    "promotion": ["promot", "marketing", "reach", "connect", "campaign", "advertis", "pitch", "playlist", "tiktok",
                  "instagram", "reels", "shorts", "go viral", "get it out", "more listeners", "more fans", "a video",
                  "music video", "content"],
    "money": ["money", "revenue", "earn", "income", "royalt", "paid", "pay", "$", "dollar", "worth", "made", "profit",
              "rate", "per stream", "estimate"],
    "streams": ["stream", "plays", "views", "played", "each platform", "per platform", "every platform", "platforms",
                "how many", "numbers", "stats", "count"],
    "daily": ["daily", "per day", "every day", "each day", "a day", "listener", "today", "yesterday", "this week"],
    "call": ["take off", "takeoff", "taking off", "blow up", "stagnat", "predict", "forecast", "future", "going to",
             "gonna", "potential", "breakout", "momentum", "trend", "outlook", "chance", "plateau", "flop"],
    "match": ["wrong song", "wrong video", "not my", "isn t my", "correct", "right song", "right video", "match", "fix"],
    "source": ["where", "source", "real", "sample", "internet", "how do you know", "accurate", "trust", "live",
               "up to date", "fetched", "updated"],
    "missing": ["missing", "not available", "unavailable", "why can t", "why not", "can t you", "don t you", "why no"],
    "model": ["model", "trained", "algorithm", "simulat", "how do you decide", "how does the call"],
    "summary": ["summary", "summar", "overview", "overall", "everything", "full read", "recap", "tell me about"],
    "help": ["help", "what can you", "what do you do", "who are you", "what are you", "how do i use"],
}
PLATFORM_WORDS = {"spotify": "spotify", "apple": "apple", "itunes": "apple", "youtube music": "youtube_music",
                  "yt music": "youtube_music", "youtube": "youtube", "soundcloud": "soundcloud", "deezer": "deezer",
                  "amazon": "amazon", "tidal": "tidal"}


def _n(value) -> str:
    return f"{value:,.0f}"


def _dollars(value: float) -> str:
    return f"${value:,.0f}" if abs(value) >= 100 else f"${value:,.2f}"


def _row_line(row: dict) -> str:
    if row["streams"] is not None:
        line = f"{row['name']}: {_n(row['streams'])} {row['streams_label']}. {row['source_words']}."
        if row["match"] == "possible":
            line += " This is a possible match: check it is your song."
        return line
    return f"{row['name']}: {row['status']}"


def streams_section(analysis: dict, only: list[str] | None = None) -> str:
    rows = [r for r in analysis["track"]["platforms"] if only is None or r["platform"] in only]
    counted = [r for r in rows if r["streams"] is not None]
    lines = ["Streams by platform:"] + [_row_line(r) for r in counted]
    hidden = [r for r in rows if r["streams"] is None and r["status"].startswith("Not published")]
    absent = [r for r in rows if r["streams"] is None and not r["status"].startswith("Not published") and r["platform"] != "other"]
    if only:
        lines += [_row_line(r) for r in hidden + absent]
    else:
        if hidden:
            lines.append("Not published by the platform: " + ", ".join(r["name"] for r in hidden) + ".")
        lines += [_row_line(r) for r in absent]
    if not counted and not only:
        lines.append("So there is no real stream count for this song yet. Paste its YouTube or SoundCloud link, "
                     "or import your Spotify for Artists export.")
    return "\n".join(lines)


def money_section(analysis: dict, only: list[str] | None = None) -> str:
    track = analysis["track"]
    money = track["money"]
    rows = [r for r in track["platforms"] if only is None or r["platform"] in only]
    paid = [r for r in rows if r["money"] and r["money"]["kind"] == "actual"]
    guessed = [r for r in rows if r["money"] and r["money"]["kind"] == "estimate"]
    lines = ["Money by platform:"]
    if paid:
        lines.append(f"Actual, from your royalty report, {money['actual_period']}:")
        lines += [f"{r['name']}: ${r['money']['amount']:,.2f}." for r in paid]
        if only is None:
            lines.append(f"Reported total: ${money['actual_total']:,.2f}.")
    if guessed:
        lines.append("Estimates, not earnings:")
        for r in guessed:
            m = r["money"]
            lines.append(f"{r['name']}: {_dollars(m['low'])} to {_dollars(m['high'])}, from {m['basis']} at "
                         f"${m['rate_low']:.4f} to ${m['rate_high']:.4f} each.")
        lines.append(money["note"] + " The rates are typical reported ranges, not official ones; you can change them "
                     "on the Song tab.")
    nothing = [r["name"] for r in rows if not r["money"] and r["platform"] != "other"]
    if nothing:
        lines.append("No figure for " + ", ".join(nothing) + ": there is no stream count to base one on"
                     + (" and no line for them in your royalty report." if paid else "."))
    royalties = money.get("royalties")
    if royalties and royalties["matched"] == "none":
        titles = ", ".join(t["title"] for t in royalties["other_titles"][:6])
        lines.append(f"Your royalty report has no rows for this song's title. Titles in it: {titles}.")
    elif not royalties:
        lines.append("For what it really earned, import your distributor's royalty report on the Data tab.")
    return "\n".join(lines)


def daily_section(analysis: dict) -> str:
    track = analysis["track"]
    tracking = track["tracking"]
    lines = ["Plays per day:", tracking["message"]]
    for s in tracking["series"]:
        if s["days"]:
            recent = s["daily"][-7:]
            average = sum(d["value"] for d in recent) / len(recent)
            lines.append(f"{s['name']}: about {_n(average)} a day over the last {len(recent)} tracked "
                         f"day{'s' if len(recent) != 1 else ''}.")
        if s["today_so_far"] is not None:
            lines.append(f"{s['name']} so far today: {_n(s['today_so_far'])}.")
    for row in track["platforms"]:
        if row.get("average_per_day") is not None:
            lines.append(f"{row['name']}: about {_n(row['average_per_day'])} {row['streams_label']} a day on average since "
                         f"it was published on {row['published']}. That is a lifetime average, not a daily count.")
    spotify = track["spotify"]
    if spotify:
        li = spotify["listeners"]
        unit = "listeners" if li["has_listeners"] else "streams"
        lines.append(f"Spotify, from your export: {_n(li['avg_7'])} {unit} a day over its last 7 days.")
    else:
        lines.append("Daily listeners are not published anywhere. They come from your Spotify for Artists export.")
    return "\n".join(lines)


def call_section(analysis: dict) -> str:
    track = analysis["track"]
    call = track["call"]
    if not call:
        return "Take off or stagnate:\n" + track["call_status"]["message"]
    lines = ["Take off or stagnate:",
             f"{call['headline']}: {round(call['probability'] * 100)}% chance of taking off. {track['call_status']['message']}",
             "Why: " + "; ".join(call["reasons"]) + "."]
    if call["against"]:
        lines.append("Against that: " + "; ".join(call["against"]) + ".")
    lines.append(analysis["model"]["note"])
    return "\n".join(lines)


def _ideas(items: list[dict]) -> list[str]:
    return [f"{item['title']}. {item['text']} (Based on: {item['because']})" for item in items]


def growth_section(analysis: dict) -> str:
    ideas = analysis["track"]["suggestions"]
    if not ideas["growth"]:
        return "Growth opportunities:\n" + (ideas["note"] or "Nothing in this song's numbers points to one yet.")
    return "\n".join(["Growth opportunities, as suggestions from this song's numbers:"] + _ideas(ideas["growth"]))


def promotion_section(analysis: dict) -> str:
    ideas = analysis["track"]["suggestions"]
    if not ideas["promotion"]:
        return "Promotion suggestions:\n" + (ideas["note"] or "Nothing in this song's numbers points to one yet. "
                                             "They will come as more numbers arrive: tracked days, or your exports.")
    return "\n".join(["Promotion suggestions, from this song's numbers:"] + _ideas(ideas["promotion"]))


def match_section(analysis: dict) -> str:
    lines = ["The song on each platform:"]
    for row in analysis["track"]["platforms"]:
        if row["found"] and row["url"]:
            lines.append(f"{row['name']}: {row['match_words']}. \"{row['item_title']}\" by {row['item_by']}. {row['url']}")
    lines.append("If one is not your song, paste the right link for that platform in the link box and I will use it instead.")
    return "\n".join(lines)


def source_section(analysis: dict) -> str:
    track = analysis["track"]
    return "\n".join([
        f"These are real numbers, not sample data. I read them from public pages, last checked {track['checked_words']}.",
        f"The song was identified from its {track['service_name']} link: {track['url']}",
        "YouTube, YouTube Music and SoundCloud publish play counts, which I read live. Spotify, Apple Music, Deezer, "
        "Amazon Music and Tidal do not, so those rows say so. Your own exports fill in the rest.",
    ])


def missing_section(analysis: dict) -> str:
    return "\n".join(["What I cannot get from a link:"] + [f"{u['what']}: {u['why']}" for u in analysis["track"]["unavailable"]])


def opening_read(analysis: dict) -> list[str]:
    track = analysis["track"]
    by = f" by {track['artist']}" if track["artist"] else ""
    intro = (f"These are real numbers for {track['title']}{by}, read from its {track['service_name']} link and from the "
             f"same song on other platforms. Checked {track['checked_words']}.")
    if track["release_date"]:
        intro += f" Released {track['release_date']}."
    ideas = track["suggestions"]
    paragraphs = [intro, streams_section(analysis), money_section(analysis), daily_section(analysis), call_section(analysis)]
    if ideas["growth"] or ideas["promotion"]:
        lines = []
        if ideas["growth"]:
            lines.append("Growth opportunities: " + "; ".join(i["title"] for i in ideas["growth"]) + ".")
        if ideas["promotion"]:
            lines.append("Promotion suggestions: " + "; ".join(i["title"] for i in ideas["promotion"]) + ".")
        lines.append("Ask me about either for the detail.")
        paragraphs.append("\n".join(lines))
    if track["problems"]:
        paragraphs.append("Some pages could not be read this time:\n" + "\n".join(track["problems"]))
    return paragraphs


# The question model's subjects, as the topics a song loaded from its link can answer.
MODEL_TOPICS = {"money": "money", "streams": "streams", "daily": "daily", "call": "call", "growth": "growth",
                "promotion": "promotion", "match": "match", "source": "source", "missing": "missing", "model": "model",
                "summary": "summary", "help": "help", "social": "missing", "data": "summary"}
# What a bare "why?" is about, by what was just answered.
WHY_AFTER = {"call": "call", "money": "money", "streams": "missing", "daily": "daily", "growth": "growth",
             "promotion": "promotion", "model": "model", "missing": "missing", "source": "source", "match": "match",
             "summary": "source"}


def answer(question: str, analysis: dict, context: dict | None = None) -> dict:
    q = " " + re.sub(r"[^a-z0-9$ ]+", " ", question.lower()) + " "
    scores = {topic: sum(1 for key in keys if key in q) for topic, keys in TOPICS.items()}
    named = []
    for word, platform in PLATFORM_WORDS.items():
        if f" {word} " in q and platform not in named:
            if platform == "youtube" and "youtube_music" in named:
                continue
            named.append(platform)

    def reply(intent: str, text: str) -> dict:
        return {"intent": intent, "songs": [analysis["track"]["title"]], "answer": text}

    best = max(scores, key=scores.get)
    topic = best if scores[best] > 0 else None
    # "How can it make more money" is about growth, not about what it has made.
    if scores["growth"] and topic == "money":
        topic = "growth"
    if scores["promotion"] and topic in ("streams", "daily", "source"):
        topic = "promotion"
    # "How many plays per day" is about the daily numbers, not the totals.
    if scores["daily"] and topic == "streams" and not named:
        topic = "daily"

    # Ziqio's own question model reads the subject; the key words above are the fallback.
    label, sure = understand.subject(question)
    title = analysis["track"]["title"]
    if sure and label == "greeting" and topic is None:
        return reply("greeting", f"Hi. I have {title} open. " + CAN_ANSWER)
    if sure and label == "thanks" and topic is None:
        return reply("thanks", f"Any time. Ask me anything else about {title}, or paste another song's link.")
    topic = understand.choose(question, topic, MODEL_TOPICS)
    # A follow-up is read against what was just said.
    last = (context or {}).get("intent")
    if last and not named:
        if thread.bare_why(question) or (sure and label == "why"):
            topic = WHY_AFTER.get(last, "source")
        elif thread.wants_more(question):
            topic = "summary"
        elif topic is None and thread.follows_on(question) and last in WHY_AFTER:
            topic = last

    if topic == "growth":
        return reply("growth", growth_section(analysis))
    if topic == "promotion":
        return reply("promotion", promotion_section(analysis))
    if topic == "money":
        return reply("money", money_section(analysis, named or None))
    if topic == "match":
        return reply("match", match_section(analysis))
    if named and topic in (None, "streams", "daily", "source"):
        return reply("streams", streams_section(analysis, named) + "\n" + money_section(analysis, named))
    if topic == "streams":
        return reply("streams", streams_section(analysis))
    if topic == "daily":
        return reply("daily", daily_section(analysis))
    if topic == "call":
        return reply("call", call_section(analysis))
    if topic == "model":
        return reply("model", model_section(analysis))
    if topic == "source":
        return reply("source", source_section(analysis))
    if topic == "missing":
        return reply("missing", missing_section(analysis))
    if topic == "summary":
        return reply("summary", "\n\n".join(opening_read(analysis)))
    if topic == "help":
        return reply("help", "I'm Ziqio. " + CAN_ANSWER + " Paste another song's link at any time to load that song.")
    return reply("unknown", "I can't answer that. I only answer from this song's numbers. " + CAN_ANSWER)
