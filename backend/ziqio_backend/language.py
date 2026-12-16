"""Ziqio's words: the read it gives of a dataset, and its answers to questions about it.

There is no outside language model here. A question is matched to what it is about (money,
listeners, social, the take-off call, one song, a comparison) and the answer is written from the
numbers in the analysis. Anything else gets an honest "I can't answer that".
"""
from __future__ import annotations

import difflib
import re

from . import thread, understand

SUGGESTIONS = [
    "Which songs make money?",
    "How many people listen every day?",
    "Which song will take off?",
    "How is the social engagement?",
]

CAN_ANSWER = ("I can tell you which songs make money, how many people listen each day, how many social posts "
              "there are and how much engagement they get, and whether a song looks set to take off or stagnate.")


# ---------- wording helpers ----------

def money(value) -> str:
    if value is None:
        return "no revenue data"
    return f"${value:,.0f}" if abs(value) >= 100 else f"${value:,.2f}"


def count(value) -> str:
    return "no data" if value is None else f"{value:,.0f}"


def change(pct) -> str:
    if pct is None:
        return "no earlier week to compare"
    if abs(pct) < 3:
        return "level with last week"
    return f"up {pct:.0f}% on last week" if pct > 0 else f"down {abs(pct):.0f}% on last week"


def names(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def chance(call: dict) -> str:
    return f"{round(call['probability'] * 100)}% chance of taking off"


def verdict(call: dict) -> str:
    """The call and its chance in one phrase: "likely to take off (97% chance)"."""
    if call["label"] == "take_off":
        return f"{call['headline'].lower()} ({round(call['probability'] * 100)}% chance)"
    return f"{call['headline'].lower()} ({chance(call)})"


STATUS_WORDS = {
    "earning": "earning",
    "small": "earning a little",
    "not_earning": "not earning",
    "profit": "in profit",
    "loss": "losing money",
    "unknown": "no revenue data",
}


def _floor_words(analysis: dict) -> str:
    return f"at least {money(analysis['money_floor'])} in the last 28 days"


# ---------- sections, each written from the analysis ----------

def money_section(analysis: dict, songs: list[dict] | None = None) -> str:
    songs = songs if songs is not None else analysis["songs"]
    with_revenue = [s for s in songs if s["money"]["has_revenue"]]
    if not with_revenue:
        return ("There is no revenue column in this data, so I can't say which songs make money. "
                "Add a revenue (or earnings) number per day and I will.")
    ranked = sorted(with_revenue, key=lambda s: s["money"]["revenue_28"], reverse=True)
    if any(s["money"]["status"] in ("profit", "loss") for s in ranked):
        lines = []
        for s in ranked:
            m = s["money"]
            if m["net_28"] is None:
                lines.append(f"{s['title']}: {money(m['revenue_28'])} in, no spend given.")
            else:
                word = "in profit" if m["net_28"] > 0 else "losing money"
                lines.append(f"{s['title']}: {word}. {money(m['revenue_28'])} in, {money(m['spend_28'])} spent, "
                             f"{money(m['net_28'])} net over the last {m['span_days']} days.")
        return "Money after spend:\n" + "\n".join(lines)

    earning = [s for s in ranked if s["money"]["status"] == "earning"]
    small = [s for s in ranked if s["money"]["status"] == "small"]
    none = [s for s in ranked if s["money"]["status"] == "not_earning"]

    def listed(group):
        return names([f"{s['title']} ({money(s['money']['revenue_28'])})" for s in group])

    parts = []
    if earning:
        verb = "is" if len(earning) == 1 else "are"
        parts.append(f"Making money: {listed(earning)} {verb} earning, meaning {_floor_words(analysis)}.")
    else:
        parts.append(f"No song is earning yet, meaning none brought in {_floor_words(analysis)}.")
    if small:
        parts.append(f"Earning a little: {listed(small)}.")
    if none:
        parts.append(f"Not making money: {listed(none)}.")
    total = sum(s["money"]["revenue_28"] for s in ranked)
    if len(ranked) > 1 and total > 0:
        top = ranked[0]
        share = round(100 * top["money"]["revenue_28"] / total)
        parts.append(f"{top['title']} brings in {share}% of the {money(total)} total.")
    parts.append("This is revenue only. I have no cost numbers, so I can't say what is left after spending.")
    return "\n".join(parts)


def listeners_section(analysis: dict, songs: list[dict] | None = None) -> str:
    songs = songs if songs is not None else analysis["songs"]
    ranked = sorted(songs, key=lambda s: s["listeners"]["avg_7"] or 0, reverse=True)
    what = "listeners" if all(s["listeners"]["has_listeners"] for s in ranked) else "streams"
    lines = [f"Average daily {what} over the last 7 days:"]
    for s in ranked:
        li = s["listeners"]
        unit = "listeners" if li["has_listeners"] else "streams"
        lines.append(f"{s['title']}: {count(li['avg_7'])} {unit} a day, {change(li['change_pct'])}.")
    if what == "streams":
        lines.append("Some songs have no listeners column, so those lines count streams instead.")
    if len(ranked) > 1:
        movers = [s for s in ranked if s["listeners"]["change_pct"] is not None]
        if movers:
            fastest = max(movers, key=lambda s: s["listeners"]["change_pct"])
            if fastest["listeners"]["change_pct"] >= 3:
                lines.append(f"Growing fastest: {fastest['title']}.")
    return "\n".join(lines)


def social_section(analysis: dict, songs: list[dict] | None = None) -> str:
    songs = songs if songs is not None else analysis["songs"]
    with_posts = [s for s in songs if s["social"]["has_posts"]]
    if not with_posts:
        return ("There are no social columns in this data. Add posts, likes, comments and shares per day and "
                "I will read the engagement.")
    ranked = sorted(with_posts, key=lambda s: s["social"]["posts_7"] or 0, reverse=True)
    lines = ["Social posts over the last 7 days:"]
    for s in ranked:
        so = s["social"]
        line = f"{s['title']}: {count(so['posts_7'])} posts"
        if so["posts_prev_7"] is not None:
            line += f" ({count(so['posts_prev_7'])} the week before)"
        if so["per_post_7"] is not None:
            line += f", about {count(so['per_post_7'])} reactions per post"
            if so["per_post_prev_7"] is not None and so["per_post_prev_7"] > 0:
                ratio = so["per_post_7"] / so["per_post_prev_7"]
                if ratio >= 1.15:
                    line += ", rising"
                elif ratio <= 0.85:
                    line += ", falling"
        lines.append(line + ".")
    with_engagement = [s for s in ranked if s["social"]["per_post_7"] is not None]
    if len(with_engagement) > 1:
        best = max(with_engagement, key=lambda s: s["social"]["per_post_7"])
        lines.append(f"Most engagement per post: {best['title']}. Reactions are likes, comments and shares added up.")
    return "\n".join(lines)


def call_section(analysis: dict, songs: list[dict] | None = None) -> str:
    songs = songs if songs is not None else analysis["songs"]
    called = sorted([s for s in songs if s["call"]], key=lambda s: s["call"]["probability"], reverse=True)
    uncalled = [s for s in songs if not s["call"]]
    lines = []
    up = [s for s in called if s["call"]["label"] == "take_off"]
    down = [s for s in called if s["call"]["label"] == "stagnate"]
    if up:
        lines.append("Set to take off:")
        lines += [f"{s['title']}: {chance(s['call'])}. {s['call']['reasons'][0].capitalize()}." for s in up]
    elif called:
        lines.append("I don't see any song set to take off in the next four weeks.")
    if down:
        lines.append("Set to stagnate:")
        lines += [f"{s['title']}: {chance(s['call'])}. {s['call']['reasons'][0].capitalize()}." for s in down]
    for s in uncalled:
        lines.append(f"{s['title']}: no call. {s['no_call_reason']}")
    lines.append('"Take off" means the next 28 days average at least 1.5 times this week\'s streams. '
                 + analysis["model"]["note"])
    return "\n".join(lines)


def song_section(analysis: dict, s: dict) -> str:
    lines = []
    if s["call"]:
        c = s["call"]
        lines.append(f"{s['title']}: {verdict(c)}.")
        lines.append("Why: " + "; ".join(c["reasons"]) + ".")
        if c["against"]:
            lines.append("Against that: " + "; ".join(c["against"]) + ".")
    else:
        lines.append(f"{s['title']}: no call yet. {s['no_call_reason']}")
    m = s["money"]
    if m["has_revenue"]:
        line = f"Money: {money(m['revenue_28'])} in the last {m['span_days']} days ({STATUS_WORDS[m['status']]})"
        if m["per_1k_streams"] is not None:
            line += f", {money(m['per_1k_streams'])} per 1,000 streams"
        lines.append(line + ".")
    else:
        lines.append("Money: no revenue data for this song.")
    li = s["listeners"]
    unit = "listeners" if li["has_listeners"] else "streams"
    lines.append(f"Daily {unit}: {count(li['avg_7'])} a day this week, {change(li['change_pct'])}. "
                 f"Best day: {count(li['peak'])} on {li['peak_date']}.")
    so = s["social"]
    if so["has_posts"]:
        line = f"Social: {count(so['posts_7'])} posts this week"
        if so["posts_prev_7"] is not None:
            line += f" ({count(so['posts_prev_7'])} the week before)"
        if so["per_post_7"] is not None:
            line += f", about {count(so['per_post_7'])} reactions per post"
        lines.append(line + ".")
    else:
        lines.append("Social: no social data for this song.")
    return "\n".join(lines)


def why_section(analysis: dict, s: dict) -> str:
    if not s["call"]:
        return f"{s['title']}: I have not made a call. {s['no_call_reason']}"
    c = s["call"]
    lines = [f"{s['title']}: {verdict(c)}.",
             "What pushed the call: " + "; ".join(c["reasons"]) + "."]
    if c["against"]:
        lines.append("Pulling the other way: " + "; ".join(c["against"]) + ".")
    if c["confidence"] == "lean":
        lines.append("It is close to even, so read this as a lean, not a firm call.")
    lines.append(analysis["model"]["note"])
    return "\n".join(lines)


def model_section(analysis: dict) -> str:
    m = analysis["model"]
    lines = ["The call comes from a model that looks at each song's last 8 weeks: how fast streams are growing "
             "and whether that is speeding up, how often listeners come back, how posts and reactions per post "
             "are moving, and how far the song is from its best week.",
             "It was trained on simulated songs, because there is no real history of outcomes behind it yet."]
    if m.get("accuracy") is not None:
        lines.append(f"On {count(m['songs_test'])} simulated songs it had never seen, it called "
                     f"{round(m['accuracy'] * 100)}% correctly. That says how well it learned the simulation, "
                     "not how well it will do on real releases.")
    lines.append("Treat every call as provisional until the model is retrained on real outcomes.")
    return "\n".join(lines)


def data_section(analysis: dict) -> str:
    d = analysis["dataset"]
    lines = [f"Loaded: {d['name']}. {d['songs']} song{'s' if d['songs'] != 1 else ''}, "
             f"{d['first_date']} to {d['last_date']}."]
    if d["is_sample"]:
        lines.append("This is sample data. Every number in it is simulated; none of it is a real artist's.")
    lines.append("Songs: " + names([f"{s['title']} ({s['days']} days)" for s in analysis["songs"]]) + ".")
    lines += d["notes"]
    if d["ignored_columns"]:
        lines.append("Columns I did not use: " + ", ".join(d["ignored_columns"]) + ".")
    return "\n".join(lines)


def compare_section(analysis: dict, songs: list[dict]) -> str:
    lines = ["Side by side:"]
    for s in songs:
        bits = []
        if s["call"]:
            bits.append(verdict(s["call"]))
        if s["money"]["has_revenue"]:
            bits.append(f"{money(s['money']['revenue_28'])} in 28 days")
        li = s["listeners"]
        bits.append(f"{count(li['avg_7'])} daily {'listeners' if li['has_listeners'] else 'streams'}, {change(li['change_pct'])}")
        if s["social"]["has_posts"]:
            bits.append(f"{count(s['social']['posts_7'])} posts this week")
        lines.append(f"{s['title']}: " + "; ".join(bits) + ".")
    called = [s for s in songs if s["call"]]
    if len(called) > 1:
        best = max(called, key=lambda s: s["call"]["probability"])
        lines.append(f"The stronger outlook is {best['title']}.")
    return "\n".join(lines)


def opening_read(analysis: dict) -> list[str]:
    """What Ziqio says when data is first loaded: one paragraph per thing it was asked to cover."""
    d = analysis["dataset"]
    intro = (f"Here is my read of {d['name']}: {d['songs']} song{'s' if d['songs'] != 1 else ''}, "
             f"{d['first_date']} to {d['last_date']}.")
    if d["is_sample"]:
        intro += " This is sample data: every number in it is simulated."
    paragraphs = [intro, money_section(analysis), listeners_section(analysis), social_section(analysis),
                  call_section(analysis)]
    paragraphs += d["notes"]
    return paragraphs


# ---------- questions ----------

TOPICS = {
    "money": ["money", "revenue", "earn", "income", "profit", "royalt", "paid", "pay", "$", "cash", "dollar",
              "monetiz", "worth", "financ", "losing", "loss"],
    "listeners": ["listener", "listen", "audience", "stream", "plays", "played", "views", "daily", "every day",
                  "each day", "per day", "how many people", "fans", "traffic"],
    "social": ["post", "social", "tiktok", "instagram", "reel", "engag", "like", "comment", "share", "buzz",
               "talking about", "ugc", "creator"],
    "call": ["take off", "takeoff", "taking off", "blow up", "blowing up", "stagnat", "predict", "forecast",
             "future", "going to", "gonna", "potential", "breakout", "break out", "viral", "momentum", "trend",
             "next month", "next week", "outlook", "hit", "pop off", "plateau", "flop", "die", "dead", "chance"],
    "model": ["how do you", "how does", "accura", "trust", "trained", "model", "confident", "how sure", "reliable",
              "algorithm", "how are you", "simulat"],
    "data": ["what data", "which data", "data do you", "loaded", "dataset", "what songs", "which songs do you have",
             "how many songs", "date range", "columns", "what do you have"],
    "summary": ["summary", "summar", "overview", "overall", "everything", "full read", "recap", "how is my catalog",
                "how am i doing", "how are we doing", "big picture"],
    "help": ["help", "what can you", "what do you do", "who are you", "what are you", "how do i use", "how to use"],
    "promo": ["promote", "promotion", "marketing", "advertis", "campaign", "pitch", "playlist pitching", "ad spend",
              "should i post", "content plan", "strategy"],
}
WHY = ["why", "how come", "explain", "reason", "what makes", "because"]
COMPARE = ["compare", " vs ", " vs.", "versus", "against", "better than", "or "]
STOP = {"the", "a", "an", "of", "and", "in", "on", "to", "my", "out", "demo"}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9$ ]+", " ", text.lower()).strip()


def find_songs(question: str, analysis: dict) -> list[dict]:
    """Songs the question names: by full title, by its distinctive words, or by a near spelling."""
    q = " " + _norm(question) + " "
    q_words = q.split()
    found = []
    for s in analysis["songs"]:
        title = _norm(s["title"])
        words = [w for w in title.split() if w not in STOP]
        if f" {title} " in q:
            found.append(s)
            continue
        if words and all(w in q_words for w in words):
            found.append(s)
            continue
        # A word of the title that no other title has, or a close misspelling of one.
        others = {w for o in analysis["songs"] if o is not s for w in _norm(o["title"]).split()}
        unique = [w for w in words if w not in others and len(w) >= 4]
        if any(difflib.get_close_matches(w, q_words, n=1, cutoff=0.84) for w in unique):
            found.append(s)
    return found


# The question model's subjects, as the topics daily rows can answer.
MODEL_TOPICS = {"money": "money", "streams": "listeners", "daily": "listeners", "social": "social", "call": "call",
                "growth": "promo", "promotion": "promo", "model": "model", "data": "data", "source": "data",
                "missing": "data", "summary": "summary", "help": "help", "match": None}


def _topic_scores(q: str) -> dict[str, int]:
    return {topic: sum(1 for key in keys if key in q) for topic, keys in TOPICS.items()}


def answer(question: str, analysis: dict, context: dict | None = None) -> dict:
    """Ziqio's answer to one question about the loaded data."""
    q = " " + _norm(question) + " "
    if not q.strip():
        return {"intent": "empty", "songs": [], "answer": "Ask me something about the loaded data. " + CAN_ANSWER}

    songs = find_songs(question, analysis)
    titles = [s["title"] for s in songs]
    scores = _topic_scores(q)
    asks_why = any(w in q for w in WHY)
    asks_compare = any(w in q for w in COMPARE)
    best = max(scores, key=scores.get)
    topic = best if scores[best] > 0 else None

    # Ziqio's own question model reads the subject; the key words above are the fallback.
    label, sure = understand.subject(question)
    topic = understand.choose(question, topic, MODEL_TOPICS)
    asks_why = asks_why or (sure and label == "why")
    # A follow-up is read against what was just said: the same songs, and the same subject.
    last = context or {}
    leans = thread.follows_on(question) or thread.bare_why(question)
    if not songs and last.get("songs") and leans:
        songs = [s for s in analysis["songs"] if s["title"] in last["songs"]]
        titles = [s["title"] for s in songs]
    if topic is None and leans and last.get("intent") in ("money", "listeners", "social", "call"):
        topic = last["intent"]

    def reply(intent: str, text: str) -> dict:
        return {"intent": intent, "songs": titles, "answer": text}

    if sure and label == "greeting" and topic is None and not songs:
        return reply("greeting", "Hi. " + CAN_ANSWER + " Ask about the loaded data, or name a song.")
    if sure and label == "thanks" and topic is None and not songs:
        return reply("thanks", "Any time. Ask me anything else about the loaded data.")
    if len(songs) >= 2 and (asks_compare or topic is None):
        return reply("compare", compare_section(analysis, songs))
    if topic == "promo":
        said = "\n\n".join(why_section(analysis, s) for s in songs) if songs else call_section(analysis)
        return reply("promo", "Promotion and growth suggestions are written for a song loaded from its link, from that "
                     "song's real numbers. Paste a song link to get them. For this data, what the numbers say:\n" + said)
    if songs:
        if asks_why and topic in (None, "call"):
            return reply("why", "\n\n".join(why_section(analysis, s) for s in songs))
        if topic == "money":
            return reply("money", money_section(analysis, songs))
        if topic == "listeners":
            return reply("listeners", listeners_section(analysis, songs))
        if topic == "social":
            return reply("social", social_section(analysis, songs))
        if topic == "call":
            return reply("call", "\n\n".join(why_section(analysis, s) for s in songs))
        return reply("song", "\n\n".join(song_section(analysis, s) for s in songs))

    if topic == "help":
        return reply("help", "I'm Ziqio. I analyze the song data you load into me. " + CAN_ANSWER
                     + " I only answer from the loaded data; I can't look anything up or answer general questions.")
    if topic == "model" or (asks_why and topic is None):
        return reply("model", model_section(analysis))
    if topic == "money":
        return reply("money", money_section(analysis))
    if topic == "listeners":
        return reply("listeners", listeners_section(analysis))
    if topic == "social":
        return reply("social", social_section(analysis))
    if topic == "call":
        return reply("call", call_section(analysis))
    if topic == "data":
        return reply("data", data_section(analysis))
    if topic == "summary":
        return reply("summary", "\n\n".join(opening_read(analysis)))

    return reply("unknown", "I can't answer that. I only answer questions about the data that is loaded. "
                 + CAN_ANSWER + " You can also name a song to get everything I have on it.")
