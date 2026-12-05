"""Klaro REST API. Every endpoint lives under /api and speaks JSON.

Errors always look like {"error": "message"} with a matching status code.
"""
from flask import Blueprint, jsonify
from werkzeug.exceptions import HTTPException

from exceptions import ApiError, DuplicateEnrollmentError, GradingConfigError

api = Blueprint("api", __name__, url_prefix="/api")


@api.errorhandler(ApiError)
def handle_api_error(exc):
    return jsonify({"error": exc.message}), exc.status


@api.errorhandler(DuplicateEnrollmentError)
def handle_duplicate(exc):
    return jsonify({"error": str(exc)}), 409


@api.errorhandler(GradingConfigError)
def handle_config(exc):
    return jsonify({"error": str(exc)}), 400


@api.errorhandler(HTTPException)
def handle_http(exc):
    return jsonify({"error": exc.description or exc.name}), exc.code


from api import auth_routes, class_routes, pipeline_routes, student_routes  # noqa: E402,F401
