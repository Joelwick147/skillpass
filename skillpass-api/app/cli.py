"""Admin bootstrap. Usage: python -m app.cli create-admin --email you@example.com

Creates the first admin only. Refuses if any admin exists or if ENVIRONMENT=production.
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.enums import UserRole
from app.models.user import User
from app.services.audit import log_event


def create_admin(email: str, full_name: str) -> int:
    if get_settings().is_production:
        print("Refusing: admin bootstrap is disabled when ENVIRONMENT=production.")
        return 1
    password = getpass.getpass("Password (min 12 chars): ")
    if len(password) < 12 or password != getpass.getpass("Repeat password: "):
        print("Passwords differ or are shorter than 12 characters.")
        return 1
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.role == UserRole.admin.value)):
            print("Refusing: an admin already exists.")
            return 1
        if db.scalar(select(User.id).where(User.email == email.lower())):
            print("Refusing: that email is already registered.")
            return 1
        user = User(
            email=email.lower(), full_name=full_name,
            role=UserRole.admin.value, password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        log_event(db, action="admin.bootstrap", entity_type="user",
                  actor_id=user.id, entity_id=user.id)
        db.commit()
    print("Admin created.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-admin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    return create_admin(args.email, args.name)


if __name__ == "__main__":
    sys.exit(main())
