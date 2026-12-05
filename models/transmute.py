"""Transmutation: turns a 0-100 computed grade into the 1.00-5.00 scale.

Two strategies share one interface (polymorphism). The class picks one with
get_transmuter(name) and calls .transmute() without caring which it got.
"""

# (lowest percentage, grade). Checked from the top down. Editable per school.
DEFAULT_TABLE = (
    (97, 1.00), (94, 1.25), (91, 1.50), (88, 1.75), (85, 2.00),
    (82, 2.25), (79, 2.50), (76, 2.75), (75, 3.00),
)
FAILING_GRADE = 5.00
PASSING_LIMIT = 3.00


class Transmuter:
    name = "base"
    label = "Base transmuter"

    def transmute(self, percentage):
        raise NotImplementedError

    def remarks(self, grade):
        return "PASSED" if grade <= PASSING_LIMIT else "FAILED"

    def describe(self):
        return self.label


class TableTransmuter(Transmuter):
    """Looks the percentage up in a table of cut-offs."""
    name = "table"
    label = "Direct table (97-100 = 1.00 ... 75 = 3.00, below 75 = 5.00)"

    def __init__(self, table=DEFAULT_TABLE):
        # Sorted high to low so the first match is the right one.
        self._table = tuple(sorted(table, key=lambda pair: pair[0], reverse=True))

    @property
    def table(self):
        return self._table

    def transmute(self, percentage):
        if percentage is None:
            raise ValueError("percentage is required")
        pct = round(float(percentage), 2)
        if pct < 0 or pct > 100:
            raise ValueError(f"percentage must be 0 to 100, got {pct}")
        grade = FAILING_GRADE
        for cutoff, band_grade in self._table:
            if pct >= cutoff:
                grade = band_grade
                break  # the table is sorted high to low, so the first match wins
        return grade


class Base50Transmuter(TableTransmuter):
    """Base-50 grading: a raw 0% becomes 50%, then the table is applied.

    adjusted = percentage / 2 + 50, so 50% raw -> 75% -> 3.00 (passing).
    """
    name = "base50"
    label = "Base-50 (percentage / 2 + 50, then the table)"

    def adjust(self, percentage):
        return float(percentage) * 0.5 + 50

    def transmute(self, percentage):
        if percentage is None:
            raise ValueError("percentage is required")
        if percentage < 0 or percentage > 100:
            raise ValueError(f"percentage must be 0 to 100, got {percentage}")
        return super().transmute(self.adjust(percentage))


TRANSMUTERS = {cls.name: cls for cls in (TableTransmuter, Base50Transmuter)}


def get_transmuter(name):
    try:
        return TRANSMUTERS[name]()
    except KeyError:
        raise ValueError(f"Unknown transmutation '{name}'") from None
