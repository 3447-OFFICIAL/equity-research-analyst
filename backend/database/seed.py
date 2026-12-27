"""Idempotent admin user seeder driven solely by environment variables.

Usage:
    ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='...' python -m backend.database.seed
"""

import os
import sys

from backend.core.config import settings
from backend.core.security import get_password_hash
from backend.database.session import SessionLocal
from backend.models.user import User


def seed_admin(email: str | None = None, password: str | None = None) -> User | None:
    admin_email = (email or settings.admin_email or os.getenv("ADMIN_EMAIL") or "").strip().lower()
    admin_password = password or settings.admin_password or os.getenv("ADMIN_PASSWORD") or ""

    if not admin_email or not admin_password:
        raise ValueError("ADMIN_EMAIL and ADMIN_PASSWORD must both be set to seed the admin user.")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == admin_email).first()
        if user is not None:
            return user
        user = User(
            email=admin_email,
            hashed_password=get_password_hash(admin_password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


if __name__ == "__main__":
    try:
        seeded = seed_admin()
        print(f"Seeded admin user id={seeded.id} email={seeded.email}")
    except Exception as exc:
        print(f"Admin seed failed: {exc}", file=sys.stderr)
        sys.exit(1)
