"""The country and the fire service: read by every signed-in user, changed by admins."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from brigade.api.deps import Db, Now, needs
from brigade.api.schemas import (
    CallTypeIn,
    CallTypeOut,
    CrewIn,
    CrewOut,
    RegionOut,
    StationOut,
    StationUpdateIn,
    VehicleCreateIn,
    VehicleMoveIn,
    VehicleOut,
    ZoneOut,
    ZoneUpdateIn,
)
from brigade.models import User, VehicleStatus, VehicleType
from brigade.rbac import Permission
from brigade.services import reference as service

router = APIRouter(prefix="/api", tags=["reference"])

Reader = Annotated[User, Depends(needs(Permission.READ_REFERENCE))]
Editor = Annotated[User, Depends(needs(Permission.WRITE_REFERENCE))]


@router.get("/regions")
def regions(_: Reader, db: Db) -> list[RegionOut]:
    return [RegionOut.model_validate(r) for r in service.regions(db)]


@router.get("/zones")
def zones(_: Reader, db: Db, region_id: int | None = None) -> list[ZoneOut]:
    return [ZoneOut.model_validate(z) for z in service.zones(db, region_id)]


@router.patch("/zones/{zone_id}")
def update_zone(zone_id: int, body: ZoneUpdateIn, actor: Editor, db: Db, now: Now) -> ZoneOut:
    zone = service.update_zone(db, actor, zone_id, name=body.name, demand=body.demand, now=now)
    return ZoneOut.model_validate(zone)


@router.get("/stations")
def stations(_: Reader, db: Db, region_id: int | None = None) -> list[StationOut]:
    return [StationOut.model_validate(s) for s in service.stations(db, region_id)]


@router.patch("/stations/{station_id}")
def update_station(
    station_id: int, body: StationUpdateIn, actor: Editor, db: Db, now: Now
) -> StationOut:
    return StationOut.model_validate(
        service.update_station(db, actor, station_id, name=body.name, now=now)
    )


@router.get("/vehicles")
def vehicles(
    _: Reader,
    db: Db,
    region_id: int | None = None,
    status: VehicleStatus | None = None,
    type: VehicleType | None = None,
) -> list[VehicleOut]:
    rows = service.vehicles(db, region_id=region_id, status=status, kind=type)
    return [VehicleOut.model_validate(v) for v in rows]


@router.post("/vehicles", status_code=status.HTTP_201_CREATED)
def create_vehicle(body: VehicleCreateIn, actor: Editor, db: Db, now: Now) -> VehicleOut:
    vehicle = service.create_vehicle(
        db, actor, callsign=body.callsign, kind=body.type, station_id=body.station_id, now=now
    )
    return VehicleOut.model_validate(vehicle)


@router.post("/vehicles/{vehicle_id}/move")
def move_vehicle(
    vehicle_id: int, body: VehicleMoveIn, actor: Editor, db: Db, now: Now
) -> VehicleOut:
    return VehicleOut.model_validate(
        service.move_vehicle(db, actor, vehicle_id, body.station_id, now)
    )


@router.delete("/vehicles/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vehicle(vehicle_id: int, actor: Editor, db: Db, now: Now) -> None:
    service.delete_vehicle(db, actor, vehicle_id, now)


@router.get("/crews")
def crews(_: Reader, db: Db, station_id: int | None = None) -> list[CrewOut]:
    return [CrewOut.model_validate(c) for c in service.crews(db, station_id)]


@router.post("/crews", status_code=status.HTTP_201_CREATED)
def create_crew(body: CrewIn, actor: Editor, db: Db, now: Now) -> CrewOut:
    crew = service.save_crew(db, actor, crew_id=None, now=now, **body.model_dump())
    return CrewOut.model_validate(crew)


@router.put("/crews/{crew_id}")
def update_crew(crew_id: int, body: CrewIn, actor: Editor, db: Db, now: Now) -> CrewOut:
    crew = service.save_crew(db, actor, crew_id=crew_id, now=now, **body.model_dump())
    return CrewOut.model_validate(crew)


@router.delete("/crews/{crew_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_crew(crew_id: int, actor: Editor, db: Db, now: Now) -> None:
    service.delete_crew(db, actor, crew_id, now)


@router.get("/call-types")
def call_types(_: Reader, db: Db) -> list[CallTypeOut]:
    return [CallTypeOut.model_validate(c) for c in service.call_types(db)]


def _save_call_type(
    call_type_id: int | None, body: CallTypeIn, actor: User, db: Db, now: Now
) -> CallTypeOut:
    call_type = service.save_call_type(
        db,
        actor,
        call_type_id=call_type_id,
        code=body.code,
        name=body.name,
        priority=body.priority,
        required=[kind.value for kind in body.required],
        now=now,
    )
    return CallTypeOut.model_validate(call_type)


@router.post("/call-types", status_code=status.HTTP_201_CREATED)
def create_call_type(body: CallTypeIn, actor: Editor, db: Db, now: Now) -> CallTypeOut:
    return _save_call_type(None, body, actor, db, now)


@router.put("/call-types/{call_type_id}")
def update_call_type(
    call_type_id: int, body: CallTypeIn, actor: Editor, db: Db, now: Now
) -> CallTypeOut:
    return _save_call_type(call_type_id, body, actor, db, now)
