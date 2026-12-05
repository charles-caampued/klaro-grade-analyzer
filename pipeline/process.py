"""Stage 4 - Process: merge new scores with stored ones and compute every grade."""
from pipeline.base import PipelineStage
from services.grade_service import compute_grades, load_assessments, load_roster, load_scores, load_tree


class ProcessStage(PipelineStage):
    name = "Process"
    description = "Compute each student's grade with the recursive calculator and transmute it"

    def run(self, data, ctx):
        if not isinstance(data, list):
            raise TypeError("Process expects a list of rows")
        class_row, tree = load_tree(ctx.conn, ctx.class_id)
        title_to_id = {a["title"].strip().lower(): a["id"] for a in load_assessments(ctx.conn, ctx.class_id)}

        # Start from what is already stored, keyed by student number.
        roster = load_roster(ctx.conn, ctx.class_id)
        id_to_no = {r["id"]: r["student_no"] for r in roster}
        names = {r["student_no"]: r["name"] for r in roster}
        scores = {id_to_no[sid]: dict(items) for sid, items in load_scores(ctx.conn, ctx.class_id).items()
                  if sid in id_to_no}

        new_scores = []
        for row in data:
            assessment_id = title_to_id[row["assessment"].lower()]
            names.setdefault(row["student_no"], row["name"])
            scores.setdefault(row["student_no"], {})[assessment_id] = row["raw"]
            new_scores.append((row["student_no"], assessment_id, row["raw"]))

        grades = compute_grades(class_row, tree, list(names.keys()), scores)
        output = {"names": names, "scores": new_scores, "grades": grades}
        computed = sum(1 for g in grades.values() if g is not None)
        return output, len(data), computed
