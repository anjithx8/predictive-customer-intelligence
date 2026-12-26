import unittest
import json
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, average_precision_score
from phase1.audit import history_features
from phase1.data import partitions, HORIZONS, FEATURES, ROOT
from phase1.train import tune
from phase1.evaluate import metrics, ranking
from phase1.predict import CustomerPredictor
from unittest.mock import Mock


class TestPhase1(unittest.TestCase):
    def test_boundaries(self):
        for task, days in HORIZONS.items():
            train, val, test = partitions(task)
            self.assertGreaterEqual((val.min()-train.max()).days, days)
            self.assertGreaterEqual((test.min()-val.max()).days, days)
            self.assertEqual(len(test), 1 if days == 30 else 3)

    def test_history(self):
        cutoff = pd.Timestamp("2015-08-18")
        end = cutoff.value // 1000000
        e = pd.DataFrame(dict(visitorid=[1]*5, itemid=[2]*5,
                              timestamp=[end-30*86400000-1, end-3600002, end-1800002, end-1, end],
                              event=["transaction","view","view","addtocart","transaction"]))
        x = history_features(e, cutoff).iloc[0]
        self.assertEqual(x.num_sessions, 2)
        self.assertEqual(x.num_transactions, 0)
        self.assertEqual(x.avg_session_duration_sec, 900)
        self.assertEqual(x.total_events, 3)

    def test_thresholds_with_ties(self):
        y = np.array([0,1,1,0,0,1,1])
        s = np.array([.2,.2,.7,.8,.1,.9,.9])
        for macro in (True,False):
            t, value = tune(y,s,macro)
            expected = max(f1_score(y,s>=i, average="macro" if macro else "binary") for i in s)
            self.assertAlmostEqual(value, expected)
            self.assertAlmostEqual(metrics(y,s,t)["macro_f1" if macro else "f1"], expected)
        self.assertAlmostEqual(ranking(y,s,Mock(),"test")["pr_auc"], average_precision_score(y,s))

    def test_predictor(self):
        if not (ROOT/"ml_data/temporal_training_data.csv.gz").exists():
            self.skipTest("Requires the optional RetailRocket training cache")
        run = ROOT/"artifacts/phase1/run01"
        if not (run/"comparison.csv").exists():
            self.skipTest("Requires completed run01")
        predictor = CustomerPredictor(run)
        x = pd.read_csv(ROOT/"ml_data/temporal_training_data.csv.gz", nrows=4)[FEATURES]
        batches = predictor.predict_batch(x)
        self.assertEqual(len(batches),4)
        self.assertEqual(set(batches[0]),set(HORIZONS))
        self.assertEqual(predictor.predict(x.iloc[0].to_dict()),batches[0])
        with self.assertRaises(ValueError):
            predictor.predict({"visitorid": 1})
        with self.assertRaises(ValueError):
            predictor.predict(dict(x.iloc[0], total_events=np.nan))
        report = pd.read_csv(run/"comparison.csv")
        self.assertEqual(report.selected.sum(),3)
        self.assertTrue((report[["tn","fp","fn","tp"]].sum(axis=1)==report.rows).all())
        self.assertTrue(report.groupby("task").rows.nunique().eq(1).all())

    def test_saved_selection(self):
        run = ROOT/"artifacts/phase1/run01"
        if not (run/"comparison.csv").exists():
            self.skipTest("Requires completed run01")
        report = pd.read_csv(run/"comparison.csv")
        meta = json.loads((run/"metadata.json").read_text())
        self.assertEqual(len(meta["candidates"]),9)
        predictor = CustomerPredictor(run)
        for task, model in predictor.models.items():
            candidates = [c for c in meta["candidates"] if c["task"] == task]
            best = max(candidates, key=lambda c: c["validation_score"])
            self.assertEqual(best["algorithm"], model["algorithm"])
            selected = report[(report.task == task) & report.selected].iloc[0]
            self.assertEqual(selected.model, best["algorithm"])
            self.assertAlmostEqual(selected.threshold, best["threshold"])
            self.assertEqual(len(report[(report.task == task) & (report.source=="original")]),3)
