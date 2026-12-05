"""Small fixtures shared by the tests: a temporary database with one class."""
import os
import tempfile

from models.user import User
from services.criteria import apply_template
from services.db import connect, init_db

PASSWORD = "Password123!"
_hash_cache = {}


def hashed(password=PASSWORD):
    if password not in _hash_cache:
        _hash_cache[password] = User.hash_password(password)
    return _hash_cache[password]


def temp_db_path():
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    return path


def make_db(path=":memory:", template=True, students=3):
    """Returns (conn, ids) with one instructor, one class and a few enrolled students."""
    conn = connect(path)
    init_db(conn)
    ids = {}
    cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES ('instructor', ?, ?, ?)",
                       ("Ana Reyes", "ana@test.ph", hashed()))
    ids["instructor"] = cur.lastrowid
    cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES ('instructor', ?, ?, ?)",
                       ("Ben Cruz", "ben@test.ph", hashed()))
    ids["other_instructor"] = cur.lastrowid
    cur = conn.execute(
        """INSERT INTO classes (instructor_id, code, title, section, term, access_code)
           VALUES (?, 'ELEC 4', 'Python Programming', 'IV-BSIT-A', '1st Sem', 'ABC123')""", (ids["instructor"],))
    ids["class"] = cur.lastrowid
    if template:
        apply_template(conn, ids["class"])
    ids["students"] = []
    for n in range(1, students + 1):
        cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES ('student', ?, ?, ?)",
                           (f"Student {n}", f"s{n}@test.ph", hashed()))
        user_id = cur.lastrowid
        cur = conn.execute("INSERT INTO students (student_no, name, user_id) VALUES (?, ?, ?)",
                           (f"2023-0000{n}", f"Student, Number {n}", user_id))
        conn.execute("INSERT INTO enrollments (class_id, student_id) VALUES (?, ?)", (ids["class"], cur.lastrowid))
        ids["students"].append(cur.lastrowid)
    conn.commit()
    return conn, ids


def assessment_id(conn, class_id, title):
    return conn.execute(
        """SELECT a.id FROM assessments a JOIN components c ON c.id = a.component_id
           WHERE c.class_id = ? AND a.title = ?""", (class_id, title)).fetchone()["id"]


GOOD_CSV = (
    "student_no,name,Quiz 1,Quiz 2,Midterm Exam\n"
    "2023-00001,\"Student, Number 1\",18,20,90\n"
    "2023-00002,\"Student, Number 2\",10,12,70\n"
    "2023-00099,\"  new,   STUDENT \",20,20,100\n"
)
