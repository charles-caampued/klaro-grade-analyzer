import unittest

from exceptions import RowValidationError
from models.rules import KnownAssessmentRule, RequiredFieldsRule, Rule, ScoreRangeRule, StudentNoFormatRule


def row(**kw):
    base = {"row_no": 2, "student_no": "2023-00001", "name": "Cruz, Ana", "assessment": "Quiz 1", "raw": "18"}
    base.update(kw)
    return base


class TestRules(unittest.TestCase):
    def test_all_rules_share_check_interface(self):
        rules = [RequiredFieldsRule(), StudentNoFormatRule(), KnownAssessmentRule(["Quiz 1"]),
                 ScoreRangeRule({"Quiz 1": 20})]
        for rule in rules:
            self.assertIsInstance(rule, Rule)
            rule.check(row())  # a good row passes every rule

    def test_required_field_missing(self):
        with self.assertRaises(RowValidationError) as ctx:
            RequiredFieldsRule().check(row(name="   "))
        self.assertEqual(ctx.exception.field, "name")
        self.assertEqual(ctx.exception.row_no, 2)

    def test_student_no_format(self):
        StudentNoFormatRule().check(row(student_no="22-LN-0123"))
        for bad in ("2023/001", "ABCDE", "12", "-2023-1"):
            with self.assertRaises(RowValidationError):
                StudentNoFormatRule().check(row(student_no=bad))

    def test_unknown_assessment(self):
        with self.assertRaises(RowValidationError):
            KnownAssessmentRule(["Quiz 1"]).check(row(assessment="Quiz 9"))

    def test_unknown_assessment_blank_cell_is_ignored(self):
        KnownAssessmentRule(["Quiz 1"]).check(row(assessment="Quiz 9", raw=""))

    def test_assessment_match_ignores_case(self):
        KnownAssessmentRule(["Quiz 1"]).check(row(assessment="quiz 1"))

    def test_score_range_boundaries(self):
        rule = ScoreRangeRule({"Quiz 1": 20})
        rule.check(row(raw="0"))
        rule.check(row(raw="20"))
        with self.assertRaises(RowValidationError):
            rule.check(row(raw="20.5"))
        with self.assertRaises(RowValidationError):
            rule.check(row(raw="-1"))

    def test_score_not_a_number(self):
        with self.assertRaises(RowValidationError) as ctx:
            ScoreRangeRule({"Quiz 1": 20}).check(row(raw="abc"))
        self.assertIn("not a number", ctx.exception.reason)

    def test_error_to_dict(self):
        err = RowValidationError("bad", row_no=4, field="raw")
        self.assertEqual(err.to_dict(), {"row": 4, "field": "raw", "reason": "bad"})


if __name__ == "__main__":
    unittest.main()
