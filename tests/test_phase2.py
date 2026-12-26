import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from phase2.app import create_app, WINDOW


class TestStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.temp.name) / "test.db"
        cls.app = create_app(cls.db)
        cls.app.testing = True

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.client = self.app.test_client()

    def action(self, action, item=None, status=200):
        r = self.client.post("/api/store", json=dict(action=action, item=item),
                             headers={"X-Store": "demo"})
        self.assertEqual(r.status_code, status)
        return r.json

    def test_flow(self):
        self.assertEqual(self.client.get("/api/store").json["scores"], {})
        visitor = self.action("view", 1)
        for task in ("purchase_intent", "conversion", "churn"):
            score = visitor["scores"][task]
            self.assertEqual(score["prediction"], int(score["score"] >= score["threshold"]))
        self.action("addtocart", 1)
        self.action("addtocart", 1)
        self.action("addtocart", 2)
        self.assertEqual(self.client.get("/api/store").json["cart"], {"1": 2, "2": 1})
        self.assertEqual(self.app.test_client().get("/api/store").json["cart"], {})
        result = self.action("checkout")
        self.assertEqual(result["cart"], {})
        self.assertEqual(result["features"]["num_transactions"], 2)
        self.assertEqual(result["features"]["total_events"], 6)
        self.action("checkout", status=409)
        with sqlite3.connect(self.db) as db:
            count = db.execute("SELECT count(*) FROM events WHERE transactionid=?",
                               (result["order"],)).fetchone()[0]
            self.assertEqual(count, 2)
        db.close()
        new = self.action("restart")
        self.assertNotEqual(visitor["visitor"], new["visitor"])
        self.assertEqual(new["features"], {})

    def test_validation(self):
        self.action("transaction", 1, 400)
        self.action("view", True, 400)
        self.action("addtocart", 999, 400)
        self.assertEqual(self.client.post("/api/store", json={"action":"checkout"}).status_code, 400)
        self.action("addtocart", 2)
        response = self.action("remove", 2)
        self.assertEqual(response["cart"], {})
        self.assertEqual(response["features"]["total_events"], 1)

    def test_history(self):
        start = 1700000000000
        for offset, sessions, events in [(0,1,1),(1800000,1,2),(3600001,2,3),(WINDOW+4000000,1,1)]:
            with patch("phase2.app.time.time_ns", return_value=(start+offset)*1000000):
                f = self.action("view", 3)["features"]
                self.assertEqual(f["num_sessions"], sessions)
                self.assertEqual(f["total_events"], events)
