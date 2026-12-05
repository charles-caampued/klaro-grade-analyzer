"""Loads a class from the database and computes grades for every student.

Used by the Process stage of the pipeline and by the REST API after a score
is edited, so both paths compute grades the same way.
"""
import json

from exceptions import GradingConfigError
from models.grading import GradeCalculator, build_tree, validate_weights
from models.transmute import get_transmuter


def load_class(conn, class_id):
    return conn.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()


def load_components(conn, class_id):
    return conn.execute(
        "SELECT * FROM components WHERE class_id = ? ORDER BY position, id", (class_id,)).fetchall()


def load_assessments(conn, class_id):
    return conn.execute(
        """SELECT a.*, c.name AS component_name FROM assessments a
           JOIN components c ON c.id = a.component_id
           WHERE c.class_id = ? ORDER BY c.position, c.id, a.id""", (class_id,)).fetchall()


def load_tree(conn, class_id):
    class_row = load_class(conn, class_id)
    if class_row is None:
        raise GradingConfigError(f"Class {class_id} does not exist")
    tree = build_tree(load_components(conn, class_id), load_assessments(conn, class_id),
                      class_name=class_row["code"])
    return class_row, tree


def load_roster(conn, class_id):
    return conn.execute(
        """SELECT s.id, s.student_no, s.name, u.email FROM enrollments e
           JOIN students s ON s.id = e.student_id
           LEFT JOIN users u ON u.id = s.user_id
           WHERE e.class_id = ? ORDER BY s.name""", (class_id,)).fetchall()


def load_scores(conn, class_id):
    """Returns {student_id: {assessment_id: raw}}."""
    rows = conn.execute(
        """SELECT sc.student_id, sc.assessment_id, sc.raw FROM scores sc
           JOIN assessments a ON a.id = sc.assessment_id
           JOIN components c ON c.id = a.component_id
           WHERE c.class_id = ?""", (class_id,)).fetchall()
    result = {}
    for row in rows:
        result.setdefault(row["student_id"], {})[row["assessment_id"]] = row["raw"]
    return result


def compute_grades(class_row, tree, student_ids, scores_by_student):
    """Pure computation (no database). Returns {student_id: grade dict or None}."""
    validate_weights(tree)  # fail early even when nobody has scores yet
    given = {aid for scores in scores_by_student.values() for aid in scores}  # set union
    calculator = GradeCalculator(tree, get_transmuter(class_row["transmutation"]), given_ids=given)
    results = {}
    for student_id in student_ids:
        scores = scores_by_student.get(student_id, {})
        # No scores at all yet = no grade yet (not an automatic 5.00).
        results[student_id] = calculator.grade(scores) if scores else None
    return results


def save_grades(conn, class_id, grades):
    for student_id, grade in grades.items():
        if grade is None:
            conn.execute("DELETE FROM grades WHERE class_id = ? AND student_id = ?",
                         (class_id, student_id))
            continue
        conn.execute(
            """INSERT INTO grades (class_id, student_id, initial, transmuted, remarks, breakdown_json, computed_at)
               VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT (class_id, student_id) DO UPDATE SET
                 initial = excluded.initial, transmuted = excluded.transmuted,
                 remarks = excluded.remarks, breakdown_json = excluded.breakdown_json,
                 computed_at = excluded.computed_at""",
            (class_id, student_id, grade["initial"], grade["transmuted"], grade["remarks"],
             json.dumps({"method": grade["method"], "tree": grade["breakdown"]})))


def recompute_class(conn, class_id):
    """Recompute and store every grade of a class. Returns the number computed.

    Raises GradingConfigError when the criteria are incomplete; the caller
    shows that message to the instructor.
    """
    class_row, tree = load_tree(conn, class_id)
    if not tree.children:
        conn.execute("DELETE FROM grades WHERE class_id = ?", (class_id,))
        return 0
    roster = load_roster(conn, class_id)
    grades = compute_grades(class_row, tree, [r["id"] for r in roster], load_scores(conn, class_id))
    save_grades(conn, class_id, grades)
    return sum(1 for g in grades.values() if g is not None)


def try_recompute(conn, class_id):
    """Like recompute_class but returns (count, error message) instead of raising."""
    try:
        return recompute_class(conn, class_id), None
    except GradingConfigError as exc:
        conn.execute("DELETE FROM grades WHERE class_id = ?", (class_id,))
        return 0, str(exc)


def class_grades(conn, class_id):
    return conn.execute(
        """SELECT g.*, s.student_no, s.name FROM grades g JOIN students s ON s.id = g.student_id
           WHERE g.class_id = ? ORDER BY s.name""", (class_id,)).fetchall()
