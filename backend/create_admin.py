"""One-time CLI script to create the first admin user for SecureCheck.

Loads the same environment/database configuration as the Flask app, prompts for
username and password using getpass, and stores a salted password hash with role='admin'.
"""

import getpass
import sys
from pathlib import Path

from sqlalchemy import select
from werkzeug.security import generate_password_hash

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import get_session, init_db  # noqa: E402
from models import User  # noqa: E402


def main() -> int:
    """Prompt for admin credentials and store the admin account in the database."""
    if not init_db(retries=3, delay_seconds=2):
        print("Error: Could not connect to or initialize the database.", file=sys.stderr)
        return 1

    username = input("Admin username: ").strip()
    if len(username) < 3 or len(username) > 64:
        print("Error: Username must be between 3 and 64 characters.", file=sys.stderr)
        return 1

    password = getpass.getpass("Admin password: ")
    if len(password) < 6:
        print("Error: Password must be at least 6 characters.", file=sys.stderr)
        return 1

    confirm = getpass.getpass("Confirm admin password: ")
    if password != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1

    with get_session() as db_session:
        existing = db_session.execute(
            select(User).where(User.username == username)
        ).scalar_one_or_none()
        if existing is not None:
            print(f"Error: User '{username}' already exists.", file=sys.stderr)
            return 1

        admin_user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="admin",
        )
        db_session.add(admin_user)
        db_session.commit()

    print(f"Admin user '{username}' created successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
