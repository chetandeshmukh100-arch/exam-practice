"""Create the admin, or reset its password, from FIRST_ADMIN_USERNAME / FIRST_ADMIN_PASSWORD in .env.

Run from the backend folder:  python -m app.reset_admin
The password is never printed. Nothing is deleted.
"""
import sys

from sqlalchemy import select

from .config import settings
from .db import SessionLocal, engine
from .models import Base, Profile
from .security import hash_password


def reset_admin() -> str:
    username = settings.first_admin_username.strip().lower()
    if not username or not settings.first_admin_password:
        raise SystemExit("Set FIRST_ADMIN_USERNAME and FIRST_ADMIN_PASSWORD in backend/.env first.")
    if len(settings.first_admin_password) < 6:
        raise SystemExit("FIRST_ADMIN_PASSWORD must be at least 6 characters.")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        p = db.scalar(select(Profile).where(Profile.username == username))
        if p is None:
            db.add(Profile(username=username, name="Admin", role="admin", active=True,
                           password_hash=hash_password(settings.first_admin_password)))
            action = "created"
        elif p.role != "admin":
            raise SystemExit(f"'{username}' exists but is a {p.role}, not an admin. Choose another username.")
        else:
            p.password_hash = hash_password(settings.first_admin_password)
            p.active = True
            action = "password reset"
        db.commit()
    return f"Admin '{username}': {action}."


if __name__ == "__main__":
    print(reset_admin())
    sys.exit(0)
