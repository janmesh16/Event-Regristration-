"""
Environment-driven bootstrap script to initialize the first event administrator.
Never exposes an HTTP endpoint and never hardcodes credentials in code.

Usage:
  ADMIN_BOOTSTRAP_EMAIL=... ADMIN_BOOTSTRAP_PASSWORD=... \
  backend/.venv/bin/python backend/scripts/bootstrap_admin.py
"""
import getpass
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db import db_transaction  # noqa: E402
from app.models.admin_user import AdminUserModel  # noqa: E402
from app.utils.auth import hash_password  # noqa: E402
from app.utils.validators import is_valid_email, normalize_email  # noqa: E402
from config import get_config  # noqa: E402


def main() -> int:
    cfg = get_config()

    raw_email = os.getenv('ADMIN_BOOTSTRAP_EMAIL', '').strip()
    if not raw_email:
        raw_email = input('Administrator email: ').strip()

    if not is_valid_email(raw_email):
        print('Error: Invalid administrator email format.', file=sys.stderr)
        return 1

    email = normalize_email(raw_email)
    username = (
        os.getenv('ADMIN_BOOTSTRAP_USERNAME', '').strip()
        or email.split('@')[0][:64]
    )
    full_name = (
        os.getenv('ADMIN_BOOTSTRAP_FULL_NAME', '').strip()
        or 'Event Coordinator Admin'
    )

    password = os.getenv('ADMIN_BOOTSTRAP_PASSWORD', '')
    if not password:
        password = getpass.getpass('Administrator password (min 10 chars): ')

    if len(password) < 10:
        print('Error: Password must be at least 10 characters.', file=sys.stderr)
        return 1

    pw_hash = hash_password(password)
    with db_transaction(cfg.db_params()) as conn:
        admin = AdminUserModel.upsert_admin_user(
            conn,
            username=username,
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            role='SUPER_ADMIN',
        )

    print(
        f"Initialized administrator id={admin['id']} username={admin['username']} role={admin['role']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
