"""The same checks run against the AI slop import and the engineered pipeline.

    python -m unittest discover -s ai-slop -v

Expected: every EngineeredImport test passes; most SlopImport tests fail or error.
This folder is not part of the main test suite (tests/), which must stay green.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["AUTO_SEED"] = "0"

from import_slop import import_scores  # noqa: E402
from pipeline.run import run_pipeline  # noqa: E402
from tests.helpers import make_db  # noqa: E402

HEADER = "student_no,name,Quiz 1,Quiz 2\n"


class ImportChecks:
    """Mixin: subclasses set do_import(conn, class_id, text)."""

    def setUp(self):
        self.conn, self.ids = make_db()

    def tearDown(self):
        self.conn.close()

    def scores(self):
        return [r["raw"] for r in self.conn.execute("SELECT raw FROM scores ORDER BY raw")]

    def safe_import(self, text):
        try:
            self.do_import(self.conn, self.ids["class"], text)
        except Exception as exc:  # the check is: no crash
            self.fail(f"Import crashed: {type(exc).__name__}: {exc}")

    def test_good_file_imports(self):
        self.safe_import(HEADER + "2023-00001,\"Student, Number 1\",18,20\n")
        self.assertEqual(self.scores(), [18.0, 20.0])

    def test_rejects_score_above_max(self):
        self.safe_import(HEADER + "2023-00001,A B,25,20\n")
        self.assertNotIn(25.0, self.scores())

    def test_rejects_negative_score(self):
        self.safe_import(HEADER + "2023-00001,A B,-5,20\n")
        self.assertNotIn(-5.0, self.scores())

    def test_text_score_does_not_crash(self):
        self.safe_import(HEADER + "2023-00001,A B,abc,20\n")

    def test_blank_cell_does_not_crash(self):
        self.safe_import(HEADER + "2023-00001,A B,,20\n")

    def test_duplicate_row_does_not_crash(self):
        self.safe_import(HEADER + "2023-00001,A B,18,20\n2023-00001,A B,18,20\n")

    def test_wrong_header_does_not_crash(self):
        self.safe_import("id,score\n1,2\n")

    def test_name_with_apostrophe_is_stored_safely(self):
        self.safe_import(HEADER + "2023-00050,\"O'Brien, Kim\",10,10\n")
        row = self.conn.execute("SELECT name FROM students WHERE student_no = '2023-00050'").fetchone()
        self.assertIsNotNone(row)


class SlopImport(ImportChecks, unittest.TestCase):
    def do_import(self, conn, class_id, text):
        import_scores(conn, class_id, text)


class EngineeredImport(ImportChecks, unittest.TestCase):
    def do_import(self, conn, class_id, text):
        run_pipeline(conn, class_id, text, "test.csv")


if __name__ == "__main__":
    unittest.main()
