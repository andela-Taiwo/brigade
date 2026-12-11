"""Incidents and dispatch by hand.

The life of an incident:

    open ──assign──▶ dispatched ──arrive──▶ on_scene ──close──▶ closed
      │                  │
      └──────cancel──────┴──────────────────────────────────▶ cancelled

Engines are chosen by the dispatcher. Suggesting the nearest engine, and checking every
dispatch from an event log, belong to later sessions; this module enforces the rules a human
dispatcher must not break: an engine is on one call at a time, it serves the region it is in
(its home region, or the region it is on loan to), and a closed call frees every engine on it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brigade import audit
from brigade.errors import Conflict, Invalid, NotFound
from brigade.models import (
    Assignment,
    CallType,
    Incident,
    IncidentStatus,
    Station,
    User,
    Vehicle,
    VehicleStatus,
    Zone,
)
from brigade.rbac import Permission, require, require_scope

ACTIVE = (IncidentStatus.OPEN, IncidentStatus.DISPATCHED, IncidentStatus.ON_SCENE)
COMMITTED = (VehicleStatus.DISPATCHED, VehicleStatus.ON_SCENE)


def serving_region(db: Session, vehicle: Vehicle) -> int:
    """The region a vehicle currently works for."""
    if vehicle.on_loan_to_region_id is not None:
        return vehicle.on_loan_to_region_id
    station = db.get(Station, vehicle.station_id)
    assert station is not None
    return station.region_id


def list_incidents(
    db: Session,
    *,
    region_id: int | None = None,
    status: IncidentStatus | None = None,
    active_only: bool = False,
    limit: int = 200,
) -> Sequence[Incident]:
    query = select(Incident).order_by(Incident.reported_at.desc(), Incident.id.desc())
    if region_id is not None:
        query = query.where(Incident.region_id == region_id)
    if status is not None:
        query = query.where(Incident.status == status)
    if active_only:
        query = query.where(Incident.status.in_(ACTIVE))
    return db.scalars(query.limit(limit)).all()


def get_incident(db: Session, incident_id: int) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise NotFound(f"incident {incident_id} does not exist")
    return incident


def shortfall(incident: Incident) -> list[str]:
    """Vehicle types the call type needs that no current assignment provides."""
    needed = Counter(incident.call_type.required)
    have = Counter(a.vehicle.type.value for a in incident.assignments if a.released_at is None)
    return sorted((needed - have).elements())


def _next_reference(db: Session, now: datetime) -> str:
    day = now.strftime("%Y%m%d")
    prefix = f"INC-{day}-"
    count = (
        db.scalar(
            select(func.count()).select_from(Incident).where(Incident.reference.like(f"{prefix}%"))
        )
        or 0
    )
    return f"{prefix}{count + 1:04d}"


def log_incident(
    db: Session, actor: User, *, call_type_id: int, zone_id: int, notes: str, now: datetime
) -> Incident:
    require(actor, Permission.LOG_INCIDENTS)
    zone = db.get(Zone, zone_id)
    if zone is None:
        raise Invalid(f"zone {zone_id} does not exist")
    if db.get(CallType, call_type_id) is None:
        raise Invalid(f"call type {call_type_id} does not exist")
    require_scope(actor, zone.region_id)

    incident = Incident(
        reference=_next_reference(db, now),
        call_type_id=call_type_id,
        zone_id=zone.id,
        region_id=zone.region_id,
        status=IncidentStatus.OPEN,
        reported_at=now,
        notes=notes.strip(),
        created_by_id=actor.id,
    )
    db.add(incident)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="incident.log",
        entity="incident",
        entity_id=incident.id,
        at=now,
        after=audit.snapshot(incident),
    )
    return incident


def _transition(
    db: Session, actor: User, incident: Incident, to: IncidentStatus, action: str, now: datetime
) -> None:
    before = audit.snapshot(incident)
    incident.status = to
    if to in (IncidentStatus.CLOSED, IncidentStatus.CANCELLED):
        incident.closed_at = now
    db.flush()
    audit.record(
        db,
        actor=actor,
        action=action,
        entity="incident",
        entity_id=incident.id,
        at=now,
        before=before,
        after=audit.snapshot(incident),
    )


def assign(
    db: Session, actor: User, incident_id: int, vehicle_id: int, now: datetime
) -> Assignment:
    require(actor, Permission.DISPATCH)
    incident = get_incident(db, incident_id)
    require_scope(actor, incident.region_id)
    if incident.status not in ACTIVE:
        raise Conflict(f"{incident.reference} is {incident.status}")

    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise Invalid(f"vehicle {vehicle_id} does not exist")
    if vehicle.status != VehicleStatus.AVAILABLE:
        raise Conflict(f"{vehicle.callsign} is {vehicle.status.value.replace('_', ' ')}")
    if serving_region(db, vehicle) != incident.region_id:
        raise Conflict(f"{vehicle.callsign} does not serve this region; request mutual aid for it")

    vehicle.status = (
        VehicleStatus.ON_SCENE
        if incident.status == IncidentStatus.ON_SCENE
        else VehicleStatus.DISPATCHED
    )
    assignment = Assignment(
        incident_id=incident.id, vehicle_id=vehicle.id, assigned_at=now, assigned_by_id=actor.id
    )
    db.add(assignment)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="incident.assign",
        entity="incident",
        entity_id=incident.id,
        at=now,
        after={"vehicle": vehicle.callsign, "assignment": assignment.id},
    )
    if incident.status == IncidentStatus.OPEN:
        _transition(db, actor, incident, IncidentStatus.DISPATCHED, "incident.dispatched", now)
    return assignment


def arrive(db: Session, actor: User, incident_id: int, now: datetime) -> Incident:
    require(actor, Permission.DISPATCH)
    incident = get_incident(db, incident_id)
    require_scope(actor, incident.region_id)
    if incident.status != IncidentStatus.DISPATCHED:
        raise Conflict(f"only a dispatched incident can be marked on scene, not {incident.status}")
    for assignment in incident.assignments:
        if assignment.released_at is None:
            assignment.vehicle.status = VehicleStatus.ON_SCENE
    _transition(db, actor, incident, IncidentStatus.ON_SCENE, "incident.on_scene", now)
    return incident


def _release(db: Session, actor: User, assignment: Assignment, now: datetime) -> None:
    assignment.released_at = now
    assignment.vehicle.status = VehicleStatus.AVAILABLE
    audit.record(
        db,
        actor=actor,
        action="incident.release",
        entity="incident",
        entity_id=assignment.incident_id,
        at=now,
        after={"vehicle": assignment.vehicle.callsign, "assignment": assignment.id},
    )


def release(db: Session, actor: User, incident_id: int, vehicle_id: int, now: datetime) -> Incident:
    """Send one engine back while the call continues."""
    require(actor, Permission.DISPATCH)
    incident = get_incident(db, incident_id)
    require_scope(actor, incident.region_id)
    open_assignments = [a for a in incident.assignments if a.released_at is None]
    match = next((a for a in open_assignments if a.vehicle_id == vehicle_id), None)
    if match is None:
        raise Conflict(f"vehicle {vehicle_id} is not on {incident.reference}")
    if len(open_assignments) == 1:
        raise Conflict("the last engine on a live call cannot be released; close the call")
    _release(db, actor, match, now)
    db.flush()
    return incident


def _finish(
    db: Session,
    actor: User,
    incident_id: int,
    to: IncidentStatus,
    allowed: tuple[IncidentStatus, ...],
    now: datetime,
) -> Incident:
    require(actor, Permission.DISPATCH)
    incident = get_incident(db, incident_id)
    require_scope(actor, incident.region_id)
    if incident.status not in allowed:
        raise Conflict(f"{incident.reference} is {incident.status} and cannot become {to}")
    for assignment in incident.assignments:
        if assignment.released_at is None:
            _release(db, actor, assignment, now)
    _transition(db, actor, incident, to, f"incident.{to.value}", now)
    return incident


def close(db: Session, actor: User, incident_id: int, now: datetime) -> Incident:
    return _finish(
        db,
        actor,
        incident_id,
        IncidentStatus.CLOSED,
        (IncidentStatus.DISPATCHED, IncidentStatus.ON_SCENE),
        now,
    )


def cancel(db: Session, actor: User, incident_id: int, now: datetime) -> Incident:
    return _finish(
        db,
        actor,
        incident_id,
        IncidentStatus.CANCELLED,
        (IncidentStatus.OPEN, IncidentStatus.DISPATCHED),
        now,
    )


def set_vehicle_status(
    db: Session, actor: User, vehicle_id: int, status: VehicleStatus, now: datetime
) -> Vehicle:
    """Take a free engine off the run, or put it back. Calls move engines; people do not."""
    require(actor, Permission.SET_VEHICLE_STATUS)
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise NotFound(f"vehicle {vehicle_id} does not exist")
    require_scope(actor, serving_region(db, vehicle))
    if status not in (VehicleStatus.AVAILABLE, VehicleStatus.OUT_OF_SERVICE):
        raise Invalid("only available and out of service can be set by hand")
    if vehicle.status in COMMITTED:
        raise Conflict(f"{vehicle.callsign} is on a call")
    if vehicle.status == status:
        return vehicle
    before = audit.snapshot(vehicle)
    vehicle.status = status
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="vehicle.status",
        entity="vehicle",
        entity_id=vehicle.id,
        at=now,
        before=before,
        after=audit.snapshot(vehicle),
    )
    return vehicle
