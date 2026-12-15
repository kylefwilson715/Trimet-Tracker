import os
import re
from datetime import date

import psycopg
from dotenv import load_dotenv
from flask import Flask, abort, g, jsonify, request

import stats

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)

app = Flask(__name__)


def cursor():
    """One read-only database connection per request, closed when it ends."""
    if "conn" not in g:
        g.conn = psycopg.connect(DATABASE_URL, autocommit=True)
        g.conn.execute("SET default_transaction_read_only = on")
    return g.conn.cursor()


@app.teardown_appcontext
def close_conn(_exc):
    conn = g.pop("conn", None)
    if conn is not None:
        conn.close()


def choice(name, allowed):
    value = request.args.get(name, "")
    if value not in allowed:
        abort(400, f"{name} must be one of: {', '.join(allowed)}")
    return value


def required(name):
    value = request.args.get(name, "")
    if not value:
        abort(400, f"{name} is required")
    return value


@app.errorhandler(400)
@app.errorhandler(404)
def json_error(err):
    return jsonify(error=err.description), err.code


@app.get("/api/routes")
def get_routes():
    return jsonify(stats.routes(cursor()))


@app.get("/api/routes/<route_id>/directions")
def get_directions(route_id):
    result = stats.directions(cursor(), route_id)
    if result is None:
        abort(404, f"no route {route_id}")
    return jsonify(result)


@app.get("/api/stop-stats")
def get_stop_stats():
    route_id = required("route")
    direction = required("direction")
    if direction not in ("0", "1"):
        abort(400, "direction must be 0 or 1")
    stop_id = required("stop")
    days = choice("days", stats.DAY_TYPES)
    window = choice("window", tuple(stats.WINDOWS))
    return jsonify(stats.stop_stats(cursor(), route_id, int(direction), stop_id, days, window))


@app.get("/api/overview")
def get_overview():
    month = required("month")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        abort(400, "month must look like 2026-12")
    window = choice("window", tuple(stats.WINDOWS))
    month_start = date(int(month[:4]), int(month[5:]), 1)
    return jsonify(stats.overview(cursor(), month_start, window))
