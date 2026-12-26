"""Password hashing, session tokens, the login limit and CSRF protection (TDD section 10)."""
import hashlib
import hmac
import secrets
import threading
import time
from collections import deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id
# Each hash needs 64 MiB, so a burst of logins must not run them all at once.
_hash_slots = threading.BoundedSemaphore(4)
# Checked when the account doesn't exist, so both failures take equally long.
_UNKNOWN_ACCOUNT_HASH = _hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    with _hash_slots:
        try:
            matches = _hasher.verify(password_hash or _UNKNOWN_ACCOUNT_HASH, password)
        except (VerificationError, InvalidHashError):
            return False
    return matches and password_hash is not None


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """What the database stores. A leaked table is useless without the cookie's token."""
    secret = get_settings().session_secret.get_secret_value()
    return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()


class LoginLimiter:
    """At most `limit` attempts per account in `window` seconds.

    Counted per account and not per address, because the web app proxies every login. Kept in
    memory, which is enough for the MVP's single API process.
    """

    def __init__(self, limit: int = 10, window: float = 15 * 60):
        self._limit, self._window = limit, window
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, account: str) -> bool:
        """Count one attempt, unless the account has used them all."""
        now = time.monotonic()
        with self._lock:
            for key, times in list(self._attempts.items()):
                while times and times[0] <= now - self._window:
                    times.popleft()
                if not times:
                    del self._attempts[key]
            times = self._attempts.setdefault(account, deque())
            if len(times) >= self._limit:
                return False
            times.append(now)
            return True

    def reset(self, account: str | None = None) -> None:
        with self._lock:
            if account is None:
                self._attempts.clear()
            else:
                self._attempts.pop(account, None)


login_limiter = LoginLimiter()


def require_same_origin(request: Request) -> None:
    """CSRF protection: a request that changes something must come from our own web app.

    Browsers always send Origin with a POST and pages can't forge it. SameSite=Lax on the
    session cookie is the second layer.
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if request.headers.get("origin") not in get_settings().allowed_origin_list:
        raise HTTPException(403, "This request did not come from an allowed web address.")
