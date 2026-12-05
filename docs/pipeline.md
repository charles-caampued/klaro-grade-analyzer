# Klaro processing pipeline

Scores go through six stages, in order, every time a CSV is imported (from the Import page, the REST API `POST /api/classes/<id>/imports`, or the command line `python -m pipeline.run`). Each stage is its own class in `pipeline/` that inherits from `PipelineStage` (`pipeline/base.py`) and overrides `run()`. `pipeline/run.py` runs them in order, times each one, and saves a log of rows in, rows out and rejected rows to the `pipeline_runs` and `stage_logs` tables and to `logs/pipeline.log`. If a stage fails, the remaining stages are skipped and the database changes are rolled back.

```mermaid
flowchart LR
  A["Acquire<br/>CSV upload"] --> B["Validate<br/>rule classes"]
  B -->|valid rows| C["Clean<br/>trim + dedupe"]
  B -->|invalid rows| X["Rejected rows<br/>with reasons"]
  C --> D["Process<br/>recursive grade + transmute"]
  D --> E[("SQLite")]
  E --> F["Serve<br/>REST API + CSV report"]
  F --> G["Class record, stats<br/>+ QuickChart"]
  F --> H["Grade notices<br/>Brevo email API"]
```

| # | Stage | File | Input | Output | Rejects / fails when |
|---|---|---|---|---|---|
| 1 | Acquire | `pipeline/acquire.py` | CSV text, bytes or a file path (wide layout: `student_no,name,<assessment titles>`) | one dict per score cell: `row_no, student_no, name, assessment, raw` | Fails with `CSVFormatError`: empty file, no header, missing `student_no`/`name`, duplicate columns, no student rows, over 2 MB, not UTF-8 |
| 2 | Validate | `pipeline/validate.py` | rows from Acquire | rows that pass every rule | Rejects a row (with row number and reason) when a required field is empty, the student number has a bad format, the assessment is not in the class, or the score is not a number, negative, or above the max. Uses `RequiredFieldsRule`, `StudentNoFormatRule`, `KnownAssessmentRule`, `ScoreRangeRule` (all subclasses of `Rule`) |
| 3 | Clean | `pipeline/clean.py` | valid rows | tidy rows with `raw` as a float | Trims and title-cases names, upper-cases student numbers, drops blank cells, and drops duplicate (student, assessment) pairs using a set (keeps the first, logs the rest) |
| 4 | Process | `pipeline/process.py` | clean rows | `{names, scores, grades}` | Merges new scores with stored ones and computes each student's grade with the recursive `GradeCalculator`, then transmutes it. Fails with `GradingConfigError` when weights don't add up to 100% |
| 5 | Model | — | — | — | ML projects only; not used in CS-01 |
| 6 | Store | `pipeline/store.py` | Process output | counts of students and scores saved | Inserts/updates students, enrollments, scores and grades using `?` placeholders |
| 7 | Serve | `pipeline/serve.py` | Store output | `data/processed/class_<id>_grades.csv` | Writes the report and clears the chart cache. The REST API and pages read the stored grades |

## Try it

```bash
python -m pipeline.run --class-id 1 --file data/raw/scores_class_01.csv      # clean file
python -m pipeline.run --class-id 1 --file data/raw/scores_with_errors.csv   # shows rejected rows
python -m pipeline.run                                                       # asks for the class and file
```
