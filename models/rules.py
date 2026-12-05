"""Validation rules for imported score rows.

Every rule has the same check(row) interface. The Validate stage loops over a
list of rules without knowing which kind each one is (polymorphism).
"""
import re

from exceptions import RowValidationError

STUDENT_NO_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{3,18}[A-Z0-9]$")


class Rule:
    name = "rule"

    def check(self, row):
        raise NotImplementedError

    def fail(self, row, reason, field=None):
        raise RowValidationError(reason, row_no=row.get("row_no"), field=field)


class RequiredFieldsRule(Rule):
    name = "required"

    def __init__(self, fields=("student_no", "name", "assessment")):
        self.fields = fields

    def check(self, row):
        for field_name in self.fields:
            value = row.get(field_name)
            if value is None or not str(value).strip():
                self.fail(row, f"'{field_name}' is empty", field_name)


class StudentNoFormatRule(Rule):
    name = "student_no_format"

    def check(self, row):
        value = str(row.get("student_no", "")).strip().upper()
        if not STUDENT_NO_PATTERN.match(value) or not any(ch.isdigit() for ch in value):
            self.fail(row, f"Student number '{row.get('student_no')}' is not valid "
                           "(use letters, digits and dashes, like 2023-00123)", "student_no")


class KnownAssessmentRule(Rule):
    name = "known_assessment"

    def __init__(self, assessment_titles):
        self.titles = {title.strip().lower() for title in assessment_titles}

    def check(self, row):
        if str(row.get("raw", "")).strip() == "":
            return  # an empty cell under an unknown column is harmless
        title = str(row.get("assessment", "")).strip().lower()
        if title not in self.titles:
            self.fail(row, f"Unknown assessment '{row.get('assessment')}'. "
                           "Add it on the Criteria page first", "assessment")


class ScoreRangeRule(Rule):
    """Score must be a number from 0 up to the assessment's max score."""
    name = "score_range"

    def __init__(self, max_scores):
        self.max_scores = {title.strip().lower(): float(mx) for title, mx in max_scores.items()}

    def check(self, row):
        text = str(row.get("raw", "")).strip()
        if text == "":
            return  # blank cell = not taken yet; skipped by the Clean stage
        try:
            value = float(text)
        except ValueError:
            self.fail(row, f"Score '{text}' is not a number", "raw")
        if value < 0:
            self.fail(row, f"Score {value:g} is negative", "raw")
        limit = self.max_scores.get(str(row.get("assessment", "")).strip().lower())
        if limit is not None and value > limit:
            self.fail(row, f"Score {value:g} is above the max of {limit:g}", "raw")
