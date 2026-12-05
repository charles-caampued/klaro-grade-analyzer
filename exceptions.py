"""Custom exceptions used across Klaro.

Each one is raised in a real part of the system and caught where the user
gets a friendly message (pages, REST API or pipeline run log).
"""


class KlaroError(Exception):
    """Base class for every error Klaro raises on purpose."""


class CSVFormatError(KlaroError):
    """The uploaded file is not a usable scores CSV (empty, wrong headers)."""


class RowValidationError(KlaroError):
    """One CSV row breaks a rule. Keeps the row number and the reason."""

    def __init__(self, reason, row_no=None, field=None):
        self.reason = reason
        self.row_no = row_no
        self.field = field
        where = f"Row {row_no}: " if row_no is not None else ""
        super().__init__(f"{where}{reason}")

    def to_dict(self):
        return {"row": self.row_no, "field": self.field, "reason": self.reason}


class GradingConfigError(KlaroError):
    """Grading criteria cannot be used (weights do not add up to 100, etc.)."""


class DuplicateEnrollmentError(KlaroError):
    """The student is already enrolled in this class."""


class ChartServiceError(KlaroError):
    """QuickChart could not return a chart image."""


class NoticeServiceError(KlaroError):
    """The email API could not send a grade notice."""


class ApiError(KlaroError):
    """Raised inside REST endpoints; turned into {"error": ...} JSON."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status
