"""GET /api/pipeline/runs and /api/pipeline/runs/<id> (instructor's own classes only)."""
import json

from flask import jsonify, request

from api import api
from auth import api_login_required, current_user
from exceptions import ApiError
from services.db import get_db, rows_to_dicts


def run_with_stages(conn, run_row):
    stages = []
    for row in conn.execute("SELECT * FROM stage_logs WHERE run_id = ? ORDER BY position", (run_row["id"],)):
        extra = json.loads(row["errors_json"])
        stages.append({"stage": row["stage"], "status": row["status"], "rows_in": row["rows_in"],
                       "rows_out": row["rows_out"], "ms": row["ms"], "message": extra.get("message", ""),
                       "error_count": extra.get("error_count", 0), "errors": extra.get("errors", [])})
    data = dict(run_row)
    data["stages"] = stages
    return data


def visible_runs_sql():
    return """SELECT r.*, c.code, c.section FROM pipeline_runs r JOIN classes c ON c.id = r.class_id
              WHERE c.instructor_id = ?"""


@api.get("/pipeline/runs")
@api_login_required("instructor")
def list_runs():
    limit = request.args.get("limit", "20")
    if not limit.isdigit() or not 1 <= int(limit) <= 100:
        raise ApiError("limit must be a number from 1 to 100", 400)
    params = [current_user().id]
    sql = visible_runs_sql()
    class_id = request.args.get("class_id")
    if class_id:
        if not class_id.isdigit():
            raise ApiError("class_id must be a number", 400)
        sql += " AND r.class_id = ?"
        params.append(int(class_id))
    rows = get_db().execute(sql + " ORDER BY r.id DESC LIMIT ?", (*params, int(limit))).fetchall()
    return jsonify({"runs": rows_to_dicts(rows)})


@api.get("/pipeline/runs/<int:run_id>")
@api_login_required("instructor")
def get_run(run_id):
    conn = get_db()
    row = conn.execute(visible_runs_sql() + " AND r.id = ?", (current_user().id, run_id)).fetchone()
    if row is None:
        raise ApiError("Pipeline run not found", 404)
    return jsonify({"run": run_with_stages(conn, row)})


@api.get("/pipeline/runs/latest")
@api_login_required("instructor")
def latest_run():
    conn = get_db()
    row = conn.execute(visible_runs_sql() + " ORDER BY r.id DESC LIMIT 1", (current_user().id,)).fetchone()
    if row is None:
        raise ApiError("No pipeline runs yet", 404)
    return jsonify({"run": run_with_stages(conn, row)})
