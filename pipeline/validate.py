"""Stage 2 - Validate: check every row against the rules; reject bad rows with a reason."""
from exceptions import RowValidationError
from models.rules import KnownAssessmentRule, RequiredFieldsRule, ScoreRangeRule, StudentNoFormatRule
from pipeline.base import PipelineStage
from services.grade_service import load_assessments


def build_rules(assessment_rows):
    titles = [row["title"] for row in assessment_rows]
    max_scores = {row["title"]: row["max_score"] for row in assessment_rows}
    # Order matters: cheap presence checks first, then format, then lookups.
    return [RequiredFieldsRule(), StudentNoFormatRule(),
            KnownAssessmentRule(titles), ScoreRangeRule(max_scores)]


class ValidateStage(PipelineStage):
    name = "Validate"
    description = "Reject rows with missing fields, bad student numbers, unknown assessments or out-of-range scores"

    def __init__(self, rules=None):
        super().__init__()
        self._rules = rules

    def run(self, data, ctx):
        if not isinstance(data, list):
            raise TypeError("Validate expects a list of rows")
        rules = self._rules or build_rules(load_assessments(ctx.conn, ctx.class_id))
        valid = []
        for row in data:
            try:
                for rule in rules:
                    rule.check(row)  # same call for every kind of rule
            except RowValidationError as exc:
                self.reject(exc.to_dict())
                continue
            valid.append(row)
        return valid, len(data), len(valid)
