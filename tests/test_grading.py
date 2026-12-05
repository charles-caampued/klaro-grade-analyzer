import unittest

from exceptions import GradingConfigError
from models.grading import (AssessmentItem, ComponentNode, GradeCalculator, build_tree, count_leaves,
                            validate_weights)
from models.transmute import TableTransmuter


def leaf(id_, name, weight, *items):
    return ComponentNode(id_, name, weight, assessments=[AssessmentItem(*i) for i in items])


def sample_tree():
    midterm = ComponentNode(1, "Midterm", 50, children=[
        leaf(2, "Quizzes", 40, (10, "Quiz 1", 20), (11, "Quiz 2", 20)),
        leaf(3, "Exam", 60, (12, "Midterm Exam", 100)),
    ])
    finals = ComponentNode(4, "Finals", 50, children=[leaf(5, "Final Exam", 100, (13, "Final Exam", 100))])
    return ComponentNode(0, "Class", 100, children=[midterm, finals])


class TestRecursiveCalculator(unittest.TestCase):
    def setUp(self):
        self.calc = GradeCalculator(sample_tree(), TableTransmuter())

    def test_full_scores(self):
        result = self.calc.grade({10: 20, 11: 20, 12: 100, 13: 100})
        self.assertEqual(result["initial"], 100.0)
        self.assertEqual(result["transmuted"], 1.00)
        self.assertEqual(result["remarks"], "PASSED")

    def test_weighted_nested_value(self):
        # Quizzes 75% (15/20, 15/20); Exam 80 -> Midterm 0.4*75 + 0.6*80 = 78; Finals 90 -> 84
        result = self.calc.grade({10: 15, 11: 15, 12: 80, 13: 90})
        self.assertAlmostEqual(result["initial"], 84.0)
        self.assertEqual(result["transmuted"], 2.25)
        midterm = result["breakdown"]["children"][0]
        self.assertAlmostEqual(midterm["value"], 78.0)
        self.assertAlmostEqual(midterm["children"][0]["value"], 75.0)

    def test_missing_score_counts_as_zero(self):
        result = self.calc.grade({10: 20, 12: 100, 13: 100})
        quizzes = result["breakdown"]["children"][0]["children"][0]
        self.assertEqual(quizzes["value"], 50.0)
        self.assertTrue(quizzes["items"][1]["missing"])

    def test_component_without_assessments_is_left_out(self):
        tree = sample_tree()
        tree.children[1].children[0].assessments = []  # Finals has nothing yet
        calc = GradeCalculator(tree, TableTransmuter())
        result = calc.grade({10: 20, 11: 20, 12: 100})
        self.assertEqual(result["initial"], 100.0)
        self.assertIn("note", result["breakdown"])

    def test_no_assessments_at_all_returns_none(self):
        tree = ComponentNode(0, "Class", 100, children=[ComponentNode(1, "Midterm", 100)])
        self.assertIsNone(GradeCalculator(tree, TableTransmuter()).grade({}))

    def test_boundary_exact_passing(self):
        tree = ComponentNode(0, "Class", 100, children=[leaf(1, "Exam", 100, (1, "Exam", 100))])
        result = GradeCalculator(tree, TableTransmuter()).grade({1: 75})
        self.assertEqual(result["transmuted"], 3.00)

    def test_assessment_not_given_yet_is_skipped(self):
        calc = GradeCalculator(sample_tree(), TableTransmuter(), given_ids={10, 11, 12})
        result = calc.grade({10: 20, 11: 20, 12: 100})
        self.assertEqual(result["initial"], 100.0)  # Final Exam not given yet, so Finals is left out
        finals = result["breakdown"]["children"][1]
        self.assertIsNone(finals["value"])

    def test_given_but_missing_counts_as_zero(self):
        calc = GradeCalculator(sample_tree(), TableTransmuter(), given_ids={10, 11, 12, 13})
        result = calc.grade({10: 20, 11: 20, 12: 100})
        self.assertEqual(result["initial"], 50.0)

    def test_count_leaves_recursive(self):
        self.assertEqual(count_leaves(sample_tree()), 3)


class TestValidateWeights(unittest.TestCase):
    def test_valid_tree(self):
        validate_weights(sample_tree())

    def test_bad_top_level(self):
        tree = sample_tree()
        tree.children[0].weight = 60
        with self.assertRaises(GradingConfigError):
            validate_weights(tree)

    def test_bad_nested_level_found_by_recursion(self):
        tree = sample_tree()
        tree.children[0].children[0].weight = 30
        with self.assertRaises(GradingConfigError) as ctx:
            validate_weights(tree)
        self.assertIn("Midterm", str(ctx.exception))

    def test_calculator_refuses_bad_weights(self):
        tree = sample_tree()
        tree.children[1].weight = 10
        with self.assertRaises(GradingConfigError):
            GradeCalculator(tree, TableTransmuter()).grade({})


class TestBuildTree(unittest.TestCase):
    def test_build_from_rows(self):
        components = [
            {"id": 1, "parent_id": None, "name": "Midterm", "weight": 100, "position": 0},
            {"id": 2, "parent_id": 1, "name": "Quizzes", "weight": 100, "position": 0},
        ]
        assessments = [{"id": 5, "component_id": 2, "title": "Quiz 1", "max_score": 20}]
        rows = [_Row(r) for r in components]
        tree = build_tree(rows, [_Row(a) for a in assessments])
        self.assertEqual(tree.children[0].children[0].assessments[0].title, "Quiz 1")

    def test_missing_parent(self):
        rows = [_Row({"id": 2, "parent_id": 99, "name": "Orphan", "weight": 100, "position": 0})]
        with self.assertRaises(GradingConfigError):
            build_tree(rows, [])


class _Row(dict):
    """Acts like sqlite3.Row for build_tree (supports keys())."""


if __name__ == "__main__":
    unittest.main()
