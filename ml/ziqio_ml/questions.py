"""Understanding what a question is about.

A small text classifier, trained on questions written the way artists, labels and publishers
ask them. It reads a question and says which of Ziqio's subjects it is about, or that it is
about none of them. It is Ziqio's own model, trained on this computer from the examples in
this file; it is not a general language model and it cannot hold a conversation by itself.

The score that matters is measured on phrasings the model never saw in training
(`python -m ziqio_ml.questions` trains it, writes the artifact and prints that score).
"""
from __future__ import annotations

import json
import random
import re
import warnings
from pathlib import Path

import joblib
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline, make_pipeline

ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"
MODEL_PATH = ARTIFACTS / "questions_model.joblib"
METRICS_PATH = ARTIFACTS / "questions_metrics.json"
SEED = 11
HELD_OUT = 0.25  # share of each subject's phrasings kept back for the test

# Every phrasing is one a person might type. None is a template filled in by a program, so the
# held-out test is made of wordings the model has not seen.
EXAMPLES: dict[str, list[str]] = {
    "money": [
        "how much money has it made", "what has this song earned so far", "how much did I get paid for this track",
        "what are the royalties on it", "is this song making money", "which songs make money", "show me the revenue",
        "how much is spotify paying me for it", "what's my income from this record", "total earnings please",
        "did this track pay anything last month", "what did it bring in", "how much cash is this single generating",
        "is it profitable", "what's the payout looking like", "which of my songs are losing money",
        "how many dollars has it made", "what did I earn on apple music", "give me the money breakdown by platform",
        "royalty breakdown", "what is it worth so far", "how much revenue per platform", "are we in the green on this one",
        "what's the estimate of what it made", "earnings for this release", "what are my payouts",
    ],
    "streams": [
        "how many streams does it have", "how many plays on each platform", "what are the numbers on youtube",
        "stream count per platform", "how many views does the video have", "how many times has it been played",
        "show me the streams", "what are the stats", "total plays so far", "how is it doing on spotify",
        "how many streams on apple music", "give me the play counts", "what's the view count",
        "how many spins has it got", "plays across all platforms", "what do the numbers look like",
        "how many listens in total", "is anybody playing it on soundcloud", "counts for every store",
        "where is it getting the most plays", "which platform has the most streams", "how big is it on youtube music",
        "what's it at right now", "streams breakdown", "how many people played this",
    ],
    "daily": [
        "how many people listen every day", "plays per day", "how many streams a day is it getting",
        "what did it do yesterday", "how many listeners today", "daily numbers", "show me day by day",
        "how is it moving this week", "is it getting more plays each day", "what's the daily average",
        "how many new plays since yesterday", "listeners per day", "how did it do this week compared to last",
        "what's the day to day trend", "how many a day", "are daily plays going up or down",
        "give me the last seven days", "what's today looking like", "weekly numbers", "how fast is it growing per day",
        "day by day plays please", "how many listeners does it get daily", "did plays drop this week",
    ],
    "social": [
        "how is the social engagement", "how many tiktok posts use it", "how many people are posting about it",
        "what's the engagement on the posts", "are creators using the sound", "how many reels has it got",
        "likes and comments on the posts", "is there buzz on social media", "how many videos were made with it",
        "what's the engagement per post", "is anyone talking about it online", "how many shares is it getting",
        "social numbers for this song", "is it getting ugc", "how are the instagram numbers",
        "posts per week", "how much engagement does each post get", "are people commenting on it",
        "is the song being used by creators", "how many posts this week", "what's the social activity like",
    ],
    "call": [
        "will it take off", "is this song going to blow up", "is it going to stagnate", "what's the forecast",
        "does it have momentum", "is it a hit", "what's the outlook for this track", "which song will take off",
        "is it about to break out", "will this one pop off", "has it peaked", "is it dying", "is it going anywhere",
        "what are its chances", "do you think it'll go viral", "is it trending up", "is the song plateauing",
        "predict how it does next month", "is it going to flop", "should I expect it to grow",
        "what happens next with this song", "does it have potential", "take off or stagnate", "is it heating up",
        "is this record done", "when will there be a take off call",
    ],
    "growth": [
        "how can it earn more", "how do I make more money from this song", "what can I do to increase revenue",
        "growth opportunities", "where am I leaving money on the table", "how do I monetize it better",
        "ways to boost the income from it", "how can this track generate more", "what would raise my royalties",
        "how to maximize earnings", "any way to get more out of this release", "what else could it be earning",
        "how do I grow the revenue", "is there more money to be made here", "revenue ideas for this song",
        "what should I do to earn more from it", "how can I squeeze more income out of it",
        "where could extra income come from", "opportunities to make more on it", "help me increase what it pays",
        "how do I get this song paying better",
    ],
    "promotion": [
        "how do I promote it", "how can I get more listeners", "how do I reach more people with this song",
        "marketing ideas for it", "should I make a video for it", "how do I get it on playlists",
        "how can it connect with people more", "what's the best way to push this track", "how do I get it out there",
        "ideas to grow the audience", "should I run a campaign", "how do I get more fans from this single",
        "what should I post about it", "how to make it go viral", "promotion plan for this song",
        "how can I maximize its reach", "how do I pitch it", "what content should I make for it",
        "would a music video help", "how do I get people to care about it", "how to spread the word on this record",
        "get me more ears on it", "what's a good rollout for it",
    ],
    "match": [
        "that's the wrong song", "this isn't my video", "you matched the wrong track on youtube",
        "that apple music result is not mine", "how do I fix the match", "the youtube one is a different song",
        "wrong artist on deezer", "that's not my song", "how do I correct the link", "you found the wrong version",
        "the match is off", "this is someone else's track", "how do I give you the right video",
        "it picked a cover not my original", "can I change which song it matched", "the soundcloud one is wrong",
        "that isn't the right release", "fix the youtube match", "how do I tell you the correct page",
        "wrong song came up for apple",
    ],
    "source": [
        "where do these numbers come from", "is this real data", "is this sample data", "are these numbers live",
        "how do you know that", "are you using data from the internet", "when was this last updated",
        "can I trust these numbers", "how accurate is this", "is this up to date", "where did you get that",
        "what's your source", "is this made up", "how fresh is the data", "did you actually check youtube",
        "are these the real stats", "when did you last check", "is that from the platform itself",
        "how do I know this is right", "which of these are estimates", "what is real and what is estimated",
    ],
    "missing": [
        "why can't you show spotify streams", "why is apple music empty", "why no tiktok numbers",
        "what's missing", "why don't you have the spotify plays", "what can't you see", "why is there no money figure",
        "why is that not available", "how come there are no instagram counts", "why can't you get amazon",
        "what numbers are unavailable", "why is spotify blank", "why don't I see my real earnings",
        "why isn't there a stream count for deezer", "what do you not have access to", "why no listeners for spotify",
        "what would I need to give you to fill that in", "how do I get the spotify row filled",
        "why does it say not published", "what are you unable to read",
    ],
    "model": [
        "how does the take off call work", "how do you decide", "what is the model trained on",
        "how sure are you", "how accurate is the prediction", "what is this call based on", "is it an ai",
        "how were you trained", "what's behind the forecast", "how confident is the model",
        "why should I believe the call", "what data did you learn from", "is the prediction reliable",
        "how does your algorithm work", "explain how you predict", "was it trained on real songs",
        "what does the percentage mean", "how do you work out the chance", "how good is your model",
        "tell me about the model",
    ],
    "data": [
        "what data do you have", "what is loaded", "which songs do you have", "how many songs are loaded",
        "what date range is this", "what columns did you read", "what did I give you", "what's in this dataset",
        "what are you looking at right now", "list the songs", "what file is loaded", "which song is open",
        "what period does this cover", "what do you have on file", "show me what was imported",
        "did my export load", "what did you ignore in my file", "what songs are in here",
        "how many days of data do you have", "what am I looking at",
    ],
    "summary": [
        "give me a summary", "overview please", "tell me about this song", "what's the big picture",
        "how is my catalog doing", "full read", "recap everything", "how am I doing overall",
        "sum it up for me", "give me the rundown", "what's the story with this track", "break it all down",
        "everything you have on it", "how's it going", "quick overview", "what should I know about this song",
        "the whole picture please", "catch me up on this release", "what do you see", "give me the highlights",
        "tell me everything",
    ],
    "help": [
        "what can you do", "help", "who are you", "what are you", "how do I use this", "what is ziqio",
        "what should I ask you", "how does this work", "what do you do", "what are you for",
        "what kind of questions can I ask", "how do I get started", "what can I ask", "show me what you can do",
        "what are your features", "can you help me", "what is this app", "how do I load a song",
        "how do I add my song", "what do I do first",
    ],
    "why": [
        "why", "why is that", "how come", "explain that", "why do you say that", "what makes you say so",
        "what's the reason", "why though", "how so", "explain", "why not", "what makes you think that",
        "based on what", "can you explain why", "and why is that", "what's behind that", "why would that be",
        "talk me through why", "give me the reasons", "how did you get there",
    ],
    "greeting": [
        "hi", "hello", "hey", "hey ziqio", "good morning", "yo", "what's up", "hello there", "hi ziqio",
        "good evening", "hey there", "sup", "howdy", "good afternoon", "hiya", "hello ziqio", "morning",
        "hey hey", "what's good", "greetings",
    ],
    "thanks": [
        "thanks", "thank you", "appreciate it", "that helps", "great thanks", "perfect thank you", "cheers",
        "got it thanks", "awesome", "nice one", "cool thanks", "ok thank you", "thanks a lot", "much appreciated",
        "that's helpful", "good to know", "ok got it", "alright thanks", "sweet", "thanks ziqio",
    ],
    "other": [
        "what's the weather today", "write me a verse", "who won the grammy last year", "what's the capital of france",
        "tell me a joke", "can you book studio time", "write a press release", "what time is it",
        "who is the best rapper alive", "translate this to spanish", "what should I eat for dinner",
        "make me a beat", "how do I fix my car", "write lyrics about heartbreak", "what's bitcoin at",
        "recommend a movie", "what's 15 times 12", "who is the president", "design my album cover",
        "master my song", "set a reminder for tomorrow", "what's a good microphone to buy",
        "explain quantum physics", "plan my tour dates", "what's in the news",
    ],
}

# A second batch, written after the first test showed which subjects were confused with each other.
MORE: dict[str, list[str]] = {
    "money": [
        "how much has this record made me", "what did I make off this song", "show me what it's earned",
        "is the song paying", "what's the money situation", "how much have I been paid in total",
        "what are the earnings on spotify", "did I make anything from youtube", "what's my cut looking like",
        "how much did the single bring in", "any income from this one yet", "what has it paid out",
        "how much is it worth in dollars", "is this one earning", "money made so far",
    ],
    "streams": [
        "what's the stream count", "how many plays has it got", "plays on apple music", "views on youtube",
        "how many streams total", "what are the play numbers", "how's it doing on each store",
        "which store is it biggest on", "how many listens on soundcloud", "numbers per platform please",
        "what are my streaming stats", "is it getting plays", "how many times was it streamed",
        "show the counts for each platform", "what's the total across platforms",
    ],
    "daily": [
        "how many plays did it get today", "streams per day", "what's the daily play count",
        "how many people a day", "day by day numbers", "plays this week versus last week",
        "is it up from yesterday", "how many listeners a day", "what does a normal day look like",
        "average plays per day", "how did yesterday go", "what's the trend over the last week",
        "is each day better than the last", "how's this week going", "daily listeners please",
    ],
    "social": [
        "how many tiktoks", "is it on tiktok", "how many creators posted it", "what's the tiktok count",
        "engagement on social", "how are the posts doing", "any reels using the song",
        "how many likes do the posts get", "is the sound being used", "how many posts so far",
        "what's happening on social", "comments and shares on the posts", "is social picking it up",
        "how's the buzz", "are fans posting it",
    ],
    "call": [
        "is it going to take off", "will this song blow up", "is this track going to stagnate",
        "what's going to happen to it", "is it on the way up", "does it look like a breakout",
        "is the momentum real", "will it keep growing", "is this going to be big", "is it fading",
        "should I expect a take off", "what's your call on it", "is it gaining steam", "will it stall",
        "is this the one",
    ],
    "growth": [
        "how do I earn more from it", "how can I make this song pay more", "ways to raise the revenue",
        "how to get more money out of this track", "what would increase my earnings", "more income ideas",
        "how do I boost what it earns", "where can it make more", "how can I grow its income",
        "what are the growth opportunities", "how could this release earn more", "tips to increase royalties",
        "what would make it more profitable", "how do I turn plays into more money", "bigger payouts how",
    ],
    "promotion": [
        "how should I promote this song", "how do I market it", "how do I get more plays",
        "what's the best promo for it", "how do I get it heard", "should I shoot a video",
        "how to reach new fans", "how can I push it on tiktok", "what's my promotion strategy",
        "help me promote this track", "how do I get more people listening", "how do I build hype for it",
        "what would make it connect", "how do I get it in front of people", "should I advertise it",
    ],
    "match": [
        "that's not the right song", "wrong video", "that youtube video isn't mine", "you got the wrong track",
        "this is the wrong match", "that's a different artist", "not my song on apple music",
        "the deezer match is wrong", "fix the match please", "can I correct that", "that's the wrong version of it",
        "wrong release", "you matched someone else's song", "how do I swap the video", "it's the wrong one",
    ],
    "source": [
        "where is this from", "is that a real number", "are those real", "is this live data",
        "how current is this", "who told you that", "where do you get your numbers", "is this from youtube directly",
        "is any of this made up", "which numbers are estimates", "how do you get this data",
        "is this actual data or a sample", "when were these read", "is that number accurate",
        "can I rely on this",
    ],
    "missing": [
        "why is spotify missing", "why can't I see apple music streams", "why isn't tiktok here",
        "why are some rows empty", "why does spotify say not published", "what can't you get",
        "why no numbers for amazon", "why don't you show my earnings", "how do I fill in spotify",
        "why is there nothing for tidal", "what's not available", "why can't you read instagram",
        "why is the money blank", "what do you need from me for spotify", "why no stream count there",
    ],
    "model": [
        "how do you make the call", "what's the model", "how is the prediction made", "is this ai",
        "how reliable is the call", "what was it trained on", "how do you know it will take off",
        "how accurate is your model", "how do you calculate the chance", "what goes into the forecast",
        "can I trust the prediction", "what's the percentage based on", "is the model any good",
        "explain the model", "how does the ai work",
    ],
    "data": [
        "what's loaded right now", "which song am I looking at", "what songs are loaded",
        "what did you import", "what's in my file", "how much data is there", "what dates does it cover",
        "which file is this", "what do you have loaded", "is my data in", "show me the dataset",
        "how many rows did you read", "what song is this", "which columns were used", "what's on file",
    ],
    "summary": [
        "summary please", "give me an overview", "what's the overall picture", "sum up this song",
        "how's the song doing overall", "the short version", "rundown please", "what are the main points",
        "tell me how it's doing", "give me the full picture", "overall how is it", "wrap it up for me",
        "what's the headline", "brief me on this track", "how are things looking",
    ],
    "help": [
        "what can I do here", "how do I start", "what do you help with", "what can you tell me",
        "how does ziqio work", "what questions do you answer", "show me the features", "I'm new what do I do",
        "how do I use ziqio", "what is this", "what's this app for", "how do I paste a link",
        "can you explain what you do", "what are my options", "guide me",
    ],
    "why": [
        "why's that", "why so", "how come that is", "what's the why", "explain please", "why did you say that",
        "tell me why", "what's the logic", "what led to that", "so why", "why exactly", "reasons please",
        "break down why", "how do you figure", "and the reason",
    ],
    "greeting": [
        "hey ziqio how are you", "hi there", "hello hello", "good day", "evening", "hey you", "yo ziqio",
        "hi again", "hello again", "what's happening", "hey what's up", "good to see you", "hi hi", "heya", "ayo",
    ],
    "thanks": [
        "thank you so much", "thanks for that", "ok thanks", "great", "nice", "that's great", "perfect",
        "love it", "cool", "good stuff", "that's what I needed", "you're the best", "thanks man", "ok cool",
        "that's all thanks",
    ],
    "other": [
        "what's the stock market doing", "book me a flight", "write my bio", "who sang this in 1995",
        "what's a good name for my album", "how do I get a record deal", "write a hook for me",
        "what's the best daw", "find me a producer", "what's my horoscope", "call my manager",
        "how tall is drake", "what year did hip hop start", "order me food", "fix my mix",
    ],
}
for _label, _more in MORE.items():
    EXAMPLES[_label] = EXAMPLES[_label] + [m for m in _more if m not in EXAMPLES[_label]]

LABELS = list(EXAMPLES)


def clean(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").split())


def split(seed: int = SEED) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Phrasings for training and phrasings kept back, the same share of every subject."""
    rng = random.Random(seed)
    train, test = [], []
    for label, phrasings in EXAMPLES.items():
        order = phrasings[:]
        rng.shuffle(order)
        keep = max(3, round(len(order) * HELD_OUT))
        test += [(p, label) for p in order[:keep]]
        train += [(p, label) for p in order[keep:]]
    return train, test


def lexicon() -> dict[str, list[str]]:
    """The key words the app's answer writers already know for each subject."""
    from ziqio_backend import language, track_language  # imported here: the backend also imports this package

    words: dict[str, list[str]] = {}
    for source in (track_language.TOPICS, language.TOPICS, {"why": language.WHY}):
        for subject, keys in source.items():
            have = words.setdefault(subject, [])
            have += [k for k in keys if k not in have]
    return words


class KeyWords(BaseEstimator, TransformerMixin):
    """How many of each subject's key words a question contains, as evidence beside its wording."""

    def fit(self, questions, y=None):
        self.words_ = lexicon()
        return self

    def transform(self, questions):
        rows = []
        for q in questions:
            text = " " + re.sub(r"[^a-z0-9$ ]+", " ", q.lower()) + " "
            rows.append([min(sum(1 for w in keys if w in text), 3) / 3 for keys in self.words_.values()]
                        + [min(len(q.split()), 12) / 12])
        return np.array(rows)


def build() -> Pipeline:
    features = FeatureUnion([
        ("words", TfidfVectorizer(preprocessor=clean, ngram_range=(1, 2), sublinear_tf=True)),
        ("letters", TfidfVectorizer(preprocessor=clean, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ("keys", KeyWords()),
    ], transformer_weights={"keys": 2.0})
    return make_pipeline(features, LogisticRegression(C=12.0, max_iter=3000))


def rules_alone(question: str) -> str:
    """What key words alone would say, for comparison with the model."""
    text = " " + re.sub(r"[^a-z0-9$ ]+", " ", question.lower()) + " "
    scores = {subject: sum(1 for w in keys if w in text) for subject, keys in lexicon().items()}
    best = max(scores, key=scores.get)
    return {"listeners": "daily", "promo": "promotion"}.get(best, best) if scores[best] > 0 else "other"


def held_out_score(seed: int) -> tuple[float, float]:
    """Accuracy on one held-out split: the model's, and the key-word rules' on the same questions."""
    train, test = split(seed)
    model = build().fit([q for q, _ in train], [y for _, y in train])
    said = model.predict([q for q, _ in test])
    ours = sum(1 for (_, want), got in zip(test, said) if want == got) / len(test)
    theirs = sum(1 for q, want in test if rules_alone(q) == want) / len(test)
    return ours, theirs


def train_and_score(seed: int = SEED) -> tuple[Pipeline, dict]:
    """Fit on the training phrasings, score on the held-out ones, then refit on everything."""
    warnings.filterwarnings("ignore", category=FutureWarning)
    train, test = split(seed)
    model = build().fit([q for q, _ in train], [y for _, y in train])
    said = model.predict([q for q, _ in test])
    right = sum(1 for (_, want), got in zip(test, said) if want == got)
    repeats = [held_out_score(seed + i) for i in range(5)]
    by_label = {}
    for (_, want), got in zip(test, said):
        seen = by_label.setdefault(want, [0, 0])
        seen[1] += 1
        seen[0] += int(want == got)
    metrics = {
        "what": "which of Ziqio's subjects a question is about",
        "subjects": len(LABELS),
        "phrasings_train": len(train),
        "phrasings_test": len(test),
        "accuracy_held_out": round(right / len(test), 4),
        "accuracy_held_out_mean_of_5_splits": round(sum(a for a, _ in repeats) / len(repeats), 4),
        "key_word_rules_on_the_same_questions": round(sum(b for _, b in repeats) / len(repeats), 4),
        "by_subject": {k: f"{a} of {b}" for k, (a, b) in by_label.items()},
        "misses": [{"question": q, "meant": want, "read_as": got} for (q, want), got in zip(test, said) if want != got],
        "note": "Scored on phrasings held out of training. All phrasings were written by hand for this app; "
                "real users will word things in ways this test does not cover.",
    }
    final = build().fit([q for qs in (train, test) for q, _ in qs], [y for qs in (train, test) for _, y in qs])
    return final, metrics


class QuestionModel:
    """The trained reader, or nothing when its artifact has not been built."""

    def __init__(self, pipeline: Pipeline, metrics: dict):
        self.pipeline = pipeline
        self.metrics = metrics

    @classmethod
    def load(cls) -> "QuestionModel | None":
        try:
            return cls(joblib.load(MODEL_PATH), json.loads(METRICS_PATH.read_text()))
        except (OSError, ValueError):
            return None

    def read(self, question: str) -> tuple[str, float]:
        """The subject of the question and how sure the model is, from 0 to 1."""
        probabilities = self.pipeline.predict_proba([question])[0]
        best = int(probabilities.argmax())
        return str(self.pipeline.classes_[best]), float(probabilities[best])


def main() -> None:
    # Train through the importable module, so the saved model does not point at "__main__".
    from ziqio_ml import questions

    model, metrics = questions.train_and_score()
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2) + "\n")
    print(json.dumps({k: v for k, v in metrics.items() if k != "note"}, indent=2))


if __name__ == "__main__":
    main()
