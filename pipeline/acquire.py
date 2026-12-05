"""Stage 1 - Acquire: read a wide scores CSV and turn it into one row per score.

Input CSV (the layout instructors already use in spreadsheets):

    student_no,name,Quiz 1,Quiz 2,Midterm Exam
    2023-00001,Dela Cruz Juan,18,20,45

Output: [{"row_no": 2, "student_no": "2023-00001", "name": "Dela Cruz Juan",
          "assessment": "Quiz 1", "raw": "18"}, ...]
"""
import csv
import io
from pathlib import Path

from exceptions import CSVFormatError
from pipeline.base import PipelineStage

REQUIRED_COLUMNS = ("student_no", "name")
MAX_FILE_BYTES = 2 * 1024 * 1024


def read_source(source):
    """source can be CSV text, bytes, or a path to a .csv file."""
    if isinstance(source, bytes):
        try:
            return source.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise CSVFormatError("File is not UTF-8 text. Save it as 'CSV UTF-8' and try again") from exc
    if isinstance(source, Path):
        try:
            with open(source, encoding="utf-8-sig", newline="") as handle:
                return handle.read()
        except FileNotFoundError as exc:
            raise CSVFormatError(f"File not found: {source}") from exc
    if isinstance(source, str):
        return source.lstrip("﻿")
    raise TypeError("source must be CSV text, bytes or a pathlib.Path")


class AcquireStage(PipelineStage):
    name = "Acquire"
    description = "Read the uploaded CSV and turn each score cell into a row"

    def run(self, data, ctx):
        text = read_source(data)
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise CSVFormatError("File is larger than 2 MB")
        if not text.strip():
            raise CSVFormatError("The file is empty")

        reader = csv.reader(io.StringIO(text))
        header = next(reader, None)
        if not header:
            raise CSVFormatError("The file has no header row")
        header = [h.strip() for h in header]
        lowered = [h.lower() for h in header]
        missing = [col for col in REQUIRED_COLUMNS if col not in lowered]
        if missing:
            raise CSVFormatError(f"Missing column(s): {', '.join(missing)}. "
                                 "The first row must start with student_no,name")
        if len(set(lowered)) != len(lowered):
            raise CSVFormatError("Two columns have the same name")
        assessment_columns = [(i, h) for i, h in enumerate(header)
                              if h and h.lower() not in REQUIRED_COLUMNS]
        if not assessment_columns:
            raise CSVFormatError("No assessment columns found after student_no and name")

        sn_index = lowered.index("student_no")
        name_index = lowered.index("name")
        rows = []
        record_count = 0
        for line_no, cells in enumerate(reader, start=2):
            if not any(cell.strip() for cell in cells):
                continue  # skip fully blank lines
            record_count += 1
            cells = cells + [""] * (len(header) - len(cells))
            for index, title in assessment_columns:
                rows.append({"row_no": line_no, "student_no": cells[sn_index],
                             "name": cells[name_index], "assessment": title, "raw": cells[index]})
        if record_count == 0:
            raise CSVFormatError("The file has a header but no student rows")
        return rows, record_count, len(rows)
