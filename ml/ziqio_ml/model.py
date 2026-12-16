"""The take-off call: loads the trained model and turns a song's features into a probability
and the handful of features that pushed the call most."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np

from .features import FEATURES, feature_vector

ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"
MODEL_PATH = ARTIFACTS / "takeoff_model.joblib"
METRICS_PATH = ARTIFACTS / "metrics.json"

TAKE_OFF_AT = 0.5  # a probability at or above this is called a take-off
SURE_BAND = 0.15  # within this distance of 0.5 the call is marked as a lean


@dataclass
class Call:
    probability: float  # chance of taking off over the next 28 days, as the model sees it
    label: str  # "take_off" or "stagnate"
    confidence: str  # "lean" when the probability is close to even, otherwise "clear"
    pushes: list[tuple[str, float]]  # (feature, push on the model's score), strongest first


class TakeoffModel:
    def __init__(self, bundle: dict):
        self.estimator = bundle["estimator"]
        self.medians = np.asarray(bundle["medians"], dtype=float)
        self.features = list(bundle["features"])
        self.metrics = bundle.get("metrics", {})
        if self.features != FEATURES:
            raise ValueError("the saved model was trained on a different feature list; retrain it")

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> "TakeoffModel":
        return cls(joblib.load(path))

    def probability(self, x: np.ndarray) -> float:
        p = float(self.estimator.predict_proba(x.reshape(1, -1))[0, 1])
        # The calibration can land on exactly 0 or 1; nothing here justifies that much certainty.
        return min(max(p, 0.01), 0.99)

    def _score(self, X: np.ndarray) -> np.ndarray:
        """The log-odds before calibration, averaged over the fitted models. Unlike the
        calibrated probability it never flattens out, so it shows what each feature is doing
        even when the call is near certain."""
        fitted = self.estimator.calibrated_classifiers_
        return np.mean([c.estimator.decision_function(X) for c in fitted], axis=0)

    def call(self, features: dict[str, float]) -> Call:
        x = feature_vector(features)
        p = self.probability(x)
        # How much each feature pushes the call: the change in score when that feature alone
        # is swapped for a typical song's value.
        variants = np.tile(x, (len(FEATURES) + 1, 1))
        for i in range(len(FEATURES)):
            variants[i, i] = self.medians[i]
        scores = self._score(variants)
        pushes = [(name, float(scores[-1] - scores[i])) for i, name in enumerate(FEATURES)]
        pushes.sort(key=lambda item: abs(item[1]), reverse=True)
        label = "take_off" if p >= TAKE_OFF_AT else "stagnate"
        confidence = "lean" if abs(p - 0.5) < SURE_BAND else "clear"
        return Call(p, label, confidence, pushes)


def load_metrics(path: Path = METRICS_PATH) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}
