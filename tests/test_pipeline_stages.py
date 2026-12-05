"""Every stage: one positive, one negative and one boundary case (at least)."""
import csv
import shutil
import tempfile
import unittest
from pathlib import Path

from exceptions import CSVFormatError
from pipeline.acquire import AcquireStage
from pipeline.base import PipelineContext, PipelineStage
from pipeline.clean import CleanStage, clean_name
from pipeline.process import ProcessStage
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage
from tests.helpers import GOOD_CSV, assessment_id, make_db


class StageTestCase(unittest.TestCase):
    def setUp(self):
        self.conn, self.ids = make_db()
        self.ctx = PipelineContext(self.conn, self.ids["class"])

    def tearDown(self):
        self.conn.close()

    def run_stage(self, stage, data):
        return stage.execute(data, self.ctx)


class TestBaseStage(unittest.TestCase):
    def test_run_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            PipelineStage().run([], None)

    def test_execute_turns_errors_into_failed_result(self):
        class Broken(PipelineStage):
            name = "Broken"

            def run(self, data, ctx):
                raise ValueError("boom")
        output, result = Broken().execute([], None)
        self.assertIsNone(output)
        self.assertEqual(result.status, "failed")
        self.assertIn("boom", result.message)


class TestAcquire(StageTestCase):
    def test_positive_wide_to_long(self):
        rows, result = self.run_stage(AcquireStage(), GOOD_CSV)
        self.assertEqual(result.status, "done")
        self.assertEqual(result.rows_in, 3)          # three students
        self.assertEqual(len(rows), 9)              # three scores each
        self.assertEqual(rows[0]["assessment"], "Quiz 1")
        self.assertEqual(rows[0]["row_no"], 2)

    def test_negative_missing_columns(self):
        with self.assertRaises(CSVFormatError):
            AcquireStage().run("id,score\n1,2\n", self.ctx)
        _, result = self.run_stage(AcquireStage(), "id,score\n1,2\n")
        self.assertEqual(result.status, "failed")

    def test_negative_empty_and_header_only(self):
        for text in ("", "student_no,name,Quiz 1\n"):
            with self.assertRaises(CSVFormatError):
                AcquireStage().run(text, self.ctx)

    def test_boundary_short_row_and_bom_bytes(self):
        data = "﻿student_no,name,Quiz 1,Quiz 2\n2023-00001,Cruz\n".encode("utf-8")
        rows, result = self.run_stage(AcquireStage(), data)
        self.assertEqual(result.status, "done")
        self.assertEqual([r["raw"] for r in rows], ["", ""])

    def test_reads_file_path(self):
        folder = Path(tempfile.mkdtemp())
        try:
            path = folder / "s.csv"
            path.write_text(GOOD_CSV, encoding="utf-8")
            rows, result = self.run_stage(AcquireStage(), path)
            self.assertEqual(result.status, "done")
            self.assertEqual(len(rows), 9)
            _, missing = self.run_stage(AcquireStage(), folder / "nope.csv")
            self.assertEqual(missing.status, "failed")
        finally:
            shutil.rmtree(folder)

    def test_wrong_input_type(self):
        _, result = self.run_stage(AcquireStage(), 12345)
        self.assertEqual(result.status, "failed")


class TestValidate(StageTestCase):
    def rows(self, **overrides):
        base = {"row_no": 2, "student_no": "2023-00001", "name": "Cruz, Ana", "assessment": "Quiz 1", "raw": "18"}
        base.update(overrides)
        return base

    def test_positive_keeps_valid_rows(self):
        out, result = self.run_stage(ValidateStage(), [self.rows(), self.rows(assessment="Quiz 2")])
        self.assertEqual((result.rows_in, result.rows_out), (2, 2))
        self.assertEqual(out[1]["assessment"], "Quiz 2")

    def test_negative_rejects_with_reason(self):
        data = [self.rows(raw="25"), self.rows(student_no=""), self.rows(assessment="Quiz 99"),
                self.rows(raw="abc")]
        out, result = self.run_stage(ValidateStage(), data)
        self.assertEqual(out, [])
        self.assertEqual(len(result.errors), 4)
        self.assertTrue(all("reason" in e and e["row"] == 2 for e in result.errors))

    def test_boundary_zero_and_max(self):
        out, _ = self.run_stage(ValidateStage(), [self.rows(raw="0"), self.rows(raw="20")])
        self.assertEqual(len(out), 2)

    def test_wrong_input_type(self):
        _, result = self.run_stage(ValidateStage(), "not a list")
        self.assertEqual(result.status, "failed")


class TestClean(StageTestCase):
    def row(self, n, **kw):
        base = {"row_no": n, "student_no": " 2023-00001 ", "name": " cruz,  ANA ", "assessment": "Quiz  1",
                "raw": "18"}
        base.update(kw)
        return base

    def test_positive_normalizes(self):
        out, _ = self.run_stage(CleanStage(), [self.row(2)])
        self.assertEqual(out[0]["student_no"], "2023-00001")
        self.assertEqual(out[0]["name"], "Cruz, Ana")
        self.assertEqual(out[0]["assessment"], "Quiz 1")
        self.assertEqual(out[0]["raw"], 18.0)

    def test_negative_duplicate_removed_with_set(self):
        out, result = self.run_stage(CleanStage(), [self.row(2), self.row(3, raw="10")])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["raw"], 18.0)  # the first one is kept
        self.assertEqual(len(result.errors), 1)

    def test_boundary_blank_cell_dropped(self):
        out, result = self.run_stage(CleanStage(), [self.row(2, raw="  ")])
        self.assertEqual(out, [])
        self.assertEqual(result.errors, [])

    def test_clean_name_keeps_mixed_case(self):
        self.assertEqual(clean_name("mcArthur, JOSE"), "mcArthur, Jose")


class TestProcess(StageTestCase):
    def cleaned(self, student_no="2023-00001", title="Quiz 1", raw=20.0, name="Student, Number 1"):
        return {"row_no": 2, "student_no": student_no, "name": name, "assessment": title, "raw": raw}

    def test_positive_computes_grades_for_roster(self):
        out, result = self.run_stage(ProcessStage(), [self.cleaned(), self.cleaned(title="Midterm Exam", raw=90)])
        self.assertEqual(result.status, "done")
        self.assertEqual(result.rows_out, 1)  # only student 1 has scores
        grade = out["grades"]["2023-00001"]
        self.assertGreater(grade["initial"], 0)

    def test_negative_bad_criteria_fails_stage(self):
        self.conn.execute("UPDATE components SET weight = 10 WHERE parent_id IS NULL AND name = 'Finals'")
        _, result = self.run_stage(ProcessStage(), [self.cleaned()])
        self.assertEqual(result.status, "failed")
        self.assertIn("100%", result.message)

    def test_boundary_new_student_and_empty_input(self):
        out, _ = self.run_stage(ProcessStage(), [self.cleaned(student_no="2023-00099", name="New, One")])
        self.assertIn("2023-00099", out["names"])
        out, result = self.run_stage(ProcessStage(), [])
        self.assertEqual(result.rows_out, 0)


class TestStore(StageTestCase):
    def processed(self):
        rows = [{"row_no": 2, "student_no": "2023-00099", "name": "New, One", "assessment": "Quiz 1", "raw": 15.0}]
        out, _ = ProcessStage().execute(rows, self.ctx)
        return out

    def test_positive_inserts_student_score_grade(self):
        out, result = self.run_stage(StoreStage(), self.processed())
        self.assertEqual(result.rows_out, 1)
        student = self.conn.execute("SELECT id FROM students WHERE student_no = '2023-00099'").fetchone()
        self.assertIsNotNone(student)
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM grades WHERE student_id = ?",
                                               (student["id"],)).fetchone())

    def test_boundary_update_existing_score(self):
        self.run_stage(StoreStage(), self.processed())
        data = self.processed()
        data["scores"] = [("2023-00099", data["scores"][0][1], 19.0)]
        self.run_stage(StoreStage(), data)
        raw = self.conn.execute("SELECT raw FROM scores WHERE assessment_id = ?",
                                (assessment_id(self.conn, self.ids["class"], "Quiz 1"),)).fetchall()
        self.assertEqual([r["raw"] for r in raw], [19.0])

    def test_negative_wrong_input(self):
        _, result = self.run_stage(StoreStage(), ["not", "a", "dict"])
        self.assertEqual(result.status, "failed")


class TestServe(StageTestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.folder)
        super().tearDown()

    def test_positive_writes_report(self):
        rows = [{"row_no": 2, "student_no": "2023-00001", "name": "S", "assessment": "Quiz 1", "raw": 20.0}]
        processed, _ = ProcessStage().execute(rows, self.ctx)
        stored, _ = StoreStage().execute(processed, self.ctx)
        out, result = self.run_stage(ServeStage(self.folder), stored)
        self.assertEqual(result.status, "done")
        with open(out["report"], encoding="utf-8") as handle:
            lines = list(csv.reader(handle))
        self.assertEqual(lines[0][0], "student_no")
        self.assertEqual(len(lines), 2)

    def test_boundary_no_grades_header_only(self):
        out, result = self.run_stage(ServeStage(self.folder), {"students": 0})
        self.assertEqual(result.rows_out, 0)
        self.assertTrue(Path(out["report"]).exists())

    def test_negative_wrong_input(self):
        _, result = self.run_stage(ServeStage(self.folder), None)
        self.assertEqual(result.status, "failed")


if __name__ == "__main__":
    unittest.main()
