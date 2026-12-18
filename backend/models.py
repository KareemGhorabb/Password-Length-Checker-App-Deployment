"""SQLAlchemy ORM models for SecureCheck.

Stores aggregated daily strength statistics and salted cryptographic hashes
of checked passwords (plaintext passwords are never stored).
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, ForeignKey, Integer, String, TIMESTAMP, func, text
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


class CheckedPassword(Base):
    """Checked password record storing only a salted cryptographic hash."""

    __tablename__ = "checked_passwords"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    checked_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
        index=True,
    )


class User(Base):
    """User account for authentication and role-based access control."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default="user", server_default=text("'user'")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    def to_dict(self) -> dict:
        """Return safe user fields without exposing password_hash."""
        return {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class UserPasswordAudit(Base):
    """Per-user labeled password audit entry storing only an HMAC reuse fingerprint."""

    __tablename__ = "user_password_audits"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    reuse_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    checked_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    def to_dict(self, is_reused: bool = False, reused_with: list[str] | None = None) -> dict:
        """Return safe audit summary without exposing reuse_fingerprint."""
        return {
            "id": self.id,
            "label": self.label,
            "category": self.category,
            "is_reused": is_reused,
            "reused_with": reused_with or [],
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
        }
