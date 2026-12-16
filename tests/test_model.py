import json

import numpy as np

from ziqio_ml.features import FEATURES, compute_features
from ziqio_ml.model import METRICS_PATH, TakeoffModel
from ziqio_ml.simulate import HORIZON, simulate_song, took_off

MODEL = TakeoffModel.load()


def test_the_label_compares_the_next_28_days_with_the_last_7():
    flat = np.full(60 + HORIZON, 100.0)
    assert not took_off(flat, 60)
    doubled = flat.copy()
    doubled[60:] = 200.0
    assert took_off(doubled, 60)
    just_under = flat.copy()
    just_under[60:] = 149.0
    assert not took_off(just_under, 60)


def test_the_simulator_is_repeatable_and_well_formed():
    a = simulate_song(np.random.default_rng(7))
    b = simulate_song(np.random.default_rng(7))
    assert np.array_equal(a.streams, b.streams) and a.regime == b.regime
    assert len(a.streams) == a.cutoff + HORIZON
    for series in (a.listeners, a.streams, a.revenue, a.posts, a.likes, a.comments, a.shares):
        assert (series >= 0).all()
    assert np.array_equal(a.engagement, a.likes + a.comments + a.shares)
    assert len(a.observed()["streams"]) == a.cutoff


def test_a_call_has_a_probability_a_label_and_every_feature_ranked():
    song = simulate_song(np.random.default_rng(1), regime="flat", days_observed=40)
    seen = song.observed()
    call = MODEL.call(compute_features(seen["streams"], seen["listeners"], seen["posts"],
                                       seen["likes"] + seen["comments"] + seen["shares"]))
    assert 0.01 <= call.probability <= 0.99
    assert call.label in ("take_off", "stagnate")
    assert call.confidence in ("clear", "lean")
    assert sorted(name for name, _ in call.pushes) == sorted(FEATURES)
    sizes = [abs(push) for _, push in call.pushes]
    assert sizes == sorted(sizes, reverse=True)


def test_a_climbing_song_scores_above_a_fading_one():
    days = np.arange(42, dtype=float)
    climbing = 500 * np.exp(0.06 * days)
    fading = 5000 * np.exp(-0.03 * days)
    up = MODEL.call(compute_features(climbing, climbing / 1.9)).probability
    down = MODEL.call(compute_features(fading, fading / 1.2)).probability
    assert up > down
    assert down < 0.2


def test_a_call_works_without_listener_or_social_columns():
    song = simulate_song(np.random.default_rng(3), regime="steady", days_observed=30)
    call = MODEL.call(compute_features(song.observed()["streams"]))
    assert 0.01 <= call.probability <= 0.99


def test_the_saved_results_beat_always_saying_stagnate():
    metrics = json.loads(METRICS_PATH.read_text())
    assert metrics["trained_on"].startswith("simulated")
    assert metrics["accuracy"] > metrics["always_stagnate_accuracy"]
    assert metrics["roc_auc"] > 0.85
