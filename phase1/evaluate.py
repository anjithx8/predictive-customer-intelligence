import json
import platform
import shutil
import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.metrics import precision_recall_curve, roc_auc_score, average_precision_score
from .data import ROOT, FEATURES, HORIZONS, partitions

NAMES = ["logistic_regression", "random_forest", "xgboost"]


def select(run):
    target = run / "selected_models"
    target.mkdir()
    rows = []
    for task in HORIZONS:
        best = -1
        for name in NAMES:
            path = run / "models" / f"{task}_{name}.joblib"
            b = joblib.load(path)
            model = b.pop("model")
            b["params"] = model.get_params()
            if name == "xgboost":
                b["best_iteration"] = model.best_iteration
            rows.append(b)
            if b["validation_score"] > best:
                best = b["validation_score"]
                winner = path
        shutil.copyfile(winner, target / (task + ".joblib"))
    meta = dict(python=platform.python_version(), pandas=pd.__version__, numpy=np.__version__,
                sklearn=sklearn.__version__, xgboost=xgboost.__version__, joblib=joblib.__version__,
                candidates=rows)
    (run / "metadata.json").write_text(json.dumps(meta, indent=2, default=str).replace(': NaN', ': null'))


def metrics(y, score, threshold, pred=None):
    if pred is None:
        pred = score >= threshold
    tp = int(y[pred].sum())
    fp = int(pred.sum()) - tp
    fn = int(y.sum()) - tp
    tn = len(y) - tp - fp - fn
    precision = tp/max(1,tp+fp)
    recall = tp/(tp+fn)
    f1 = 2*tp/(2*tp+fp+fn)
    negative_f1 = 2*tn/(2*tn+fp+fn)
    return dict(threshold=threshold, tn=tn, fp=fp, fn=fn, tp=tp, precision=precision,
                recall=recall, f1=f1, negative_f1=negative_f1,
                macro_f1=(f1+negative_f1)/2, balanced_accuracy=(recall+tn/(tn+fp))/2)


def ranking(y, score, ax, name):
    p, r, _ = precision_recall_curve(y, score)
    m = dict(pr_auc=float(-np.dot(np.diff(r),p[:-1])), roc_auc=roc_auc_score(y,score),
             negative_ap=average_precision_score(1-y, -score))
    idx = np.unique(np.linspace(0,len(p)-1,min(2000,len(p)),dtype=int))
    if name != "baseline constant":
        ax.step(r[idx],p[idx], where="post", label=name, lw=1)
    for percent in (1,5,10):
        k = int(np.ceil(len(y)*percent/100))
        cutoff = np.partition(score,-k)[-k]
        above, tied = score > cutoff, score == cutoff
        # Expected precision with random tie breaking at the boundary.
        value = (y[above].sum() + (k-above.sum())*y[tied].mean())/k
        m[f"precision_top_{percent}"] = value
        m[f"lift_top_{percent}"] = value/y.mean()
    return m


def evaluate(df, run):
    import os
    os.environ.setdefault("MPLCONFIGDIR", str(run / "plot_cache"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    select(run)  # Freeze every decision before test scoring.
    rows = []
    for task in HORIZONS:
        print("Evaluating", task, flush=True)
        test = df[df.cutoff_date.isin(partitions(task)[2])]
        x = test[FEATURES]
        y = test["label_"+task].to_numpy()
        winner = joblib.load(run / "selected_models" / (task+".joblib"))["algorithm"]
        fig, ax = plt.subplots(figsize=(9,6))
        ax.axhline(y.mean(), ls="--", color="grey", label="Random ranking")
        for source in ["original","candidate","baseline"]:
            for name in (NAMES if source != "baseline" else ["constant","recency","rule"]):
                selected = source == "candidate" and name == winner
                if source == "baseline":
                    recent = x.recency_days.to_numpy()
                    if name == "constant":
                        scores = np.zeros(len(y))
                        settings = [("always_zero",1), ("always_one",0)]
                    elif name == "recency":
                        scores = recent if task == "churn" else -recent
                        settings = [("fixed", 14 if task == "churn" else -7)]
                    else:
                        scores = (x.num_sessions.eq(1) if task == "churn" else x.num_addtocart.gt(0)).to_numpy(float)
                        settings = [("fixed",.5)]
                else:
                    folder = ROOT if source == "original" else run
                    b = joblib.load(folder / "models" / f"{task}_{name}.joblib")
                    if b["task"] != task or b["feature_columns"] != FEATURES:
                        raise ValueError("Unexpected artifact")
                    model = b["model"]
                    if name != "logistic_regression":
                        model.set_params(n_jobs=5)
                    scores = model.predict_proba(x)[:,1]
                    settings = [("default",.5)]
                    if source == "candidate":
                        settings.append(("validation",b["threshold"]))
                rank = ranking(y,scores,ax,source+" "+name)
                for policy, threshold in settings:
                    pred = None
                    if policy == "default" and np.any(scores == .5):
                        pred = scores > .5
                        ties = scores == .5
                        pred[ties] = model.predict(x.loc[ties]).astype(bool)
                    rows.append(dict(task=task, source=source, model=name, policy=policy,
                                     selected=selected and policy=="validation",
                                     rows=len(y), prevalence=y.mean(), **rank,
                                     **metrics(y,scores,threshold,pred)))
        ax.set(xlabel="Recall", ylabel="Precision", title=task.replace("_"," ").title())
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(run / f"{task}_pr.png")
        plt.close(fig)
    pd.DataFrame(rows).to_csv(run / "comparison.csv", index=False)
