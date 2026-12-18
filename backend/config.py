"""Configuration module for the SecureCheck Flask backend.

Loads settings from environment variables (and an optional .env file)
without hardcoding database passwords or sensitive credentials.
"""

import hashlib
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

# Load .env from project root if it exists (local development convenience).
# In Docker or Kubernetes, environment variables are injected directly.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"
if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE)


class Config:
    """Application configuration loaded from environment variables."""

    FLASK_ENV: str = os.getenv("FLASK_ENV", "production")
    DEBUG: bool = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "5000"))

    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_NAME: str = os.getenv("DB_NAME", "securecheck")
    DB_USER: str = os.getenv("DB_USER", "securecheck_user")
    DB_PASSWORD: str | None = os.getenv("DB_PASSWORD")

    @classmethod
    def get_database_uri(cls) -> str:
        """Build the SQLAlchemy database URI from environment variables.

        Raises:
            RuntimeError: If DB_PASSWORD is not provided when using MySQL.
        """
        explicit_url = os.getenv("DATABASE_URL")
        if explicit_url:
            return explicit_url

        if cls.DB_PASSWORD is None:
            raise RuntimeError(
                "DB_PASSWORD environment variable is required. "
                "Set DB_PASSWORD in your environment or .env file."
            )

        encoded_user = quote_plus(cls.DB_USER)
        encoded_password = quote_plus(cls.DB_PASSWORD)
        return (
            f"mysql+pymysql://{encoded_user}:{encoded_password}"
            f"@{cls.DB_HOST}:{cls.DB_PORT}/{cls.DB_NAME}?charset=utf8mb4"
        )

    @classmethod
    def get_secret_key(cls) -> str:
        """Return the Flask session secret key.

        Uses SECRET_KEY if set; otherwise derives a deterministic key from
        DB_PASSWORD so all Kubernetes replicas share the same signing key
        without requiring extra environment variables.
        """
        explicit_secret = os.getenv("SECRET_KEY")
        if explicit_secret:
            return explicit_secret

        seed = os.getenv("DB_PASSWORD") or cls.DB_PASSWORD or os.getenv("DATABASE_URL") or "securecheck-dev"
        return hashlib.sha256(f"securecheck-session:{seed}".encode("utf-8")).hexdigest()
