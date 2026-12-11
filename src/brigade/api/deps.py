"""Request plumbing: the database session, the clock, the signed-in user and the CSRF check."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from brigade.config import Settings
from brigade.models import AuthSession, User
from brigade.rbac import Permission, allows
from brigade.security import csrf_matches, resolve

SESSION_COOKIE = "brigade_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_db(request: Request) -> Iterator[Session]:
    """One transaction per request: committed if the route returns, rolled back if it raises."""
    factory: sessionmaker[Session] = request.app.state.sessions
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_now(request: Request) -> datetime:
    clock: Callable[[], datetime] = request.app.state.clock
    return clock()


Db = Annotated[Session, Depends(get_db)]
Now = Annotated[datetime, Depends(get_now)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def current_session(request: Request, db: Db, now: Now) -> AuthSession:
    session = resolve(db, request.cookies.get(SESSION_COOKIE), now)
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "sign in first")
    if request.method not in SAFE_METHODS and not csrf_matches(
        session, request.headers.get(CSRF_HEADER)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing or wrong CSRF token")
    return session


CurrentSession = Annotated[AuthSession, Depends(current_session)]


def current_user(session: CurrentSession) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


def needs(permission: Permission) -> Callable[[User], User]:
    """A dependency that refuses the request unless the user's role allows ``permission``."""

    def check(user: CurrentUser) -> User:
        if not allows(user.role, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"{user.role} may not {permission}")
        return user

    return check
