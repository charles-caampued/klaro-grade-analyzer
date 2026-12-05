"""Default grading criteria template that a new class can start from."""

# (name, weight, children or assessments). Leaves list (title, max_score).
STANDARD_TEMPLATE = (
    ("Midterm", 50, (
        ("Quizzes", 30, [("Quiz 1", 20), ("Quiz 2", 20)]),
        ("Activities", 30, [("Activity 1", 50), ("Activity 2", 50)]),
        ("Midterm Exam", 40, [("Midterm Exam", 100)]),
    )),
    ("Finals", 50, (
        ("Quizzes", 30, [("Quiz 3", 20), ("Quiz 4", 20)]),
        ("Activities", 30, [("Activity 3", 50), ("Activity 4", 50)]),
        ("Final Exam", 40, [("Final Exam", 100)]),
    )),
)


def apply_template(conn, class_id, template=STANDARD_TEMPLATE, parent_id=None):
    """Recursively inserts a template. Tuples = sub-components, lists = assessments."""
    for position, (name, weight, content) in enumerate(template):
        cur = conn.execute(
            "INSERT INTO components (class_id, parent_id, name, weight, position) VALUES (?, ?, ?, ?, ?)",
            (class_id, parent_id, name, weight, position))
        component_id = cur.lastrowid
        if isinstance(content, tuple):
            apply_template(conn, class_id, content, component_id)
        else:
            for title, max_score in content:
                conn.execute("INSERT INTO assessments (component_id, title, max_score) VALUES (?, ?, ?)",
                             (component_id, title, max_score))
