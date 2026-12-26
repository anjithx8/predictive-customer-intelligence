"""Strata dashboard. Only the isolated simulator accepts writes."""
import csv
import sqlite3
import time
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory, abort

from phase1.data import ROOT,HORIZONS
from phase3.engine import policy
from phase3.tracking import unpack
from simulator.api import install
from .metrics import DAY, archive, historical, overview, prepare
from .customers import inspect, predictor

RUN = ROOT/"artifacts/phase1/run01"
DB = ROOT/"phase2/local/store.sqlite3"


def decisions(db,start,end):
    records = []
    groups = []
    if db:
        feedback = {}
        for key,kind,t in db.execute("""SELECT f.decision_id,f.kind,f.timestamp_ms FROM nba_feedback f
                JOIN nba_decisions d ON d.id=f.decision_id WHERE d.created_ms BETWEEN ? AND ?""",
                                     (start,end)):
            feedback.setdefault(key,{})[kind]=t
        for uid,key,created,expires,snapshot in db.execute("""SELECT visitorid,id,created_ms,expires_ms,snapshot
                FROM nba_decisions WHERE created_ms BETWEEN ? AND ? ORDER BY id DESC""",(start,end)):
            d = unpack((key,created,expires,snapshot))
            fb = feedback.get(key,{})
            arm = d["assignment"] or {}
            records.append(dict(id=key,customer=uid,time=created,expires=expires,
                action=d["action"],reason=d["explanation"],proposed=d["proposed"],
                arm=arm.get("arm","Unassigned"),experiment=arm.get("experiment",""),
                products=", ".join(map(str,d["product_ids"])),version=d["policy"]["version"],
                **{k:fb.get(k) for k in ("shown","accepted","dismissed")}))
        groups = [dict(experiment=e,arm=a,visitors=n) for e,a,n in db.execute(
            "SELECT experiment,arm,count(*) FROM nba_assignments WHERE assigned_ms BETWEEN ? AND ? "
            "GROUP BY experiment,arm",(start,end))]
    return dict(records=records, groups=groups, policy=policy())


def create_app(database=DB):
    app = Flask(__name__)
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1","localhost"]
    app.config["MAX_CONTENT_LENGTH"] = 2048
    simulator = install(app, database)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Frame-Options"]="DENY"
        return response

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder,"index.html")

    @app.get("/curves/<task>")
    def curves(task):
        if task not in HORIZONS:
            abort(404)
        return send_from_directory(RUN,task+"_pr.png")

    @app.get("/api/<section>")
    def report(section):
        now = time.time_ns()//1000000
        if section=="models":
            with (RUN/"comparison.csv").open() as f:
                return jsonify(rows=list(csv.DictReader(f)))
        if section not in ("overview","customers","actions","funnel"):
            abort(404)
        source = request.args.get("source","archive")
        if source not in ("live","archive","simulated"):
            abort(400)
        live = source!="archive"
        if section=="actions" and not live:
            abort(400)
        try:
            start,end = [(date.fromisoformat(request.args[k])-date(1970,1,1)).days for k in ("start","end")]
            query = int(request.args["id"]) if request.args.get("id") else None
            page = int(request.args.get("page",0))
            if not (0<=start<=end<=now//DAY and end-start<366 and 0<=page<=1000000):
                abort(400)
        except (ValueError,KeyError):
            abort(400)
        cutoff = min(now+1,(end+1)*DAY)
        if live:
            target = simulator.storage.path if source=="simulated" else Path(database)
            with closing(sqlite3.connect(target.resolve().as_uri()+"?mode=ro",uri=True)
                         if target.exists() else sqlite3.connect(":memory:")) as db:
                db.execute("BEGIN")
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if section=="actions":
                    return jsonify(decisions(db if "nba_decisions" in tables else None,
                                             start*DAY,cutoff-1))
                frame = prepare(pd.read_sql_query("SELECT * FROM events ORDER BY id",db)
                                if "events" in tables else pd.DataFrame(columns=[
                                    "timestamp","visitorid","event","itemid","transactionid"]))
        else:
            if not (ROOT/"data/raw/events.csv").is_file():
                abort(404)
            if section!="customers":
                return jsonify(historical(start,end,section=="funnel"))
            frame = archive()
        if section=="customers":
            return jsonify(inspect(frame,live,start,cutoff,request.args.get("segment"),query,page))
        return jsonify(overview(frame,start,end,True,section=="funnel"))
    return app


if __name__=="__main__":
    dashboard = create_app()
    try:
        dashboard.run(host="127.0.0.1",port=5051,threaded=False)
    finally:
        dashboard.extensions["simulator"].close()
