"""Loads realistic made-up sample data. Safe to run again (it starts fresh).

    python -m scripts.seed

Creates 20 instructors, 45 student accounts, 22 classes with criteria and
assessments, writes one scores CSV per class to data/raw/ and imports each
one through the real pipeline. All passwords are hashed.
Test password for every sample account: Password123!
"""
import csv
import random
import string
from pathlib import Path

from models.user import User
from pipeline.run import run_pipeline
from services.criteria import STANDARD_TEMPLATE, apply_template
from services.db import connect, init_db

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
SAMPLE_PASSWORD = "Password123!"

FIRST = ["Juan", "Maria", "Jose", "Ana", "Mark", "Kristine", "John Paul", "Angelica", "Carlo", "Jasmine",
         "Paolo", "Bea", "Miguel", "Camille", "Rafael", "Nicole", "Andrei", "Patricia", "Joshua", "Erika",
         "Gabriel", "Princess", "Kevin", "Shiela", "Renz", "Aira", "Christian", "Joy", "Daniel", "Kyla"]
LAST = ["Dela Cruz", "Santos", "Reyes", "Garcia", "Mendoza", "Bautista", "Villanueva", "Ramos", "Castillo",
        "Aquino", "Fernandez", "Soriano", "De Guzman", "Manalo", "Navarro", "Tolentino", "Pascual", "Cabrera",
        "Salazar", "Domingo", "Ferrer", "Gonzales", "Rosario", "Ocampo", "Valdez"]
SUBJECTS = [("ELEC 4", "Python Programming"), ("ELEC 3", "Node.js Development"),
            ("SIA 101", "System Integration and Architecture"), ("IAS 102", "Information Assurance and Security"),
            ("SA 101", "System Administration"), ("CAP 102", "Capstone Project 2"),
            ("IM 101", "Information Management"), ("NET 102", "Networking 2"),
            ("WEB 101", "Web Systems and Technologies"), ("HCI 101", "Human Computer Interaction"),
            ("QM 101", "Quantitative Methods"), ("PT 101", "Platform Technologies")]
SECTIONS = ["IV-BSIT-A", "IV-BSIT-B", "IV-BSIT-C", "III-BSIT-A", "III-BSIT-B"]
TERM = "1st Sem 2026-2027"
INSTRUCTOR_COUNT = 20
STUDENT_COUNT = 45
CLASS_COUNT = 22
CLASS_SIZE = 20


def unique_names(rng, count):
    names = set()
    while len(names) < count:
        names.add(f"{rng.choice(LAST)}, {rng.choice(FIRST)}")
    return sorted(names)


def leaf_assessments(template=STANDARD_TEMPLATE):
    """Recursively lists (title, max) of every assessment in the template."""
    items = []
    for _name, _weight, content in template:
        if isinstance(content, tuple):
            items.extend(leaf_assessments(content))
        else:
            items.extend(content)
    return items


def access_code(rng):
    return "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(6))


def write_class_csv(rng, path, students, assessments, finals_done=True):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["student_no", "name"] + [title for title, _ in assessments])
        for student_no, name in students:
            ability = min(max(rng.gauss(0.83, 0.08), 0.45), 0.99)
            row = [student_no, name]
            for title, max_score in assessments:
                if not finals_done and title in ("Quiz 4", "Activity 4", "Final Exam"):
                    row.append("")
                    continue
                pct = min(max(rng.gauss(ability, 0.07), 0.2), 1.0)
                row.append(f"{round(pct * max_score)}")
            writer.writerow(row)


def seed(conn=None, raw_dir=RAW_DIR, verbose=True):
    own = conn is None
    conn = conn or connect()
    init_db(conn)
    rng = random.Random(2026)
    for table in ("notices", "stage_logs", "pipeline_runs", "grades", "scores", "assessments",
                  "components", "enrollments", "classes", "students", "users"):
        conn.execute(f"DELETE FROM {table}")  # table names are constants, not user input
    conn.execute("DELETE FROM sqlite_sequence")

    instructor_ids = []
    for n, name in enumerate(unique_names(rng, INSTRUCTOR_COUNT), start=1):
        last, first = name.split(", ")
        cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES ('instructor', ?, ?, ?)",
                           (f"{first} {last}", f"instructor{n}@klaro.test", User.hash_password(SAMPLE_PASSWORD)))
        instructor_ids.append(cur.lastrowid)

    students = []
    for n, name in enumerate(unique_names(rng, STUDENT_COUNT), start=1):
        student_no = f"2023-{n:05d}"
        last, first = name.split(", ")
        cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES ('student', ?, ?, ?)",
                           (f"{first} {last}", f"student{n}@klaro.test", User.hash_password(SAMPLE_PASSWORD)))
        conn.execute("INSERT INTO students (student_no, name, user_id) VALUES (?, ?, ?)",
                     (student_no, name, cur.lastrowid))
        students.append((student_no, name))
    conn.commit()

    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    assessments = leaf_assessments()
    class_ids = []
    for n in range(1, CLASS_COUNT + 1):
        code, title = SUBJECTS[(n - 1) % len(SUBJECTS)]
        section = SECTIONS[(n - 1) // len(SUBJECTS) % len(SECTIONS)] if n > len(SUBJECTS) else SECTIONS[0]
        instructor_id = instructor_ids[(n - 1) % INSTRUCTOR_COUNT]
        cur = conn.execute(
            """INSERT INTO classes (instructor_id, code, title, section, term, access_code, transmutation)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (instructor_id, code, title, section, TERM, access_code(rng), "base50" if n % 5 == 0 else "table"))
        class_id = cur.lastrowid
        class_ids.append(class_id)
        apply_template(conn, class_id)
        conn.commit()

        roster = rng.sample(students[1:], CLASS_SIZE - 1)
        if n <= 6:
            roster = [students[0]] + roster   # student1 has several classes to show
        else:
            roster = rng.sample(students, CLASS_SIZE)
        path = raw_dir / f"scores_class_{class_id:02d}.csv"
        write_class_csv(rng, path, sorted(roster, key=lambda s: s[1]), assessments, finals_done=n % 4 != 0)
        summary = run_pipeline(conn, class_id, path, source_name=path.name)
        if verbose:
            print(f"class {class_id:>2} {code:<8} {summary['status']:<6} {summary['rows_out']} scores")

    write_error_sample(raw_dir, students)

    # Sample grade notices (simulated, no email is sent while seeding).
    for class_id in class_ids[:3]:
        rows = conn.execute(
            """SELECT g.student_id, u.email FROM grades g JOIN students s ON s.id = g.student_id
               LEFT JOIN users u ON u.id = s.user_id WHERE g.class_id = ? LIMIT 8""", (class_id,)).fetchall()
        for row in rows:
            conn.execute("INSERT INTO notices (class_id, student_id, email, status, detail) VALUES (?, ?, ?, ?, ?)",
                         (class_id, row["student_id"], row["email"], "simulated", "Sample notice from seed"))
    conn.commit()
    counts = {table: conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
              for table in ("users", "students", "classes", "enrollments", "components", "assessments",
                            "scores", "grades", "pipeline_runs", "stage_logs", "notices")}
    if verbose:
        print("Seeded:", ", ".join(f"{k}={v}" for k, v in counts.items()))
        print(f"Test logins: instructor1@klaro.test / student1@klaro.test  password: {SAMPLE_PASSWORD}")
    if own:
        conn.close()
    return counts


def write_error_sample(raw_dir, students):
    """A CSV for class 1 with deliberate mistakes, for demoing the Validate and Clean stages."""
    rows = [
        ["student_no", "name", "Quiz 1", "Quiz 2", "Quiz 99"],
        [students[0][0], students[0][1], "19", "18", "10"],
        [students[1][0], "  dela cruz,   JUAN  ", "25", "17", ""],
        ["", "No Number, Student", "15", "15", ""],
        ["2023/BAD", "Bad Number, Student", "15", "-3", ""],
        [students[2][0], students[2][1], "abc", "20", ""],
        [students[2][0], students[2][1], "18", "20", ""],
        [students[3][0], students[3][1], "20", "0", ""],
    ]
    with open(Path(raw_dir) / "scores_with_errors.csv", "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    seed()
