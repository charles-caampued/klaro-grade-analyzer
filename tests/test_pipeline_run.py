import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline import run as run_module
from pipeline.run import default_stages, run_pipeline
from pipeline.serve import ServeStage
from tests.helpers import GOOD_CSV, make_db


class TestRunPipeline(unittest.TestCase):
    def setUp(self):
        self.conn, self.ids = make_db()
        self.folder = Path(tempfile.mkdtemp())
        stages = default_stages()
        stages[-1] = ServeStage(self.folder)
        self.stages = stages
        self.log_patch = patch.object(run_module, "LOG_PATH", self.folder / "pipeline.log")
        self.log_patch.start()

    def tearDown(self):
        self.log_patch.stop()
        self.conn.close()
        shutil.rmtree(self.folder)

    def test_full_run_logs_every_stage(self):
        summary = run_pipeline(self.conn, self.ids["class"], GOOD_CSV, "good.csv", self.stages)
        self.assertEqual(summary["status"], "done")
        self.assertEqual([s["stage"] for s in summary["stages"]],
                         ["Acquire", "Validate", "Clean", "Process", "Store", "Serve"])
        self.assertEqual(summary["rows_out"], 9)
        logs = self.conn.execute("SELECT COUNT(*) AS n FROM stage_logs WHERE run_id = ?",
                                 (summary["run_id"],)).fetchone()["n"]
        self.assertEqual(logs, 6)
        self.assertTrue((self.folder / "pipeline.log").exists())

    def test_failed_stage_skips_the_rest_and_rolls_back(self):
        summary = run_pipeline(self.conn, self.ids["class"], "wrong,header\n1,2\n", "bad.csv", self.stages)
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["stages"][0]["status"], "failed")
        self.assertTrue(all(s["status"] == "skipped" for s in summary["stages"][1:]))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) AS n FROM scores").fetchone()["n"], 0)
        run = self.conn.execute("SELECT status FROM pipeline_runs WHERE id = ?", (summary["run_id"],)).fetchone()
        self.assertEqual(run["status"], "failed")

    def test_new_student_is_enrolled(self):
        run_pipeline(self.conn, self.ids["class"], GOOD_CSV, "good.csv", self.stages)
        row = self.conn.execute(
            """SELECT s.name FROM students s JOIN enrollments e ON e.student_id = s.id
               WHERE s.student_no = '2023-00099' AND e.class_id = ?""", (self.ids["class"],)).fetchone()
        self.assertEqual(row["name"], "New, Student")


if __name__ == "__main__":
    unittest.main()
