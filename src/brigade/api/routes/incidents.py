"""Incidents, dispatch by hand, and the vehicle board."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from brigade.api.deps import Db, Now, needs
from brigade.api.schemas import (
    AssignIn,
    AssignmentOut,
    IncidentIn,
    IncidentOut,
    VehicleOut,
    VehicleStatusIn,
)
from brigade.models import Incident, IncidentStatus, User
from brigade.rbac import Permission
from brigade.services import incidents as service

router = APIRouter(prefix="/api", tags=["incidents"])

Reader = Annotated[User, Depends(needs(Permission.READ_INCIDENTS))]
Logger = Annotated[User, Depends(needs(Permission.LOG_INCIDENTS))]
Dispatcher = Annotated[User, Depends(needs(Permission.DISPATCH))]
Commander = Annotated[User, Depends(needs(Permission.SET_VEHICLE_STATUS))]


def incident_out(incident: Incident) -> IncidentOut:
    return IncidentOut(
        id=incident.id,
        reference=incident.reference,
        call_type_id=incident.call_type_id,
        call_type=incident.call_type.name,
        priority=incident.call_type.priority,
        zone_id=incident.zone_id,
        zone=incident.zone.name,
        region_id=incident.region_id,
        status=incident.status,
        reported_at=incident.reported_at,
        closed_at=incident.closed_at,
        notes=incident.notes,
        assignments=[
            AssignmentOut(
                id=a.id,
                vehicle_id=a.vehicle_id,
                callsign=a.vehicle.callsign,
                vehicle_type=a.vehicle.type,
                assigned_at=a.assigned_at,
                released_at=a.released_at,
            )
            for a in incident.assignments
        ],
        shortfall=service.shortfall(incident),
    )


@router.get("/incidents")
def list_incidents(
    _: Reader,
    db: Db,
    region_id: int | None = None,
    status: IncidentStatus | None = None,
    active: bool = False,
) -> list[IncidentOut]:
    rows = service.list_incidents(db, region_id=region_id, status=status, active_only=active)
    return [incident_out(i) for i in rows]


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: int, _: Reader, db: Db) -> IncidentOut:
    return incident_out(service.get_incident(db, incident_id))


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def log_incident(body: IncidentIn, actor: Logger, db: Db, now: Now) -> IncidentOut:
    incident = service.log_incident(
        db,
        actor,
        call_type_id=body.call_type_id,
        zone_id=body.zone_id,
        notes=body.notes,
        now=now,
    )
    return incident_out(incident)


@router.post("/incidents/{incident_id}/assign")
def assign(incident_id: int, body: AssignIn, actor: Dispatcher, db: Db, now: Now) -> IncidentOut:
    service.assign(db, actor, incident_id, body.vehicle_id, now)
    return incident_out(service.get_incident(db, incident_id))


@router.post("/incidents/{incident_id}/release")
def release(incident_id: int, body: AssignIn, actor: Dispatcher, db: Db, now: Now) -> IncidentOut:
    return incident_out(service.release(db, actor, incident_id, body.vehicle_id, now))


@router.post("/incidents/{incident_id}/arrive")
def arrive(incident_id: int, actor: Dispatcher, db: Db, now: Now) -> IncidentOut:
    return incident_out(service.arrive(db, actor, incident_id, now))


@router.post("/incidents/{incident_id}/close")
def close(incident_id: int, actor: Dispatcher, db: Db, now: Now) -> IncidentOut:
    return incident_out(service.close(db, actor, incident_id, now))


@router.post("/incidents/{incident_id}/cancel")
def cancel(incident_id: int, actor: Dispatcher, db: Db, now: Now) -> IncidentOut:
    return incident_out(service.cancel(db, actor, incident_id, now))


@router.post("/vehicles/{vehicle_id}/status")
def set_vehicle_status(
    vehicle_id: int, body: VehicleStatusIn, actor: Commander, db: Db, now: Now
) -> VehicleOut:
    vehicle = service.set_vehicle_status(db, actor, vehicle_id, body.status, now)
    return VehicleOut.model_validate(vehicle)
