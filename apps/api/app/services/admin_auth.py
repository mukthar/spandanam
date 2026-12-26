"""Admin accounts and their sessions (SP-030 to SP-032)."""
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_session_token, new_session_token, verify_password
from app.models import AdminSession, AdminUser
from app.models.base import utcnow

SESSION_LIFETIME = timedelta(hours=12)


def authenticate(db: Session, email: str, password: str) -> AdminUser | None:
    """The admin, or None without saying whether the email, password or account was the problem."""
    admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
    matches = verify_password(password, admin.password_hash if admin else None)
    return admin if admin and matches and admin.is_active else None


def start_session(db: Session, admin: AdminUser) -> str:
    """Store a new session and return its token, which only the browser's cookie keeps."""
    now = utcnow()
    token = new_session_token()
    db.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    db.add(AdminSession(admin_user_id=admin.id, token_hash=hash_session_token(token),
                        created_at=now, expires_at=now + SESSION_LIFETIME))
    db.commit()
    return token


def find_admin(db: Session, token: str) -> AdminUser | None:
    return db.scalar(
        select(AdminUser).join(AdminSession, AdminSession.admin_user_id == AdminUser.id)
        .where(AdminSession.token_hash == hash_session_token(token),
               AdminSession.expires_at > utcnow(), AdminUser.is_active))


def end_session(db: Session, token: str) -> None:
    db.execute(delete(AdminSession).where(AdminSession.token_hash == hash_session_token(token)))
    db.commit()
