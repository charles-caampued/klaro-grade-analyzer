"""SQLite helpers.

Every query in Klaro uses ? placeholders. sqlite3 sends the values separately
from the SQL text, so a name like "O'Brien'; DROP TABLE users;--" is stored as
plain text and can never change the query (no SQL injection).
"""
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_DB_PATH = BASE_DIR / "data" / "klaro.db"


def db_path():
    return os.getenv("DATABASE_PATH") or str(DEFAULT_DB_PATH)


def connect(path=None):
    path = path or db_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn):
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def is_empty(conn):
    row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
    return row["n"] == 0


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


# ---------- Flask integration (one connection per request) ----------

def get_db():
    from flask import current_app, g
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    from flask import g
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()
