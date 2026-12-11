"""User administration. Admins only."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from brigade.api.deps import Db, Now, needs
from brigade.api.schemas import PasswordResetIn, UserCreateIn, UserOut, UserUpdateIn
from brigade.models import User
from brigade.rbac import Permission
from brigade.services import users as service

router = APIRouter(prefix="/api/users", tags=["users"])

Admin = Annotated[User, Depends(needs(Permission.MANAGE_USERS))]


@router.get("")
def list_users(actor: Admin, db: Db) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in service.list_users(db, actor)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreateIn, actor: Admin, db: Db, now: Now) -> UserOut:
    user = service.create_user(
        db,
        actor,
        email=body.email,
        name=body.name,
        role=body.role,
        region_id=body.region_id,
        password=body.password,
        now=now,
    )
    return UserOut.model_validate(user)


@router.patch("/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, actor: Admin, db: Db, now: Now) -> UserOut:
    user = service.update_user(
        db,
        actor,
        user_id,
        name=body.name,
        role=body.role,
        region_id=body.region_id,
        clear_region=body.clear_region,
        active=body.active,
        now=now,
    )
    return UserOut.model_validate(user)


@router.post("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(user_id: int, body: PasswordResetIn, actor: Admin, db: Db, now: Now) -> None:
    service.reset_password(db, actor, user_id, body.password, now)
