"""Personal security health audit and password reuse detection routes.

Stores only account labels, strength categories, and keyed HMAC-SHA256
fingerprints per user so password reuse can be detected without storing plaintext.
"""

from collections import Counter
import hashlib
import hmac
import logging

from flask import Blueprint, jsonify, request, session
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from config import Config
from database import get_session
from models import UserPasswordAudit
from routes.auth import require_login

logger = logging.getLogger(__name__)

audit_bp = Blueprint("audit", __name__, url_prefix="/api/my")

ALLOWED_CATEGORIES = frozenset({"weak", "medium", "strong"})
ALLOWED_AUDIT_FIELDS = frozenset({"label", "category", "password"})


def compute_reuse_fingerprint(password: str) -> str:
    """Compute a keyed HMAC-SHA256 digest for per-user reuse detection."""
    secret_key = Config.get_secret_key().encode("utf-8")
    return hmac.new(secret_key, password.encode("utf-8"), hashlib.sha256).hexdigest()


@audit_bp.route("/audit", methods=["GET"])
@require_login
def get_my_audit():
    """Return the logged-in user's personal password health summary and audit list."""
    user_id = session["user_id"]

    try:
        with get_session() as db_session:
            rows = (
                db_session.execute(
                    select(UserPasswordAudit)
                    .where(UserPasswordAudit.user_id == user_id)
                    .order_by(UserPasswordAudit.checked_at.desc(), UserPasswordAudit.id.desc())
                )
                .scalars()
                .all()
            )
    except SQLAlchemyError as exc:
        logger.error("Failed to load user audit: %s", type(exc).__name__)
        return jsonify({"error": "Database error while loading personal audit."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while loading user audit: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    fp_counts = Counter(row.reuse_fingerprint for row in rows)
    weak_count = sum(1 for r in rows if r.category == "weak")
    medium_count = sum(1 for r in rows if r.category == "medium")
    strong_count = sum(1 for r in rows if r.category == "strong")
    total = len(rows)

    health_score = round(((strong_count * 100) + (medium_count * 50)) / total) if total else 0
    reused_count = sum(1 for r in rows if fp_counts[r.reuse_fingerprint] > 1)

    items = []
    for row in rows:
        is_reused = fp_counts[row.reuse_fingerprint] > 1
        reused_with = [
            other.label
            for other in rows
            if other.id != row.id and other.reuse_fingerprint == row.reuse_fingerprint
        ]
        items.append(row.to_dict(is_reused=is_reused, reused_with=reused_with))

    return jsonify(
        {
            "summary": {
                "total": total,
                "weak_count": weak_count,
                "medium_count": medium_count,
                "strong_count": strong_count,
                "health_score": health_score,
                "reused_count": reused_count,
            },
            "items": items,
        }
    ), 200


@audit_bp.route("/audit", methods=["POST"])
@require_login
def create_my_audit():
    """Save a labeled strength audit and check for password reuse within the user's account."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a valid JSON object."}), 400

    if not set(payload.keys()).issubset(ALLOWED_AUDIT_FIELDS):
        return jsonify({"error": "Only 'label', 'category', and 'password' fields are permitted."}), 400

    raw_label = payload.get("label")
    raw_category = payload.get("category")
    raw_password = payload.get("password")

    if not isinstance(raw_label, str) or not raw_label.strip():
        return jsonify({"error": "Account label is required."}), 400
    label = raw_label.strip()
    if len(label) > 64:
        return jsonify({"error": "Account label must be at most 64 characters."}), 400

    if not isinstance(raw_category, str):
        return jsonify({"error": "'category' must be a string."}), 400
    category = raw_category.strip().lower()
    if category not in ALLOWED_CATEGORIES:
        return jsonify({"error": "Invalid category. Allowed values: weak, medium, strong."}), 400

    if not isinstance(raw_password, str) or not raw_password:
        return jsonify({"error": "'password' must be a non-empty string."}), 400

    user_id = session["user_id"]
    fingerprint = compute_reuse_fingerprint(raw_password)

    try:
        with get_session() as db_session:
            matching_rows = (
                db_session.execute(
                    select(UserPasswordAudit).where(
                        UserPasswordAudit.user_id == user_id,
                        UserPasswordAudit.reuse_fingerprint == fingerprint,
                    )
                )
                .scalars()
                .all()
            )
            reused_with = [row.label for row in matching_rows]

            entry = UserPasswordAudit(
                user_id=user_id,
                label=label,
                category=category,
                reuse_fingerprint=fingerprint,
            )
            db_session.add(entry)
            db_session.commit()
            db_session.refresh(entry)
            item_data = entry.to_dict(is_reused=bool(reused_with), reused_with=reused_with)
    except SQLAlchemyError as exc:
        logger.error("Failed to save user audit: %s", type(exc).__name__)
        return jsonify({"error": "Database error while saving personal audit."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while saving user audit: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify(
        {
            "message": "Audit entry saved.",
            "item": item_data,
            "is_reused": bool(reused_with),
            "reused_with": reused_with,
        }
    ), 201


@audit_bp.route("/audit/<int:audit_id>", methods=["DELETE"])
@require_login
def delete_my_audit(audit_id: int):
    """Delete an audit entry only if it belongs to the logged-in user (prevents IDOR)."""
    user_id = session["user_id"]

    try:
        with get_session() as db_session:
            entry = db_session.execute(
                select(UserPasswordAudit).where(
                    UserPasswordAudit.id == audit_id,
                    UserPasswordAudit.user_id == user_id,
                )
            ).scalar_one_or_none()
            if entry is None:
                return jsonify({"error": "Audit entry not found."}), 404
            db_session.delete(entry)
            db_session.commit()
    except SQLAlchemyError as exc:
        logger.error("Failed to delete user audit: %s", type(exc).__name__)
        return jsonify({"error": "Database error while deleting audit entry."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while deleting user audit: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify({"message": "Audit entry deleted."}), 200
