"""POST /api/auth/register, /api/auth/login, /api/auth/logout and GET /api/me."""
import sqlite3

from flask import jsonify, session

from api import api
from api.helpers import email, json_body, text
from auth import api_login_required, current_user, login_session
from exceptions import ApiError
from models.names import InvalidNameError, compose_names
from models.rules import STUDENT_NO_PATTERN
from models.user import User
from services.db import get_db

MIN_PASSWORD = 8


def password_field(data):
    value = data.get("password")
    if not isinstance(value, str) or len(value) < MIN_PASSWORD:
        raise ApiError(f"Password must be at least {MIN_PASSWORD} characters", 400)
    if value.isdigit() or value.isalpha():
        raise ApiError("Password must mix letters and numbers", 400)
    return value


@api.post("/auth/register")
def register():
    data = json_body()
    role = data.get("role")
    if role not in ("instructor", "student"):
        raise ApiError("Role must be 'instructor' or 'student'", 400)
    try:
        names = compose_names(data.get("first_name"), data.get("middle_name"),
                              data.get("last_name"), data.get("suffix"))
    except InvalidNameError as exc:
        raise ApiError(str(exc), 400) from None
    address = email(data)
    password = password_field(data)
    conn = get_db()
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (address,)).fetchone():
        raise ApiError("An account with this email already exists", 409)

    class_row = None
    student_no = None
    if role == "student":
        student_no = text(data, "student_no", "Student number", max_len=20).upper()
        if not STUDENT_NO_PATTERN.match(student_no) or not any(c.isdigit() for c in student_no):
            raise ApiError("Student number must use letters, digits and dashes, like 2023-00123", 400)
        existing = conn.execute("SELECT * FROM students WHERE student_no = ?", (student_no,)).fetchone()
        if existing and existing["user_id"]:
            raise ApiError("This student number already has an account", 409)
        code = text(data, "access_code", "Class access code", required=False, max_len=12)
        if code:
            class_row = conn.execute("SELECT * FROM classes WHERE access_code = ?", (code.upper(),)).fetchone()
            if class_row is None:
                raise ApiError("No class uses that access code", 400)
        if existing:
            # The number is already on a class roster: prove it's yours with that class's code.
            enrolled = class_row and conn.execute(
                "SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                (class_row["id"], existing["id"])).fetchone()
            if not enrolled:
                raise ApiError("This student number is on a class roster. Enter the access code "
                               "of that class to claim it", 403)

    try:
        cur = conn.execute("INSERT INTO users (role, name, email, password_hash) VALUES (?, ?, ?, ?)",
                           (role, names["display"], address, User.hash_password(password)))
        user_id = cur.lastrowid
        if role == "student":
            conn.execute("INSERT INTO students (student_no, name) VALUES (?, ?) ON CONFLICT (student_no) DO NOTHING",
                         (student_no, names["roster"]))
            conn.execute("UPDATE students SET user_id = ? WHERE student_no = ?", (user_id, student_no))
            if class_row:
                student_id = conn.execute("SELECT id FROM students WHERE student_no = ?",
                                          (student_no,)).fetchone()["id"]
                conn.execute("INSERT OR IGNORE INTO enrollments (class_id, student_id) VALUES (?, ?)",
                             (class_row["id"], student_id))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ApiError("That account already exists", 409) from None

    from auth import load_user
    user = load_user(user_id)
    login_session(user)
    return jsonify({"user": user.to_dict(), "redirect": user.home_url()}), 201


@api.post("/auth/login")
def login():
    data = json_body()
    identifier = text(data, "identifier", "Email or student number", max_len=120)
    password = data.get("password")
    if not isinstance(password, str) or not password:
        raise ApiError("Password is required", 400)
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (identifier.lower(),)).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT u.* FROM users u JOIN students s ON s.user_id = u.id WHERE s.student_no = ?",
            (identifier.upper(),)).fetchone()
    from auth import load_user
    user = load_user(row["id"]) if row else None
    if user is None or not user.check_password(password):
        raise ApiError("Wrong email/student number or password", 401)
    login_session(user)
    return jsonify({"user": user.to_dict(), "redirect": user.home_url()})


@api.post("/auth/logout")
def logout():
    session.clear()
    return "", 204


@api.get("/me")
@api_login_required()
def me():
    return jsonify({"user": current_user().to_dict()})
