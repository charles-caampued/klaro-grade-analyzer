"""Klaro - Class Record and Grade Computation Analyzer (CS-01).

Run locally:  flask --app app run --debug   (or: python app.py)
Production:   gunicorn app:app
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from api import api
from auth import current_user
from services.db import close_db, connect, init_db, is_empty

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-me"),
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "klaro.db")),
        AUTO_SEED=os.getenv("AUTO_SEED", "1") == "1",
        SITE_URL=os.getenv("SITE_URL", "http://127.0.0.1:5000"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)

    prepare_database(app)
    app.teardown_appcontext(close_db)
    app.register_blueprint(api)

    from views import views
    app.register_blueprint(views)

    @app.context_processor
    def inject_user():
        return {"user": current_user()}

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    return app


def prepare_database(app):
    """Creates the tables, and loads sample data when the database is empty.

    Free hosting plans have no permanent disk, so the SQLite file disappears on
    every restart. Seeding on an empty database keeps the live demo usable.
    """
    conn = connect(app.config["DATABASE_PATH"])
    try:
        init_db(conn)
        if app.config["AUTO_SEED"] and is_empty(conn):
            from scripts.seed import seed
            seed(conn, verbose=False)
    finally:
        conn.close()


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
