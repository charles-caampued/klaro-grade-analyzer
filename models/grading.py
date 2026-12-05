"""Grading criteria tree and the recursive grade calculator.

Criteria are a tree, for example:

    Midterm 50%                Finals 50%
      Quizzes 30%                Quizzes 30%
      Activities 30%             Activities 30%
      Midterm Exam 40%           Final Exam 40%

A leaf holds assessments (Quiz 1, Quiz 2 ...). A grade is computed with
recursion: a leaf's value is the average of its assessment percentages
(base case); any other node's value is the weighted sum of its children.
"""
from dataclasses import dataclass, field

from exceptions import GradingConfigError

WEIGHT_TOLERANCE = 0.01


@dataclass
class AssessmentItem:
    id: int
    title: str
    max_score: float


@dataclass
class ComponentNode:
    id: int
    name: str
    weight: float
    children: list = field(default_factory=list)
    assessments: list = field(default_factory=list)

    @property
    def is_leaf(self):
        return not self.children


def build_tree(component_rows, assessment_rows, class_name="Final grade"):
    """Turn flat DB rows into a tree. Returns a root node holding the top level."""
    nodes = {}
    for row in component_rows:
        nodes[row["id"]] = ComponentNode(row["id"], row["name"], float(row["weight"]))
    root = ComponentNode(0, class_name, 100.0)
    ordered = sorted(component_rows, key=lambda r: (r["position"] if "position" in r.keys() else 0, r["id"]))
    for row in ordered:
        node = nodes[row["id"]]
        parent = nodes.get(row["parent_id"]) if row["parent_id"] else root
        if parent is None:
            raise GradingConfigError(f"Component '{row['name']}' points to a missing parent")
        parent.children.append(node)
    for row in assessment_rows:
        node = nodes.get(row["component_id"])
        if node is None:
            continue
        node.assessments.append(AssessmentItem(row["id"], row["title"], float(row["max_score"])))
    return root


def validate_weights(node, path=None):
    """Recursively check that children weights add up to 100 at every level."""
    path = path or node.name
    if node.is_leaf:
        return
    total = sum(child.weight for child in node.children)
    if abs(total - 100) > WEIGHT_TOLERANCE:
        raise GradingConfigError(
            f"Weights under '{path}' add up to {total:g}%, not 100%")
    for child in node.children:
        if child.children and child.assessments:
            raise GradingConfigError(
                f"'{child.name}' has sub-components and assessments; move the assessments down")
        validate_weights(child, f"{path} > {child.name}")


class GradeCalculator:
    """Computes one student's grade from the tree and their scores."""

    def __init__(self, tree, transmuter, given_ids=None):
        self._tree = tree
        self._transmuter = transmuter
        # Assessments that at least one student has a score for. Others are
        # "not given yet" and are left out instead of counting as 0 for everyone.
        self._given_ids = given_ids

    def compute(self, node, scores):
        """Recursive. Returns (percentage or None, breakdown dict).

        scores: {assessment_id: raw score}. A missing score counts as 0 when the
        assessment has been given; assessments nobody has taken yet are skipped.
        A component with no assessments yet returns None and its weight is
        shared among its siblings, so a class in progress still gets a grade.
        """
        if node.is_leaf:  # base case
            if not node.assessments:
                return None, {"name": node.name, "weight": node.weight, "value": None,
                              "note": "No assessments yet", "items": []}
            items = []
            percentages = []
            for item in node.assessments:
                if self._given_ids is not None and item.id not in self._given_ids:
                    items.append({"id": item.id, "title": item.title, "raw": None, "max": item.max_score,
                                  "percent": None, "missing": False, "pending": True})
                    continue
                raw = scores.get(item.id)
                missing = raw is None
                raw_value = 0.0 if missing else float(raw)
                pct = raw_value / item.max_score * 100
                percentages.append(pct)
                items.append({"id": item.id, "title": item.title, "raw": None if missing else raw_value,
                              "max": item.max_score, "percent": round(pct, 2), "missing": missing})
            if not percentages:
                return None, {"name": node.name, "weight": node.weight, "value": None,
                              "note": "Not given yet", "items": items}
            value = sum(percentages) / len(percentages)
            return value, {"name": node.name, "weight": node.weight, "value": round(value, 2),
                           "formula": f"average of {len(percentages)} item(s)", "items": items}

        parts = []
        for child in node.children:
            child_value, child_breakdown = self.compute(child, scores)  # recursive step
            parts.append((child, child_value, child_breakdown))

        counted = [(c, v) for c, v, _ in parts if v is not None]
        if not counted:
            return None, {"name": node.name, "weight": node.weight, "value": None,
                          "note": "No assessments yet", "children": [b for _, _, b in parts]}
        weight_with_data = sum(c.weight for c, _ in counted)
        value = sum(v * (c.weight / weight_with_data) for c, v in counted)
        children = []
        for child, child_value, breakdown in parts:
            if child_value is not None:
                share = child.weight / weight_with_data * 100
                breakdown["effective_weight"] = round(share, 2)
                breakdown["contribution"] = round(child_value * child.weight / weight_with_data, 2)
            children.append(breakdown)
        result = {"name": node.name, "weight": node.weight, "value": round(value, 2),
                  "formula": " + ".join(f"{b['name']} {b.get('effective_weight', 0):g}%"
                                        for b in children if b.get("value") is not None),
                  "children": children}
        if weight_with_data < 100 - WEIGHT_TOLERANCE:
            result["note"] = f"Only {weight_with_data:g}% of the weight has scores so far"
        return value, result

    def grade(self, scores):
        validate_weights(self._tree)
        value, breakdown = self.compute(self._tree, scores)
        if value is None:
            return None
        initial = round(min(max(value, 0.0), 100.0), 2)
        transmuted = self._transmuter.transmute(initial)
        return {
            "initial": initial,
            "transmuted": transmuted,
            "remarks": self._transmuter.remarks(transmuted),
            "method": self._transmuter.describe(),
            "breakdown": breakdown,
        }


def count_leaves(node):
    """Recursive helper used by the criteria page."""
    if node.is_leaf:
        return 1
    return sum(count_leaves(child) for child in node.children)
