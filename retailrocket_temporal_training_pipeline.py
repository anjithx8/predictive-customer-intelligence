"""
Retailrocket temporal customer prediction pipeline.

Builds weekly visitor snapshots from events.csv and trains:
  1. Purchase intent: add-to-cart OR transaction in next 7 days
  2. Conversion: transaction in next 7 days
  3. Churn: no event in next 30 days

Only visitors active in the 30-day observation window are included.
All eligible visitor-snapshots are used; no random visitor sampling.

Run from the project root:
    python train_customer_models.py

Optional:
    python train_customer_models.py --snapshot-days 7
    python train_customer_models.py --skip-random-forest
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import joblib

from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore", category=FutureWarning)

try:
    from xgboost import XGBClassifier
except ImportError as exc:
    raise SystemExit(
        "XGBoost is not installed. Run: python -m pip install xgboost"
    ) from exc


ROOT = Path(__file__).resolve().parent
RAW_FILE = ROOT / "data" / "raw" / "events.csv"
ML_DIR = ROOT / "ml_data"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"

OBSERVATION_DAYS = 30
PURCHASE_HORIZON_DAYS = 7
CONVERSION_HORIZON_DAYS = 7
CHURN_HORIZON_DAYS = 30
SESSION_GAP_SECONDS = 30 * 60

FEATURE_COLUMNS = [
    "total_events",
    "num_views",
    "num_addtocart",
    "num_transactions",
    "num_unique_items",
    "num_sessions",
    "avg_events_per_session",
    "avg_session_duration_sec",
    "view_to_cart_rate",
    "cart_to_purchase_rate",
    "active_days",
    "recency_days",
]

TARGETS = {
    "purchase_intent": "label_purchase_intent",
    "conversion": "label_conversion",
    "churn": "label_churn",
}


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def load_events() -> pd.DataFrame:
    if not RAW_FILE.exists():
        raise FileNotFoundError(
            f"Could not find {RAW_FILE}. Run this script from your project folder "
            "and check data/raw/events.csv."
        )

    logging.info("Reading %s", RAW_FILE)
    df = pd.read_csv(
        RAW_FILE,
        usecols=["timestamp", "visitorid", "event", "itemid"],
        dtype={
            "timestamp": "int64",
            "visitorid": "int32",
            "event": "category",
            "itemid": "int32",
        },
    )

    # Retailrocket timestamps are Unix milliseconds.
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms")
    df = df.dropna(subset=["timestamp", "visitorid", "event", "itemid"])
    df = df[df["event"].isin(["view", "addtocart", "transaction"])].copy()
    df.sort_values(["visitorid", "timestamp"], inplace=True, kind="mergesort")
    df.reset_index(drop=True, inplace=True)

    logging.info(
        "Loaded %s events from %s to %s; %s visitors",
        f"{len(df):,}",
        df["datetime"].min(),
        df["datetime"].max(),
        f"{df['visitorid'].nunique():,}",
    )
    return df


def add_session_ids(events: pd.DataFrame) -> pd.DataFrame:
    """Assign visitor-specific sessions; a gap over 30 minutes starts a new one."""
    logging.info("Assigning sessions using a 30-minute inactivity threshold")
    gap = events.groupby("visitorid", sort=False)["timestamp"].diff()
    new_session = gap.isna() | (gap > SESSION_GAP_SECONDS * 1000)
    events["session_number"] = (
        new_session.groupby(events["visitorid"], sort=False).cumsum().astype("int32")
    )
    return events


def build_snapshot(
    events: pd.DataFrame,
    cutoff: pd.Timestamp,
) -> pd.DataFrame:
    """Build one row per visitor active in [cutoff-30d, cutoff)."""
    history_start = cutoff - pd.Timedelta(days=OBSERVATION_DAYS)
    future_7_end = cutoff + pd.Timedelta(days=PURCHASE_HORIZON_DAYS)
    future_30_end = cutoff + pd.Timedelta(days=CHURN_HORIZON_DAYS)

    hist = events[
        (events["datetime"] >= history_start) &
        (events["datetime"] < cutoff)
    ]

    if hist.empty:
        return pd.DataFrame()

    # Per-visitor counts and activity.
    grouped = hist.groupby("visitorid", sort=False, observed=True)
    features = grouped.agg(
        total_events=("event", "size"),
        num_unique_items=("itemid", "nunique"),
        active_days=("datetime", lambda x: x.dt.floor("D").nunique()),
        last_event=("datetime", "max"),
    )

    event_counts = (
        hist.groupby(["visitorid", "event"], observed=True)
        .size()
        .unstack(fill_value=0)
    )
    for event_name in ["view", "addtocart", "transaction"]:
        if event_name not in event_counts.columns:
            event_counts[event_name] = 0

    features["num_views"] = event_counts["view"]
    features["num_addtocart"] = event_counts["addtocart"]
    features["num_transactions"] = event_counts["transaction"]

    # Session-level statistics within the observation window.
    session_stats = (
        hist.groupby(["visitorid", "session_number"], sort=False, observed=True)
        .agg(
            session_start=("timestamp", "min"),
            session_end=("timestamp", "max"),
            session_events=("timestamp", "size"),
        )
        .reset_index()
    )
    session_stats["session_duration_sec"] = (
        session_stats["session_end"] - session_stats["session_start"]
    ) / 1000.0

    visitor_sessions = session_stats.groupby("visitorid", sort=False).agg(
        num_sessions=("session_number", "size"),
        total_session_events=("session_events", "sum"),
        total_session_duration_sec=("session_duration_sec", "sum"),
    )

    features = features.join(visitor_sessions, how="left")
    features["avg_events_per_session"] = (
        features["total_session_events"] / features["num_sessions"].clip(lower=1)
    )
    features["avg_session_duration_sec"] = (
        features["total_session_duration_sec"] / features["num_sessions"].clip(lower=1)
    )

    features["view_to_cart_rate"] = (
        features["num_addtocart"] / features["num_views"].clip(lower=1)
    )
    features["cart_to_purchase_rate"] = (
        features["num_transactions"] / features["num_addtocart"].clip(lower=1)
    )
    features["recency_days"] = (
        (cutoff - features["last_event"]).dt.total_seconds() / 86400.0
    )

    # Future labels are computed separately and never enter the feature columns.
    future_7 = events[
        (events["datetime"] >= cutoff) &
        (events["datetime"] < future_7_end)
    ]
    future_30 = events[
        (events["datetime"] >= cutoff) &
        (events["datetime"] < future_30_end)
    ]

    future_7_counts = (
        future_7.groupby(["visitorid", "event"], observed=True)
        .size()
        .unstack(fill_value=0)
    )
    for event_name in ["addtocart", "transaction"]:
        if event_name not in future_7_counts.columns:
            future_7_counts[event_name] = 0

    purchase = (
        future_7_counts["addtocart"].gt(0) |
        future_7_counts["transaction"].gt(0)
    )
    conversion = future_7_counts["transaction"].gt(0)

    future_30_visitors = pd.Index(future_30["visitorid"].unique())
    churn = ~features.index.isin(future_30_visitors)

    result = features[FEATURE_COLUMNS].copy()
    result["label_purchase_intent"] = (
        result.index.to_series().map(purchase).fillna(False).astype("int8").to_numpy()
    )
    result["label_conversion"] = (
        result.index.to_series().map(conversion).fillna(False).astype("int8").to_numpy()
    )
    result["label_churn"] = churn.astype("int8")
    result["cutoff_date"] = cutoff.strftime("%Y-%m-%d")
    result["visitorid"] = result.index.astype("int32")
    result.reset_index(drop=True, inplace=True)

    # Use compact numeric types to reduce memory.
    for col in [
        "total_events", "num_views", "num_addtocart", "num_transactions",
        "num_unique_items", "num_sessions", "active_days",
    ]:
        result[col] = result[col].fillna(0).astype("int32")

    for col in [
        "avg_events_per_session", "avg_session_duration_sec",
        "view_to_cart_rate", "cart_to_purchase_rate", "recency_days",
    ]:
        result[col] = result[col].replace([np.inf, -np.inf], np.nan).astype("float32")

    return result


def create_training_data(
    events: pd.DataFrame,
    snapshot_days: int,
) -> pd.DataFrame:
    first_cutoff = events["datetime"].min().normalize() + pd.Timedelta(
        days=OBSERVATION_DAYS
    )
    # Churn needs a full 30-day future window, so every snapshot has complete labels.
    last_cutoff = events["datetime"].max().normalize() - pd.Timedelta(
        days=CHURN_HORIZON_DAYS
    )

    cutoffs = pd.date_range(
        start=first_cutoff,
        end=last_cutoff,
        freq=f"{snapshot_days}D",
    )

    logging.info(
        "Building %d weekly snapshots from %s to %s",
        len(cutoffs),
        first_cutoff.date(),
        last_cutoff.date(),
    )

    snapshots = []
    for i, cutoff in enumerate(cutoffs, start=1):
        logging.info("Snapshot %d/%d: %s", i, len(cutoffs), cutoff.date())
        snapshot = build_snapshot(events, cutoff)
        if not snapshot.empty:
            snapshots.append(snapshot)
            logging.info("  Eligible visitor snapshots: %s", f"{len(snapshot):,}")

    if not snapshots:
        raise RuntimeError("No training snapshots were created.")

    data = pd.concat(snapshots, ignore_index=True)
    data.sort_values(["cutoff_date", "visitorid"], inplace=True)
    data.reset_index(drop=True, inplace=True)

    logging.info("Total training rows: %s", f"{len(data):,}")
    logging.info("Positive label rates:")
    for name, label in TARGETS.items():
        logging.info("  %s: %.4f%%", name, data[label].mean() * 100)

    ML_DIR.mkdir(parents=True, exist_ok=True)
    output = ML_DIR / "temporal_training_data.csv.gz"
    logging.info("Saving intermediate data to %s", output)
    data.to_csv(output, index=False, compression="gzip")
    return data


def chronological_split(data: pd.DataFrame):
    dates = sorted(data["cutoff_date"].unique())
    if len(dates) < 5:
        raise RuntimeError(
            "Not enough snapshots for a chronological split. "
            "Try a smaller --snapshot-days value."
        )

    # Keep the most recent 25% of cutoff dates for testing.
    split_index = max(1, int(len(dates) * 0.75))
    split_index = min(split_index, len(dates) - 1)
    test_dates = set(dates[split_index:])
    first_test_cutoff = pd.Timestamp(min(test_dates))

    # Purge training cutoffs whose 30-day future-label window could overlap
    # the first test cutoff. This prevents future-label leakage across the split.
    train_dates = {
        d for d in dates[:split_index]
        if pd.Timestamp(d) + pd.Timedelta(days=CHURN_HORIZON_DAYS)
        <= first_test_cutoff
    }

    if not train_dates:
        raise RuntimeError(
            "The 30-day purge left no training snapshots. "
            "Try --snapshot-days 3 to create more cutoffs."
        )

    train = data[data["cutoff_date"].isin(train_dates)].copy()
    test = data[data["cutoff_date"].isin(test_dates)].copy()

    logging.info(
        "Chronological split with 30-day purge: train through %s (%s rows); "
        "test from %s (%s rows)",
        max(train_dates), f"{len(train):,}",
        min(test_dates), f"{len(test):,}",
    )
    return train, test


def make_models(y_train: pd.Series, include_rf: bool = True):
    positives = int(y_train.sum())
    negatives = int(len(y_train) - positives)
    scale_pos_weight = negatives / max(positives, 1)

    models = {
        "logistic_regression": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(
                max_iter=300,
                class_weight="balanced",
                solver="lbfgs",
                n_jobs=-1,
                random_state=42,
            )),
        ]),
        "xgboost": XGBClassifier(
            n_estimators=160,
            max_depth=5,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=5,
            reg_lambda=2.0,
            objective="binary:logistic",
            eval_metric="logloss",
            tree_method="hist",
            scale_pos_weight=scale_pos_weight,
            n_jobs=max(1, (os.cpu_count() or 4) - 1),
            random_state=42,
        ),
    }

    if include_rf:
        models["random_forest"] = RandomForestClassifier(
            n_estimators=100,
            max_depth=14,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight="balanced_subsample",
            n_jobs=max(1, (os.cpu_count() or 4) - 1),
            random_state=42,
        )

    return models


def evaluate_model(model, X_test, y_test):
    predictions = model.predict(X_test)
    probabilities = model.predict_proba(X_test)[:, 1]

    metrics = {
        "precision": float(precision_score(y_test, predictions, zero_division=0)),
        "recall": float(recall_score(y_test, predictions, zero_division=0)),
        "f1": float(f1_score(y_test, predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(y_test, probabilities)),
        "roc_auc": (
            float(roc_auc_score(y_test, probabilities))
            if y_test.nunique() == 2 else None
        ),
        "test_rows": int(len(y_test)),
        "positive_test_rows": int(y_test.sum()),
        "confusion_matrix": confusion_matrix(y_test, predictions).tolist(),
        "classification_report": classification_report(
            y_test, predictions, zero_division=0, output_dict=True
        ),
    }
    return metrics


def train_all(
    data: pd.DataFrame,
    include_rf: bool = True,
) -> None:
    train, test = chronological_split(data)
    X_train = train[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan)
    X_test = test[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    full_report = {}

    for task_name, label_column in TARGETS.items():
        logging.info("=" * 65)
        logging.info("TASK: %s", task_name.upper())

        y_train = train[label_column].astype("int8")
        y_test = test[label_column].astype("int8")

        logging.info(
            "Train positives: %s/%s | Test positives: %s/%s",
            f"{int(y_train.sum()):,}", f"{len(y_train):,}",
            f"{int(y_test.sum()):,}", f"{len(y_test):,}",
        )

        if y_train.nunique() < 2 or y_test.nunique() < 2:
            logging.warning(
                "Skipping %s because train or test contains only one class.",
                task_name,
            )
            continue

        models = make_models(y_train, include_rf=include_rf)

        for model_name, model in models.items():
            logging.info("Training %s for %s", model_name, task_name)
            model.fit(X_train, y_train)

            metrics = evaluate_model(model, X_test, y_test)
            key = f"{task_name}__{model_name}"
            full_report[key] = metrics

            model_path = MODEL_DIR / f"{task_name}_{model_name}.joblib"
            joblib.dump(
                {
                    "model": model,
                    "feature_columns": FEATURE_COLUMNS,
                    "task": task_name,
                    "target_column": label_column,
                },
                model_path,
                compress=3,
            )

            summary_rows.append({
                "task": task_name,
                "model": model_name,
                "precision": metrics["precision"],
                "recall": metrics["recall"],
                "f1": metrics["f1"],
                "pr_auc": metrics["pr_auc"],
                "roc_auc": metrics["roc_auc"],
                "test_rows": metrics["test_rows"],
                "positive_test_rows": metrics["positive_test_rows"],
            })

            logging.info(
                "%s | Precision %.4f | Recall %.4f | F1 %.4f | PR-AUC %.4f | ROC-AUC %s",
                model_name,
                metrics["precision"],
                metrics["recall"],
                metrics["f1"],
                metrics["pr_auc"],
                f"{metrics['roc_auc']:.4f}" if metrics["roc_auc"] is not None else "N/A",
            )
            logging.info("Saved model: %s", model_path)

    summary = pd.DataFrame(summary_rows)
    summary_path = REPORT_DIR / "model_comparison.csv"
    summary.to_csv(summary_path, index=False)

    report_path = REPORT_DIR / "detailed_metrics.json"
    with report_path.open("w", encoding="utf-8") as f:
        json.dump(full_report, f, indent=2)

    logging.info("=" * 65)
    logging.info("MODEL COMPARISON")
    if not summary.empty:
        print("\n" + summary.to_string(index=False))
    logging.info("Saved comparison: %s", summary_path)
    logging.info("Saved detailed metrics: %s", report_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--snapshot-days",
        type=int,
        default=7,
        help="Days between prediction cutoffs (default: 7).",
    )
    parser.add_argument(
        "--skip-random-forest",
        action="store_true",
        help="Skip Random Forest if training time or memory is a concern.",
    )
    args = parser.parse_args()

    if args.snapshot_days < 1:
        parser.error("--snapshot-days must be at least 1")

    configure_logging()
    ML_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    events = load_events()
    events = add_session_ids(events)
    training_data = create_training_data(events, args.snapshot_days)

    # Release raw event table before model fitting where possible.
    del events

    train_all(
        training_data,
        include_rf=not args.skip_random_forest,
    )


if __name__ == "__main__":
    main()
