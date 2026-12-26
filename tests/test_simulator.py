import math
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime,timezone
from random import Random
from itertools import islice

from phase4.app import create_app
from phase2.app import create_app as create_store
from simulator.runner import Simulator
from simulator.behaviour import TYPES,journey
from simulator.storage import Conflict


class Simulation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.live = Path(temp.name)/"store.sqlite3"
        self.app = create_app(self.live)
        self.app.testing = True
        self.sim = self.app.extensions["simulator"]
        self.sim.rng.seed(42)
        self.addCleanup(self.sim.close)
        self.client = self.app.test_client()

    def command(self,command,code=200,**args):
        r=self.client.post("/api/simulator",headers={"X-Strata":"simulator"},
                           json=dict(command=command,**args))
        self.assertEqual(r.status_code,code,r.json)
        return r.json

    def report(self,section,source="simulated",extra=""):
        day=datetime.now(timezone.utc).date().isoformat()
        result=self.client.get(f"/api/{section}?source={source}&start={day}&end={day}"+extra)
        self.assertEqual(result.status_code,200)
        return result.json

    def test_behaviours(self):
        for kind in TYPES:
            seq=list(islice(journey(kind,Random(123),.45),30))
            actions=[a for a,_,_ in seq]
            self.assertTrue(all(t>0 for _,_,t in seq))
            self.assertEqual(actions[0],"view")
            if kind in ("impulsive","loyal"):
                self.assertIn("checkout",actions)
            if kind in ("inactive","abandoner","window"):
                self.assertNotIn("checkout",actions)
            if kind=="abandoner":
                self.assertTrue(any(a=="addtocart" and t>1800 for a,_,t in seq))
            if kind=="inactive":
                self.assertGreater(seq[1][2],1800)

    def test_guards(self):
        for n in (0,101,True,2.5):
            self.command("start",400,count=n,speed="normal",kind="window")
        self.command("start",400,count=1,speed="warp",kind="window")
        self.command("start",400,count=1,speed="fast",kind="other")
        self.command("reset",400)
        self.assertEqual(self.client.post("/api/simulator",json={"command":"stop"}).status_code,400)
        self.command("start",count=2,speed="slow",kind="inactive")
        self.command("start",409,count=2,speed="slow",kind="inactive")
        second=Simulator(self.live)
        self.addCleanup(second.close)
        with self.assertRaises(Conflict):
            second.command("start",count=1,speed="normal",kind="loyal")
        with self.assertRaises(Conflict):
            second.command("reset")
        self.sim.close()
        self.assertIsNone(self.sim.thread)
        second.command("reset")

    def test_foreign_database(self):
        path=self.sim.storage.path
        create_store(path).test_client().get("/api/store")
        original=path.read_bytes()
        self.command("reset",409,confirm=True)
        self.command("start",409,count=1,speed="normal",kind="loyal")
        self.assertEqual(original,path.read_bytes())

    def test_isolation(self):
        shopper=create_store(self.live).test_client()
        shopper.post("/api/store",json={"action":"view","item":2},headers={"X-Store":"demo"})
        original=self.live.read_bytes()
        self.command("start",count=1,speed="fast",kind="window")
        end=time.monotonic()+8
        while not self.sim.status()["events"] and time.monotonic()<end:
            time.sleep(.05)
        self.assertEqual(self.report("overview","live")["counts"],[1,0,0])
        self.assertGreater(self.report("overview")["counts"][0],0)
        self.assertEqual(self.command("reset",confirm=True)["events"],0)
        self.assertEqual(self.report("overview")["totals"],[0,0,0,None])
        self.assertFalse(self.report("actions")["records"])
        self.assertEqual(self.live.read_bytes(),original)

    def test_ramp(self):
        for count in (5,20,50):
            with self.subTest(count=count):
                self.exercise(count)

    def exercise(self,count):
        start=time.monotonic()
        status=self.command("start",count=count,speed="fast",kind="mixed")
        self.assertEqual(status["active"],count)
        while True:
            time.sleep(.2)
            status=self.client.get("/api/simulator").json
            self.assertFalse(status["error"],status)
            with self.sim.storage.connect() as db:
                visitors=db.execute("SELECT COUNT(DISTINCT visitorid) FROM events").fetchone()[0]
                buyers=db.execute("""SELECT count(*) FROM bot_profiles WHERE kind IN ('impulsive','loyal')
                    AND visitorid NOT IN (SELECT visitorid FROM events WHERE event='transaction')""").fetchone()[0]
            if visitors==count and not buyers:
                break
            self.assertLess(time.monotonic()-start,90)
        paused=self.command("pause")
        self.assertEqual(paused["active"],0)
        time.sleep(.35)
        self.assertEqual(self.sim.status()["events"],paused["events"])
        self.command("resume")
        deadline=time.monotonic()+6
        while self.sim.status()["events"]==paused["events"]:
            time.sleep(.1)
            self.assertLess(time.monotonic(),deadline)
        final=self.command("stop")
        self.assertEqual(final["state"],"stopped")
        self.assertIsNone(self.sim.thread)
        with self.sim.storage.connect() as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(db.execute("SELECT count(DISTINCT token) FROM visitors").fetchone()[0],count)
            events=db.execute("SELECT count(*) FROM events").fetchone()[0]
            self.assertEqual(events,final["events"])
            self.assertEqual(db.execute("SELECT count(DISTINCT visitorid) FROM nba_decisions").fetchone()[0],count)
            uid,total=db.execute("SELECT visitorid,count(*) FROM events GROUP BY visitorid ORDER BY count(*) DESC LIMIT 1").fetchone()
        summary=self.report("overview")
        self.assertEqual(summary["totals"][:3],[count,count,final["orders"]])
        self.assertEqual(sum(summary["counts"]),events)
        self.assertEqual(self.report("funnel")["counts"],summary["counts"])
        self.assertGreater(min(summary["counts"]),0)
        customer=self.report("customers",extra=f"&id={uid}")
        self.assertEqual(customer["features"]["total_events"],total)
        self.assertEqual(len(customer["features"]),12)
        self.assertEqual(len(customer["scores"]),3)
        for task,x in customer["scores"].items():
            shap=customer["shap"][task]
            self.assertAlmostEqual(x["score"],1/(1+math.exp(-shap["base"]-sum(shap["values"].values()))),places=5)
        decisions=self.report("actions")["records"]
        self.assertTrue(all(r["reason"] for r in decisions))
        self.assertTrue(any(r["action"]=="no_action" for r in decisions))
        self.assertFalse(self.live.exists())
        print(f"bots={count} events={events} breakdown={summary['counts']} orders={final['orders']} "
              f"decisions={len(decisions)} elapsed={time.monotonic()-start:.2f}s",flush=True)
        self.command("reset",confirm=True)
