"""Ziqio's question model and the thread of a conversation."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from ziqio_backend import language, thread, track_language, track_view, tracks, understand
from ziqio_backend.analyze import analyze
from ziqio_backend.app import app
from ziqio_backend.ingest import read_dataset
from ziqio_backend.samples import sample_rows
from ziqio_backend.tracking import Store
from ziqio_ml import questions
from ziqio_ml.model import TakeoffModel

NOW = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)


@pytest.fixture
def song(tmp_path, pages):
    store = Store(tmp_path / "t.sqlite3")
    track_id, problems = tracks.add_link(store, "https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8", NOW)
    result = track_view.build(store, track_id, TakeoffModel.load(), NOW, problems)
    store.close()
    return result


@pytest.fixture(scope="module")
def catalog():
    return analyze(read_dataset(sample_rows("catalog")), TakeoffModel.load(), name="Sample catalog", is_sample=True)


def test_the_held_out_test_shares_no_phrasing_with_training():
    train, test = questions.split()
    assert not {q for q, _ in train} & {q for q, _ in test}
    assert len({label for _, label in test}) == len(questions.LABELS) == 18


def test_the_saved_model_reports_a_held_out_score_that_beats_the_key_word_rules():
    info = understand.info()
    assert info is not None
    assert info["accuracy_held_out"] >= 0.75 > info["key_word_rules"]
    assert info["phrasings_test"] >= 150 and "held out" in info["note"]


@pytest.mark.parametrize("question, subject", [
    ("what has this record earned", "money"), ("is it going to blow up", "call"), ("how do I get it heard", "promotion"),
    ("hello", "greeting"), ("thanks a lot", "thanks"), ("what's the weather", "other"),
])
def test_the_model_reads_plain_questions(question, subject):
    label, sure = understand.subject(question)
    assert (label, sure) == (subject, True)


def test_wordings_the_key_words_miss_are_now_answered(song):
    # None of these contains a key word of the subject it is about.
    assert track_language.answer("what did it bring in", song)["intent"] == "money"
    assert track_language.answer("get me more ears on it", song)["intent"] == "promotion"
    assert track_language.answer("is this the one", song)["intent"] == "call"


def test_a_greeting_and_a_thank_you_get_a_reply_not_a_refusal(song):
    assert track_language.answer("hey", song)["intent"] == "greeting"
    assert track_language.answer("appreciate it", song)["intent"] == "thanks"
    assert track_language.answer("what's the capital of France", song)["intent"] == "unknown"


def test_a_bare_why_is_answered_about_what_was_just_said(song):
    after_call = track_language.answer("why?", song, {"intent": "call", "songs": []})
    assert after_call["intent"] == "call"
    after_streams = track_language.answer("how come", song, {"intent": "streams", "songs": []})
    assert after_streams["intent"] == "missing"
    assert track_language.answer("tell me more", song, {"intent": "money", "songs": []})["intent"] == "summary"


def test_a_follow_up_keeps_the_song_and_the_subject(catalog):
    first = catalog["songs"][0]["title"]
    second = catalog["songs"][1]["title"]
    about_money = language.answer(f"how much money does {first} make", catalog)
    assert about_money["intent"] == "money" and about_money["songs"] == [first]
    same_song = language.answer("and will it take off?", catalog, {"intent": "money", "songs": [first]})
    assert same_song["songs"] == [first] and same_song["intent"] in ("call", "why")
    same_subject = language.answer(f"what about {second}?", catalog, {"intent": "money", "songs": [first]})
    assert same_subject["intent"] == "money" and same_subject["songs"] == [second]


def test_without_context_a_follow_up_is_not_guessed(catalog):
    assert language.answer("and that one?", catalog)["songs"] == []


def test_next_questions_relate_to_the_answer_and_skip_what_was_asked(song, catalog):
    after_streams = thread.next_questions(song, "streams", [])
    assert after_streams[0] == "How much money has it made?" and len(after_streams) <= 3
    assert "How much money has it made?" not in thread.next_questions(song, "streams", ["money"])
    assert thread.next_questions(None, "empty", []) == []
    assert any("take off" in q for q in thread.next_questions(catalog, "money", []))


def test_the_chat_route_takes_the_thread_and_offers_next_questions():
    with TestClient(app) as client:
        loaded = client.post("/api/analyze", json={"sample": "catalog"}).json()
        first = loaded["songs"][0]["title"]
        one = client.post("/api/chat", json={"question": f"how many listeners does {first} have", "analysis_id": loaded["id"]}).json()
        assert one["intent"] == "listeners" and one["next"]
        two = client.post("/api/chat", json={"question": "and the money?", "analysis_id": loaded["id"],
                                             "last_intent": one["intent"], "last_songs": one["songs"], "asked": ["listeners"]}).json()
        assert two["intent"] == "money" and two["songs"] == [first]
        assert client.get("/api/health").json()["question_model"]["accuracy_held_out"] >= 0.75
