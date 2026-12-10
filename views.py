"""HTML pages. Pages read data on the server and change data through the /api endpoints."""
import io
import json

from flask import Blueprint, Response, abort, redirect, render_template, request, send_file, session, url_for

from auth import current_user, page_login_required
from exceptions import ChartServiceError
from exceptions import GradingConfigError
from models.grading import validate_weights
from pipeline.base import PipelineStage
from pipeline.run import default_stages
from pipeline.serve import write_report
from services import email_notice, quickchart
from services.db import BASE_DIR, get_db
from services.grade_service import class_grades, load_assessments, load_roster, load_scores, load_tree
from services.stats import summarize

views = Blueprint("views", __name__)
instructor_page = page_login_required("instructor")
student_page = page_login_required("student")


def instructor_class_or_404(class_id):
    row = get_db().execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
    if row is None or not current_user().can_manage_class(row):
        abort(404)
    return row


def config_problem(tree):
    try:
        validate_weights(tree)
    except GradingConfigError as exc:
        return str(exc)
    if not tree.children:
        return "This class has no grading criteria yet."
    return None


# ---------------- public ----------------

@views.get("/")
def landing():
    video_dir = BASE_DIR / "static" / "video"
    has_video = all((video_dir / f"{name}.mp4").exists() for name in ("idle", "transition", "end"))
    return render_template("landing.html", has_video=has_video)


@views.get("/login")
def login():
    if current_user():
        return redirect(current_user().home_url())
    return render_template("login.html", next_url=request.args.get("next", ""))


@views.get("/register")
def register():
    return render_template("register.html", role=request.args.get("role", "student"))


@views.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("views.landing"))


@views.get("/architecture")
def architecture():
    # docs/architecture.html stays a standalone file for the repo; inside the app
    # we add the same top navigation bar the other pages have.
    html = (BASE_DIR / "docs" / "architecture.html").read_text(encoding="utf-8")
    html = html.replace("<body>", "<body>\n" + render_template("_arch_topbar.html"), 1)
    return Response(html, mimetype="text/html")


@views.get("/compare")
def compare():
    shots = {name: (BASE_DIR / "static" / "compare" / f"{name}.png").exists()
             for name in ("slop-desktop", "slop-phone", "after-desktop", "after-phone")}
    return render_template("compare.html", shots=shots)


# ---------------- instructor ----------------

@views.get("/instructor")
@instructor_page
def instructor_home():
    rows = get_db().execute(
        """SELECT c.*, (SELECT COUNT(*) FROM enrollments e WHERE e.class_id = c.id) AS students,
                  (SELECT ROUND(AVG(initial), 2) FROM grades g WHERE g.class_id = c.id) AS average,
                  (SELECT COUNT(*) FROM grades g WHERE g.class_id = c.id AND g.remarks = 'FAILED') AS failing
           FROM classes c WHERE c.instructor_id = ? ORDER BY c.id DESC""", (current_user().id,)).fetchall()
    return render_template("instructor_home.html", classes=rows)


@views.get("/classes/<int:class_id>")
@instructor_page
def class_record(class_id):
    class_row = instructor_class_or_404(class_id)
    conn = get_db()
    _, tree = load_tree(conn, class_id)
    assessments = load_assessments(conn, class_id)
    grades = {row["student_id"]: row for row in class_grades(conn, class_id)}
    return render_template("class_record.html", cls=class_row, assessments=assessments,
                           roster=load_roster(conn, class_id), scores=load_scores(conn, class_id),
                           grades=grades, problem=config_problem(tree), tab="record")


@views.get("/classes/<int:class_id>/criteria")
@instructor_page
def class_criteria(class_id):
    class_row = instructor_class_or_404(class_id)
    _, tree = load_tree(get_db(), class_id)
    return render_template("class_criteria.html", cls=class_row, tree=tree, problem=config_problem(tree),
                           tab="criteria")


@views.get("/classes/<int:class_id>/settings")
@instructor_page
def class_settings(class_id):
    class_row = instructor_class_or_404(class_id)
    _, tree = load_tree(get_db(), class_id)
    return render_template("class_settings.html", cls=class_row, problem=config_problem(tree),
                           tab="settings")


@views.get("/classes/<int:class_id>/import")
@instructor_page
def class_import(class_id):
    class_row = instructor_class_or_404(class_id)
    titles = [a["title"] for a in load_assessments(get_db(), class_id)]
    return render_template("class_import.html", cls=class_row, titles=titles,
                           stages=default_stages(), tab="import")


@views.get("/classes/<int:class_id>/template.csv")
@instructor_page
def class_template(class_id):
    instructor_class_or_404(class_id)
    conn = get_db()
    titles = [a["title"] for a in load_assessments(conn, class_id)]
    lines = [",".join(["student_no", "name"] + titles)]
    for student in load_roster(conn, class_id):
        name = student["name"].replace('"', "")
        lines.append(",".join([student["student_no"], f'"{name}"'] + [""] * len(titles)))
    return Response("\n".join(lines) + "\n", mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=class_{class_id}_template.csv"})


@views.get("/classes/<int:class_id>/stats")
@instructor_page
def class_stats(class_id):
    class_row = instructor_class_or_404(class_id)
    conn = get_db()
    grades = class_grades(conn, class_id)
    notices = conn.execute(
        """SELECT n.*, s.name FROM notices n JOIN students s ON s.id = n.student_id
           WHERE n.class_id = ? ORDER BY n.id DESC LIMIT 15""", (class_id,)).fetchall()
    return render_template("class_stats.html", cls=class_row, stats=summarize(grades), grades=grades,
                           notices=notices, email_configured=email_notice.is_configured(), tab="stats")


@views.get("/classes/<int:class_id>/chart.png")
@instructor_page
def class_chart(class_id):
    class_row = instructor_class_or_404(class_id)
    stats = summarize(class_grades(get_db(), class_id))
    config = quickchart.distribution_config(stats["distribution"],
                                            f"{class_row['code']} {class_row['section']} - grade distribution")
    try:
        png = quickchart.get_chart_png(config)
    except ChartServiceError as exc:
        return Response(str(exc), status=503, mimetype="text/plain")
    return send_file(io.BytesIO(png), mimetype="image/png", max_age=300)


@views.get("/classes/<int:class_id>/report.csv")
@instructor_page
def class_report(class_id):
    class_row = instructor_class_or_404(class_id)
    path, _ = write_report(get_db(), class_id)
    return send_file(path, mimetype="text/csv", as_attachment=True,
                     download_name=f"{class_row['code'].replace(' ', '')}_{class_row['section']}_grades.csv")


# ---------------- pipeline page ----------------

@views.get("/pipeline")
@instructor_page
def pipeline_page():
    conn = get_db()
    base = """SELECT r.*, c.code, c.section FROM pipeline_runs r JOIN classes c ON c.id = r.class_id
              WHERE c.instructor_id = ?"""
    runs = conn.execute(base + " ORDER BY r.id DESC LIMIT 15", (current_user().id,)).fetchall()
    run_id = request.args.get("run", type=int)
    selected = None
    if run_id:
        selected = conn.execute(base + " AND r.id = ?", (current_user().id, run_id)).fetchone()
    elif runs:
        selected = runs[0]
    stages = []
    if selected:
        for row in conn.execute("SELECT * FROM stage_logs WHERE run_id = ? ORDER BY position", (selected["id"],)):
            extra = json.loads(row["errors_json"])
            stages.append({**dict(row), **extra})
    descriptions = {stage.name: stage.description for stage in default_stages()}
    return render_template("pipeline.html", runs=runs, selected=selected, stages=stages,
                           descriptions=descriptions, base_class=PipelineStage.__name__)


# ---------------- student ----------------

@views.get("/student")
@student_page
def student_home():
    user = current_user()
    rows = get_db().execute(
        """SELECT c.*, g.initial, g.transmuted, g.remarks FROM enrollments e
           JOIN classes c ON c.id = e.class_id
           LEFT JOIN grades g ON g.class_id = c.id AND g.student_id = e.student_id
           WHERE e.student_id = ? ORDER BY c.code""", (user.student_id or 0,)).fetchall()
    return render_template("student_home.html", classes=rows)


@views.get("/student/classes/<int:class_id>")
@student_page
def student_breakdown(class_id):
    user = current_user()
    conn = get_db()
    class_row = conn.execute(
        """SELECT c.*, u.name AS instructor FROM classes c JOIN users u ON u.id = c.instructor_id
           JOIN enrollments e ON e.class_id = c.id WHERE c.id = ? AND e.student_id = ?""",
        (class_id, user.student_id or 0)).fetchone()
    if class_row is None:
        abort(404)
    grade = conn.execute("SELECT * FROM grades WHERE class_id = ? AND student_id = ?",
                         (class_id, user.student_id)).fetchone()
    detail = json.loads(grade["breakdown_json"]) if grade else None
    return render_template("student_breakdown.html", cls=class_row, grade=grade, detail=detail)


@views.app_errorhandler(404)
def not_found(_exc):
    if request.path.startswith("/api/"):
        return {"error": "Not found"}, 404
    return render_template("error.html", code=404, message="That page does not exist."), 404


@views.app_errorhandler(500)
def server_error(_exc):
    if request.path.startswith("/api/"):
        return {"error": "Something went wrong on the server"}, 500
    return render_template("error.html", code=500, message="Something went wrong on our side."), 500


@views.app_errorhandler(413)
def too_large(_exc):
    if request.path.startswith("/api/"):
        return {"error": "File is larger than 2 MB"}, 413
    return render_template("error.html", code=413, message="That file is too large (2 MB max)."), 413
