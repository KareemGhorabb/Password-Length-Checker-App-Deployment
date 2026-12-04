"""SQLAlchemy ORM models for SecureCheck.

Only aggregated daily strength statistics are stored.
Individual passwords, hashes, and user identifiers are never stored.
"""

from datetime import date, datetime

from sqlalchemy import Date, Integer, TIMESTAMP, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


class DailyStrengthStat(Base):
    """Aggregated daily counts of password strength evaluations."""

    __tablename__ = "daily_strength_stats"

    stat_date: Mapped[date] = mapped_column(Date, primary_key=True)
    weak_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    medium_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    strong_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    def to_dict(self) -> dict:
        """Serialize the daily statistics record to a JSON-friendly dictionary."""
        weak = int(self.weak_count or 0)
        medium = int(self.medium_count or 0)
        strong = int(self.strong_count or 0)
        return {
            "stat_date": self.stat_date.isoformat(),
            "weak_count": weak,
            "medium_count": medium,
            "strong_count": strong,
            "total_checks": weak + medium + strong,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
