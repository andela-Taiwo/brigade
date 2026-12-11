"""Coverage now: which zones an available pump can reach within the target time.

This feeds the coverage screen from the live vehicle board, using ``brigade.coverage`` for the
arithmetic. A station counts as available when it has a pump at home that is free and not on
loan. Engines on loan are not counted for either region: where they physically stand is the
event engine's business, and guessing would make the number look better than it is.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade.coverage import cover_counts, covered_share, uncovered_zones
from brigade.models import Station, TravelTime, Vehicle, VehicleStatus, VehicleType, Zone


@dataclass(frozen=True)
class StationCover:
    id: int
    code: str
    name: str
    region_id: int
    x_km: float
    y_km: float
    free_pumps: int


@dataclass(frozen=True)
class ZoneCover:
    id: int
    code: str
    name: str
    region_id: int
    x_km: float
    y_km: float
    demand: float
    stations_in_reach: int


@dataclass(frozen=True)
class CoverageReport:
    target_min: float
    covered_share: float
    backup_share: float
    uncovered: list[ZoneCover]
    zones: list[ZoneCover]
    stations: list[StationCover]


def report(db: Session, target_min: float, region_id: int | None = None) -> CoverageReport:
    station_rows = list(db.scalars(select(Station).order_by(Station.id)))
    zone_rows = list(db.scalars(select(Zone).order_by(Zone.id)))
    if region_id is not None:
        zone_rows = [z for z in zone_rows if z.region_id == region_id]

    free: dict[int, int] = {}
    for vehicle in db.scalars(
        select(Vehicle).where(
            Vehicle.type == VehicleType.PUMP,
            Vehicle.status == VehicleStatus.AVAILABLE,
            Vehicle.on_loan_to_region_id.is_(None),
        )
    ):
        free[vehicle.station_id] = free.get(vehicle.station_id, 0) + 1

    station_index = {s.id: i for i, s in enumerate(station_rows)}
    zone_index = {z.id: j for j, z in enumerate(zone_rows)}
    travel = np.full((len(station_rows), len(zone_rows)), np.inf)
    for row in db.scalars(select(TravelTime)):
        j = zone_index.get(row.zone_id)
        if j is not None:
            travel[station_index[row.station_id], j] = row.minutes

    demand = np.array([z.demand for z in zone_rows], dtype=np.float64)
    available = np.array([free.get(s.id, 0) > 0 for s in station_rows], dtype=bool)

    stations = [
        StationCover(s.id, s.code, s.name, s.region_id, s.x_km, s.y_km, free.get(s.id, 0))
        for s in station_rows
    ]
    if not zone_rows:
        return CoverageReport(target_min, 1.0, 1.0, [], [], stations)

    counts = cover_counts(travel, demand, target_min, available)
    zones = [
        ZoneCover(z.id, z.code, z.name, z.region_id, z.x_km, z.y_km, z.demand, int(counts[j]))
        for j, z in enumerate(zone_rows)
    ]
    gaps = [zones[j] for j in uncovered_zones(travel, demand, target_min, available)]
    return CoverageReport(
        target_min=target_min,
        covered_share=covered_share(travel, demand, target_min, available),
        backup_share=covered_share(travel, demand, target_min, available, min_stations=2),
        uncovered=gaps,
        zones=zones,
        stations=stations,
    )
