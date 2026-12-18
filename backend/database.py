"""Database connection management and atomic statistics operations."""

import logging
import time
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from werkzeug.security import generate_password_hash

from config import Config
from models import Base, CheckedPassword, DailyStrengthStat, User, UserPasswordAudit

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the singleton SQLAlchemy engine, creating it on first use."""
    global _engine, _SessionLocal
    if _engine is None:
        database_uri = Config.get_database_uri()
        connect_args = {}
        if database_uri.startswith("mysql+"):
            connect_args["connect_timeout"] = 5

        _engine = create_engine(
            database_uri,
            pool_pre_ping=True,
            pool_recycle=3600,
            pool_size=5,
            max_overflow=10,
            connect_args=connect_args,
        )
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session() -> Session:
    """Create a new database session."""
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def init_db(retries: int = 5, delay_seconds: int = 2) -> bool:
    """Ensure required tables exist, retrying briefly if MySQL is still starting."""
    for attempt in range(1, retries + 1):
        try:
            engine = get_engine()
            if engine.dialect.name == "mysql":
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            """
                            CREATE TABLE IF NOT EXISTS daily_strength_stats (
                                stat_date DATE NOT NULL,
                                weak_count INT NOT NULL DEFAULT 0,
                                medium_count INT NOT NULL DEFAULT 0,
                                strong_count INT NOT NULL DEFAULT 0,
                                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                                PRIMARY KEY (stat_date)
                            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TABLE IF NOT EXISTS checked_passwords (
                                id BIGINT NOT NULL AUTO_INCREMENT,
                                password_hash VARCHAR(255) NOT NULL,
                                category VARCHAR(16) NOT NULL,
                                checked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                PRIMARY KEY (id),
                                INDEX idx_checked_passwords_category (category),
                                INDEX idx_checked_passwords_checked_at (checked_at)
                            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TABLE IF NOT EXISTS users (
                                id BIGINT NOT NULL AUTO_INCREMENT,
                                username VARCHAR(64) NOT NULL,
                                password_hash VARCHAR(255) NOT NULL,
                                role VARCHAR(16) NOT NULL DEFAULT 'user',
                                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                PRIMARY KEY (id),
                                UNIQUE KEY uq_users_username (username)
                            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TABLE IF NOT EXISTS user_password_audits (
                                id BIGINT NOT NULL AUTO_INCREMENT,
                                user_id BIGINT NOT NULL,
                                label VARCHAR(64) NOT NULL,
                                category VARCHAR(16) NOT NULL,
                                reuse_fingerprint VARCHAR(64) NOT NULL,
                                checked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                PRIMARY KEY (id),
                                INDEX idx_user_audits_user_id (user_id),
                                INDEX idx_user_audits_fingerprint (reuse_fingerprint),
                                CONSTRAINT fk_user_audits_user
                                    FOREIGN KEY (user_id) REFERENCES users (id)
                                    ON DELETE CASCADE
                            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                            """
                        )
                    )
            else:
                Base.metadata.create_all(bind=engine)
            logger.info("Database schema verified successfully.")
            return True
        except SQLAlchemyError as exc:
            logger.warning(
                "Database initialization attempt %d/%d failed: %s",
                attempt,
                retries,
                type(exc).__name__,
            )
            if attempt < retries:
                time.sleep(delay_seconds)
    return False


def check_db_connection() -> bool:
    """Verify live connectivity to the MySQL database."""
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, RuntimeError):
        return False


def get_today_utc() -> date:
    """Return the current UTC date used as the daily statistics key."""
    return datetime.now(timezone.utc).date()


def hash_password(password: str) -> str:
    """Create a salted cryptographic hash of a password for database storage."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    return generate_password_hash(password)


def record_category_check(
    category: str,
    password: str | None = None,
    target_date: date | None = None,
) -> date:
    """Atomically increment the daily counter and optionally store the hashed password.

    Uses MySQL's INSERT ... ON DUPLICATE KEY UPDATE so concurrent requests
    never lose updates or create race conditions. Plaintext passwords are
    hashed via Werkzeug before persistence and never stored.
    """
    stat_date = target_date or get_today_utc()
    password_hash = hash_password(password) if password is not None else None
    increments = {
        "weak": 1 if category == "weak" else 0,
        "medium": 1 if category == "medium" else 0,
        "strong": 1 if category == "strong" else 0,
    }

    engine = get_engine()
    dialect = engine.dialect.name

    with get_session() as session:
        if dialect == "mysql":
            stmt = mysql_insert(DailyStrengthStat).values(
                stat_date=stat_date,
                weak_count=increments["weak"],
                medium_count=increments["medium"],
                strong_count=increments["strong"],
            )
            stmt = stmt.on_duplicate_key_update(
                weak_count=DailyStrengthStat.weak_count + increments["weak"],
                medium_count=DailyStrengthStat.medium_count + increments["medium"],
                strong_count=DailyStrengthStat.strong_count + increments["strong"],
            )
            session.execute(stmt)
        else:
            # Fallback atomic upsert for SQLite in unit testing environments
            session.execute(
                text(
                    """
                    INSERT INTO daily_strength_stats (
                        stat_date, weak_count, medium_count, strong_count, updated_at
                    )
                    VALUES (:stat_date, :weak_inc, :medium_inc, :strong_inc, CURRENT_TIMESTAMP)
                    ON CONFLICT(stat_date) DO UPDATE SET
                        weak_count = daily_strength_stats.weak_count + excluded.weak_count,
                        medium_count = daily_strength_stats.medium_count + excluded.medium_count,
                        strong_count = daily_strength_stats.strong_count + excluded.strong_count,
                        updated_at = CURRENT_TIMESTAMP
                    """
                ),
                {
                    "stat_date": stat_date.isoformat(),
                    "weak_inc": increments["weak"],
                    "medium_inc": increments["medium"],
                    "strong_inc": increments["strong"],
                },
            )
        if password_hash is not None:
            session.add(
                CheckedPassword(
                    password_hash=password_hash,
                    category=category,
                )
            )
        session.commit()

    return stat_date
