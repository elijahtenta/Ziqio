import math

import numpy as np
import pytest

from ziqio_ml.features import FEATURES, MIN_DAYS, compute_features, feature_vector


def test_week_over_week_growth_is_the_log_of_the_ratio():
    streams = [100.0] * 7 + [200.0] * 7
    f = compute_features(streams)
    assert f["growth_7"] == pytest.approx(math.log(201 / 101))
    assert f["level"] == pytest.approx(math.log10(201))


def test_too_little_history_is_refused():
    with pytest.raises(ValueError):
        compute_features([10.0] * (MIN_DAYS - 1))


def test_features_needing_a_missing_column_are_nan_and_the_rest_are_not():
    f = compute_features([50.0] * 30)
    for name in ("streams_per_listener", "spl_change", "listener_growth_7", "posts_7", "post_growth",
                 "eng_per_post", "eng_per_post_change", "eng_per_listener"):
        assert math.isnan(f[name]), name
    for name in ("level", "growth_7", "growth_14", "accel", "slope_14", "volatility", "peak_ratio", "days_since_peak"):
        assert math.isfinite(f[name]), name


def test_longer_comparisons_need_longer_history():
    f = compute_features([50.0] * 14)
    assert math.isnan(f["growth_14"]) and math.isnan(f["accel"])
    assert math.isfinite(compute_features([50.0] * 21)["accel"])


def test_a_song_at_its_peak_today():
    streams = np.arange(1, 31, dtype=float) * 10
    f = compute_features(streams)
    assert f["peak_ratio"] == pytest.approx(1.0)
    assert f["days_since_peak"] == 0.0
    assert f["slope_14"] > 0


def test_repeat_listening_and_engagement_per_post():
    days = 14
    f = compute_features(streams=[300.0] * days, listeners=[200.0] * days, posts=[2.0] * days, engagement=[100.0] * days)
    assert f["streams_per_listener"] == pytest.approx(1.5)
    assert f["spl_change"] == pytest.approx(0.0)
    assert f["posts_7"] == pytest.approx(math.log1p(14))
    assert f["eng_per_post"] == pytest.approx(math.log1p(50))  # 700 reactions over 14 posts
    assert f["eng_per_listener"] == pytest.approx(math.log1p(1000 * 700 / 1400))


def test_the_vector_follows_the_feature_order():
    f = compute_features([40.0] * 28)
    assert feature_vector(f).shape == (len(FEATURES),)
    assert len(FEATURES) == 16
