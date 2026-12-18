"""SecureCheck Flask REST API and static frontend server.

Provides privacy-preserving endpoints for recording anonymous strength
categories (weak, medium, strong) and serving aggregated daily statistics.
"""

import logging
import os
from pathlib import Path

from flask import Flask, jsonify, redirect, request, send_from_directory

try:
    from flask_cors import CORS
except ImportError:
    CORS = None

from config import Config
from database import check_db_connection, init_db
from routes.audit import audit_bp
from routes.auth import auth_bp
from routes.checks import checks_bp
from routes.statistics import statistics_bp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app() -> Flask:
    """Create and configure the Flask application instance."""
    static_folder = str(FRONTEND_DIR) if FRONTEND_DIR.exists() else None
    app = Flask(__name__, static_folder=static_folder, static_url_path="")
    app.config["SECRET_KEY"] = Config.get_secret_key()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = False

    if CORS is not None:
        CORS(app, resources={r"/api/*": {"origins": "*"}})
    else:
        @app.after_request
        def add_cors_headers(response):
            if request.path.startswith("/api/"):
                response.headers["Access-Control-Allow-Origin"] = "*"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type"
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            return response

    app.register_blueprint(audit_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(checks_bp)
    app.register_blueprint(statistics_bp)

    @app.route("/api/live", methods=["GET"])
    def liveness_check():
        """Lightweight liveness probe confirming the Flask process is up."""
        return jsonify({"status": "alive", "service": "securecheck-api"}), 200

    @app.route("/api/health", methods=["GET"])
    def health_check():
        """Report backend liveness and MySQL connectivity."""
        db_connected = check_db_connection()
        status_code = 200 if db_connected else 503
        return (
            jsonify(
                {
                    "status": "ok" if db_connected else "degraded",
                    "service": "securecheck-api",
                    "database": "connected" if db_connected else "disconnected",
                }
            ),
            status_code,
        )

    @app.route("/", methods=["GET"])
    def serve_index():
        """Serve the frontend password checker page when hosted by Flask."""
        if not FRONTEND_DIR.exists():
            return jsonify({"message": "SecureCheck API is running."}), 200
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.route("/analytics", methods=["GET"])
    @app.route("/analytics.html", methods=["GET"])
    def serve_analytics():
        """Redirect legacy public analytics routes to the login page."""
        return redirect("/login.html")

    @app.route("/admin", methods=["GET"])
    def serve_admin():
        """Serve the admin dashboard page (API endpoints enforce admin role)."""
        if not FRONTEND_DIR.exists():
            return jsonify({"message": "SecureCheck API is running."}), 200
        return send_from_directory(FRONTEND_DIR, "admin.html")

    @app.route("/login", methods=["GET"])
    def serve_login():
        """Serve the login page."""
        if not FRONTEND_DIR.exists():
            return jsonify({"message": "SecureCheck API is running."}), 200
        return send_from_directory(FRONTEND_DIR, "login.html")

    @app.route("/register", methods=["GET"])
    def serve_register():
        """Serve the registration page."""
        if not FRONTEND_DIR.exists():
            return jsonify({"message": "SecureCheck API is running."}), 200
        return send_from_directory(FRONTEND_DIR, "register.html")

    @app.route("/dashboard", methods=["GET"])
    def serve_dashboard():
        """Serve the personal security health dashboard for logged-in users."""
        if not FRONTEND_DIR.exists():
            return jsonify({"message": "SecureCheck API is running."}), 200
        return send_from_directory(FRONTEND_DIR, "dashboard.html")

    @app.errorhandler(404)
    def handle_not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        if FRONTEND_DIR.exists():
            return send_from_directory(FRONTEND_DIR, "index.html")
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return jsonify({"error": "HTTP method not allowed for this endpoint."}), 405

    @app.errorhandler(500)
    def handle_internal_error(_error):
        return jsonify({"error": "Internal server error."}), 500

    # Initialize database table on startup unless explicitly skipped (e.g., tests)
    if os.getenv("SKIP_DB_INIT", "false").lower() != "true":
        init_db(retries=3, delay_seconds=2)

    return app


app = create_app()

if __name__ == "__main__":
    logger.info("Starting SecureCheck API on %s:%s", Config.APP_HOST, Config.APP_PORT)
    app.run(host=Config.APP_HOST, port=Config.APP_PORT, debug=Config.DEBUG)
