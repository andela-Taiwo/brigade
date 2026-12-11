"""Who may do what, in one table.

Authorisation has two parts and both are needed:

- **Permission**: does this role allow the action at all? Read from ``MATRIX``.
- **Scope**: is the object in the user's patch? Dispatchers and commanders act only in their
  own region; national roles act anywhere. A role check alone would let a dispatcher in one
  region close another region's incident.

Routes never test roles directly. They ask for a permission, and the service asks for the
scope, so a reviewer can read every rule here.
"""

from __future__ import annotations

from enum import StrEnum

from brigade.models import Role, User


class Permission(StrEnum):
    READ_REFERENCE = "reference:read"
    WRITE_REFERENCE = "reference:write"
    READ_INCIDENTS = "incidents:read"
    LOG_INCIDENTS = "incidents:log"
    DISPATCH = "incidents:dispatch"
    SET_VEHICLE_STATUS = "vehicles:set_status"
    READ_AID = "aid:read"
    REQUEST_AID = "aid:request"
    DECIDE_AID = "aid:decide"
    READ_COVERAGE = "coverage:read"
    MANAGE_USERS = "users:manage"
    READ_AUDIT = "audit:read"


_READ = {
    Permission.READ_REFERENCE,
    Permission.READ_INCIDENTS,
    Permission.READ_AID,
    Permission.READ_COVERAGE,
}
_DISPATCH = _READ | {Permission.LOG_INCIDENTS, Permission.DISPATCH}
_COMMAND = _DISPATCH | {
    Permission.SET_VEHICLE_STATUS,
    Permission.REQUEST_AID,
    Permission.DECIDE_AID,
}

MATRIX: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset(_READ),
    Role.DISPATCHER: frozenset(_DISPATCH),
    Role.COMMANDER: frozenset(_COMMAND),
    Role.COORDINATOR: frozenset(_COMMAND | {Permission.READ_AUDIT}),
    Role.ADMIN: frozenset(
        _READ | {Permission.WRITE_REFERENCE, Permission.MANAGE_USERS, Permission.READ_AUDIT}
    ),
}
"""Admins manage the system and its people; they do not run incidents. Coordinators do."""

REGIONAL_ROLES = frozenset({Role.DISPATCHER, Role.COMMANDER})
"""Roles that must belong to a region and act only inside it."""


class Forbidden(Exception):
    """The user is signed in but may not do this."""


def allows(role: Role, permission: Permission) -> bool:
    return permission in MATRIX[role]


def require(user: User, permission: Permission) -> None:
    if not allows(user.role, permission):
        raise Forbidden(f"{user.role} may not {permission}")


def in_scope(user: User, region_id: int) -> bool:
    """Whether the user may act on something in ``region_id``."""
    if user.role in REGIONAL_ROLES:
        return user.region_id == region_id
    return True


def require_scope(user: User, region_id: int) -> None:
    if not in_scope(user, region_id):
        raise Forbidden("that belongs to another region")


def visible_region(user: User) -> int | None:
    """The region a list should be limited to, or None for every region.

    Reads are national for everyone: a dispatcher needs to see a neighbour's incidents to ask
    for help. Writes are what scope limits.
    """
    return None


def permissions_for(role: Role) -> list[str]:
    """For the browser, which hides what the server would refuse anyway."""
    return sorted(permission.value for permission in MATRIX[role])
