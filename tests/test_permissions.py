"""Every route against every role, read from one table.

The request bodies are deliberately empty or invalid. FastAPI resolves the permission
dependency before it validates a body, so a role that is allowed gets past the permission
check (and then a 422, 404 or 200), while a role that is not allowed gets 403. That isolates
the permission layer from the business rules tested elsewhere.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from brigade.models import Role
from brigade.rbac import MATRIX, Permission
from tests.conftest import Api

P = Permission

ROUTES: list[tuple[str, str, Permission]] = [
    ("GET", "/api/regions", P.READ_REFERENCE),
    ("GET", "/api/zones", P.READ_REFERENCE),
    ("PATCH", "/api/zones/1", P.WRITE_REFERENCE),
    ("GET", "/api/stations", P.READ_REFERENCE),
    ("PATCH", "/api/stations/1", P.WRITE_REFERENCE),
    ("GET", "/api/vehicles", P.READ_REFERENCE),
    ("POST", "/api/vehicles", P.WRITE_REFERENCE),
    ("POST", "/api/vehicles/1/move", P.WRITE_REFERENCE),
    ("DELETE", "/api/vehicles/999", P.WRITE_REFERENCE),
    ("POST", "/api/vehicles/1/status", P.SET_VEHICLE_STATUS),
    ("GET", "/api/crews", P.READ_REFERENCE),
    ("POST", "/api/crews", P.WRITE_REFERENCE),
    ("PUT", "/api/crews/1", P.WRITE_REFERENCE),
    ("DELETE", "/api/crews/999", P.WRITE_REFERENCE),
    ("GET", "/api/call-types", P.READ_REFERENCE),
    ("POST", "/api/call-types", P.WRITE_REFERENCE),
    ("PUT", "/api/call-types/1", P.WRITE_REFERENCE),
    ("GET", "/api/incidents", P.READ_INCIDENTS),
    ("GET", "/api/incidents/999", P.READ_INCIDENTS),
    ("POST", "/api/incidents", P.LOG_INCIDENTS),
    ("POST", "/api/incidents/999/assign", P.DISPATCH),
    ("POST", "/api/incidents/999/release", P.DISPATCH),
    ("POST", "/api/incidents/999/arrive", P.DISPATCH),
    ("POST", "/api/incidents/999/close", P.DISPATCH),
    ("POST", "/api/incidents/999/cancel", P.DISPATCH),
    ("GET", "/api/aid", P.READ_AID),
    ("GET", "/api/aid/999", P.READ_AID),
    ("GET", "/api/aid/999/lendable", P.DECIDE_AID),
    ("POST", "/api/aid", P.REQUEST_AID),
    ("POST", "/api/aid/999/approve", P.DECIDE_AID),
    ("POST", "/api/aid/999/refuse", P.DECIDE_AID),
    ("POST", "/api/aid/999/cancel", P.REQUEST_AID),
    ("POST", "/api/aid/999/return", P.REQUEST_AID),
    ("GET", "/api/coverage", P.READ_COVERAGE),
    ("POST", "/api/erlang", P.READ_COVERAGE),
    ("GET", "/api/dashboard", P.READ_COVERAGE),
    ("GET", "/api/audit", P.READ_AUDIT),
    ("GET", "/api/users", P.MANAGE_USERS),
    ("POST", "/api/users", P.MANAGE_USERS),
    ("PATCH", "/api/users/1", P.MANAGE_USERS),
    ("POST", "/api/users/1/password", P.MANAGE_USERS),
]

USERS = {
    Role.VIEWER: "viewer@brigade.example",
    Role.DISPATCHER: "ard.dispatcher@brigade.example",
    Role.COMMANDER: "ard.commander@brigade.example",
    Role.COORDINATOR: "coordinator@brigade.example",
    Role.ADMIN: "admin@brigade.example",
}

OPEN_ROUTES = {
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/password"),
    ("GET", "/api/health"),
}
"""Routes any signed-in user (or anyone, for login and health) may call."""


def _normalise(path: str) -> str:
    return "/".join("{}" if part.isdigit() else part for part in path.split("/"))


def test_every_api_route_is_in_the_table(app: FastAPI) -> None:
    """A new route without a row here would have no permission test."""
    declared = {(method, _normalise(path)) for method, path, _ in ROUTES}
    declared |= {(method, _normalise(path)) for method, path in OPEN_ROUTES}
    missing = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api"):
            continue
        path = _normalise(
            "/".join("{}" if part.startswith("{") else part for part in route.path.split("/"))
        )
        for method in route.methods or set():
            if (method, path) not in declared:
                missing.append(f"{method} {route.path}")
    assert not missing, missing


@pytest.mark.parametrize("role", list(USERS), ids=lambda role: role.value)
def test_each_role_reaches_exactly_the_routes_its_permissions_allow(
    role: Role, login: Callable[[str], Api]
) -> None:
    api = login(USERS[role])
    wrong: list[str] = []
    for method, path, permission in ROUTES:
        kwargs: dict[str, object] = {} if method in ("GET", "DELETE") else {"json": {}}
        if method == "GET":
            response = api.get(path)
        else:
            response = getattr(api, method.lower())(path, **kwargs)
        allowed = permission in MATRIX[role]
        refused = response.status_code == 403
        if allowed == refused:
            expected = "allowed" if allowed else "refused"
            wrong.append(f"{method} {path}: expected {expected}, got {response.status_code}")
    assert not wrong, "\n".join(wrong)


def test_admins_manage_people_but_do_not_run_incidents() -> None:
    assert P.MANAGE_USERS in MATRIX[Role.ADMIN]
    assert P.DISPATCH not in MATRIX[Role.ADMIN]
    assert P.DECIDE_AID not in MATRIX[Role.ADMIN]


def test_every_role_can_read_the_board() -> None:
    for role, permissions in MATRIX.items():
        assert P.READ_INCIDENTS in permissions, role
        assert P.READ_COVERAGE in permissions, role
