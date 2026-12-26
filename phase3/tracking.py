"""Use the caller's SQLite transaction for decisions, assignment and feedback."""
import json
import secrets
from .engine import decide, MINUTE, WEEK

SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_decisions(
 id INTEGER PRIMARY KEY, visitorid INTEGER NOT NULL, created_ms INTEGER NOT NULL,
 expires_ms INTEGER NOT NULL, snapshot TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS nba_history ON nba_decisions(visitorid,id);
CREATE TABLE IF NOT EXISTS nba_feedback(
 decision_id INTEGER NOT NULL, kind TEXT NOT NULL, timestamp_ms INTEGER NOT NULL,
 PRIMARY KEY(decision_id,kind));
CREATE TABLE IF NOT EXISTS nba_assignments(
 visitorid INTEGER NOT NULL, experiment TEXT NOT NULL, arm TEXT NOT NULL,
 holdout_percent INTEGER NOT NULL, assigned_ms INTEGER NOT NULL,
 PRIMARY KEY(visitorid,experiment));
"""


def assignment(db, uid, exp, now):
    if not exp:
        return None
    key = (uid, exp["id"])
    row = db.execute("SELECT arm,holdout_percent,assigned_ms FROM nba_assignments "
                     "WHERE visitorid=? AND experiment=?", key).fetchone()
    if row is None:
        pct = exp["holdout_percent"]
        row = ("control" if secrets.randbelow(100) < pct else "treatment", pct, now)
        db.execute("INSERT INTO nba_assignments VALUES(?,?,?,?,?)", (*key, *row))
    return dict(experiment=exp["id"], arm=row[0], holdout_percent=row[1], assigned_ms=row[2])


def unpack(row):
    key, created, expires, snapshot = row
    return dict(id=key, created_ms=created, expires_ms=expires, **json.loads(snapshot))


def recommend(db, uid, now, cfg, features, scores, cart, history, products):
    latest = db.execute("SELECT max(id) FROM events WHERE visitorid=?", (uid,)).fetchone()[0]
    idle = now - int(history.timestamp.iloc[-1]) if len(history) else 0
    removal = db.execute("SELECT updated_ms FROM nba_cart_activity WHERE visitorid=?", (uid,)).fetchone()
    if removal:
        idle = min(idle, now-removal[0])
    purchased = bool(len(history) and history.event.iloc[-1] == "transaction")
    related = []
    views = history.loc[history.event == "view", "itemid"]
    if len(views):
        group = products[int(views.iloc[-1])-1][1]
        seen = set(history.itemid)
        related = [i for i,p in enumerate(products,1) if p[1] == group and i not in seen]
    since = now - max(WEEK, cfg["cooldown_minutes"] * MINUTE)
    ages = [now-t for (t,) in db.execute(
        "SELECT f.timestamp_ms FROM nba_decisions d JOIN nba_feedback f ON d.id=f.decision_id "
        "WHERE d.visitorid=? AND f.kind='shown' AND f.timestamp_ms>?", (uid,since))]
    chosen = decide(cfg, features, scores, cart, related, purchased, idle, ages)
    arm = assignment(db, uid, cfg["experiment"], now) if chosen["contact"] else None
    proposed = chosen["action"]
    if arm and arm["arm"] == "control":
        chosen.update(action="no_action", contact=False, product_ids=[],
                      explanation="Control assignment withheld the proposed intervention.")
    snapshot = dict(**chosen, proposed=proposed, assignment=arm, policy=cfg,
                    features=features, scores=scores, model_run="run01",
                    event_id=latest, cart={str(k):v for k,v in cart.items()})
    previous = db.execute("SELECT id,created_ms,expires_ms,snapshot FROM nba_decisions "
                          "WHERE visitorid=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    if previous and previous[2] > now:
        last = unpack(previous)
        # Recency and raw scores drift on refresh. Preserve the original decision context.
        keys = ("event_id","cart","policy","action","matches","assignment","product_ids")
        if all(last[k] == snapshot[k] for k in keys) and (
                last["features"].get("total_events") == features.get("total_events")):
            return last
    expires = now + cfg["valid_minutes"] * MINUTE
    data = json.dumps(snapshot, allow_nan=False)
    key = db.execute("INSERT INTO nba_decisions(visitorid,created_ms,expires_ms,snapshot) "
                     "VALUES(?,?,?,?)", (uid, now, expires, data)).lastrowid
    return unpack((key, now, expires, data))


def history_page(db, uid, before):
    rows = db.execute("SELECT id,created_ms,expires_ms,snapshot FROM nba_decisions "
                      "WHERE visitorid=? AND id<? ORDER BY id DESC LIMIT 50", (uid,before))
    results = []
    for row in rows:
        result = unpack(row)
        result["feedback"] = dict(db.execute("SELECT kind,timestamp_ms FROM nba_feedback "
                                              "WHERE decision_id=?", (row[0],)))
        results.append(result)
    return results


def feedback(db, uid, decision_id, kind, now, cfg):
    row = db.execute("SELECT id,created_ms,expires_ms,snapshot FROM nba_decisions "
                     "WHERE visitorid=? AND id=?", (uid,decision_id)).fetchone()
    if not row:
        return {"error": "Decision not found"}, 404
    d = unpack(row)
    prior = dict(db.execute("SELECT kind,timestamp_ms FROM nba_feedback WHERE decision_id=?",
                            (decision_id,)))
    if kind in prior:
        return {"kind":kind, "timestamp_ms":prior[kind]}, 200
    if kind == "shown":
        newest = db.execute("SELECT max(id) FROM nba_decisions WHERE visitorid=?", (uid,)).fetchone()[0]
        if not d["contact"] or newest != decision_id or now >= d["expires_ms"] or d["policy"] != cfg:
            return {"error":"Decision is inactive or not deliverable"}, 409
    elif "shown" not in prior or len(prior) > 1:
        return {"error":"Expected an exposure without a final response"}, 409
    db.execute("INSERT INTO nba_feedback VALUES(?,?,?)", (decision_id,kind,now))
    return {"kind":kind, "timestamp_ms":now}, 201
