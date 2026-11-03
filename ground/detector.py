"""Fizik kontrolü + ML modelini birleştirip durum üretir."""
from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd

from common import config
from ground import physics_check
from ground.features import FEATURES


class Detector:
    def __init__(self, model_path: str | None = None) -> None:
        path = Path(model_path or config.load()["ground"]["model_path"])
        self.model = joblib.load(path) if path.exists() else None

    def ml_score(self, feat: dict) -> float | None:
        if self.model is None:
            return None
        X = pd.DataFrame([[feat.get(f, 0.0) for f in FEATURES]], columns=FEATURES)
        return float(self.model.predict_proba(X)[0, 1])

    def evaluate(self, feat: dict) -> dict:
        phys = physics_check.check(feat)
        score = self.ml_score(feat)
        state = phys.state
        if score is not None and score > 0.8 and state == "NORMAL":
            state = "SUSPECT"  # TODO(İP5): birleştirme kuralını gerekçelendir
        return {"state": state, "physics": phys.reasons, "ml_score": score}
