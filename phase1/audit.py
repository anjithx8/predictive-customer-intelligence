import numpy as np
import pandas as pd
from .data import ROOT, FEATURES, HORIZONS, DATES


def history_features(events, cutoff):
    """Input sorted by visitor and time, timestamps in epoch milliseconds."""
    day = 86400000
    end = cutoff.value // 1000000
    h = events.loc[events.timestamp.between(end - 30*day, end, inclusive="left")].copy()
    h["day"] = h.timestamp // day
    g = h.groupby("visitorid", sort=False)
    h["session"] = g.timestamp.diff().fillna(1800001).gt(1800000).cumsum()
    sessions = h.groupby("session", sort=False).agg(
        visitorid=("visitorid", "first"), start=("timestamp", "min"), stop=("timestamp", "max"))
    sessions["seconds"] = (sessions.stop - sessions.start) / 1000
    x = g.agg(total_events=("timestamp", "size"), num_unique_items=("itemid", "nunique"),
              active_days=("day", "nunique"), last=("timestamp", "max"))
    for name, kind in zip(FEATURES[1:4], ["view", "addtocart", "transaction"]):
        x[name] = h.event.eq(kind).groupby(h.visitorid, sort=False).sum()
    x["num_sessions"] = sessions.groupby("visitorid").size()
    x["avg_events_per_session"] = x.total_events / x.num_sessions
    x["avg_session_duration_sec"] = sessions.groupby("visitorid").seconds.mean()
    x["view_to_cart_rate"] = x.num_addtocart / x.num_views.clip(lower=1)
    x["cart_to_purchase_rate"] = x.num_transactions / x.num_addtocart.clip(lower=1)
    x["recency_days"] = (end - x["last"]) / day
    return x[FEATURES]


def audit(df, out):
    e = pd.read_csv(ROOT / "data/raw/events.csv", dtype={"event": "category"})
    e.sort_values(["visitorid", "timestamp"], inplace=True)
    t = e.timestamp
    rows = []
    for date in DATES:
        s = date.value // 1000000
        if s + 30*86400000 > t.max():
            raise ValueError("Incomplete future")
        actual = df[df.cutoff_date == date].set_index("visitorid").sort_index()
        expected = history_features(e, date)
        pd.testing.assert_index_equal(actual.index, expected.index, exact=False)
        np.testing.assert_allclose(actual[FEATURES].values, expected.values, rtol=2e-6)
        row = dict(date=str(date.date()), rows=len(actual), raw_duplicates=int(e.duplicated().sum()) if not rows else None,
                   missing_history_seconds=max(0, t.min() - (s-30*86400000))/1000)
        for task, days in HORIZONS.items():
            future = e[t.between(s, s+days*86400000, inclusive="left")]
            if days == 7:
                future = future[future.event.ne("view") if task == "purchase_intent" else future.event.eq("transaction")]
            y = actual.index.isin(future.visitorid) ^ (task == "churn")
            np.testing.assert_array_equal(actual["label_"+task], y)
            row[task] = int(y.sum())
        rows.append(row)
        print("Verified", date.date(), flush=True)
    pd.DataFrame(rows).to_csv(out / "audit.csv", index=False)
