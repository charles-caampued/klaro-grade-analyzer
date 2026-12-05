"""Base class shared by every pipeline stage."""
import time
from dataclasses import dataclass, field

from exceptions import KlaroError

MAX_LOGGED_ERRORS = 200


@dataclass
class PipelineContext:
    conn: object
    class_id: int
    source_name: str = "upload.csv"


@dataclass
class StageResult:
    stage: str
    status: str = "pending"      # done | failed | skipped
    rows_in: int = 0
    rows_out: int = 0
    errors: list = field(default_factory=list)
    message: str = ""
    ms: float = 0.0

    def to_dict(self):
        return {"stage": self.stage, "status": self.status, "rows_in": self.rows_in,
                "rows_out": self.rows_out, "errors": self.errors[:MAX_LOGGED_ERRORS],
                "error_count": len(self.errors), "message": self.message, "ms": round(self.ms, 2)}


class PipelineStage:
    """Subclasses override run(data, ctx) and return (output, rows_in, rows_out)."""
    name = "stage"
    description = ""

    def __init__(self):
        self._errors = []

    def reject(self, error_dict):
        """Record a rejected row without stopping the stage."""
        self._errors.append(error_dict)

    def run(self, data, ctx):
        raise NotImplementedError(f"{type(self).__name__} must override run()")

    def execute(self, data, ctx):
        """Runs the stage, timing it and turning exceptions into a failed result."""
        self._errors = []
        result = StageResult(stage=self.name)
        started = time.perf_counter()
        output = None
        try:
            output, result.rows_in, result.rows_out = self.run(data, ctx)
        except KlaroError as exc:
            result.status = "failed"
            result.message = str(exc)
        except (TypeError, ValueError) as exc:
            result.status = "failed"
            result.message = f"{type(exc).__name__}: {exc}"
        else:
            result.status = "done"
        finally:
            result.ms = (time.perf_counter() - started) * 1000
            result.errors = list(self._errors)
        return output, result
