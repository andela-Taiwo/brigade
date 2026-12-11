"""User administration: roles need the right scope, and the system keeps an admin."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy.orm import Session

from tests.conftest import Api, user_id


def _new(admin: Api, **overrides: object) -> object:
    body = {
        "email": "new.dispatcher@brigade.example",
        "name": "Nell New",
        "role": "dispatcher",
        "region_id": 1,
        "password": "a-long-enough-password",
        **overrides,
    }
    return admin.post("/api/users", json=body)


def test_an_admin_creates_a_user_who_can_then_sign_in(
    admin: Api, login: Callable[[str, str], Api]
) -> None:
    response = _new(admin)

    assert response.status_code == 201  # type: ignore[attr-defined]
    me = login("new.dispatcher@brigade.example", "a-long-enough-password")
    assert me.get("/api/auth/me").json()["user"]["role"] == "dispatcher"


def test_emails_are_unique_ignoring_case(admin: Api) -> None:
    _new(admin)

    again = _new(admin, email="NEW.Dispatcher@brigade.example")

    assert again.status_code == 409  # type: ignore[attr-defined]


def test_regional_roles_need_a_region_and_national_roles_must_not_have_one(admin: Api) -> None:
    no_region = _new(admin, region_id=None)
    coordinator_with_region = _new(admin, role="coordinator", region_id=1)

    assert no_region.status_code == 422  # type: ignore[attr-defined]
    assert coordinator_with_region.status_code == 422  # type: ignore[attr-defined]


def test_short_passwords_are_refused(admin: Api) -> None:
    response = _new(admin, password="short")

    assert response.status_code == 422  # type: ignore[attr-defined]
    assert "12 characters" in response.json()["detail"]  # type: ignore[attr-defined]


def test_changing_a_role_signs_the_user_out(admin: Api, ard_dispatcher: Api, db: Session) -> None:
    target = user_id(db, "ard.dispatcher@brigade.example")

    response = admin.patch(f"/api/users/{target}", json={"role": "commander"})

    assert response.json()["role"] == "commander"
    assert ard_dispatcher.get("/api/auth/me").status_code == 401


def test_renaming_does_not_sign_the_user_out(admin: Api, ard_dispatcher: Api, db: Session) -> None:
    target = user_id(db, "ard.dispatcher@brigade.example")

    admin.patch(f"/api/users/{target}", json={"name": "Sam A. Ardmoor"})

    assert ard_dispatcher.get("/api/auth/me").status_code == 200


def test_moving_a_dispatcher_to_national_needs_the_region_cleared(admin: Api, db: Session) -> None:
    target = user_id(db, "ard.dispatcher@brigade.example")

    keeps_region = admin.patch(f"/api/users/{target}", json={"role": "viewer"})
    cleared = admin.patch(f"/api/users/{target}", json={"role": "viewer", "clear_region": True})

    assert keeps_region.status_code == 422
    assert cleared.json()["region_id"] is None


def test_the_last_admin_cannot_be_demoted_or_disabled(admin: Api, db: Session) -> None:
    me = user_id(db, "admin@brigade.example")

    demote = admin.patch(f"/api/users/{me}", json={"role": "viewer"})
    disable = admin.patch(f"/api/users/{me}", json={"active": False})

    assert demote.status_code == 409
    assert disable.status_code == 409


def test_a_password_reset_unlocks_the_account_and_ends_its_sessions(
    admin: Api, viewer: Api, anon: Api, db: Session
) -> None:
    for _ in range(5):
        anon.client.post(
            "/api/auth/login", json={"email": "viewer@brigade.example", "password": "x" * 12}
        )
    target = user_id(db, "viewer@brigade.example")

    reset = admin.post(f"/api/users/{target}/password", json={"password": "another-long-one-1"})

    assert reset.status_code == 204
    assert viewer.get("/api/auth/me").status_code == 401
    fresh = anon.client.post(
        "/api/auth/login",
        json={"email": "viewer@brigade.example", "password": "another-long-one-1"},
    )
    assert fresh.status_code == 200


def test_the_audit_never_records_a_password_hash(admin: Api) -> None:
    _new(admin)

    entries = admin.get("/api/audit", params={"entity": "user"}).json()

    created = next(e for e in entries if e["action"] == "user.create")
    assert "password_hash" not in created["after"]
    assert created["after"]["email"] == "new.dispatcher@brigade.example"
