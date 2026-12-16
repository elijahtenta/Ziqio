from datetime import datetime, timezone

import pytest

from ziqio_ml.model import TakeoffModel
from ziqio_backend import track_language, track_view, tracks
from ziqio_backend.tracking import Store

NOW = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)


@pytest.fixture
def analysis(tmp_path, pages):
    store = Store(tmp_path / "t.sqlite3")
    track_id, problems = tracks.add_link(store, "https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8", NOW)
    result = track_view.build(store, track_id, TakeoffModel.load(), NOW, problems)
    store.close()
    return result


@pytest.mark.parametrize("question, intent", [
    ("How many streams on each platform?", "streams"),
    ("how many views does it have on youtube", "streams"),
    ("How much money has it made?", "money"),
    ("what did it earn on spotify", "money"),
    ("How can it earn more?", "growth"),
    ("how do i make more money from this song", "growth"),
    ("How do I promote it?", "promotion"),
    ("should I make a music video", "promotion"),
    ("how many plays per day", "daily"),
    ("will it take off or stagnate", "call"),
    ("is that the right video", "match"),
    ("is this real data or sample data", "source"),
    ("why can't you show apple music", "missing"),
    ("what can you do", "help"),
    ("what's the capital of France", "unknown"),
])
def test_questions_about_a_linked_song_are_routed(analysis, question, intent):
    assert track_language.answer(question, analysis)["intent"] == intent


def test_the_read_opens_by_saying_the_numbers_are_real_and_where_from(analysis):
    read = track_language.opening_read(analysis)
    assert read[0].startswith("These are real numbers for Never Gonna Give You Up by Rick Astley, read from its Spotify link")
    text = "\n".join(read)
    assert "YouTube: 1,847,094,203 views. Live from YouTube, fetched today at 13:00." in text
    assert "Not published by the platform: Spotify, Apple Music, Deezer, Amazon Music, Tidal." in text
    assert "Tracking started today." in text and "Not enough days yet." in text
    assert "sample" not in text.lower() and "simulated" not in text.lower()


def test_money_answers_never_give_one_figure_as_fact(analysis):
    text = track_language.answer("how much money has it made", analysis)["answer"]
    assert "Estimates, not earnings:" in text
    assert "YouTube: $1,292,966 to $3,694,188" in text and "at $0.0007 to $0.0020 each" in text
    assert "No figure for Spotify, Apple Music, SoundCloud, Deezer, Amazon Music, Tidal" in text
    assert "royalty report" in text


def test_a_platform_named_in_a_question_gets_that_platforms_row(analysis):
    text = track_language.answer("what about apple music?", analysis)["answer"]
    assert "Apple Music: Not published." in text and "YouTube:" not in text


def test_growth_and_promotion_answers_cite_their_numbers(analysis):
    growth = track_language.answer("how can it earn more", analysis)["answer"]
    assert growth.startswith("Growth opportunities, as suggestions from this song's numbers:")
    assert "(Based on: " in growth
    promotion = track_language.answer("how do i promote it", analysis)["answer"]
    assert "(Based on: " in promotion and "video" in promotion.lower()


def test_the_match_answer_shows_each_page_so_it_can_be_checked(analysis):
    text = track_language.answer("is that the right song", analysis)["answer"]
    assert "https://www.youtube.com/watch?v=dQw4w9WgXcQ" in text and "Apple Music: Match." in text
    assert "paste the right link" in text
