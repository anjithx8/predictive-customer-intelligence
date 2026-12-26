"""Load only trusted, locally produced joblib files."""
import joblib
from pathlib import Path
import pandas as pd
import numpy as np
from .data import ROOT, FEATURES, HORIZONS


class CustomerPredictor:
    def __init__(self, run=ROOT / "artifacts/phase1/run01"):
        self.models = {}
        for task in HORIZONS:
            b = joblib.load(Path(run) / "selected_models" / (task + ".joblib"))
            if b["task"] != task or b["feature_columns"] != FEATURES:
                raise ValueError("Model schema mismatch")
            self.models[task] = b

    def predict(self, features):
        return self.predict_batch([features])[0]

    def predict_batch(self, records):
        x = pd.DataFrame(records)
        if x.empty and len(x) == 0:
            return []
        if x.columns.has_duplicates or set(x.columns) != set(FEATURES):
            raise ValueError("Expected exactly the 12 temporal features")
        x = x[FEATURES].astype("float32")
        counts = x[FEATURES[:6] + ["active_days"]]
        if (not np.isfinite(x.values).all() or (x.values < 0).any()
                or (counts % 1 != 0).any().any()
                or (x.total_events != x.num_views + x.num_addtocart + x.num_transactions).any()
                or (x[["num_sessions", "num_unique_items", "active_days"]] < 1).any().any()
                or counts.gt(x.total_events, axis=0).any().any()
                or (x.recency_days > 30).any()):
            raise ValueError("Invalid or inactive visitor")
        result = [{} for _ in range(len(x))]
        for task, b in self.models.items():
            threshold = b["threshold"]
            scores = b["model"].predict_proba(x)[:, 1]
            for item, score in zip(result, scores):
                item[task] = dict(score=float(score), threshold=threshold,
                                  prediction=int(float(score) >= threshold))
        return result
