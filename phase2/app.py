from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
import time

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory

from phase1.audit import history_features
from phase1.predict import CustomerPredictor
from phase3.engine import policy
from phase3.tracking import SCHEMA, recommend, feedback, history_page

HERE = Path(__file__).resolve().parent
WINDOW = 30 * 86400000
PRODUCTS = [
    ("Relay FM", "Radios", 3490, "A portable AM/FM radio with a folding handle, analog dial and twin speakers."),
    ("Orbit 01", "Headphones", 4990, "Over-ear headphones with padded cups and a flexible headband."),
    ("Tempo Mini", "Players", 2790, "A pocket cassette player with a transparent tape window and wired output."),
    ("Echo S", "Speakers", 3990, "A compact desktop speaker with a woven grille and analog volume control."),
    ("Relay Air", "Radios", 4290, "A rechargeable stereo radio with a carry handle and telescoping antenna."),
    ("Orbit Lite", "Headphones", 2990, "Lightweight headphones with soft cushions and an adjustable frame."),
    ("Tempo Plus", "Players", 3590, "A portable cassette recorder with tactile controls and a built-in microphone."),
    ("Echo D", "Speakers", 5490, "A two-way bookshelf speaker for a desk or listening nook."),
]


def create_app(database=HERE / "local" / "store.sqlite3", policy_path=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1024
    predictor = CustomerPredictor()
    cfg = policy(policy_path)
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS visitors(id INTEGER PRIMARY KEY, token TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS cart(visitorid INTEGER, itemid INTEGER, qty INTEGER,
                                           PRIMARY KEY(visitorid,itemid));
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, timestamp INTEGER,
            visitorid INTEGER, event TEXT, itemid INTEGER, transactionid TEXT);
        CREATE INDEX IF NOT EXISTS timeline ON events(visitorid,timestamp);
        CREATE TABLE IF NOT EXISTS nba_cart_activity(visitorid INTEGER PRIMARY KEY, updated_ms INTEGER);
        """)
        db.executescript(SCHEMA)

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/recommendations")
    @app.route("/api/store", methods=["GET", "POST"])
    def store():
        action, item = None, None
        if request.method == "POST":
            if request.headers.get("X-Store") != "demo" or not request.is_json:
                return {"error": "Expected a store request."}, 400
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                return {"error": "Invalid request."}, 400
            action, item = payload.get("action"), payload.get("item")
            if action not in ("view", "addtocart", "remove", "checkout", "restart"):
                return {"error": "Unknown action."}, 400
            if action in ("view", "addtocart", "remove") and (
                    type(item) is not int or not 1 <= item <= len(PRODUCTS)):
                return {"error": "Unknown product."}, 400

        token = request.cookies.get("store_visitor", "")
        with closing(sqlite3.connect(database, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            visitor = db.execute("SELECT id FROM visitors WHERE token=?", (token,)).fetchone()
            if not visitor or action == "restart":
                token = secrets.token_hex(32)
                uid = db.execute("INSERT INTO visitors(token) VALUES(?)", (token,)).lastrowid
            else:
                uid = visitor[0]
            now = time.time_ns() // 1000000
            order = None

            def cart():
                return dict(db.execute("SELECT itemid,qty FROM cart WHERE visitorid=?", (uid,)))

            def record(kind, product):
                db.execute("INSERT INTO events(timestamp,visitorid,event,itemid,transactionid) "
                           "VALUES(?,?,?,?,?)", (now, uid, kind, product, order))

            if action == "addtocart":
                if cart().get(item, 0) >= 20:
                    return {"error": "Limit of 20 per item."}, 409
                db.execute("INSERT INTO cart VALUES(?,?,1) ON CONFLICT(visitorid,itemid) "
                           "DO UPDATE SET qty=qty+1", (uid, item))
                record(action, item)
            elif action == "view":
                record(action, item)
            elif action == "remove":
                removed = db.execute("DELETE FROM cart WHERE visitorid=? AND itemid=?", (uid, item))
                if removed.rowcount:
                    db.execute("INSERT OR REPLACE INTO nba_cart_activity VALUES(?,?)", (uid,now))
            elif action == "checkout":
                items = cart()
                if not items:
                    return {"error": "Your bag is empty."}, 409
                order = secrets.token_hex(8)
                for product in items:
                    record("transaction", product)
                db.execute("DELETE FROM cart WHERE visitorid=?", (uid,))

            history = pd.read_sql_query(
                "SELECT timestamp,visitorid,event,itemid FROM events WHERE visitorid=? "
                "AND timestamp BETWEEN ? AND ? ORDER BY timestamp,id", db,
                params=(uid, now+1-WINDOW, now))
            features, scores = {}, {}
            if not history.empty:
                cutoff = pd.Timestamp(now+1, unit="ms")
                features = history_features(history, cutoff).iloc[0].to_dict()
                scores = predictor.predict(features)
            contents = cart()
            decision = recommend(db, uid, now, cfg, features, scores, contents, history, PRODUCTS)
            if request.path == "/api/recommendations":
                response = jsonify(decision)
            else:
                response = jsonify(products=PRODUCTS, visitor=uid, cart=contents, order=order,
                                   features=features, scores=scores, recommendation=decision)
            response.set_cookie("store_visitor", token, httponly=True, samesite="Strict",
                                max_age=30*86400)
            response.headers["Cache-Control"] = "no-store"
            return response

    @app.get("/api/recommendations/history")
    @app.post("/api/recommendations/<int:decision_id>/feedback")
    def tracking(decision_id=None):
        before = request.args.get("before", 2**63-1, type=int)
        if not 0 < before < 2**63 or (decision_id is not None and decision_id >= 2**63):
            return {"error":"Invalid identifier"}, 400
        with closing(sqlite3.connect(database, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            visitor = db.execute("SELECT id FROM visitors WHERE token=?",
                                 (request.cookies.get("store_visitor",""),)).fetchone()
            if not visitor:
                return {"error":"Start a visitor first"}, 401
            if decision_id is None:
                return jsonify(history_page(db, visitor[0], before)), 200, {"Cache-Control":"no-store"}
            body = request.get_json(silent=True)
            if (request.headers.get("X-Store") != "demo" or not isinstance(body,dict)
                    or body.get("kind") not in ("shown","accepted","dismissed")):
                return {"error":"Invalid feedback"}, 400
            return feedback(db, visitor[0], decision_id, body["kind"], time.time_ns()//1000000, cfg)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050, threaded=False)
