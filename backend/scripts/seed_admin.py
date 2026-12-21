"""Create the first platform admin from environment variables.

Usage:
  SEED_ADMIN_EMAIL=admin@example.com SEED_ADMIN_PASSWORD='...' \
  SEED_ADMIN_NAME='Platform Admin' python -m scripts.seed_admin
Run from the backend/ directory after migrations.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import Role  # noqa: E402
from app.services import core as svc  # noqa: E402


def main() -> None:
    email = os.environ.get("SEED_ADMIN_EMAIL")
    password = os.environ.get("SEED_ADMIN_PASSWORD")
    name = os.environ.get("SEED_ADMIN_NAME", "Platform Admin")
    if not email or not password or len(password) < 10:
        raise SystemExit("Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD (>=10 chars)")
    db = SessionLocal()
    try:
        if svc.get_user_by_email(db, email):
            print("Admin already exists; nothing to do.")
            return
        admin = svc.create_user(db, email=email, password=password, full_name=name, role=Role.platform_admin)
        admin.is_email_verified = True
        svc.audit(db, admin.id, "admin.seed", str(admin.id))
        db.commit()
        print(f"Platform admin created: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
