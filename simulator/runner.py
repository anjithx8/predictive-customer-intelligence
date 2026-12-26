import heapq
import logging
from random import Random
from threading import Condition, Lock, Thread
from time import monotonic

from phase2.app import create_app as store_app, PRODUCTS
from .behaviour import TYPES, SPEEDS, journey
from .storage import Storage, Conflict


class Simulator:
    """Concurrent cookie sessions scheduled on a single, bounded writer."""
    def __init__(self, live_path, *, seed=None, interval=.10):
        self.storage = Storage(live_path)
        self.rng = Random(seed)
        self.interval = interval
        self.commands = Lock()
        self.condition = Condition()
        self.thread = None
        self.state = "stopped"
        self.settings = {}
        self.error = None
        self.store = None

    def _start(self, count, speed, kind):
        if type(count) is not int or not 1 <= count <= 100:
            raise ValueError("Choose between 1 and 100 bots.")
        if not isinstance(speed,str) or speed not in SPEEDS:
            raise ValueError("Unknown speed.")
        if not isinstance(kind,str) or (kind != "mixed" and kind not in TYPES):
            raise ValueError("Unknown behaviour.")
        if self.thread and self.thread.is_alive():
            raise Conflict("Stop the current run before starting another.")
        lease = self.storage.lease()
        try:
            self.storage.initialize()
            if self.store is None:
                self.store = store_app(self.storage.path)
            kinds = [list(TYPES)[i % len(TYPES)] if kind=="mixed" else kind for i in range(count)]
            self.rng.shuffle(kinds)
            clients = self.storage.clients(self.store,kinds)
            queue = []
            for (uid,client),profile in zip(clients,kinds):
                rng = Random(self.rng.getrandbits(64))
                steps = journey(profile,rng,SPEEDS[speed])
                heapq.heappush(queue,(monotonic()+rng.uniform(0,.20),uid,client,steps))
            self.settings = dict(count=count,speed=speed,kind=kind)
            self.state = "running"
            self.error = None
            self.thread = Thread(target=self._run,args=(queue,lease),name="strata-bots",daemon=True)
            self.thread.start()
        except Exception:
            self.state = "stopped"
            lease.close()
            raise

    def _run(self, queue, lease):
        next_slot = 0
        try:
            while True:
                with self.condition:
                    if self.state == "stopping":
                        return
                    if self.state == "paused":
                        self.condition.wait()
                        continue
                    wait = max(queue[0][0],next_slot)-monotonic()
                    if wait > 0:
                        self.condition.wait(wait)
                        continue
                    _,uid,client,steps = heapq.heappop(queue)
                    action,item,delay = next(steps)
                    # Hold the control barrier through commit so pause has precise semantics.
                    if action == "reassess":
                        response = client.get("/api/store")
                    else:
                        response = client.post("/api/store",headers={"X-Store":"demo"},
                                               json={"action":action,"item":item})
                    if response.status_code != 200 or response.json["visitor"] != uid:
                        raise RuntimeError(f"Bot {uid} failed {action} (HTTP {response.status_code})")
                    next_slot = monotonic()+self.interval
                    heapq.heappush(queue,(monotonic()+delay,uid,client,steps))
        except Exception as exc:
            logging.exception("Simulation worker failed")
            self.error = str(exc)
        finally:
            lease.close()
            with self.condition:
                self.state = "stopped"
                self.condition.notify_all()

    def _stop(self):
        with self.condition:
            if self.state != "stopped":
                self.state = "stopping"
                self.condition.notify_all()
        if self.thread:
            self.thread.join()
            self.thread = None

    def command(self, command, **args):
        with self.commands:
            if command=="start":
                self._start(args.get("count"),args.get("speed"),args.get("kind"))
            elif command in ("pause","resume"):
                expected,after = ("running","paused") if command=="pause" else ("paused","running")
                with self.condition:
                    if self.state!=expected:
                        raise Conflict(f"Cannot {command} a {self.state} simulation.")
                    self.state = after
                    self.condition.notify_all()
            elif command in ("stop","reset"):
                self._stop()
                if command=="reset":
                    self.storage.clear()
                    self.settings = {}
                    self.error = None
            else:
                raise ValueError("Unknown command.")

    def close(self):
        with self.commands:
            self._stop()

    def status(self):
        with self.condition:
            events,orders,log = self.storage.stats()
            for row in log:
                row["product"] = PRODUCTS[row.pop("item")-1][0]
                row["profile"] = TYPES[row["kind"]]
            return dict(state=self.state,settings=self.settings,
                        active=self.settings.get("count",0) if self.state=="running" else 0,
                        events=events,orders=orders,log=log,error=self.error,
                        profiles=TYPES,delays=SPEEDS,source="simulated")
