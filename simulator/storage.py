"""Only the simulator's private, marked database can be cleared."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import secrets

MAGIC = 0x53494D31
TABLES = ("nba_feedback","nba_assignments","nba_decisions","nba_cart_activity",
          "cart","events","bot_profiles","visitors")


class Conflict(Exception):
    pass


class Storage:
    def __init__(self, live_path):
        self.live = Path(live_path).resolve()
        self.path = self.live.with_name(self.live.name+".bots.sqlite3")
        self.lock_path = self.path.with_suffix(".lease.sqlite3")

    def lease(self):
        # This transaction is on a separate file. A crashed process releases it.
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db = sqlite3.connect(self.lock_path, timeout=0, check_same_thread=False)
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            db.close()
            raise Conflict("Another simulator owns this database.") from exc
        return db

    @contextmanager
    def connect(self, create=False):
        if self.path.is_symlink() or (self.live.exists() and self.path.exists()
                                     and self.path.samefile(self.live)):
            raise Conflict("Refusing an aliased simulator file.")
        if not create and not self.path.exists():
            raise Conflict("Simulator database missing.")
        with closing(sqlite3.connect(self.path,timeout=10)) as db, db:
            marker = db.execute("PRAGMA application_id").fetchone()[0]
            if marker != MAGIC:
                if not create or marker or db.execute("SELECT 1 FROM sqlite_master").fetchone():
                    raise Conflict("Refusing a database without the simulator marker.")
                db.execute("BEGIN IMMEDIATE")
                db.execute(f"PRAGMA application_id={MAGIC}")
                db.execute("CREATE TABLE bot_profiles(visitorid INTEGER PRIMARY KEY, kind TEXT NOT NULL)")
                db.execute("CREATE TABLE visitors(id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE)")
                db.execute("INSERT INTO sqlite_sequence(name,seq) VALUES('visitors',2000000000)")
            elif not db.execute("SELECT 1 FROM sqlite_master WHERE name='bot_profiles'").fetchone():
                raise Conflict("Missing simulator registry.")
            yield db

    def initialize(self):
        with self.connect(create=True):
            pass
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL").fetchone()

    def clients(self, app, kinds):
        clients = []
        with self.connect() as db:
            for kind in kinds:
                token = secrets.token_hex(32)
                uid = db.execute("INSERT INTO visitors(token) VALUES(?)",(token,)).lastrowid
                db.execute("INSERT INTO bot_profiles VALUES(?,?)",(uid,kind))
                client = app.test_client()
                client.set_cookie("store_visitor",token)
                clients.append((uid,client))
        return clients

    def clear(self):
        with closing(self.lease()):
            if not self.path.exists():
                return
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT id FROM visitors EXCEPT SELECT visitorid FROM bot_profiles").fetchone():
                    raise Conflict("Unexpected unregistered visitor. Reset refused.")
                for table in TABLES:
                    db.execute(f"DELETE FROM {table}")

    def stats(self):
        if not self.path.exists():
            return 0,0,[]
        with self.connect() as db:
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='events'").fetchone():
                return 0,0,[]
            events,orders = db.execute("SELECT count(*),count(DISTINCT transactionid) FROM events").fetchone()
            rows = db.execute("""SELECT e.id,e.timestamp,e.visitorid,b.kind,e.event,e.itemid
                FROM events e JOIN bot_profiles b USING(visitorid) ORDER BY e.id DESC LIMIT 60""")
            log = [dict(id=i,time=t,visitor=v,kind=k,event=e,item=p) for i,t,v,k,e,p in rows]
            return events,orders,log
