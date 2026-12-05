"""Session login helpers shared by the pages and the REST API."""
from functools import wraps

from flask import g, jsonify, redirect, request, session, url_for

from models.user import User
from services.db import get_db


def load_user(user_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    student_row = None
    if row["role"] == "student":
        student_row = conn.execute("SELECT * FROM students WHERE user_id = ?", (row["id"],)).fetchone()
    return User.from_row(row, student_row)


def current_user():
    if "user" not in g:
        user_id = session.get("user_id")
        g.user = load_user(user_id) if user_id else None
    return g.user


def login_session(user):
    session.clear()
    session["user_id"] = user.id
    session.permanent = True


def page_login_required(role=None):
    """For HTML pages: redirect to /login (or the user's home) when not allowed."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("views.login", next=request.path))
            if role and user.role != role:
                return redirect(user.home_url())
            return view(*args, **kwargs)
        return wrapped
    return decorator


def api_login_required(role=None):
    """For /api endpoints: 401 when not logged in, 403 for the wrong role."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return jsonify({"error": "Please log in first"}), 401
            if role and user.role != role:
                return jsonify({"error": f"Only {role}s can do this"}), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator
