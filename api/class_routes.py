"""Instructor endpoints: classes, criteria, assessments, roster, scores, imports, grades, stats, notices."""
import secrets
import string

from flask import current_app, jsonify, request

from api import api
from api.helpers import json_body, number, owned_assessment, owned_class, owned_component, text
from auth import api_login_required, current_user
from exceptions import ApiError, DuplicateEnrollmentError, NoticeServiceError
from models.rules import STUDENT_NO_PATTERN
from pipeline.clean import clean_name
from pipeline.run import run_pipeline
from services import email_notice
from services.criteria import apply_template
from services.db import get_db, rows_to_dicts
from services.grade_service import class_grades, load_assessments, load_components, try_recompute
from services.stats import summarize

instructor_only = api_login_required("instructor")
TRANSMUTATIONS = ("table", "base50")


def new_access_code(conn):
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if not conn.execute("SELECT 1 FROM classes WHERE access_code = ?", (code,)).fetchone():
            return code


def class_fields(data):
    fields = {
        "code": text(data, "code", "Subject code", max_len=20),
        "title": text(data, "title", "Descriptive title", min_len=3, max_len=100),
        "section": text(data, "section", "Section", max_len=30),
        "term": text(data, "term", "Term", max_len=40),
        "transmutation": data.get("transmutation", "table"),
    }
    if fields["transmutation"] not in TRANSMUTATIONS:
        raise ApiError("Transmutation must be 'table' or 'base50'", 400)
    return fields


def recompute_response(conn, class_id, payload, status=200):
    count, problem = try_recompute(conn, class_id)
    conn.commit()
    payload["grades_computed"] = count
    if problem:
        payload["warning"] = problem
    return jsonify(payload), status


# ---------------- classes ----------------

@api.get("/classes")
@instructor_only
def list_classes():
    rows = get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM enrollments e WHERE e.class_id = c.id) AS students,
                  (SELECT ROUND(AVG(initial), 2) FROM grades g WHERE g.class_id = c.id) AS average
           FROM classes c WHERE c.instructor_id = ? ORDER BY c.id DESC""", (current_user().id,)).fetchall()
    return jsonify({"classes": rows_to_dicts(rows)})


@api.post("/classes")
@instructor_only
def create_class():
    data = json_body()
    fields = class_fields(data)
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO classes (instructor_id, code, title, section, term, access_code, transmutation)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (current_user().id, fields["code"], fields["title"], fields["section"], fields["term"],
         new_access_code(conn), fields["transmutation"]))
    class_id = cur.lastrowid
    if data.get("use_template", True):
        apply_template(conn, class_id)
    conn.commit()
    row = conn.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
    return jsonify({"class": dict(row)}), 201


@api.get("/classes/<int:class_id>")
@instructor_only
def get_class(class_id):
    row = owned_class(class_id)
    conn = get_db()
    return jsonify({"class": dict(row),
                    "components": rows_to_dicts(load_components(conn, class_id)),
                    "assessments": rows_to_dicts(load_assessments(conn, class_id))})


@api.put("/classes/<int:class_id>")
@instructor_only
def update_class(class_id):
    owned_class(class_id)
    fields = class_fields(json_body())
    conn = get_db()
    conn.execute("UPDATE classes SET code = ?, title = ?, section = ?, term = ?, transmutation = ? WHERE id = ?",
                 (fields["code"], fields["title"], fields["section"], fields["term"],
                  fields["transmutation"], class_id))
    row = conn.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
    return recompute_response(conn, class_id, {"class": dict(row)})


@api.delete("/classes/<int:class_id>")
@instructor_only
def delete_class(class_id):
    owned_class(class_id)
    conn = get_db()
    conn.execute("DELETE FROM classes WHERE id = ?", (class_id,))
    conn.commit()
    return "", 204


# ---------------- grading criteria ----------------

def sibling_total(conn, class_id, parent_id, exclude_id=None):
    row = conn.execute(
        """SELECT COALESCE(SUM(weight), 0) AS total FROM components
           WHERE class_id = ? AND parent_id IS ? AND id IS NOT ?""",
        (class_id, parent_id, exclude_id)).fetchone()
    return row["total"]


@api.get("/classes/<int:class_id>/components")
@instructor_only
def list_components(class_id):
    owned_class(class_id)
    return jsonify({"components": rows_to_dicts(load_components(get_db(), class_id))})


@api.post("/classes/<int:class_id>/components")
@instructor_only
def create_component(class_id):
    owned_class(class_id)
    data = json_body()
    name = text(data, "name", "Component name", max_len=60)
    weight = number(data, "weight", "Weight", minimum=0, maximum=100, exclusive_min=True)
    parent_id = data.get("parent_id") or None
    conn = get_db()
    if parent_id is not None:
        parent = conn.execute("SELECT * FROM components WHERE id = ? AND class_id = ?",
                              (parent_id, class_id)).fetchone()
        if parent is None:
            raise ApiError("Parent component not found in this class", 400)
        if conn.execute("SELECT 1 FROM assessments WHERE component_id = ?", (parent_id,)).fetchone():
            raise ApiError(f"'{parent['name']}' already has assessments; it cannot have sub-components", 409)
    total = sibling_total(conn, class_id, parent_id) + weight
    if total > 100.001:
        raise ApiError(f"Weights at this level would add up to {total:g}%. The most you can add is "
                       f"{100 - (total - weight):g}%", 400)
    position = conn.execute("SELECT COUNT(*) AS n FROM components WHERE class_id = ? AND parent_id IS ?",
                            (class_id, parent_id)).fetchone()["n"]
    cur = conn.execute("INSERT INTO components (class_id, parent_id, name, weight, position) VALUES (?, ?, ?, ?, ?)",
                       (class_id, parent_id, name, weight, position))
    row = conn.execute("SELECT * FROM components WHERE id = ?", (cur.lastrowid,)).fetchone()
    return recompute_response(conn, class_id, {"component": dict(row)}, 201)


@api.put("/components/<int:component_id>")
@instructor_only
def update_component(component_id):
    row = owned_component(component_id)
    data = json_body()
    name = text(data, "name", "Component name", max_len=60, required=False) or row["name"]
    weight = number(data, "weight", "Weight", minimum=0, maximum=100, exclusive_min=True, required=False)
    weight = row["weight"] if weight is None else weight
    conn = get_db()
    total = sibling_total(conn, row["class_id"], row["parent_id"], exclude_id=component_id) + weight
    if total > 100.001:
        raise ApiError(f"Weights at this level would add up to {total:g}%", 400)
    conn.execute("UPDATE components SET name = ?, weight = ? WHERE id = ?", (name, weight, component_id))
    updated = conn.execute("SELECT * FROM components WHERE id = ?", (component_id,)).fetchone()
    return recompute_response(conn, row["class_id"], {"component": dict(updated)})


@api.delete("/components/<int:component_id>")
@instructor_only
def delete_component(component_id):
    row = owned_component(component_id)
    conn = get_db()
    conn.execute("DELETE FROM components WHERE id = ?", (component_id,))
    try_recompute(conn, row["class_id"])
    conn.commit()
    return "", 204


# ---------------- assessments ----------------

@api.get("/classes/<int:class_id>/assessments")
@instructor_only
def list_assessments(class_id):
    owned_class(class_id)
    return jsonify({"assessments": rows_to_dicts(load_assessments(get_db(), class_id))})


def title_taken(conn, class_id, title, exclude_id=None):
    return conn.execute(
        """SELECT 1 FROM assessments a JOIN components c ON c.id = a.component_id
           WHERE c.class_id = ? AND LOWER(a.title) = LOWER(?) AND a.id IS NOT ?""",
        (class_id, title, exclude_id)).fetchone() is not None


@api.post("/classes/<int:class_id>/assessments")
@instructor_only
def create_assessment(class_id):
    owned_class(class_id)
    data = json_body()
    title = text(data, "title", "Assessment title", max_len=60)
    max_score = number(data, "max_score", "Max score", minimum=0, maximum=1000, exclusive_min=True)
    conn = get_db()
    component = conn.execute("SELECT * FROM components WHERE id = ? AND class_id = ?",
                             (data.get("component_id"), class_id)).fetchone()
    if component is None:
        raise ApiError("Pick a component for this assessment", 400)
    if conn.execute("SELECT 1 FROM components WHERE parent_id = ?", (component["id"],)).fetchone():
        raise ApiError(f"'{component['name']}' has sub-components; add the assessment to one of them", 409)
    if title_taken(conn, class_id, title):
        raise ApiError(f"This class already has an assessment called '{title}'", 409)
    cur = conn.execute("INSERT INTO assessments (component_id, title, max_score, taken_on) VALUES (?, ?, ?, ?)",
                       (component["id"], title, max_score, data.get("taken_on")))
    row = conn.execute("SELECT * FROM assessments WHERE id = ?", (cur.lastrowid,)).fetchone()
    return recompute_response(conn, class_id, {"assessment": dict(row)}, 201)


@api.put("/assessments/<int:assessment_id>")
@instructor_only
def update_assessment(assessment_id):
    row = owned_assessment(assessment_id)
    data = json_body()
    title = text(data, "title", "Assessment title", max_len=60, required=False) or row["title"]
    max_score = number(data, "max_score", "Max score", minimum=0, maximum=1000, exclusive_min=True,
                       required=False) or row["max_score"]
    conn = get_db()
    if title_taken(conn, row["class_id"], title, exclude_id=assessment_id):
        raise ApiError(f"This class already has an assessment called '{title}'", 409)
    highest = conn.execute("SELECT MAX(raw) AS m FROM scores WHERE assessment_id = ?",
                           (assessment_id,)).fetchone()["m"]
    if highest is not None and highest > max_score:
        raise ApiError(f"A student already scored {highest:g}; the max score cannot be lower", 409)
    conn.execute("UPDATE assessments SET title = ?, max_score = ? WHERE id = ?", (title, max_score, assessment_id))
    updated = conn.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    return recompute_response(conn, row["class_id"], {"assessment": dict(updated)})


@api.delete("/assessments/<int:assessment_id>")
@instructor_only
def delete_assessment(assessment_id):
    row = owned_assessment(assessment_id)
    conn = get_db()
    conn.execute("DELETE FROM assessments WHERE id = ?", (assessment_id,))
    try_recompute(conn, row["class_id"])
    conn.commit()
    return "", 204


# ---------------- roster ----------------

@api.get("/classes/<int:class_id>/students")
@instructor_only
def list_students(class_id):
    owned_class(class_id)
    rows = get_db().execute(
        """SELECT s.id, s.student_no, s.name, u.email, g.initial, g.transmuted, g.remarks
           FROM enrollments e JOIN students s ON s.id = e.student_id
           LEFT JOIN users u ON u.id = s.user_id
           LEFT JOIN grades g ON g.student_id = s.id AND g.class_id = e.class_id
           WHERE e.class_id = ? ORDER BY s.name""", (class_id,)).fetchall()
    return jsonify({"students": rows_to_dicts(rows)})


@api.post("/classes/<int:class_id>/students")
@instructor_only
def enroll_student(class_id):
    owned_class(class_id)
    data = json_body()
    student_no = text(data, "student_no", "Student number", max_len=20).upper()
    if not STUDENT_NO_PATTERN.match(student_no) or not any(c.isdigit() for c in student_no):
        raise ApiError("Student number must use letters, digits and dashes, like 2023-00123", 400)
    name = clean_name(text(data, "name", "Student name", min_len=3, max_len=80))
    conn = get_db()
    conn.execute("INSERT OR IGNORE INTO students (student_no, name) VALUES (?, ?)", (student_no, name))
    student = conn.execute("SELECT * FROM students WHERE student_no = ?", (student_no,)).fetchone()
    if conn.execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                    (class_id, student["id"])).fetchone():
        raise DuplicateEnrollmentError(f"{student_no} is already enrolled in this class")
    conn.execute("INSERT INTO enrollments (class_id, student_id) VALUES (?, ?)", (class_id, student["id"]))
    return recompute_response(conn, class_id, {"student": dict(student)}, 201)


@api.delete("/classes/<int:class_id>/students/<int:student_id>")
@instructor_only
def unenroll_student(class_id, student_id):
    owned_class(class_id)
    conn = get_db()
    cur = conn.execute("DELETE FROM enrollments WHERE class_id = ? AND student_id = ?", (class_id, student_id))
    if cur.rowcount == 0:
        raise ApiError("Student is not in this class", 404)
    conn.execute("DELETE FROM grades WHERE class_id = ? AND student_id = ?", (class_id, student_id))
    conn.execute("""DELETE FROM scores WHERE student_id = ? AND assessment_id IN (
                      SELECT a.id FROM assessments a JOIN components c ON c.id = a.component_id
                      WHERE c.class_id = ?)""", (student_id, class_id))
    conn.commit()
    return "", 204


# ---------------- scores ----------------

def enrolled_or_404(conn, class_id, student_id):
    if not conn.execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                        (class_id, student_id)).fetchone():
        raise ApiError("Student is not in this class", 404)


@api.put("/assessments/<int:assessment_id>/scores/<int:student_id>")
@instructor_only
def put_score(assessment_id, student_id):
    assessment = owned_assessment(assessment_id)
    data = json_body()
    raw = number(data, "raw", "Score", minimum=0, maximum=assessment["max_score"])
    conn = get_db()
    enrolled_or_404(conn, assessment["class_id"], student_id)
    conn.execute(
        """INSERT INTO scores (assessment_id, student_id, raw) VALUES (?, ?, ?)
           ON CONFLICT (assessment_id, student_id) DO UPDATE SET raw = excluded.raw""",
        (assessment_id, student_id, raw))
    try_recompute(conn, assessment["class_id"])
    conn.commit()
    grade = conn.execute("SELECT initial, transmuted, remarks FROM grades WHERE class_id = ? AND student_id = ?",
                         (assessment["class_id"], student_id)).fetchone()
    return jsonify({"score": {"assessment_id": assessment_id, "student_id": student_id, "raw": raw},
                    "grade": dict(grade) if grade else None})


@api.delete("/assessments/<int:assessment_id>/scores/<int:student_id>")
@instructor_only
def delete_score(assessment_id, student_id):
    assessment = owned_assessment(assessment_id)
    conn = get_db()
    cur = conn.execute("DELETE FROM scores WHERE assessment_id = ? AND student_id = ?", (assessment_id, student_id))
    if cur.rowcount == 0:
        raise ApiError("No score to delete", 404)
    try_recompute(conn, assessment["class_id"])
    conn.commit()
    return "", 204


# ---------------- import (runs the pipeline) ----------------

@api.post("/classes/<int:class_id>/imports")
@instructor_only
def import_scores(class_id):
    owned_class(class_id)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ApiError("Choose a CSV file to upload", 400)
    if not upload.filename.lower().endswith(".csv"):
        raise ApiError("Only .csv files are accepted", 400)
    summary = run_pipeline(get_db(), class_id, upload.read(), source_name=upload.filename[:80])
    if summary["status"] == "failed":
        failed = next(s for s in summary["stages"] if s["status"] == "failed")
        return jsonify({"error": f"{failed['stage']} failed: {failed['message']}", "run": summary}), 400
    return jsonify({"run": summary}), 201


# ---------------- grades, stats, notices ----------------

@api.get("/classes/<int:class_id>/grades")
@instructor_only
def get_grades(class_id):
    owned_class(class_id)
    rows = class_grades(get_db(), class_id)
    grades = [{k: row[k] for k in ("student_id", "student_no", "name", "initial", "transmuted", "remarks",
                                   "computed_at")} for row in rows]
    return jsonify({"grades": grades})


@api.get("/classes/<int:class_id>/stats")
@instructor_only
def get_stats(class_id):
    owned_class(class_id)
    return jsonify({"stats": summarize(class_grades(get_db(), class_id))})


@api.get("/classes/<int:class_id>/notices")
@instructor_only
def list_notices(class_id):
    owned_class(class_id)
    rows = get_db().execute(
        """SELECT n.*, s.name, s.student_no FROM notices n JOIN students s ON s.id = n.student_id
           WHERE n.class_id = ? ORDER BY n.id DESC LIMIT 100""", (class_id,)).fetchall()
    return jsonify({"notices": rows_to_dicts(rows), "email_configured": email_notice.is_configured()})


@api.post("/classes/<int:class_id>/notices")
@instructor_only
def send_notices(class_id):
    class_row = owned_class(class_id)
    data = request.get_json(silent=True) or {}
    wanted = data.get("student_ids")
    if wanted is not None and (not isinstance(wanted, list) or not all(isinstance(i, int) for i in wanted)):
        raise ApiError("student_ids must be a list of numbers", 400)
    conn = get_db()
    rows = conn.execute(
        """SELECT g.*, s.name, u.email FROM grades g JOIN students s ON s.id = g.student_id
           LEFT JOIN users u ON u.id = s.user_id WHERE g.class_id = ?""", (class_id,)).fetchall()
    if wanted is not None:
        wanted_set = set(wanted)
        rows = [r for r in rows if r["student_id"] in wanted_set]
    if not rows:
        raise ApiError("No computed grades to send yet", 400)
    counts = {"sent": 0, "simulated": 0, "failed": 0}
    class_title = f"{class_row['code']} {class_row['title']}"
    for row in rows:
        subject, body = email_notice.build_message(row["name"], class_title, row,
                                                   current_app.config["SITE_URL"])
        try:
            status = email_notice.send_notice(row["email"], row["name"], subject, body)
            detail = "Sent through Brevo" if status == "sent" else "Email API not configured; logged only"
        except NoticeServiceError as exc:
            status, detail = "failed", str(exc)
        counts[status] += 1
        conn.execute("INSERT INTO notices (class_id, student_id, email, status, detail) VALUES (?, ?, ?, ?, ?)",
                     (class_id, row["student_id"], row["email"], status, detail))
    conn.commit()
    return jsonify({"result": counts, "email_configured": email_notice.is_configured()}), 201


