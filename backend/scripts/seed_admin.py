"""Secure one-time bootstrap for the first Platform Admin.

Usage (from backend/, after migrations):
  SEED_ADMIN_EMAIL=you@example.com SEED_ADMIN_PASSWORD='<strong password>' \
  SEED_ADMIN_NAME='Your Name' python -m scripts.seed_admin

Safety rules:
- Credentials come only from environment variables; nothing is hardcoded
  and the password is never printed.
- Refuses to run if any platform_admin already exists, unless
  SEED_ADMIN_ALLOW_ADDITIONAL=true is set explicitly (recovery/succession).
- Refuses if the email already belongs to a non-admin account (no silent
  promotion, no false success).
- The bootstrap is recorded in the audit log (admin.bootstrap).
See docs/ADMIN_BOOTSTRAP_GUIDE.md.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import Role, User  # noqa: E402
from app.services import core as svc  # noqa: E402


def main() -> None:
    email = (os.environ.get("SEED_ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("SEED_ADMIN_PASSWORD") or ""
    # Empty/whitespace secret (e.g. unset GitHub secret mapped to "") must
    # fall back too, not only a completely unset variable.
    name = (os.environ.get("SEED_ADMIN_NAME") or "").strip() or "Platform Admin"
    allow_additional = os.environ.get("SEED_ADMIN_ALLOW_ADDITIONAL", "").lower() == "true"
    if not email or "@" not in email or len(password) < 12:
        raise SystemExit(
            "Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD (>=12 chars, strong) "
            "in the environment. Never hardcode or share them in chat."
        )
    db = SessionLocal()
    try:
        existing_admins = (
            db.scalar(select(func.count()).select_from(User).where(User.role == Role.platform_admin)) or 0
        )
        existing_user = svc.get_user_by_email(db, email)
        if existing_user and existing_user.role == Role.platform_admin:
            print("That email is already a platform administrator; nothing to do.")
            return
        if existing_user:
            raise SystemExit(
                "That email already belongs to a non-admin account. Bootstrap "
                "never promotes existing accounts silently; use a different "
                "email or have an existing platform admin change the role."
            )
        if existing_admins > 0 and not allow_additional:
            raise SystemExit(
                "A platform administrator already exists. Refusing to create "
                "another. For authorised succession/recovery only, re-run "
                "with SEED_ADMIN_ALLOW_ADDITIONAL=true."
            )
        admin = svc.create_user(db, email=email, password=password, full_name=name, role=Role.platform_admin)
        admin.is_email_verified = True
        svc.audit(
            db,
            admin.id,
            "admin.bootstrap",
            str(admin.id),
            first_admin=existing_admins == 0,
            allow_additional=allow_additional,
        )
        db.commit()
        print("Platform administrator created. Sign in at the frontend /login page.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
