"""Create the first administrator (SP-030).

    python -m app.bootstrap_admin                    # once, on a new installation
    python -m app.bootstrap_admin --reset-password   # a new password, and every session ended

Uses ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD, and asks for whichever is not set. The
password is never printed, and only its Argon2id hash is stored.
"""
import argparse
import getpass
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import SettingsError, get_bootstrap_settings
from app.core.database import get_sessionmaker
from app.core.security import hash_password
from app.models import AdminSession, AdminUser
from app.schemas.admin import Email

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256  # what the login accepts


class BootstrapError(Exception):
    """Nothing was changed. The message is safe to print."""


def clean_email(value: str) -> str:
    try:
        return TypeAdapter(Email).validate_python(value)
    except ValidationError:
        raise BootstrapError("That is not a valid email address.") from None


def check_password(value: str) -> str:
    if not MIN_PASSWORD_LENGTH <= len(value) <= MAX_PASSWORD_LENGTH:
        raise BootstrapError(
            f"The password must have {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters.")
    return value


def create_admin(db: Session, email: str, password: str) -> None:
    db.execute(text("LOCK TABLE admin_users IN EXCLUSIVE MODE"))  # two at once can't both be first
    if db.scalar(select(func.count()).select_from(AdminUser)):
        raise BootstrapError("An administrator already exists. Use --reset-password to change the password.")
    db.add(AdminUser(email=email, password_hash=hash_password(password)))


def reset_password(db: Session, email: str, password: str) -> None:
    admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if admin is None:
        raise BootstrapError("No administrator has that email address.")
    admin.password_hash = hash_password(password)
    db.execute(delete(AdminSession).where(AdminSession.admin_user_id == admin.id))


def _ask_password() -> str:
    password = getpass.getpass("Password: ")
    if getpass.getpass("Repeat the password: ") != password:
        raise BootstrapError("The passwords don't match.")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the first administrator.")
    parser.add_argument("--reset-password", action="store_true",
                        help="change an existing administrator's password")
    args = parser.parse_args(argv)
    change = reset_password if args.reset_password else create_admin
    try:
        settings = get_bootstrap_settings()
        email = clean_email(settings.email or input("Email: "))
        password = check_password(
            settings.password.get_secret_value() if settings.password else _ask_password())
        with get_sessionmaker().begin() as db:
            change(db, email, password)
    except (BootstrapError, SettingsError) as exc:
        print(f"bootstrap_admin: {exc}", file=sys.stderr)
        return 2
    except EOFError:
        print("bootstrap_admin: set ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD, "
              "or run this in a terminal.", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"bootstrap_admin: database error ({type(exc).__name__}). Is PostgreSQL running, "
              "and has `alembic upgrade head` been run?", file=sys.stderr)
        return 1
    print(f"{'Changed the password of' if args.reset_password else 'Created'} administrator {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
