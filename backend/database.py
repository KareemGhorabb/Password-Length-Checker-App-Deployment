"""Database connection management and atomic statistics operations."""

import logging
import time
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from config import Config
from models import Base, DailyStrengthStat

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


def record_category_check(category: str, target_date: date | None = None) -> date:
    """Atomically increment the daily counter for a validated strength category.

    Uses MySQL's INSERT ... ON DUPLICATE KEY UPDATE so concurrent requests
    never lose updates or create race conditions.
    """
    stat_date = target_date or get_today_utc()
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
        session.commit()

    return stat_date
