"""Authentication and role-based authorization routes for SecureCheck."""

from functools import wraps
import logging

from flask import Blueprint, jsonify, request, session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_session
from models import User

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

ALLOWED_AUTH_FIELDS = frozenset({"username", "password"})


def _parse_credentials(require_min_length: bool = False):
    """Validate and extract username and password from a JSON request body."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, None, (jsonify({"error": "Request body must be a valid JSON object."}), 400)

    if not set(payload.keys()).issubset(ALLOWED_AUTH_FIELDS):
        return None, None, (
            jsonify({"error": "Only 'username' and 'password' fields are permitted."}),
            400,
        )

    raw_username = payload.get("username")
    raw_password = payload.get("password")
    if not isinstance(raw_username, str) or not isinstance(raw_password, str):
        return None, None, (jsonify({"error": "'username' and 'password' must be strings."}), 400)

    username = raw_username.strip()
    if not username:
        return None, None, (jsonify({"error": "Username is required."}), 400)
    if require_min_length and (len(username) < 3 or len(username) > 64):
        return None, None, (jsonify({"error": "Username must be between 3 and 64 characters."}), 400)

    if not raw_password:
        return None, None, (jsonify({"error": "Password is required."}), 400)
    if require_min_length and len(raw_password) < 6:
        return None, None, (jsonify({"error": "Password must be at least 6 characters."}), 400)

    return username, raw_password, None


def _load_session_user():
    """Return (User, None) for the active session, or (None, error_response)."""
    user_id = session.get("user_id")
    if not user_id:
        return None, (jsonify({"error": "Authentication required."}), 401)

    try:
        with get_session() as db_session:
            user = db_session.get(User, user_id)
    except SQLAlchemyError as exc:
        logger.error("Failed to verify session user: %s", type(exc).__name__)
        return None, (jsonify({"error": "Database error while verifying session."}), 500)
    except RuntimeError as exc:
        logger.error("Configuration error while verifying session: %s", exc)
        return None, (jsonify({"error": "Server database configuration error."}), 500)

    if user is None:
        session.clear()
        return None, (jsonify({"error": "Authentication required."}), 401)

    return user, None


def require_login(view_func):
    """Decorator that restricts an endpoint to authenticated users."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        _user, error_response = _load_session_user()
        if error_response is not None:
            return error_response
        return view_func(*args, **kwargs)

    return wrapped


def require_admin(view_func):
    """Decorator that restricts an endpoint to logged-in users with role 'admin'."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user, error_response = _load_session_user()
        if error_response is not None:
            return error_response
        if user.role != "admin":
            return jsonify({"error": "Admin access required."}), 403
        return view_func(*args, **kwargs)

    return wrapped


@auth_bp.route("/register", methods=["POST"])
def register():
    """Create a new normal 'user' account (role is always 'user')."""
    username, password, error_response = _parse_credentials(require_min_length=True)
    if error_response is not None:
        return error_response

    try:
        with get_session() as db_session:
            existing = db_session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()
            if existing is not None:
                return jsonify({"error": "Username already exists."}), 409

            user = User(
                username=username,
                password_hash=generate_password_hash(password),
                role="user",
            )
            db_session.add(user)
            db_session.commit()
            db_session.refresh(user)
            user_data = user.to_dict()
    except IntegrityError:
        return jsonify({"error": "Username already exists."}), 409
    except SQLAlchemyError as exc:
        logger.error("Failed to register user: %s", type(exc).__name__)
        return jsonify({"error": "Database error while creating account."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while registering user: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify({"message": "Account created successfully.", "user": user_data}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate a user and start a Flask session cookie."""
    username, password, error_response = _parse_credentials(require_min_length=False)
    if error_response is not None:
        return error_response

    try:
        with get_session() as db_session:
            user = db_session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()
            if user is None or not check_password_hash(user.password_hash, password):
                return jsonify({"error": "Invalid username or password."}), 401
            user_data = user.to_dict()
    except SQLAlchemyError as exc:
        logger.error("Failed to authenticate user: %s", type(exc).__name__)
        return jsonify({"error": "Database error while logging in."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while logging in: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    session.clear()
    session["user_id"] = user_data["id"]
    session["username"] = user_data["username"]
    session["role"] = user_data["role"]

    return jsonify({"message": "Logged in successfully.", "user": user_data}), 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Clear the current Flask session."""
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.route("/me", methods=["GET"])
def current_user():
    """Return the currently authenticated user, or authenticated=False."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None}), 200

    try:
        with get_session() as db_session:
            user = db_session.get(User, user_id)
            if user is None:
                session.clear()
                return jsonify({"authenticated": False, "user": None}), 200
            user_data = user.to_dict()
    except SQLAlchemyError as exc:
        logger.error("Failed to load current user: %s", type(exc).__name__)
        return jsonify({"error": "Database error while checking session."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while checking session: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify({"authenticated": True, "user": user_data}), 200


@auth_bp.route("/change-password", methods=["POST"])
@require_login
def change_password():
    """Allow an authenticated user to change their own password."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a valid JSON object."}), 400

    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    if not isinstance(current_password, str) or not isinstance(new_password, str):
        return jsonify({"error": "'current_password' and 'new_password' must be strings."}), 400

    if not current_password:
        return jsonify({"error": "Current password is required."}), 400
    if len(new_password) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    user_id = session.get("user_id")
    try:
        with get_session() as db_session:
            user = db_session.get(User, user_id)
            if user is None or not check_password_hash(user.password_hash, current_password):
                return jsonify({"error": "Current password is incorrect."}), 401
            user.password_hash = generate_password_hash(new_password)
            db_session.commit()
    except SQLAlchemyError as exc:
        logger.error("Failed to change password: %s", type(exc).__name__)
        return jsonify({"error": "Database error while changing password."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while changing password: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify({"message": "Password changed successfully."}), 200
