"""Create the optional local temporal cache without overwriting existing results."""
import gzip
import pandas as pd
from .audit import history_features
from .data import DATES, ROOT, HORIZONS


def prepare():
    output = ROOT / "ml_data/temporal_training_data.csv.gz"
    if output.exists():
        print("Keeping existing cache", output)
        return
    source = ROOT / "data/raw/events.csv"
    if not source.exists():
        raise SystemExit("Place RetailRocket events.csv in data/raw/ first. See README.md.")
    events = pd.read_csv(source, dtype={"event":"category"})
    events.sort_values(["visitorid", "timestamp"], inplace=True)
    timestamps = events.timestamp
    if timestamps.max() < (DATES[-1] + pd.Timedelta(days=30)).value // 1000000:
        raise ValueError("Incomplete future coverage")
    output.parent.mkdir(exist_ok=True)
    partial = output.with_suffix(".part")
    with gzip.open(partial, "wt", compresslevel=3) as stream:
        for i, date in enumerate(DATES):
            rows = history_features(events, date)
            start = date.value // 1000000
            for task, days in HORIZONS.items():
                future = events[timestamps.between(start,start + days*86400000,inclusive="left")]
                if task == "purchase_intent":
                    future = future[future.event.isin(["transaction","addtocart"])]
                elif task == "conversion":
                    future = future[future.event == "transaction"]
                rows["label_"+task] = (rows.index.isin(future.visitorid) ^ (task=="churn")).astype("int8")
            rows["cutoff_date"] = str(date.date())
            rows.to_csv(stream, header=i==0)
            print(date.date(), len(rows), flush=True)
    partial.rename(output)


if __name__ == "__main__":
    prepare()
