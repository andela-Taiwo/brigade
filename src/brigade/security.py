"""Passwords, sign-in sessions and lockout.

Sessions are rows, not signed tokens: signing out, disabling a user or changing their role
takes effect on the next request, with nothing to wait out. The browser holds a random token
in an HTTP-only cookie; the database holds only its SHA-256, so a copy of the database does
not let anyone sign in. Every session also carries a CSRF token that writes must echo in a
header, because a cookie is sent on cross-site requests too.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade.config import Settings
from brigade.models import AuthSession, User

_hasher = PasswordHasher()

MIN_PASSWORD_LENGTH = 12


class AuthError(Exception):
    """Sign-in failed. The message never says whether the email exists."""


class PasswordTooWeakError(ValueError):
    pass


def hash_password(password: str) -> str:
    check_password_strength(password)
    return _hasher.hash(password)


def check_password_strength(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordTooWeakError(f"passwords must be at least {MIN_PASSWORD_LENGTH} characters")
    if password.strip() != password or not password.strip():
        raise PasswordTooWeakError("passwords must not start or end with spaces")


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# A real hash of a random password, so an unknown email costs the same time as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


@dataclass(frozen=True, slots=True)
class SignIn:
    token: str
    """The raw token for the cookie. It is never stored."""
    session: AuthSession


def sign_in(db: Session, email: str, password: str, now: datetime, settings: Settings) -> SignIn:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_password(_DUMMY_HASH, password)
        raise AuthError("email or password is wrong")
    if not user.active:
        raise AuthError("this account is disabled")
    if user.locked_until is not None and user.locked_until > now:
        raise AuthError("too many failed attempts; try again later")

    if not verify_password(user.password_hash, password):
        user.failed_logins += 1
        if user.failed_logins >= settings.max_failed_logins:
            user.locked_until = now + settings.lockout
            user.failed_logins = 0
        db.flush()
        raise AuthError("email or password is wrong")

    user.failed_logins = 0
    user.locked_until = None
    token = secrets.token_urlsafe(32)
    session = AuthSession(
        token_hash=_digest(token),
        csrf_token=secrets.token_urlsafe(24),
        user_id=user.id,
        created_at=now,
        expires_at=now + settings.session_ttl,
    )
    db.add(session)
    db.flush()
    return SignIn(token=token, session=session)


def resolve(db: Session, token: str | None, now: datetime) -> AuthSession | None:
    """The live session for a cookie token, or None. A disabled user has no live session."""
    if not token:
        return None
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == _digest(token)))
    if session is None or session.revoked or session.expires_at <= now:
        return None
    if not session.user.active:
        return None
    return session


def csrf_matches(session: AuthSession, header: str | None) -> bool:
    return header is not None and hmac.compare_digest(session.csrf_token, header)


def revoke_all(db: Session, user_id: int) -> int:
    """End every session a user has, e.g. after a role change or a password reset."""
    sessions = db.scalars(
        select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked.is_(False))
    ).all()
    for session in sessions:
        session.revoked = True
    return len(sessions)
