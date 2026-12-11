"""People and their roles."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brigade import audit
from brigade.errors import Conflict, Invalid, NotFound
from brigade.models import Region, Role, User
from brigade.rbac import REGIONAL_ROLES, Permission, require
from brigade.security import hash_password, revoke_all, verify_password


def _check_region(db: Session, role: Role, region_id: int | None) -> None:
    if role in REGIONAL_ROLES and region_id is None:
        raise Invalid(f"a {role} must belong to a region")
    if role not in REGIONAL_ROLES and region_id is not None:
        raise Invalid(f"a {role} acts nationally and must not have a region")
    if region_id is not None and db.get(Region, region_id) is None:
        raise Invalid(f"region {region_id} does not exist")


def _active_admins(db: Session) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(User).where(User.role == Role.ADMIN, User.active)
        )
        or 0
    )


def list_users(db: Session, actor: User) -> list[User]:
    require(actor, Permission.MANAGE_USERS)
    return list(db.scalars(select(User).order_by(User.email)))


def create_user(
    db: Session,
    actor: User,
    *,
    email: str,
    name: str,
    role: Role,
    region_id: int | None,
    password: str,
    now: datetime,
) -> User:
    require(actor, Permission.MANAGE_USERS)
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise Conflict(f"{email} already has an account")
    _check_region(db, role, region_id)
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise Invalid(str(exc)) from exc
    user = User(
        email=email,
        name=name.strip(),
        role=role,
        region_id=region_id,
        password_hash=password_hash,
        created_at=now,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="user.create",
        entity="user",
        entity_id=user.id,
        at=now,
        after=audit.snapshot(user),
    )
    return user


def update_user(
    db: Session,
    actor: User,
    user_id: int,
    *,
    name: str | None = None,
    role: Role | None = None,
    region_id: int | None = None,
    clear_region: bool = False,
    active: bool | None = None,
    now: datetime,
) -> User:
    """Change a user. A change to role, region or active state signs them out everywhere."""
    require(actor, Permission.MANAGE_USERS)
    user = db.get(User, user_id)
    if user is None:
        raise NotFound(f"user {user_id} does not exist")
    before = audit.snapshot(user)

    new_role = role if role is not None else user.role
    new_region = None if clear_region else (region_id if region_id is not None else user.region_id)
    new_active = active if active is not None else user.active
    _check_region(db, new_role, new_region)

    losing_admin = (
        user.role == Role.ADMIN and user.active and (new_role != Role.ADMIN or not new_active)
    )
    if losing_admin and _active_admins(db) <= 1:
        raise Conflict("the last active admin cannot be demoted or disabled")
    if user.id == actor.id and not new_active:
        raise Conflict("you cannot disable your own account")

    access_changed = (new_role, new_region, new_active) != (user.role, user.region_id, user.active)
    if name is not None:
        user.name = name.strip()
    user.role, user.region_id, user.active = new_role, new_region, new_active
    if access_changed:
        revoke_all(db, user.id)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="user.update",
        entity="user",
        entity_id=user.id,
        at=now,
        before=before,
        after=audit.snapshot(user),
    )
    return user


def reset_password(db: Session, actor: User, user_id: int, password: str, now: datetime) -> None:
    require(actor, Permission.MANAGE_USERS)
    user = db.get(User, user_id)
    if user is None:
        raise NotFound(f"user {user_id} does not exist")
    try:
        user.password_hash = hash_password(password)
    except ValueError as exc:
        raise Invalid(str(exc)) from exc
    user.failed_logins = 0
    user.locked_until = None
    revoke_all(db, user.id)
    audit.record(
        db, actor=actor, action="user.reset_password", entity="user", entity_id=user.id, at=now
    )


def change_own_password(db: Session, user: User, current: str, new: str, now: datetime) -> None:
    """Any signed-in user may change their own password, given the current one."""
    if not verify_password(user.password_hash, current):
        raise Invalid("the current password is wrong")
    if current == new:
        raise Invalid("the new password must differ from the current one")
    try:
        user.password_hash = hash_password(new)
    except ValueError as exc:
        raise Invalid(str(exc)) from exc
    revoke_all(db, user.id)
    audit.record(
        db, actor=user, action="user.change_password", entity="user", entity_id=user.id, at=now
    )
