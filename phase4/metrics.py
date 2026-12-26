from functools import lru_cache
import pandas as pd
import numpy as np

from phase1.data import ROOT
from phase2.app import PRODUCTS

DAY = 86400000
KINDS = ["view", "addtocart", "transaction"]


def prepare(frame):
    frame = frame.sort_values(["visitorid","timestamp"], kind="stable").reset_index(drop=True)
    gaps = frame.groupby("visitorid", sort=False).timestamp.diff()
    frame["session"] = (gaps.isna() | gaps.gt(1800000)).cumsum()
    frame["day"] = frame.timestamp // DAY
    return frame


@lru_cache(maxsize=1)
def archive():
    return prepare(pd.read_csv(ROOT/"data/raw/events.csv", dtype={
        "event":"category", "visitorid":"int32", "itemid":"int32"}))


def product(item, live):
    return PRODUCTS[int(item)-1][0] if live and 1 <= item <= len(PRODUCTS) else f"Item {item}"


def activity(frame, live, limit=8):
    if frame.empty:
        return []
    recent = frame.nlargest(limit, "timestamp", keep="last")
    return [dict(time=int(r.timestamp), customer=int(r.visitorid), kind=r.event,
                 product=product(r.itemid, live), session=int(r.session))
            for r in recent.itertuples()]


def summary(frame, start, end):
    data = frame[frame.day.between(start,end)]
    buyers = data[data.event == "transaction"]
    visitors = data.visitorid.nunique()
    totals = [visitors, data.session.nunique(), buyers.transactionid.nunique(),
              buyers.visitorid.nunique()*100/visitors if visitors else None]
    days = pd.Index(range(start,end+1))
    daily = data.groupby("day").agg(visitors=("visitorid","nunique"), sessions=("session","nunique"))
    daily["orders"] = buyers.groupby("day").transactionid.nunique()
    daily["rate"] = buyers.groupby("day").visitorid.nunique().reindex(daily.index,fill_value=0)*100/daily.visitors
    daily = daily.reindex(days)
    for name in ("visitors","sessions","orders"):
        daily[name] = daily[name].fillna(0)
    return dict(totals=totals, series=[[None if pd.isna(v) else float(v) for v in daily[c]] for c in daily])


def products(data, live):
    if data.empty:
        return []
    table = data.groupby(["itemid","event"],observed=True).size().unstack(fill_value=0)
    table = table.reindex(columns=KINDS,fill_value=0)
    table["people"] = data.groupby("itemid").visitorid.nunique()
    return [dict(product=product(i, live),view=int(v),addtocart=int(a),transaction=int(t),visitors=int(p))
            for i,v,a,t,p in table.sort_values("view",ascending=False).head(100).itertuples(name=None)]


def funnel(data):
    # Each stage must occur in order within a single session. Use row order for timestamp ties.
    first_view = data.index[data.event=="view"]
    first_cart = data.index[data.event=="addtocart"]
    sales = data.index[data.event=="transaction"]
    def stage(index):
        part = data.loc[index,"session"]
        return pd.Series(index,index=part.values,dtype="int64").groupby(level=0).min()
    view = stage(first_view)
    cart = stage(first_cart)
    def after(index, before):
        earlier = data.loc[index,"session"].map(before)
        return stage(index[earlier.to_numpy() < index.to_numpy()])
    sequential = after(first_cart,view)
    return dict(stages=[len(view),len(sequential),len(after(sales,sequential))],
                carts=len(cart), abandoned=len(cart)-len(after(sales,cart)))


def overview(frame, start, end, live, is_funnel):
    data = frame[frame.day.between(start,end)]
    result = dict(counts=[int((data.event==k).sum()) for k in KINDS],
                  products=products(data,live), activity=activity(data,live))
    if is_funnel:
        result.update(funnel(data))
    else:
        result.update(summary(frame,start,end))
        prior = start - (end-start+1)
        if len(frame) and prior >= frame.day.min():
            result["previous"] = summary(frame,prior,start-1)
    return result


@lru_cache(maxsize=6)
def historical(start,end,is_funnel):
    return overview(archive(),start,end,False,is_funnel)
