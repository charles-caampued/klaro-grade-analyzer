"""Input validation helpers for the REST API."""
import re

from flask import request

from auth import current_user
from exceptions import ApiError
from services.db import get_db

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object in the request body", 400)
    return data


def text(data, field, label=None, required=True, max_len=120, min_len=1):
    label = label or field.replace("_", " ").capitalize()
    value = data.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(f"{label} is required", 400)
        return None
    if not isinstance(value, str):
        raise ApiError(f"{label} must be text", 400)
    value = " ".join(value.split())
    if len(value) < min_len:
        raise ApiError(f"{label} must be at least {min_len} characters", 400)
    if len(value) > max_len:
        raise ApiError(f"{label} must be at most {max_len} characters", 400)
    return value


def number(data, field, label=None, required=True, minimum=None, maximum=None, exclusive_min=False):
    label = label or field.replace("_", " ").capitalize()
    value = data.get(field)
    if value is None or value == "":
        if required:
            raise ApiError(f"{label} is required", 400)
        return None
    if isinstance(value, bool):
        raise ApiError(f"{label} must be a number", 400)
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ApiError(f"{label} must be a number", 400) from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ApiError(f"{label} must be a number", 400)
    if minimum is not None and (value <= minimum if exclusive_min else value < minimum):
        raise ApiError(f"{label} must be {'more than' if exclusive_min else 'at least'} {minimum:g}", 400)
    if maximum is not None and value > maximum:
        raise ApiError(f"{label} must be at most {maximum:g}", 400)
    return round(value, 2)


def email(data, field="email"):
    value = text(data, field, "Email", max_len=120)
    value = value.lower()
    if not EMAIL_PATTERN.match(value):
        raise ApiError("Email does not look valid", 400)
    return value


def owned_class(class_id):
    """Returns the class row if the logged-in instructor owns it; 404 / 403 otherwise."""
    row = get_db().execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
    if row is None:
        raise ApiError("Class not found", 404)
    if not current_user().can_manage_class(row):
        raise ApiError("This class belongs to another instructor", 403)
    return row


def owned_component(component_id):
    row = get_db().execute("SELECT * FROM components WHERE id = ?", (component_id,)).fetchone()
    if row is None:
        raise ApiError("Component not found", 404)
    owned_class(row["class_id"])
    return row


def owned_assessment(assessment_id):
    row = get_db().execute(
        """SELECT a.*, c.class_id FROM assessments a JOIN components c ON c.id = a.component_id
           WHERE a.id = ?""", (assessment_id,)).fetchone()
    if row is None:
        raise ApiError("Assessment not found", 404)
    owned_class(row["class_id"])
    return row
