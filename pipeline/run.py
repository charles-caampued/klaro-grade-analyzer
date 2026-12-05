"""Runs the pipeline stages in order and logs each one.

Command line:
    python -m pipeline.run --class-id 1 --file data/raw/scores_class_01.csv
    python -m pipeline.run            (asks for the class and file)
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pipeline.acquire import AcquireStage
from pipeline.base import PipelineContext
from pipeline.clean import CleanStage
from pipeline.process import ProcessStage
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "pipeline.log"


def default_stages():
    return [AcquireStage(), ValidateStage(), CleanStage(), ProcessStage(), StoreStage(), ServeStage()]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def append_log(summary, log_path=None):
    log_path = log_path or LOG_PATH
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(summary) + "\n")
    except OSError:
        pass  # logging must never break an import


def run_pipeline(conn, class_id, source, source_name="upload.csv", stages=None):
    """Runs every stage; stops at the first failure. Returns a summary dict."""
    stages = stages or default_stages()
    ctx = PipelineContext(conn=conn, class_id=class_id, source_name=source_name)
    started = now()
    results = []
    data = source
    failed = False
    for stage in stages:
        if failed:
            results.append({"stage": stage.name, "status": "skipped", "rows_in": 0, "rows_out": 0,
                            "errors": [], "error_count": 0, "message": "Skipped after a failed stage",
                            "ms": 0})
            continue
        data, result = stage.execute(data, ctx)
        results.append(result.to_dict())
        if result.status == "failed":
            failed = True

    status = "failed" if failed else "done"
    rows_in = results[0]["rows_in"] if results else 0
    stored = next((r for r in results if r["stage"] == "Store"), None)
    rows_out = stored["rows_out"] if stored else 0
    if failed:
        conn.rollback()  # nothing half-written; the run log below is still saved
    finished = now()
    cur = conn.execute(
        """INSERT INTO pipeline_runs (class_id, source, status, rows_in, rows_out, started_at, finished_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (class_id, source_name, status, rows_in, rows_out, started, finished))
    run_id = cur.lastrowid
    for position, result in enumerate(results, start=1):
        conn.execute(
            """INSERT INTO stage_logs (run_id, position, stage, status, rows_in, rows_out, errors_json, ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, position, result["stage"], result["status"], result["rows_in"], result["rows_out"],
             json.dumps({"errors": result["errors"], "message": result["message"],
                         "error_count": result["error_count"]}), result["ms"]))
    conn.commit()

    summary = {"run_id": run_id, "class_id": class_id, "source": source_name, "status": status,
               "rows_in": rows_in, "rows_out": rows_out, "started_at": started,
               "finished_at": finished, "stages": results}
    append_log({k: v for k, v in summary.items() if k != "stages"} |
               {"stages": [{k: r[k] for k in ("stage", "status", "rows_in", "rows_out", "error_count", "ms")}
                           for r in results]})
    return summary


def print_summary(summary):
    print(f"\nRun #{summary['run_id']} - {summary['status'].upper()} ({summary['source']})")
    print(f"{'Stage':<10} {'Status':<8} {'In':>6} {'Out':>6} {'Errors':>7} {'ms':>8}")
    for r in summary["stages"]:
        print(f"{r['stage']:<10} {r['status']:<8} {r['rows_in']:>6} {r['rows_out']:>6} "
              f"{r['error_count']:>7} {r['ms']:>8.1f}")
        if r["message"] and r["status"] == "failed":
            print(f"   -> {r['message']}")
        for err in r["errors"][:5]:
            print(f"   - row {err.get('row')}: {err.get('reason')}")
        if r["error_count"] > 5:
            print(f"   ... {r['error_count'] - 5} more")


def ask_class_id(conn):
    classes = conn.execute("SELECT id, code, section FROM classes ORDER BY id").fetchall()
    for row in classes[:30]:
        print(f"  {row['id']:>3}  {row['code']} {row['section']}")
    while True:
        answer = input("Class id (blank to quit): ").strip()
        if answer == "":
            return None
        if not answer.isdigit():
            print("Please type a number.")
            continue
        if any(row["id"] == int(answer) for row in classes):
            return int(answer)
        print("No class with that id.")


def main(argv=None):
    from dotenv import load_dotenv
    from services.db import connect, init_db, is_empty

    load_dotenv()
    parser = argparse.ArgumentParser(description="Run the Klaro scores pipeline")
    parser.add_argument("--class-id", type=int)
    parser.add_argument("--file", type=Path)
    args = parser.parse_args(argv)

    conn = connect()
    init_db(conn)
    if is_empty(conn):
        print("Database is empty; loading sample data first (python -m scripts.seed).")
        from scripts.seed import seed
        seed(conn)

    class_id = args.class_id or ask_class_id(conn)
    if class_id is None:
        return 0
    path = args.file
    if path is None:
        default = Path("data/raw") / f"scores_class_{class_id:02d}.csv"
        typed = input(f"CSV file [{default}]: ").strip()
        path = Path(typed) if typed else default
    summary = run_pipeline(conn, class_id, path, source_name=path.name)
    print_summary(summary)
    conn.close()
    return 0 if summary["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
