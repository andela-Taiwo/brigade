"""Reference data: regions, zones, stations, vehicles, crews and call types.

Admins maintain it. A change that would leave the country inconsistent is refused, e.g.
deleting a vehicle that is out on a call, or moving a vehicle to a station in another region
while it is on loan.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade import audit
from brigade.country import VEHICLE_TYPES
from brigade.errors import Conflict, Invalid, NotFound
from brigade.models import (
    Assignment,
    CallType,
    Crew,
    Region,
    Station,
    User,
    Vehicle,
    VehicleStatus,
    VehicleType,
    Zone,
)
from brigade.rbac import Permission, require


def regions(db: Session) -> Sequence[Region]:
    return db.scalars(select(Region).order_by(Region.code)).all()


def zones(db: Session, region_id: int | None = None) -> Sequence[Zone]:
    query = select(Zone).order_by(Zone.code)
    if region_id is not None:
        query = query.where(Zone.region_id == region_id)
    return db.scalars(query).all()


def stations(db: Session, region_id: int | None = None) -> Sequence[Station]:
    query = select(Station).order_by(Station.code)
    if region_id is not None:
        query = query.where(Station.region_id == region_id)
    return db.scalars(query).all()


def vehicles(
    db: Session,
    *,
    region_id: int | None = None,
    status: VehicleStatus | None = None,
    kind: VehicleType | None = None,
) -> Sequence[Vehicle]:
    query = select(Vehicle).join(Station).order_by(Vehicle.callsign)
    if region_id is not None:
        query = query.where(Station.region_id == region_id)
    if status is not None:
        query = query.where(Vehicle.status == status)
    if kind is not None:
        query = query.where(Vehicle.type == kind)
    return db.scalars(query).all()


def crews(db: Session, station_id: int | None = None) -> Sequence[Crew]:
    query = select(Crew).order_by(Crew.station_id, Crew.name)
    if station_id is not None:
        query = query.where(Crew.station_id == station_id)
    return db.scalars(query).all()


def call_types(db: Session) -> Sequence[CallType]:
    return db.scalars(select(CallType).order_by(CallType.priority, CallType.code)).all()


def _get[T](db: Session, model: type[T], ident: int, label: str) -> T:
    row = db.get(model, ident)
    if row is None:
        raise NotFound(f"{label} {ident} does not exist")
    return row


def update_zone(
    db: Session,
    actor: User,
    zone_id: int,
    *,
    name: str | None,
    demand: float | None,
    now: datetime,
) -> Zone:
    require(actor, Permission.WRITE_REFERENCE)
    zone = _get(db, Zone, zone_id, "zone")
    before = audit.snapshot(zone)
    if name is not None:
        zone.name = name.strip()
    if demand is not None:
        if demand < 0:
            raise Invalid("demand must not be negative")
        zone.demand = demand
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="zone.update",
        entity="zone",
        entity_id=zone.id,
        at=now,
        before=before,
        after=audit.snapshot(zone),
    )
    return zone


def update_station(
    db: Session, actor: User, station_id: int, *, name: str | None, now: datetime
) -> Station:
    require(actor, Permission.WRITE_REFERENCE)
    station = _get(db, Station, station_id, "station")
    before = audit.snapshot(station)
    if name is not None:
        station.name = name.strip()
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="station.update",
        entity="station",
        entity_id=station.id,
        at=now,
        before=before,
        after=audit.snapshot(station),
    )
    return station


def create_vehicle(
    db: Session,
    actor: User,
    *,
    callsign: str,
    kind: VehicleType,
    station_id: int,
    now: datetime,
) -> Vehicle:
    require(actor, Permission.WRITE_REFERENCE)
    _get(db, Station, station_id, "station")
    callsign = callsign.strip().upper()
    if db.scalar(select(Vehicle.id).where(Vehicle.callsign == callsign)) is not None:
        raise Conflict(f"callsign {callsign} is already in use")
    vehicle = Vehicle(callsign=callsign, type=kind, station_id=station_id)
    db.add(vehicle)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="vehicle.create",
        entity="vehicle",
        entity_id=vehicle.id,
        at=now,
        after=audit.snapshot(vehicle),
    )
    return vehicle


def move_vehicle(
    db: Session, actor: User, vehicle_id: int, station_id: int, now: datetime
) -> Vehicle:
    """Rehome a vehicle. Only when it is free: not on a call and not on loan."""
    require(actor, Permission.WRITE_REFERENCE)
    vehicle = _get(db, Vehicle, vehicle_id, "vehicle")
    _get(db, Station, station_id, "station")
    if vehicle.status in (VehicleStatus.DISPATCHED, VehicleStatus.ON_SCENE):
        raise Conflict(f"{vehicle.callsign} is on a call")
    if vehicle.on_loan_to_region_id is not None:
        raise Conflict(f"{vehicle.callsign} is on loan to another region")
    before = audit.snapshot(vehicle)
    vehicle.station_id = station_id
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="vehicle.move",
        entity="vehicle",
        entity_id=vehicle.id,
        at=now,
        before=before,
        after=audit.snapshot(vehicle),
    )
    return vehicle


def delete_vehicle(db: Session, actor: User, vehicle_id: int, now: datetime) -> None:
    """Retire a vehicle that has never been on a call. One with history stays, out of service."""
    require(actor, Permission.WRITE_REFERENCE)
    vehicle = _get(db, Vehicle, vehicle_id, "vehicle")
    if vehicle.status in (VehicleStatus.DISPATCHED, VehicleStatus.ON_SCENE):
        raise Conflict(f"{vehicle.callsign} is on a call")
    if vehicle.on_loan_to_region_id is not None:
        raise Conflict(f"{vehicle.callsign} is on loan to another region")
    if db.scalar(select(Assignment.id).where(Assignment.vehicle_id == vehicle.id).limit(1)):
        raise Conflict(f"{vehicle.callsign} has incident history; set it out of service instead")
    before = audit.snapshot(vehicle)
    db.delete(vehicle)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="vehicle.delete",
        entity="vehicle",
        entity_id=vehicle_id,
        at=now,
        before=before,
    )


def save_crew(
    db: Session,
    actor: User,
    *,
    crew_id: int | None,
    station_id: int,
    name: str,
    size: int,
    shift_start_hour: int,
    shift_hours: int,
    now: datetime,
) -> Crew:
    require(actor, Permission.WRITE_REFERENCE)
    _get(db, Station, station_id, "station")
    if not 1 <= size <= 12:
        raise Invalid("a crew has between 1 and 12 people")
    if not 0 <= shift_start_hour <= 23 or not 1 <= shift_hours <= 24:
        raise Invalid("shifts start between 00 and 23 and last 1 to 24 hours")
    clash = db.scalar(
        select(Crew.id).where(Crew.station_id == station_id, Crew.name == name.strip())
    )
    if clash is not None and clash != crew_id:
        raise Conflict(f"the station already has a crew called {name.strip()!r}")

    if crew_id is None:
        crew = Crew(
            station_id=station_id,
            name=name.strip(),
            size=size,
            shift_start_hour=shift_start_hour,
            shift_hours=shift_hours,
        )
        db.add(crew)
        before = None
        action = "crew.create"
    else:
        crew = _get(db, Crew, crew_id, "crew")
        before = audit.snapshot(crew)
        crew.station_id, crew.name, crew.size = station_id, name.strip(), size
        crew.shift_start_hour, crew.shift_hours = shift_start_hour, shift_hours
        action = "crew.update"
    db.flush()
    audit.record(
        db,
        actor=actor,
        action=action,
        entity="crew",
        entity_id=crew.id,
        at=now,
        before=before,
        after=audit.snapshot(crew),
    )
    return crew


def delete_crew(db: Session, actor: User, crew_id: int, now: datetime) -> None:
    require(actor, Permission.WRITE_REFERENCE)
    crew = _get(db, Crew, crew_id, "crew")
    before = audit.snapshot(crew)
    db.delete(crew)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="crew.delete",
        entity="crew",
        entity_id=crew_id,
        at=now,
        before=before,
    )


def save_call_type(
    db: Session,
    actor: User,
    *,
    call_type_id: int | None,
    code: str,
    name: str,
    priority: int,
    required: list[str],
    now: datetime,
) -> CallType:
    require(actor, Permission.WRITE_REFERENCE)
    if not 1 <= priority <= 5:
        raise Invalid("priority is between 1 (most urgent) and 5")
    if not required:
        raise Invalid("a call type needs at least one vehicle")
    unknown = sorted(set(required) - VEHICLE_TYPES)
    if unknown:
        raise Invalid(f"unknown vehicle types: {', '.join(unknown)}")
    code = code.strip().upper()
    clash = db.scalar(select(CallType.id).where(CallType.code == code))
    if clash is not None and clash != call_type_id:
        raise Conflict(f"call type {code} already exists")

    if call_type_id is None:
        call_type = CallType(code=code, name=name.strip(), priority=priority, required=required)
        db.add(call_type)
        before = None
        action = "call_type.create"
    else:
        call_type = _get(db, CallType, call_type_id, "call type")
        before = audit.snapshot(call_type)
        call_type.code, call_type.name = code, name.strip()
        call_type.priority, call_type.required = priority, list(required)
        action = "call_type.update"
    db.flush()
    audit.record(
        db,
        actor=actor,
        action=action,
        entity="call_type",
        entity_id=call_type.id,
        at=now,
        before=before,
        after=audit.snapshot(call_type),
    )
    return call_type
