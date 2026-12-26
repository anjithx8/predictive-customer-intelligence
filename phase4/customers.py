from functools import lru_cache
import pandas as pd
import xgboost as xgb
from phase1.predict import CustomerPredictor
from phase1.data import FEATURES, HORIZONS
from phase1.audit import history_features
from .metrics import DAY, archive, activity


@lru_cache(maxsize=1)
def predictor():
    return CustomerPredictor()


def score_table(frame, cutoff):
    recent = frame[frame.timestamp.between(cutoff-30*DAY,cutoff,inclusive="left")]
    if recent.empty:
        return pd.DataFrame(columns=FEATURES+list(HORIZONS))
    table = history_features(recent,pd.Timestamp(cutoff,unit="ms"))
    x = table[FEATURES].astype("float32")
    for task,bundle in predictor().models.items():
        table[task] = bundle["model"].predict_proba(x)[:,1]
    return table


@lru_cache(maxsize=2)
def historical_scores(cutoff):
    return score_table(archive(),cutoff)


def explain(record):
    matrix = xgb.DMatrix(record[FEATURES].astype("float32"),nthread=1)
    result = {}
    for task,bundle in predictor().models.items():
        model = bundle["model"]
        if bundle["algorithm"] == "xgboost":
            contributions = model.get_booster().predict(
                matrix,pred_contribs=True,iteration_range=(0,model.best_iteration+1))[0]
            result[task] = dict(base=float(contributions[-1]),
                                values=dict(zip(FEATURES,contributions[:-1].tolist())))
    return result


def inspect(frame, live, start, cutoff, segment, query, page):
    table = score_table(frame,cutoff) if live else historical_scores(cutoff)
    active = frame[frame.timestamp.between(start*DAY,cutoff,inclusive="left")]
    table = table.loc[table.index.isin(active.visitorid)]
    models = predictor().models
    flags = {k:table[k] >= float(b["threshold"]) for k,b in models.items()}
    counts = {k:int(v.sum()) for k,v in flags.items()}
    counts["all"] = len(table)
    if segment in flags:
        table = table[flags[segment]].sort_values(segment,ascending=False)
    else:
        table = table.sort_values("total_events",ascending=False)
    if query is not None:
        table = table[table.index == query]
    sample = table.iloc[page*25:page*25+25]
    rows = [dict(customer=int(i), events=int(row.total_events), features=row[FEATURES].to_dict(),
                 **{k:float(row[k]) for k in models}) for i,row in sample.iterrows()]
    output = dict(counts=counts,rows=rows,total=len(table),cutoff=cutoff)
    if rows:
        uid = rows[0]["customer"]
        record = table.loc[[uid],FEATURES]
        features = record.iloc[0].to_dict()
        journey = active[active.visitorid==uid]
        output.update(customer=uid, features=features, scores=predictor().predict(features),
                      shap=explain(record), journey=activity(journey,live,200), journey_count=len(journey))
    return output
