"""Stage 7 - Serve: write the grade report CSV and refresh the chart cache.

The REST API (/api/classes/<id>/grades) and the pages read the stored grades.
"""
import csv
from pathlib import Path

from pipeline.base import PipelineStage
from services import quickchart
from services.grade_service import class_grades

PROCESSED_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"


def write_report(conn, class_id, folder=PROCESSED_DIR):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"class_{class_id}_grades.csv"
    rows = class_grades(conn, class_id)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["student_no", "name", "computed_grade", "transmuted_grade", "remarks"])
        for row in rows:
            writer.writerow([row["student_no"], row["name"], f"{row['initial']:.2f}",
                             f"{row['transmuted']:.2f}", row["remarks"]])
    return path, len(rows)


class ServeStage(PipelineStage):
    name = "Serve"
    description = "Write the grade report to data/processed and refresh the chart cache"

    def __init__(self, folder=PROCESSED_DIR):
        super().__init__()
        self._folder = folder

    def run(self, data, ctx):
        if not isinstance(data, dict):
            raise TypeError("Serve expects the output of the Store stage")
        path, count = write_report(ctx.conn, ctx.class_id, self._folder)
        quickchart.clear_cache()
        return {"report": str(path), "grades": count}, data.get("students", 0), count
