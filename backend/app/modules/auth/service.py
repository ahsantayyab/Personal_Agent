"""Owner setup, login sessions, password change."""

import hashlib
import secrets
import time
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.time import as_utc, utcnow
from app.modules.auth.models import AuthSession, Owner
from app.modules.auth.passwords import MIN_LENGTH, hash_password, verify_password

SESSION_DAYS = 30
COOKIE_NAME = "alexa_session"


class AuthError(Exception):
    pass


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_owner(db: Session) -> Owner | None:
    return db.scalars(select(Owner).limit(1)).first()


def check_password_rules(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise AuthError(f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > 200:
        raise AuthError("Password is too long.")


def setup_owner(db: Session, password: str) -> Owner:
    if get_owner(db) is not None:
        raise AuthError("A password is already set. Log in instead.")
    check_password_rules(password)
    owner = Owner(password_hash=hash_password(password))
    db.add(owner)
    db.flush()
    return owner


def check_login(db: Session, password: str) -> bool:
    owner = get_owner(db)
    return owner is not None and verify_password(password, owner.password_hash)


def create_session(db: Session, user_agent: str = "") -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.add(
        AuthSession(
            token_hash=_hash_token(token),
            expires_at=now + timedelta(days=SESSION_DAYS),
            user_agent=user_agent[:200],
        )
    )
    db.flush()
    return token


def valid_session(db: Session, token: str | None, now: datetime | None = None) -> AuthSession | None:
    """Return the session if the token is valid. Sliding expiry: use extends it."""
    if not token:
        return None
    now = now or utcnow()
    session = db.scalars(select(AuthSession).where(AuthSession.token_hash == _hash_token(token))).first()
    if session is None or as_utc(session.expires_at) <= now:
        return None
    if now - as_utc(session.last_seen_at) > timedelta(hours=1):
        session.last_seen_at = now
        session.expires_at = now + timedelta(days=SESSION_DAYS)
        db.flush()
    return session


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _hash_token(token)))


def change_password(db: Session, current: str, new: str, keep_token: str | None) -> None:
    owner = get_owner(db)
    if owner is None or not verify_password(current, owner.password_hash):
        raise AuthError("Current password is wrong.")
    check_password_rules(new)
    owner.password_hash = hash_password(new)
    owner.updated_at = utcnow()
    # Log out every other browser/device.
    keep = _hash_token(keep_token) if keep_token else ""
    db.execute(delete(AuthSession).where(AuthSession.token_hash != keep))
    db.flush()


def reset_owner(db: Session) -> None:
    """Forgot the password: remove it (and all sessions). Data stays; the next visit asks for a new one."""
    db.execute(delete(AuthSession))
    db.execute(delete(Owner))


class LoginThrottle:
    """Slow down password guessing: after 5 failures, wait 60 s (doubling, max 15 min)."""

    def __init__(self) -> None:
        self.failures = 0
        self.locked_until = 0.0

    def check(self) -> float:
        return max(0.0, self.locked_until - time.monotonic())

    def failed(self) -> None:
        self.failures += 1
        if self.failures >= 5:
            self.locked_until = time.monotonic() + min(60 * 2 ** (self.failures - 5), 900)

    def succeeded(self) -> None:
        self.failures = 0
        self.locked_until = 0.0
