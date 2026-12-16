"""Reading what a question is about with Ziqio's own trained model.

The model (`ziqio_ml.questions`) names the subject of a question and how sure it is. When it is
sure, its reading is used; when it is not, or its artifact has not been built, the older
key-word rules decide, so the app never depends on the model being there.
"""
from __future__ import annotations

from ziqio_ml.questions import QuestionModel

SURE = 0.5  # below this the model's reading is not trusted over the key-word rules

_loaded: dict = {}


def model() -> QuestionModel | None:
    if "model" not in _loaded:
        _loaded["model"] = QuestionModel.load()
    return _loaded["model"]


def subject(question: str) -> tuple[str | None, bool]:
    """The subject the model reads, and whether it is sure enough to act on."""
    reader = model()
    if reader is None or not question.strip():
        return None, False
    label, probability = reader.read(question)
    return label, probability >= SURE


def choose(question: str, rule_topic: str | None, topics: dict[str, str | None]) -> str | None:
    """The topic to answer about: the model's when it is sure and the topic exists here, else the rules'.

    `topics` maps the model's subjects to the topics this part of the app can answer.
    """
    label, sure = subject(question)
    if sure and label in topics and topics[label] is not None:
        return topics[label]
    if sure and label == "other" and rule_topic is None:
        return None
    return rule_topic


def info() -> dict | None:
    """What the model is and how it scored, for the app to show."""
    reader = model()
    if reader is None:
        return None
    m = reader.metrics
    return {
        "what": m["what"],
        "subjects": m["subjects"],
        "phrasings_train": m["phrasings_train"],
        "phrasings_test": m["phrasings_test"],
        "accuracy_held_out": m["accuracy_held_out_mean_of_5_splits"],
        "key_word_rules": m["key_word_rules_on_the_same_questions"],
        "note": m["note"],
    }
