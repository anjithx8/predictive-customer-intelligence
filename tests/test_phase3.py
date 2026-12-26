import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from phase2.app import create_app
from phase3.engine import decide, policy, MINUTE, WEEK


class Rules(unittest.TestCase):
    def setUp(self):
        self.cfg = policy()

    def choose(self, flags="000", bag=False, minutes=0, ages=(), events=5, paid=False):
        scores = {key:dict(score=.7 if bit=="1" else .69, threshold=.7)
                  for key,bit in zip(("purchase_intent","conversion","churn"), flags)}
        result = decide(self.cfg, {"total_events":events}, scores, bag, [5], paid,
                        minutes*MINUTE, ages)
        self.assertTrue(result["explanation"])
        return result

    def test_actions(self):
        self.assertEqual(self.choose(events=2)["action"], "collect_history")
        self.assertEqual(self.choose()["action"], "no_action")
        self.assertEqual(self.choose("100")["product_ids"], [5])
        self.assertEqual(self.choose("100",True)["action"], "checkout_assistance")
        self.assertEqual(self.choose("001",minutes=1440)["action"], "retention")
        self.assertEqual(self.choose("111",True,1440,paid=True)["action"], "no_action")

    def test_priority_and_limits(self):
        self.assertEqual(self.choose("111",True,1440)["action"], "avoid_discount")
        self.cfg["priority"].reverse()
        self.assertEqual(self.choose("111",True,1440)["action"], "retention")
        self.assertEqual(self.choose("100",ages=[1])["action"], "no_action")
        day = WEEK//7
        self.assertEqual(self.choose("100",ages=[day,2*day,3*day])["action"], "no_action")
        self.assertTrue(self.choose("100",ages=[day,2*day,WEEK])["contact"])


class Tracking(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cfg = policy()
        self.cfg["priority"].remove("cart_reminder")
        self.cfg["priority"].insert(0,"cart_reminder")
        self.clock = patch("time.time_ns",return_value=1700000000000000000)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.headers = {"X-Store":"demo"}

    def start(self):
        path = self.root/"config.json"
        path.write_text(json.dumps(self.cfg))
        self.app = create_app(self.root/"store.db",path)
        self.app.testing = True
        self.client = self.app.test_client()

    def post(self, action, item=1):
        return self.client.post("/api/store",headers=self.headers,
                                json=dict(action=action,item=item)).json["recommendation"]

    def get(self, suffix=""):
        return self.client.get("/api/recommendations"+suffix).json

    def respond(self, key, kind, client=None):
        return (client or self.client).post(f"/api/recommendations/{key}/feedback",
                                             headers=self.headers,json={"kind":kind})

    def advance(self, minutes):
        self.now.return_value += minutes*MINUTE*1000000

    def reminder(self):
        self.assertEqual(self.get()["action"], "collect_history")
        self.post("view")
        self.post("view",2)
        self.post("addtocart")
        self.advance(29)
        self.assertNotEqual(self.get()["action"], "cart_reminder")
        self.advance(1)
        return self.get()

    def test_exposure(self):
        self.start()
        d = self.reminder()
        self.assertEqual(d["action"], "cart_reminder")
        self.assertEqual(set(d["scores"]), {"purchase_intent","conversion","churn"})
        key = d["id"]
        self.assertEqual(self.get()["id"], key)
        self.assertEqual(self.respond(key,"accepted").status_code,409)
        self.assertEqual(self.respond(key,"shown").status_code,201)
        self.assertEqual(self.respond(key,"shown").status_code,200)
        self.assertFalse(self.get()["contact"])
        self.assertEqual(self.respond(key,"accepted").status_code,201)
        self.assertEqual(self.respond(key,"dismissed").status_code,409)
        other = self.app.test_client()
        other.get("/api/store")
        self.assertEqual(self.respond(key,"shown",other).status_code,404)
        logs = self.get("/history")
        self.assertEqual(set(logs[1]["feedback"]), {"shown","accepted"})
        self.assertEqual(self.get("/history?before="+str(key))[0]["id"],key-1)

    def test_expiry_and_checkout(self):
        self.start()
        d = self.reminder()
        self.advance(15)
        self.assertEqual(self.respond(d["id"],"shown").status_code,409)
        next_id = self.get()["id"]
        self.assertNotEqual(self.post("remove")["action"], "cart_reminder")
        self.assertEqual(self.respond(next_id,"shown").status_code,409)
        self.post("addtocart")
        self.assertEqual(self.post("checkout")["action"],"no_action")

    def test_assignment(self):
        self.cfg["experiment"] = {"id":"trial","holdout_percent":20}
        self.start()
        with patch("phase3.tracking.secrets.randbelow",return_value=1):
            d = self.reminder()
        self.assertEqual(d["assignment"]["arm"],"control")
        self.assertEqual(d["proposed"],"cart_reminder")
        self.assertEqual(d["action"],"no_action")
        self.assertEqual(self.respond(d["id"],"shown").status_code,409)
        self.advance(20)
        self.assertEqual(self.get()["assignment"],d["assignment"])
