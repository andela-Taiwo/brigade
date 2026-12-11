"""Signing in and out, lockout, expiry and the CSRF check."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade.models import AuthSession, User
from tests.conftest import Api, Clock


def test_signing_in_returns_the_user_their_permissions_and_a_csrf_token(anon: Api) -> None:
    response = anon.client.post(
        "/api/auth/login",
        json={"email": "ARD.Dispatcher@brigade.example ", "password": "correct-horse-battery"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "dispatcher"
    assert "incidents:dispatch" in body["permissions"]
    assert "users:manage" not in body["permissions"]
    assert body["csrf_token"]
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_the_session_token_is_stored_only_as_a_hash(anon: Api, db: Session) -> None:
    response = anon.client.post(
        "/api/auth/login",
        json={"email": "viewer@brigade.example", "password": "correct-horse-battery"},
    )
    token = response.cookies["brigade_session"]

    stored = db.scalars(select(AuthSession.token_hash)).all()

    assert stored
    assert token not in stored


def test_a_wrong_password_and_an_unknown_email_look_the_same(anon: Api) -> None:
    wrong = anon.client.post(
        "/api/auth/login", json={"email": "viewer@brigade.example", "password": "nope-nope-nope"}
    )
    unknown = anon.client.post(
        "/api/auth/login", json={"email": "nobody@brigade.example", "password": "nope-nope-nope"}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_failures_lock_the_account_until_the_lockout_passes(
    anon: Api, clock: Clock
) -> None:
    attempt = {"email": "viewer@brigade.example", "password": "wrong-password-x"}
    for _ in range(5):
        assert anon.client.post("/api/auth/login", json=attempt).status_code == 401

    right = {"email": "viewer@brigade.example", "password": "correct-horse-battery"}
    locked = anon.client.post("/api/auth/login", json=right)
    assert locked.status_code == 401
    assert "try again later" in locked.json()["detail"]

    clock.advance(minutes=16)
    assert anon.client.post("/api/auth/login", json=right).status_code == 200


def test_a_successful_sign_in_resets_the_failure_count(anon: Api, db: Session) -> None:
    for _ in range(3):
        anon.client.post(
            "/api/auth/login", json={"email": "viewer@brigade.example", "password": "bad-bad-bad"}
        )
    anon.client.post(
        "/api/auth/login",
        json={"email": "viewer@brigade.example", "password": "correct-horse-battery"},
    )

    user = db.scalar(select(User).where(User.email == "viewer@brigade.example"))
    assert user is not None
    assert user.failed_logins == 0


def test_requests_without_a_session_are_refused(anon: Api) -> None:
    assert anon.get("/api/auth/me").status_code == 401
    assert anon.get("/api/incidents").status_code == 401


def test_a_write_without_the_csrf_token_is_refused(viewer: Api, ard_dispatcher: Api) -> None:
    no_token = ard_dispatcher.client.post("/api/incidents", json={"call_type_id": 1, "zone_id": 1})
    wrong_token = ard_dispatcher.client.post(
        "/api/incidents",
        json={"call_type_id": 1, "zone_id": 1},
        headers={"X-CSRF-Token": viewer.csrf},
    )

    assert no_token.status_code == 403
    assert wrong_token.status_code == 403


def test_a_session_expires(viewer: Api, clock: Clock) -> None:
    assert viewer.get("/api/auth/me").status_code == 200

    clock.advance(hours=12, seconds=1)

    assert viewer.get("/api/auth/me").status_code == 401


def test_signing_out_ends_the_session(viewer: Api) -> None:
    assert viewer.post("/api/auth/logout").status_code == 204

    assert viewer.get("/api/auth/me").status_code == 401


def test_a_disabled_user_is_signed_out_at_once(admin: Api, viewer: Api, db: Session) -> None:
    user = db.scalar(select(User).where(User.email == "viewer@brigade.example"))
    assert user is not None

    assert admin.patch(f"/api/users/{user.id}", json={"active": False}).status_code == 200

    assert viewer.get("/api/auth/me").status_code == 401


def test_changing_your_password_needs_the_current_one_and_signs_you_out(
    login: Callable[[str], Api], app: object
) -> None:
    me = login("viewer@brigade.example")

    wrong = me.post(
        "/api/auth/password", json={"current": "not-my-password", "new": "a-brand-new-password"}
    )
    assert wrong.status_code == 422

    short = me.post("/api/auth/password", json={"current": "correct-horse-battery", "new": "short"})
    assert short.status_code == 422

    done = me.post(
        "/api/auth/password",
        json={"current": "correct-horse-battery", "new": "a-brand-new-password"},
    )
    assert done.status_code == 204
    assert me.get("/api/auth/me").status_code == 401

    fresh = TestClient(app)  # type: ignore[arg-type]
    again = fresh.post(
        "/api/auth/login",
        json={"email": "viewer@brigade.example", "password": "a-brand-new-password"},
    )
    assert again.status_code == 200
