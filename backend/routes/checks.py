"""Route handler for recording password strength checks and hashed passwords."""

import logging

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from database import record_category_check

logger = logging.getLogger(__name__)

checks_bp = Blueprint("checks", __name__, url_prefix="/api")

ALLOWED_CATEGORIES = frozenset({"weak", "medium", "strong"})
ALLOWED_FIELDS = frozenset({"category", "password"})


@checks_bp.route("/checks", methods=["POST"])
def create_check():
    """Record a strength category and hash the checked password before DB storage.

    Expected JSON body:
        {"category": "weak" | "medium" | "strong", "password": "<optional string>"}
    """
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a valid JSON object."}), 400

    keys = set(payload.keys())
    if "category" not in keys or not keys.issubset(ALLOWED_FIELDS):
        return (
            jsonify(
                {
                    "error": (
                        "Invalid request payload. Only 'category' and optional 'password' fields are permitted."
                    )
                }
            ),
            400,
        )

    raw_category = payload.get("category")
    if not isinstance(raw_category, str):
        return jsonify({"error": "'category' must be a string."}), 400

    category = raw_category.strip().lower()
    if category not in ALLOWED_CATEGORIES:
        return (
            jsonify(
                {
                    "error": (
                        "Invalid category. Allowed values are: weak, medium, strong."
                    )
                }
            ),
            400,
        )

    raw_password = None
    if "password" in payload:
        raw_password = payload.get("password")
        if not isinstance(raw_password, str) or not raw_password:
            return jsonify({"error": "'password' must be a non-empty string."}), 400

    try:
        stat_date = record_category_check(category, password=raw_password)
    except SQLAlchemyError as exc:
        logger.error("Failed to record check in database: %s", type(exc).__name__)
        return jsonify({"error": "Database error while recording check."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while recording check: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return (
        jsonify(
            {
                "message": "Check recorded successfully.",
                "category": category,
                "stat_date": stat_date.isoformat(),
                "password_stored": raw_password is not None,
            }
        ),
        201,
    )
