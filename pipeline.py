"""
Simulated event-ingestion pipeline (Retailrocket E-commerce dataset)
Historical dataset -> simulated event ingestion -> cleaning
-> sessionization -> feature extraction -> parquet

Usage:
  python pipeline.py                     # demo: first 3000 records, batches of 1000
  python pipeline.py --max-records 0     # full dataset (2.75M rows)
  python pipeline.py --batch-size 50000 --max-records 0
"""
import argparse
import time
from pathlib import Path

import pandas as pd

RAW_PATH = Path("data/raw/events.csv")
OUT_PATH = Path("features/user_behavior_features.parquet")
SESSION_GAP_MIN = 30  # inactivity gap that starts a new session
VALID_EVENTS = {"view", "addtocart", "transaction"}
CORE_COLS = ["timestamp", "visitorid", "event", "itemid"]


# ---------------------------------------------------------------- 1. INGESTION
def simulate_ingestion(path, batch_size, max_records, delay):
    """Acts like a website backend: emits the historical log in batches."""
    print("[INGESTION STARTED]\n")
    batches, total, n = [], 0, 0
    reader = pd.read_csv(path, chunksize=batch_size)
    for chunk in reader:
        if max_records and total + len(chunk) > max_records:
            chunk = chunk.iloc[: max_records - total]
        n += 1
        total += len(chunk)
        batches.append(chunk)
        # print every batch for small runs; abbreviate for large runs
        if n <= 3 or (max_records and total >= max_records) or n % 100 == 0:
            print(f"Batch {n}: {len(chunk)} records ingested")
        elif n == 4:
            print("...")
        if delay:
            time.sleep(delay)  # simulates arrival time of a real stream
        if max_records and total >= max_records:
            break
    print("\n[INGESTION COMPLETED]\n")
    print(f"Total Records: {total}\n")
    return pd.concat(batches, ignore_index=True)


# ---------------------------------------------------------------- 2. CLEANING
def clean(df):
    print("[DATA CLEANING]\n")
    # Duplicates
    before = len(df)
    df = df.drop_duplicates()
    dupes = before - len(df)

    # Missing values in core columns (transactionid is NaN for non-purchase
    # events by design, so it is filled with 0 instead of counted as missing)
    missing = int(df[CORE_COLS].isna().any(axis=1).sum())
    df = df.dropna(subset=CORE_COLS)
    df = df[df["event"].isin(VALID_EVENTS)].copy()
    df["transactionid"] = df["transactionid"].fillna(0).astype("int64")

    # Types
    df["timestamp"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="ms")
    df["visitorid"] = df["visitorid"].astype("int64")
    df["itemid"] = df["itemid"].astype("int64")

    print(f"Duplicates Removed: {dupes}")
    print(f"Missing Values Handled: {missing}\n")
    return df.sort_values(["visitorid", "timestamp"]).reset_index(drop=True)


# ------------------------------------------------------------ 3. SESSIONIZING
def add_sessions(df):
    gap = df.groupby("visitorid")["timestamp"].diff()
    new_session = gap.isna() | (gap > pd.Timedelta(minutes=SESSION_GAP_MIN))
    df["session_id"] = new_session.cumsum()
    return df


# ------------------------------------------------------- 4. FEATURE EXTRACTION
def extract_features(df):
    print("[FEATURE EXTRACTION]\n")
    df = add_sessions(df)

    # One-hot the event type once, then sum per user (vectorized, no lambdas)
    counts = pd.get_dummies(df["event"]).reindex(
        columns=["view", "addtocart", "transaction"], fill_value=0
    )
    counts["visitorid"] = df["visitorid"].values
    c = counts.groupby("visitorid").sum()

    g = df.groupby("visitorid")
    feats = pd.DataFrame(
        {
            "total_events": g.size(),
            "num_views": c["view"],
            "num_addtocart": c["addtocart"],
            "num_transactions": c["transaction"],
            "num_sessions": g["session_id"].nunique(),
            "num_unique_items": g["itemid"].nunique(),
        }
    )
    feats["avg_events_per_session"] = feats["total_events"] / feats["num_sessions"]

    sess = df.groupby(["visitorid", "session_id"])["timestamp"].agg(["min", "max"])
    sess["dur"] = (sess["max"] - sess["min"]).dt.total_seconds()
    feats["avg_session_duration_sec"] = sess.groupby("visitorid")["dur"].mean()

    nan = float("nan")
    feats["view_to_cart_rate"] = feats["num_addtocart"] / feats["num_views"].replace(0, nan)
    feats["cart_to_purchase_rate"] = feats["num_transactions"] / feats["num_addtocart"].replace(0, nan)

    feats = feats.fillna(0).astype(float).reset_index()

    n_features = feats.shape[1] - 1  # exclude visitorid
    print(f"Unique Users Identified: {feats['visitorid'].nunique()}")
    print(f"Sessions Identified: {df['session_id'].nunique()}\n")
    print(f"Features Generated: {n_features}\n")
    return feats


# ------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(RAW_PATH))
    ap.add_argument("--batch-size", type=int, default=1000)
    ap.add_argument("--max-records", type=int, default=3000, help="0 = all rows")
    ap.add_argument("--delay", type=float, default=0.0, help="seconds between batches")
    a = ap.parse_args()

    raw = simulate_ingestion(a.input, a.batch_size, a.max_records, a.delay)
    cleaned = clean(raw)
    feats = extract_features(cleaned)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    feats.to_parquet(OUT_PATH, index=False)
    print("[PIPELINE COMPLETED]\n")
    print(f"Output: {OUT_PATH}")


if __name__ == "__main__":
    main()