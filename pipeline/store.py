"""Stage 6 - Store: save students, enrollments, scores and grades in SQLite."""
from pipeline.base import PipelineStage
from services.grade_service import save_grades


class StoreStage(PipelineStage):
    name = "Store"
    description = "Insert or update students, enrollments, scores and grades"

    def run(self, data, ctx):
        if not isinstance(data, dict) or "scores" not in data:
            raise TypeError("Store expects the output of the Process stage")
        conn = ctx.conn
        ids = {}
        for student_no, name in data["names"].items():
            conn.execute("INSERT OR IGNORE INTO students (student_no, name) VALUES (?, ?)", (student_no, name))
            row = conn.execute("SELECT id FROM students WHERE student_no = ?", (student_no,)).fetchone()
            ids[student_no] = row["id"]
            conn.execute("INSERT OR IGNORE INTO enrollments (class_id, student_id) VALUES (?, ?)",
                         (ctx.class_id, row["id"]))
        for student_no, assessment_id, raw in data["scores"]:
            conn.execute(
                """INSERT INTO scores (assessment_id, student_id, raw) VALUES (?, ?, ?)
                   ON CONFLICT (assessment_id, student_id) DO UPDATE SET raw = excluded.raw""",
                (assessment_id, ids[student_no], raw))
        save_grades(conn, ctx.class_id, {ids[no]: grade for no, grade in data["grades"].items()})
        stored = {"class_id": ctx.class_id, "students": len(ids), "scores": len(data["scores"])}
        return stored, len(data["scores"]), len(data["scores"])
