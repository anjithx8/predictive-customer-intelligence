import math
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch

from phase1.data import FEATURES
from phase2.app import create_app as store
from phase4.app import create_app
from phase4.metrics import prepare, funnel
from phase3.engine import policy
import pandas as pd


class Dashboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"demo.db"
        app = create_app(self.path)
        app.testing = True
        self.client = app.test_client()
        day = datetime.now(timezone.utc).date().isoformat()
        self.query = "?source=live&start="+day+"&end="+day

    def get(self, section, extra=""):
        response = self.client.get("/api/"+section+self.query+extra)
        self.assertEqual(response.status_code,200)
        return response.json

    def test_empty(self):
        self.assertEqual(self.get("overview")["totals"], [0,0,0,None])
        self.assertFalse(self.get("customers")["rows"])
        self.assertFalse(self.get("actions")["records"])
        self.assertEqual(self.get("funnel")["stages"],[0,0,0])
        self.assertFalse(self.path.exists())

    def test_sequencing(self):
        frame = prepare(pd.DataFrame(dict(visitorid=[1]*5+[2]*3,
            timestamp=[1,2,3,1800003,3600004,1,2,3],
            event=["transaction","view","addtocart","view","transaction",
                   "view","addtocart","transaction"])))
        self.assertEqual(frame.session.nunique(),3)
        self.assertEqual(funnel(frame),dict(stages=[2,2,1],carts=2,abandoned=1))

    def test_end_to_end(self):
        shopper = store(self.path).test_client()
        for action,item in [("view",1),("addtocart",1),("addtocart",2),("checkout",1)]:
            r = shopper.post("/api/store",headers={"X-Store":"demo"},json=dict(action=action,item=item))
            self.assertEqual(r.status_code,200)
        before = self.path.read_bytes()
        self.assertEqual(self.get("overview")["totals"],[1,1,1,100])
        f = self.get("funnel")
        self.assertEqual(f["counts"],[1,2,2])
        self.assertEqual(f["stages"],[1,1,1])
        self.assertEqual(f["abandoned"],0)
        c = self.get("customers","&id=1")
        self.assertEqual(set(c["features"]),set(FEATURES))
        self.assertEqual(c["journey_count"],5)
        self.assertEqual(len(c["shap"]),3)
        for task,details in c["shap"].items():
            margin = details["base"]+sum(details["values"].values())
            self.assertAlmostEqual(1/(1+math.exp(-margin)),c["scores"][task]["score"],places=5)
        self.assertEqual(self.get("customers","&id=9")["total"],0)
        actions = self.get("actions")
        self.assertEqual(actions["records"][0]["action"],"no_action")
        self.assertEqual(len(actions["records"]),4)
        self.assertEqual(before,self.path.read_bytes())

    def test_archive_and_models(self):
        from phase1.data import ROOT
        if not (ROOT/"data/raw/events.csv").exists():
            self.skipTest("Requires the optional RetailRocket events.csv")
        url="/api/overview?source=archive&start=2015-08-19&end=2015-09-17"
        info = self.client.get(url).json
        self.assertEqual(info["totals"][:3],[299363,354064,3448])
        self.assertEqual(info["counts"],[515634,13893,4407])
        self.assertEqual(len(info["series"][0]),30)
        report = self.get("models")
        winners = [r for r in report["rows"] if r["selected"]=="True"]
        self.assertEqual(len(winners),3)
        for row in winners:
            with self.client.get("/curves/"+row["task"]) as response:
                self.assertEqual(response.mimetype,"image/png")
        self.assertEqual(self.client.get("/api/actions?source=archive").status_code,400)
        self.assertEqual(self.client.get("/api/overview?start=2020-02-02&end=2019-02-02").status_code,400)

    def test_feedback_and_arms(self):
        cfg = policy()
        cfg["experiment"] = {"id":"test-only","holdout_percent":50}
        cfg["priority"].remove("cart_reminder")
        cfg["priority"].insert(0,"cart_reminder")
        config = self.path.with_suffix(".json")
        config.write_text(json.dumps(cfg))
        demo = store(self.path,config)
        now = int(datetime.now(timezone.utc).timestamp()) * 10**9
        headers = {"X-Store":"demo"}
        for draw in [0,99]:
            shopper = demo.test_client()
            with patch("phase3.tracking.secrets.randbelow",return_value=draw):
                with patch("time.time_ns",return_value=now-3600*10**9):
                    for action in ["view","view","addtocart"]:
                        shopper.post("/api/store",headers=headers,json=dict(action=action,item=1))
                key = shopper.get("/api/recommendations").json["id"]
                if draw:
                    for kind in ["shown","accepted"]:
                        response = shopper.post(f"/api/recommendations/{key}/feedback",
                                                headers=headers,json={"kind":kind})
                        self.assertEqual(response.status_code,201)
        previous = datetime.fromtimestamp(now/10**9-86400,timezone.utc).date().isoformat()
        self.query = f"?source=live&start={previous}&end="+self.query.split("end=")[1]
        result = self.get("actions")
        self.assertEqual({r["arm"] for r in result["groups"]},{"control","treatment"})
        self.assertEqual(sum(row["accepted"] is not None for row in result["records"]),1)
