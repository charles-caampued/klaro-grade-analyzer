"""Student endpoints: own grades, the computation breakdown, joining a class."""
import json

from flask import jsonify

from api import api
from api.helpers import json_body, text
from auth import api_login_required, current_user
from exceptions import ApiError, DuplicateEnrollmentError
from services.db import get_db, rows_to_dicts

student_only = api_login_required("student")


def my_student_id():
    user = current_user()
    if not user.student_id:
        raise ApiError("Your account is not linked to a student number", 409)
    return user.student_id


@api.get("/me/grades")
@student_only
def my_grades():
    rows = get_db().execute(
        """SELECT c.id AS class_id, c.code, c.title, c.section, c.term,
                  g.initial, g.transmuted, g.remarks, g.computed_at
           FROM enrollments e JOIN classes c ON c.id = e.class_id
           LEFT JOIN grades g ON g.class_id = c.id AND g.student_id = e.student_id
           WHERE e.student_id = ? ORDER BY c.code""", (my_student_id(),)).fetchall()
    return jsonify({"grades": rows_to_dicts(rows)})


@api.get("/me/grades/<int:class_id>")
@student_only
def my_breakdown(class_id):
    conn = get_db()
    student_id = my_student_id()
    if not conn.execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                        (class_id, student_id)).fetchone():
        raise ApiError("You are not enrolled in this class", 404)
    row = conn.execute("SELECT * FROM grades WHERE class_id = ? AND student_id = ?",
                       (class_id, student_id)).fetchone()
    if row is None:
        raise ApiError("No grade has been computed for you in this class yet", 404)
    return jsonify({"grade": {"initial": row["initial"], "transmuted": row["transmuted"],
                              "remarks": row["remarks"], "computed_at": row["computed_at"]},
                    "breakdown": json.loads(row["breakdown_json"])})


@api.post("/me/classes")
@student_only
def join_class():
    code = text(json_body(), "access_code", "Access code", max_len=12).upper()
    conn = get_db()
    class_row = conn.execute("SELECT * FROM classes WHERE access_code = ?", (code,)).fetchone()
    if class_row is None:
        raise ApiError("No class uses that access code", 404)
    student_id = my_student_id()
    if conn.execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                    (class_row["id"], student_id)).fetchone():
        raise DuplicateEnrollmentError("You are already in this class")
    conn.execute("INSERT INTO enrollments (class_id, student_id) VALUES (?, ?)", (class_row["id"], student_id))
    from services.grade_service import try_recompute
    try_recompute(conn, class_row["id"])
    conn.commit()
    return jsonify({"class": {"id": class_row["id"], "code": class_row["code"],
                              "title": class_row["title"]}}), 201
