import pytest

from ziqio_ml.model import TakeoffModel
from ziqio_backend import language
from ziqio_backend.analyze import analyze
from ziqio_backend.ingest import read_dataset
from ziqio_backend.samples import SAMPLES, sample_rows

ANALYSIS = analyze(read_dataset(sample_rows("catalog")), TakeoffModel.load(),
                   name=SAMPLES["catalog"]["name"], is_sample=True)


@pytest.mark.parametrize("question, intent", [
    ("Which songs make money?", "money"),
    ("which songs aren't earning anything", "money"),
    ("How many people listen every day?", "listeners"),
    ("what are my daily streams", "listeners"),
    ("How is the social engagement?", "social"),
    ("how many tiktok posts are there", "social"),
    ("Which song will take off?", "call"),
    ("is anything going to blow up or will it all stagnate", "call"),
    ("how accurate is the model", "model"),
    ("what data do you have loaded", "data"),
    ("give me a summary", "summary"),
    ("what can you do", "help"),
    ("what's the weather in Lagos", "unknown"),
    ("write me a marketing campaign", "promo"),
])
def test_questions_are_routed_by_what_they_ask_about(question, intent):
    assert language.answer(question, ANALYSIS)["intent"] == intent


@pytest.mark.parametrize("question, titles, intent", [
    ("tell me about Glass Harbor", ["Glass Harbor"], "song"),
    ("why will glass harbor take off", ["Glass Harbor"], "why"),
    ("how much money does ninth floor make", ["Ninth Floor"], "money"),
    ("is amber static going to take off", ["Amber Static"], "call"),
    ("compare Glass Harbor vs Low Tide Radio", ["Glass Harbor", "Low Tide Radio"], "compare"),
    ("what about glas harbour", ["Glass Harbor"], "song"),  # misspelled
    ("how are the lanterns posts doing", ["Paper Lanterns Out"], "social"),
])
def test_songs_named_in_a_question_are_found(question, titles, intent):
    reply = language.answer(question, ANALYSIS)
    assert reply["songs"] == titles
    assert reply["intent"] == intent
    for title in titles:
        assert title in reply["answer"]


def test_the_money_answer_names_earners_and_says_it_is_revenue_only():
    text = language.answer("which songs make money", ANALYSIS)["answer"]
    assert "Making money:" in text and "Low Tide Radio" in text
    assert "revenue only" in text


def test_every_call_answer_says_the_model_was_trained_on_simulated_songs():
    for question in ("which song will take off", "why will glass harbor take off", "how accurate are you"):
        assert "simulated" in language.answer(question, ANALYSIS)["answer"]


def test_the_opening_read_covers_money_listeners_social_and_the_call():
    read = language.opening_read(ANALYSIS)
    text = "\n".join(read)
    assert "sample data" in read[0] and "simulated" in read[0]
    for marker in ("Making money", "Average daily listeners", "Social posts", "Set to take off", "Set to stagnate"):
        assert marker in text


def test_an_unknown_question_says_so_and_what_can_be_asked():
    reply = language.answer("who won the game last night", ANALYSIS)
    assert reply["answer"].startswith("I can't answer that.")
    assert "which songs make money" in reply["answer"]


def test_data_without_revenue_or_social_columns_is_said_plainly():
    rows = [{"song": "Solo", "date": f"2026-03-{i + 1:02d}", "streams": 100 + i} for i in range(20)]
    bare = analyze(read_dataset(rows), TakeoffModel.load())
    assert "no revenue column" in language.answer("which songs make money", bare)["answer"]
    assert "no social columns" in language.answer("how is the engagement", bare)["answer"]
    assert "streams a day" in language.answer("how many people listen daily", bare)["answer"]
