from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FEATURES = "total_events num_views num_addtocart num_transactions num_unique_items num_sessions avg_events_per_session avg_session_duration_sec view_to_cart_rate cart_to_purchase_rate active_days recency_days".split()
HORIZONS = dict(purchase_intent=7, conversion=7, churn=30)
DATES = pd.date_range("2015-06-02", periods=12, freq="7D")


def partitions(task):
    groups = ([0, 1], [6], [11]) if task == "churn" else (range(7), [7, 8], [9, 10, 11])
    parts = [DATES[list(i)] for i in groups]
    for left, right in zip(parts, parts[1:]):
        if left.max() + pd.Timedelta(days=HORIZONS[task]) > right.min():
            raise ValueError("Overlapping label windows")
    return parts


def load():
    types = {k: "float32" for k in FEATURES}
    types.update({"label_" + t: "int8" for t in HORIZONS})
    types["visitorid"] = "int32"
    df = pd.read_csv(ROOT / "ml_data/temporal_training_data.csv.gz",
                     dtype=types, parse_dates=["cutoff_date"])
    if not pd.DatetimeIndex(df.cutoff_date.unique()).sort_values().equals(DATES):
        raise ValueError("Unexpected snapshot dates")
    if df.duplicated(["visitorid", "cutoff_date"]).any() or df.isna().any().any():
        raise ValueError("Duplicate keys or missing values")
    return df
