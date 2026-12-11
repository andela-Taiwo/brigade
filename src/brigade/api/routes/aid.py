"""Mutual aid requests between regions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from brigade.api.deps import Db, Now, needs
from brigade.api.schemas import AidApproveIn, AidOut, AidRefuseIn, AidRequestIn, VehicleOut
from brigade.models import AidStatus, User
from brigade.rbac import Permission
from brigade.services import mutual_aid as service

router = APIRouter(prefix="/api/aid", tags=["mutual aid"])

Reader = Annotated[User, Depends(needs(Permission.READ_AID))]
Requester = Annotated[User, Depends(needs(Permission.REQUEST_AID))]
Decider = Annotated[User, Depends(needs(Permission.DECIDE_AID))]


@router.get("")
def list_requests(
    _: Reader, db: Db, region_id: int | None = None, status: AidStatus | None = None
) -> list[AidOut]:
    return [
        AidOut.model_validate(r)
        for r in service.list_requests(db, region_id=region_id, status=status)
    ]


@router.get("/{request_id}")
def get_request(request_id: int, _: Reader, db: Db) -> AidOut:
    return AidOut.model_validate(service.get_request(db, request_id))


@router.get("/{request_id}/lendable")
def lendable(request_id: int, _: Decider, db: Db) -> list[VehicleOut]:
    """Engines the lending region could send now, one of the type always kept back."""
    request = service.get_request(db, request_id)
    return [VehicleOut.model_validate(v) for v in service.lendable(db, request)]


@router.post("", status_code=status.HTTP_201_CREATED)
def request_aid(body: AidRequestIn, actor: Requester, db: Db, now: Now) -> AidOut:
    request = service.request_aid(
        db,
        actor,
        lending_region_id=body.lending_region_id,
        vehicle_type=body.vehicle_type,
        count=body.count,
        reason=body.reason,
        requesting_region_id=body.requesting_region_id,
        now=now,
    )
    return AidOut.model_validate(request)


@router.post("/{request_id}/approve")
def approve(request_id: int, body: AidApproveIn, actor: Decider, db: Db, now: Now) -> AidOut:
    request = service.approve(
        db, actor, request_id, vehicle_ids=body.vehicle_ids, note=body.note, now=now
    )
    return AidOut.model_validate(request)


@router.post("/{request_id}/refuse")
def refuse(request_id: int, body: AidRefuseIn, actor: Decider, db: Db, now: Now) -> AidOut:
    return AidOut.model_validate(service.refuse(db, actor, request_id, note=body.note, now=now))


@router.post("/{request_id}/cancel")
def cancel(request_id: int, actor: Requester, db: Db, now: Now) -> AidOut:
    return AidOut.model_validate(service.cancel(db, actor, request_id, now))


@router.post("/{request_id}/return")
def return_vehicles(request_id: int, actor: Requester, db: Db, now: Now) -> AidOut:
    return AidOut.model_validate(service.return_vehicles(db, actor, request_id, now))
