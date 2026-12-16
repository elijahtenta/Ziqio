"""Trains the take-off model on simulated songs and saves it with its test results.

Run:  python -m ziqio_ml.train
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, brier_score_loss, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from .features import FEATURES, compute_features, feature_vector
from .model import ARTIFACTS, METRICS_PATH, MODEL_PATH
from .simulate import HORIZON, TAKEOFF_MULTIPLE, simulate_song

N_SONGS = 24000
SEED = 20261215


def build_dataset(n: int = N_SONGS, seed: int = SEED):
    """Features and labels for n simulated songs. A share of them have their listener or
    social columns blanked, so the model also learns to call songs that come without them."""
    rng = np.random.default_rng(seed)
    X = np.empty((n, len(FEATURES)))
    y = np.empty(n, dtype=int)
    regimes = []
    for i in range(n):
        song = simulate_song(rng)
        seen = song.observed()
        drop = rng.random()
        listeners = None if drop < 0.08 else seen["listeners"]
        social = 0.08 <= drop < 0.18
        posts = None if social else seen["posts"]
        engagement = None if social else seen["likes"] + seen["comments"] + seen["shares"]
        X[i] = feature_vector(compute_features(seen["streams"], listeners, posts, engagement))
        y[i] = int(song.took_off)
        regimes.append(song.regime)
    return X, y, np.array(regimes)


def train(n: int = N_SONGS, seed: int = SEED) -> dict:
    X, y, regimes = build_dataset(n, seed)
    X_train, X_test, y_train, y_test, _, regimes_test = train_test_split(
        X, y, regimes, test_size=0.25, random_state=seed, stratify=y)

    base = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.06, max_leaf_nodes=24,
                                          l2_regularization=1.0, random_state=seed)
    estimator = CalibratedClassifierCV(base, method="isotonic", cv=4)
    estimator.fit(X_train, y_train)

    p = estimator.predict_proba(X_test)[:, 1]
    called = (p >= 0.5).astype(int)
    # A plain rule to beat: call a take-off when streams grew 10% or more week over week.
    rule = (X_test[:, FEATURES.index("growth_7")] >= np.log(1.10)).astype(int)
    metrics = {
        "trained_on": "simulated songs (no real outcomes yet)",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "label": f"next {HORIZON} days average at least {TAKEOFF_MULTIPLE}x the last 7 days of streams",
        "songs_train": int(len(y_train)),
        "songs_test": int(len(y_test)),
        "take_off_share_test": round(float(y_test.mean()), 4),
        "accuracy": round(float(accuracy_score(y_test, called)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, p)), 4),
        "precision_take_off": round(float(precision_score(y_test, called)), 4),
        "recall_take_off": round(float(recall_score(y_test, called)), 4),
        "brier": round(float(brier_score_loss(y_test, p)), 4),
        "always_stagnate_accuracy": round(float(1 - y_test.mean()), 4),
        "growth_rule_accuracy": round(float(accuracy_score(y_test, rule)), 4),
        "growth_rule_precision": round(float(precision_score(y_test, rule)), 4),
        "growth_rule_recall": round(float(recall_score(y_test, rule)), 4),
        "accuracy_by_shape": {
            str(r): round(float(accuracy_score(y_test[regimes_test == r], called[regimes_test == r])), 4)
            for r in sorted(set(regimes_test))
        },
        "sklearn": sklearn.__version__,
    }

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "estimator": estimator,
        "features": FEATURES,
        "medians": np.nanmedian(X_train, axis=0).tolist(),
        "metrics": metrics,
    }, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
