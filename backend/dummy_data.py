"""Seed script for populating demo statistics and team admin accounts.

Run once after deployment (or locally) so the admin dashboard has sample data
and every team member has an admin account ready for login.
"""

from datetime import timedelta
import os
import sys
from pathlib import Path

from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import get_session, get_today_utc, init_db  # noqa: E402
from models import CheckedPassword, DailyStrengthStat, User  # noqa: E402

TEAM_ADMINS = (
    "maryam",
    "nada",
    "kareem",
    "mostafa",
    "abanoub",
    "jana",
    "mahmoud",
)

# Override with DEMO_ADMIN_PASSWORD env var if desired
DEFAULT_ADMIN_PASSWORD = os.getenv("DEMO_ADMIN_PASSWORD", "Admin@123")

# 14 days of realistic sample counts: (weak, medium, strong) from oldest to today
SAMPLE_DAILY_COUNTS = (
    (6, 9, 5),
    (4, 8, 7),
    (8, 10, 6),
    (5, 7, 9),
    (3, 11, 10),
    (7, 8, 8),
    (4, 6, 11),
    (9, 12, 7),
    (5, 9, 12),
    (3, 7, 10),
    (6, 11, 9),
    (4, 8, 13),
    (5, 10, 14),
    (3, 6, 11),
)

SAMPLE_CHECKED_PASSWORDS = (
    ("weak", "demo-weak-123"),
    ("medium", "DemoPass2026"),
    ("strong", "S3cur3!Ch3ck#2026"),
)


def seed_dummy_data(admin_password: str | None = None) -> dict[str, int]:
    """Insert demo daily statistics, sample hashes, and team admin accounts.

    Idempotent: existing dates are preserved, sample hashes are only added if
    checked_passwords is empty, and team accounts are created or promoted to admin.
    """
    if not init_db(retries=3, delay_seconds=2):
        raise RuntimeError("Could not connect to or initialize the database.")

    password = admin_password or os.getenv("DEMO_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
    today = get_today_utc()

    admins_created = 0
    admins_updated = 0
    days_added = 0
    samples_added = 0

    with get_session() as db_session:
        # 1. Seed team admin accounts
        for username in TEAM_ADMINS:
            existing_user = db_session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()

            if existing_user is None:
                db_session.add(
                    User(
                        username=username,
                        password_hash=generate_password_hash(password),
                        role="admin",
                    )
                )
                admins_created += 1
            elif existing_user.role != "admin":
                existing_user.role = "admin"
                existing_user.password_hash = generate_password_hash(password)
                admins_updated += 1

        # 2. Seed 14 days of daily strength statistics (without overwriting existing dates)
        total_days = len(SAMPLE_DAILY_COUNTS)
        for index, (weak, medium, strong) in enumerate(SAMPLE_DAILY_COUNTS):
            stat_date = today - timedelta(days=total_days - 1 - index)
            existing_stat = db_session.get(DailyStrengthStat, stat_date)
            if existing_stat is None:
                db_session.add(
                    DailyStrengthStat(
                        stat_date=stat_date,
                        weak_count=weak,
                        medium_count=medium,
                        strong_count=strong,
                    )
                )
                days_added += 1

        # 3. Seed sample hashed entries only if checked_passwords is empty
        existing_checks_count = db_session.execute(
            select(func.count()).select_from(CheckedPassword)
        ).scalar_one()
        if existing_checks_count == 0:
            for category, sample_pw in SAMPLE_CHECKED_PASSWORDS:
                db_session.add(
                    CheckedPassword(
                        password_hash=generate_password_hash(sample_pw),
                        category=category,
                    )
                )
                samples_added += 1

        db_session.commit()

    return {
        "admins_created": admins_created,
        "admins_updated": admins_updated,
        "days_added": days_added,
        "samples_added": samples_added,
    }


def main() -> int:
    """CLI entrypoint for seeding dummy data."""
    try:
        summary = seed_dummy_data()
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        "Dummy data seeded successfully: "
        f"{summary['admins_created']} admins created, "
        f"{summary['admins_updated']} promoted to admin, "
        f"{summary['days_added']} daily stat rows added, "
        f"{summary['samples_added']} sample hashed checks added."
    )
    print(f"Team admins: {', '.join(TEAM_ADMINS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
