import sqlite3
from flask import request, jsonify
from .runner import Simulator
from .storage import Conflict


def install(app, database):
    runner = Simulator(database)
    app.extensions["simulator"] = runner

    @app.route("/api/simulator",methods=["GET","POST"])
    def simulator_api():
        try:
            if request.method=="POST":
                body = request.get_json(silent=True)
                if request.headers.get("X-Strata") != "simulator" or not isinstance(body,dict):
                    return {"error":"Expected a dashboard command."},400
                if body.get("command")=="reset" and body.get("confirm") is not True:
                    return {"error":"Confirm reset of simulated data."},400
                runner.command(body.get("command"),count=body.get("count"),
                               speed=body.get("speed"),kind=body.get("kind"))
            return jsonify(runner.status())
        except ValueError as exc:
            return {"error":str(exc)},400
        except Conflict as exc:
            return {"error":str(exc)},409
        except sqlite3.OperationalError:
            return {"error":"Simulation storage unavailable. Check the local database."},503

    return runner
