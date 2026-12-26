import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier
from .data import FEATURES, HORIZONS, partitions


def tune(y, score, macro=False):
    # Evaluate each distinct >= threshold once, including all tied scores.
    order = np.argsort(-score)
    ends = np.r_[np.flatnonzero(np.diff(score[order])), len(y)-1]
    tp = np.cumsum(y[order])[ends]
    positive = y.sum()
    predicted = ends + 1
    f = 2*tp / (positive + predicted)
    if macro:
        tn = len(y) - positive - predicted + tp
        f = (f + 2*tn / (2*len(y)-positive-predicted)) / 2
    i = np.argmax(f)
    return float(score[order[ends[i]]]), float(f[i])


def candidates(y):
    yield "logistic_regression", make_pipeline(StandardScaler(), LogisticRegression(
        class_weight="balanced", max_iter=400, random_state=42))
    yield "xgboost", XGBClassifier(n_estimators=180, learning_rate=.08, max_depth=5,
        tree_method="hist", n_jobs=5, random_state=42, eval_metric="aucpr",
        early_stopping_rounds=18, scale_pos_weight=float(np.sqrt((len(y)-y.sum())/y.sum())))
    yield "random_forest", RandomForestClassifier(n_estimators=80, max_depth=14,
        min_samples_leaf=8, class_weight="balanced_subsample", n_jobs=5, random_state=42)


def fit(df, out):
    for task in HORIZONS:
        train, val, test = partitions(task)
        label = "label_" + task
        x, v = [df.loc[df.cutoff_date.isin(d), FEATURES] for d in (train, val)]
        y, z = [df.loc[a.index, label].to_numpy() for a in (x, v)]
        if any(np.unique(a).size != 2 for a in (y,z)):
            raise ValueError("Single class split")
        for name, model in candidates(y):
            print("Training", task, name, flush=True)
            kwargs = {"eval_set": [(v,z)], "verbose": False} if name == "xgboost" else {}
            model.fit(x,y, **kwargs)
            score = model.predict_proba(v)[:,1]
            threshold, metric = tune(z, score, task == "churn")
            print("Validation", threshold, metric, flush=True)
            bundle = dict(model=model, task=task, algorithm=name, threshold=threshold,
                          feature_columns=FEATURES, horizon_days=HORIZONS[task],
                          validation_objective="macro_f1" if task == "churn" else "f1",
                          validation_score=metric, seed=42, history_days=30,
                          dates=[d.strftime("%Y-%m-%d").tolist() for d in (train,val,test)])
            joblib.dump(bundle, out / f"{task}_{name}.joblib", compress=2)
        del x, v
