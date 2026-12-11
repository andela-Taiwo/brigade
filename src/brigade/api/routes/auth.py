"""Sign in, sign out, and who am I."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from brigade import audit
from brigade.api.deps import SESSION_COOKIE, AppSettings, CurrentSession, CurrentUser, Db, Now
from brigade.api.schemas import LoginIn, MeOut, PasswordChangeIn, UserOut
from brigade.rbac import permissions_for
from brigade.security import AuthError, sign_in
from brigade.services import users as user_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _me(session: CurrentSession) -> MeOut:
    return MeOut(
        user=UserOut.model_validate(session.user),
        permissions=permissions_for(session.user.role),
        csrf_token=session.csrf_token,
    )


@router.post("/login")
def login(body: LoginIn, response: Response, db: Db, now: Now, settings: AppSettings) -> MeOut:
    try:
        result = sign_in(db, body.email, body.password, now, settings)
    except AuthError as exc:
        # Keep the failed-attempt count: the request's transaction would otherwise roll it back.
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    audit.record(
        db,
        actor=result.session.user,
        action="auth.login",
        entity="user",
        entity_id=result.session.user_id,
        at=now,
    )
    response.set_cookie(
        SESSION_COOKIE,
        result.token,
        max_age=int(settings.session_ttl.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return _me(result.session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: CurrentSession, response: Response, db: Db, now: Now) -> None:
    session.revoked = True
    audit.record(
        db,
        actor=session.user,
        action="auth.logout",
        entity="user",
        entity_id=session.user_id,
        at=now,
    )
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(session: CurrentSession) -> MeOut:
    return _me(session)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChangeIn, user: CurrentUser, response: Response, db: Db, now: Now
) -> None:
    """Changing your password signs you out everywhere, this browser included."""
    user_service.change_own_password(db, user, body.current, body.new, now)
    response.delete_cookie(SESSION_COOKIE, path="/")
