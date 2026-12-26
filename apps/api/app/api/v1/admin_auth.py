"""Admin sign-in, sign-out and the session check every other admin route uses (SP-031, SP-032)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import login_limiter
from app.models import AdminUser
from app.schemas.admin import AdminOut, LoginRequest
from app.schemas.errors import ErrorEnvelope
from app.services import admin_auth

SESSION_COOKIE = "spandanam_admin"

Database = Annotated[Session, Depends(get_db)]


def require_admin(request: Request, response: Response, db: Database) -> AdminUser:
    response.headers["Cache-Control"] = "no-store"
    token = request.cookies.get(SESSION_COOKIE)
    admin = admin_auth.find_admin(db, token) if token else None
    if admin is None:
        raise HTTPException(401, "Sign in to continue.")
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(require_admin)]

login_router = APIRouter()  # the only admin route that works without a session
router = APIRouter()


def _cookie_options() -> dict:
    return {"httponly": True, "samesite": "lax", "path": "/",
            # Local development and tests use plain http; everything else must be https.
            "secure": get_settings().app_env not in ("development", "test")}


@login_router.post("/login", responses={
    401: {"model": ErrorEnvelope, "description": "Wrong email or password."},
    429: {"model": ErrorEnvelope, "description": "Too many attempts for this account."}})
def login(credentials: LoginRequest, response: Response, db: Database) -> AdminOut:
    if not login_limiter.allow(credentials.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    admin = admin_auth.authenticate(db, credentials.email, credentials.password.get_secret_value())
    if admin is None:
        raise HTTPException(401, "The email or password is incorrect.")
    login_limiter.reset(credentials.email)
    token = admin_auth.start_session(db, admin)
    response.set_cookie(SESSION_COOKIE, token, **_cookie_options(),
                        max_age=int(admin_auth.SESSION_LIFETIME.total_seconds()))
    response.headers["Cache-Control"] = "no-store"
    return AdminOut.model_validate(admin)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Database) -> None:
    admin_auth.end_session(db, request.cookies[SESSION_COOKIE])
    response.delete_cookie(SESSION_COOKIE, **_cookie_options())


@router.get("/me")
def me(admin: CurrentAdmin) -> AdminOut:
    return AdminOut.model_validate(admin)
