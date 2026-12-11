"""Mutual aid: one region lends engines to another, with a person deciding each request.

    pending ──approve──▶ approved ──return──▶ returned
       │
       ├──refuse──▶ refused
       └──cancel──▶ cancelled

Two rules are enforced here. Whoever asked cannot approve their own request: the lending
region, or the national coordinator, decides. And a region never lends its last available
engine of the requested type. Which engines to lend so that *cover* is kept (rather than a
simple count) is the disaster session's policy; this is the floor beneath it.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade import audit
from brigade.errors import Conflict, Invalid, NotFound
from brigade.models import (
    AidStatus,
    MutualAidRequest,
    Region,
    Role,
    Station,
    User,
    Vehicle,
    VehicleStatus,
    VehicleType,
)
from brigade.rbac import Forbidden, Permission, require, require_scope

MAX_PER_REQUEST = 5


def list_requests(
    db: Session, *, region_id: int | None = None, status: AidStatus | None = None
) -> Sequence[MutualAidRequest]:
    query = select(MutualAidRequest).order_by(MutualAidRequest.requested_at.desc())
    if region_id is not None:
        query = query.where(
            (MutualAidRequest.requesting_region_id == region_id)
            | (MutualAidRequest.lending_region_id == region_id)
        )
    if status is not None:
        query = query.where(MutualAidRequest.status == status)
    return db.scalars(query).all()


def get_request(db: Session, request_id: int) -> MutualAidRequest:
    request = db.get(MutualAidRequest, request_id)
    if request is None:
        raise NotFound(f"mutual aid request {request_id} does not exist")
    return request


def _free_at_home(db: Session, region_id: int, kind: VehicleType) -> list[Vehicle]:
    return list(
        db.scalars(
            select(Vehicle)
            .join(Station)
            .where(
                Station.region_id == region_id,
                Vehicle.type == kind,
                Vehicle.status == VehicleStatus.AVAILABLE,
                Vehicle.on_loan_to_region_id.is_(None),
            )
            .order_by(Vehicle.callsign)
        )
    )


def lendable(db: Session, request: MutualAidRequest) -> list[Vehicle]:
    """Engines the lending region could send now, keeping one of the type back."""
    free = _free_at_home(db, request.lending_region_id, request.vehicle_type)
    return free[: max(0, len(free) - 1)]


def request_aid(
    db: Session,
    actor: User,
    *,
    lending_region_id: int,
    vehicle_type: VehicleType,
    count: int,
    reason: str,
    requesting_region_id: int | None,
    now: datetime,
) -> MutualAidRequest:
    require(actor, Permission.REQUEST_AID)
    if actor.role == Role.COMMANDER:
        if requesting_region_id not in (None, actor.region_id):
            raise Forbidden("a commander asks for help for their own region")
        requesting_region_id = actor.region_id
    if requesting_region_id is None:
        raise Invalid("say which region needs the help")
    require_scope(actor, requesting_region_id)
    if db.get(Region, lending_region_id) is None or db.get(Region, requesting_region_id) is None:
        raise Invalid("both regions must exist")
    if lending_region_id == requesting_region_id:
        raise Invalid("a region cannot lend to itself")
    if not 1 <= count <= MAX_PER_REQUEST:
        raise Invalid(f"ask for between 1 and {MAX_PER_REQUEST} vehicles")
    if not reason.strip():
        raise Invalid("give a reason")

    request = MutualAidRequest(
        requesting_region_id=requesting_region_id,
        lending_region_id=lending_region_id,
        vehicle_type=vehicle_type,
        count=count,
        reason=reason.strip(),
        status=AidStatus.PENDING,
        requested_by_id=actor.id,
        requested_at=now,
        vehicle_ids=[],
    )
    db.add(request)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="aid.request",
        entity="mutual_aid",
        entity_id=request.id,
        at=now,
        after=audit.snapshot(request),
    )
    return request


def _may_decide(actor: User, request: MutualAidRequest) -> None:
    require(actor, Permission.DECIDE_AID)
    if actor.id == request.requested_by_id:
        raise Forbidden("you cannot decide a request you made")
    if actor.role == Role.COMMANDER and actor.region_id != request.lending_region_id:
        raise Forbidden("only the lending region's commander or the coordinator decides")


def approve(
    db: Session,
    actor: User,
    request_id: int,
    *,
    vehicle_ids: list[int],
    note: str,
    now: datetime,
) -> MutualAidRequest:
    request = get_request(db, request_id)
    _may_decide(actor, request)
    if request.status != AidStatus.PENDING:
        raise Conflict(f"the request is already {request.status}")
    if len(set(vehicle_ids)) != request.count:
        raise Invalid(f"choose exactly {request.count} different vehicle(s)")

    allowed = {vehicle.id: vehicle for vehicle in lendable(db, request)}
    chosen: list[Vehicle] = []
    for vehicle_id in vehicle_ids:
        vehicle = allowed.get(vehicle_id)
        if vehicle is None:
            raise Conflict(
                f"vehicle {vehicle_id} cannot be lent: it must be a free "
                f"{request.vehicle_type.value} at home in the lending region, and the region "
                "keeps one back"
            )
        chosen.append(vehicle)

    before = audit.snapshot(request)
    for vehicle in chosen:
        vehicle.on_loan_to_region_id = request.requesting_region_id
    request.status = AidStatus.APPROVED
    request.vehicle_ids = sorted(vehicle_ids)
    request.decided_by_id = actor.id
    request.decided_at = now
    request.decision_note = note.strip()
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="aid.approve",
        entity="mutual_aid",
        entity_id=request.id,
        at=now,
        before=before,
        after=audit.snapshot(request),
    )
    return request


def refuse(
    db: Session, actor: User, request_id: int, *, note: str, now: datetime
) -> MutualAidRequest:
    request = get_request(db, request_id)
    _may_decide(actor, request)
    if request.status != AidStatus.PENDING:
        raise Conflict(f"the request is already {request.status}")
    if not note.strip():
        raise Invalid("say why the request is refused")
    before = audit.snapshot(request)
    request.status = AidStatus.REFUSED
    request.decided_by_id = actor.id
    request.decided_at = now
    request.decision_note = note.strip()
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="aid.refuse",
        entity="mutual_aid",
        entity_id=request.id,
        at=now,
        before=before,
        after=audit.snapshot(request),
    )
    return request


def cancel(db: Session, actor: User, request_id: int, now: datetime) -> MutualAidRequest:
    require(actor, Permission.REQUEST_AID)
    request = get_request(db, request_id)
    require_scope(actor, request.requesting_region_id)
    if request.status != AidStatus.PENDING:
        raise Conflict(f"the request is already {request.status}")
    before = audit.snapshot(request)
    request.status = AidStatus.CANCELLED
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="aid.cancel",
        entity="mutual_aid",
        entity_id=request.id,
        at=now,
        before=before,
        after=audit.snapshot(request),
    )
    return request


def return_vehicles(db: Session, actor: User, request_id: int, now: datetime) -> MutualAidRequest:
    """Send loaned engines home. Every one must be free: none can leave a live call."""
    require(actor, Permission.REQUEST_AID)
    request = get_request(db, request_id)
    require_scope(actor, request.requesting_region_id)
    if request.status != AidStatus.APPROVED:
        raise Conflict(f"only approved aid can be returned, not {request.status}")
    vehicles = [db.get(Vehicle, vehicle_id) for vehicle_id in request.vehicle_ids]
    busy = [v.callsign for v in vehicles if v is not None and v.status != VehicleStatus.AVAILABLE]
    if busy:
        raise Conflict(f"still committed: {', '.join(busy)}")
    before = audit.snapshot(request)
    for vehicle in vehicles:
        if vehicle is not None:
            vehicle.on_loan_to_region_id = None
    request.status = AidStatus.RETURNED
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="aid.return",
        entity="mutual_aid",
        entity_id=request.id,
        at=now,
        before=before,
        after=audit.snapshot(request),
    )
    return request
