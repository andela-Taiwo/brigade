"""Load a country from a JSON file, reporting every problem at once.

A country file is reference data written by hand (the toy country) or, in a later session,
by the generator. Either way a bad file must say everything that is wrong with it, with a path
to each problem, so it can be fixed in one pass rather than one error at a time.

Travel times are derived from coordinates when the country is loaded: a fixed turnout time
plus straight-line distance at a stated road speed. That keeps the file short and the matrix
consistent; the generator session replaces it with a road network.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade.models import (
    CallType,
    Crew,
    Region,
    Station,
    TravelTime,
    Vehicle,
    VehicleStatus,
    VehicleType,
    Zone,
)

VEHICLE_TYPES = {kind.value for kind in VehicleType}


class CountryError(ValueError):
    """A country file is invalid. ``problems`` lists every one, each with its path."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__(f"{len(problems)} problem(s) in the country file")
        self.problems = problems


@dataclass
class _Check:
    problems: list[str] = field(default_factory=list)

    def fail(self, path: str, message: str) -> None:
        self.problems.append(f"{path}: {message}")

    def text(self, item: dict[str, Any], key: str, path: str, max_len: int = 80) -> str | None:
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            self.fail(f"{path}.{key}", "must be a non-empty string")
            return None
        if len(value) > max_len:
            self.fail(f"{path}.{key}", f"must be at most {max_len} characters")
            return None
        return value

    def number(
        self,
        item: dict[str, Any],
        key: str,
        path: str,
        *,
        minimum: float | None = None,
        maximum: float | None = None,
    ) -> float | None:
        value = item.get(key)
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            self.fail(f"{path}.{key}", "must be a finite number")
            return None
        if minimum is not None and value < minimum:
            self.fail(f"{path}.{key}", f"must be at least {minimum:g}")
            return None
        if maximum is not None and value > maximum:
            self.fail(f"{path}.{key}", f"must be at most {maximum:g}")
            return None
        return float(value)

    def integer(
        self, item: dict[str, Any], key: str, path: str, *, minimum: int, maximum: int
    ) -> int | None:
        value = item.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            self.fail(f"{path}.{key}", "must be a whole number")
            return None
        if not minimum <= value <= maximum:
            self.fail(f"{path}.{key}", f"must be between {minimum} and {maximum}")
            return None
        return value

    def items(self, data: dict[str, Any], key: str) -> list[tuple[str, dict[str, Any]]]:
        value = data.get(key)
        if not isinstance(value, list) or not value:
            self.fail(key, "must be a non-empty list")
            return []
        out: list[tuple[str, dict[str, Any]]] = []
        for index, item in enumerate(value):
            path = f"{key}[{index}]"
            if isinstance(item, dict):
                out.append((path, item))
            else:
                self.fail(path, "must be an object")
        return out

    def unique(self, seen: set[str], code: str | None, path: str) -> None:
        if code is None:
            return
        if code in seen:
            self.fail(path, f"duplicate code {code!r}")
        seen.add(code)


@dataclass(frozen=True)
class TravelModel:
    turnout_min: float
    speed_kmh: float

    def minutes(self, x1: float, y1: float, x2: float, y2: float) -> float:
        distance = math.hypot(x2 - x1, y2 - y1)
        return round(self.turnout_min + distance / self.speed_kmh * 60.0, 1)


def validate(data: object) -> list[str]:
    """Every problem in a country document; an empty list means it is valid."""
    check = _Check()
    if not isinstance(data, dict):
        return ["(root): must be an object"]

    travel = data.get("travel")
    if not isinstance(travel, dict):
        check.fail("travel", "must be an object with turnout_min and speed_kmh")
    else:
        check.number(travel, "turnout_min", "travel", minimum=0, maximum=15)
        check.number(travel, "speed_kmh", "travel", minimum=5, maximum=130)

    region_codes: set[str] = set()
    for path, item in check.items(data, "regions"):
        check.unique(region_codes, check.text(item, "code", path, 16), f"{path}.code")
        check.text(item, "name", path)

    zone_codes: set[str] = set()
    zones_per_region: dict[str, int] = {}
    for path, item in check.items(data, "zones"):
        check.unique(zone_codes, check.text(item, "code", path, 16), f"{path}.code")
        check.text(item, "name", path)
        region = check.text(item, "region", path, 16)
        if region is not None:
            if region not in region_codes:
                check.fail(f"{path}.region", f"unknown region {region!r}")
            zones_per_region[region] = zones_per_region.get(region, 0) + 1
        check.number(item, "demand", path, minimum=0)
        check.number(item, "x_km", path)
        check.number(item, "y_km", path)

    station_codes: set[str] = set()
    callsigns: set[str] = set()
    stations_per_region: dict[str, int] = {}
    for path, item in check.items(data, "stations"):
        check.unique(station_codes, check.text(item, "code", path, 16), f"{path}.code")
        check.text(item, "name", path)
        region = check.text(item, "region", path, 16)
        if region is not None:
            if region not in region_codes:
                check.fail(f"{path}.region", f"unknown region {region!r}")
            stations_per_region[region] = stations_per_region.get(region, 0) + 1
        check.number(item, "x_km", path)
        check.number(item, "y_km", path)

        vehicles = item.get("vehicles")
        if not isinstance(vehicles, list) or not vehicles:
            check.fail(f"{path}.vehicles", "a station needs at least one vehicle")
        else:
            for index, vehicle in enumerate(vehicles):
                vpath = f"{path}.vehicles[{index}]"
                if not isinstance(vehicle, dict):
                    check.fail(vpath, "must be an object")
                    continue
                check.unique(
                    callsigns, check.text(vehicle, "callsign", vpath, 16), f"{vpath}.callsign"
                )
                kind = vehicle.get("type")
                if kind not in VEHICLE_TYPES:
                    check.fail(f"{vpath}.type", f"unknown vehicle type {kind!r}")

        crews = item.get("crews", [])
        if not isinstance(crews, list):
            check.fail(f"{path}.crews", "must be a list")
        else:
            names: set[str] = set()
            for index, crew in enumerate(crews):
                cpath = f"{path}.crews[{index}]"
                if not isinstance(crew, dict):
                    check.fail(cpath, "must be an object")
                    continue
                check.unique(names, check.text(crew, "name", cpath, 40), f"{cpath}.name")
                check.integer(crew, "size", cpath, minimum=1, maximum=12)
                check.integer(crew, "shift_start_hour", cpath, minimum=0, maximum=23)
                check.integer(crew, "shift_hours", cpath, minimum=1, maximum=24)

    for region in sorted(region_codes):
        if zones_per_region.get(region, 0) == 0:
            check.fail(f"regions[{region}]", "has no zones")
        if stations_per_region.get(region, 0) == 0:
            check.fail(f"regions[{region}]", "has no stations")

    call_codes: set[str] = set()
    for path, item in check.items(data, "call_types"):
        check.unique(call_codes, check.text(item, "code", path, 16), f"{path}.code")
        check.text(item, "name", path)
        check.integer(item, "priority", path, minimum=1, maximum=5)
        required = item.get("required")
        if not isinstance(required, list) or not required:
            check.fail(f"{path}.required", "must list at least one vehicle type")
        else:
            for index, kind in enumerate(required):
                if kind not in VEHICLE_TYPES:
                    check.fail(f"{path}.required[{index}]", f"unknown vehicle type {kind!r}")

    return check.problems


def read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CountryError([f"(file): not valid JSON at line {exc.lineno}: {exc.msg}"]) from exc
    problems = validate(data)
    if problems:
        raise CountryError(problems)
    result: dict[str, Any] = data
    return result


def load(db: Session, data: dict[str, Any]) -> dict[str, int]:
    """Write a validated country into an empty database. Returns counts of what was created."""
    problems = validate(data)
    if problems:
        raise CountryError(problems)
    if db.scalar(select(Region.id).limit(1)) is not None:
        raise CountryError(["(database): a country is already loaded"])

    regions = {r["code"]: Region(code=r["code"], name=r["name"]) for r in data["regions"]}
    db.add_all(regions.values())
    db.flush()

    zones = [
        Zone(
            code=z["code"],
            name=z["name"],
            region_id=regions[z["region"]].id,
            demand=float(z["demand"]),
            x_km=float(z["x_km"]),
            y_km=float(z["y_km"]),
        )
        for z in data["zones"]
    ]
    db.add_all(zones)

    stations: list[Station] = []
    vehicle_count = 0
    crew_count = 0
    for s in data["stations"]:
        station = Station(
            code=s["code"],
            name=s["name"],
            region_id=regions[s["region"]].id,
            x_km=float(s["x_km"]),
            y_km=float(s["y_km"]),
        )
        db.add(station)
        db.flush()
        stations.append(station)
        for v in s["vehicles"]:
            db.add(
                Vehicle(
                    callsign=v["callsign"],
                    type=VehicleType(v["type"]),
                    station_id=station.id,
                    status=VehicleStatus.AVAILABLE,
                )
            )
            vehicle_count += 1
        for c in s.get("crews", []):
            db.add(
                Crew(
                    name=c["name"],
                    station_id=station.id,
                    size=c["size"],
                    shift_start_hour=c["shift_start_hour"],
                    shift_hours=c["shift_hours"],
                )
            )
            crew_count += 1
    db.flush()

    model = TravelModel(
        turnout_min=float(data["travel"]["turnout_min"]),
        speed_kmh=float(data["travel"]["speed_kmh"]),
    )
    for station in stations:
        for zone in zones:
            db.add(
                TravelTime(
                    station_id=station.id,
                    zone_id=zone.id,
                    minutes=model.minutes(station.x_km, station.y_km, zone.x_km, zone.y_km),
                )
            )

    for c in data["call_types"]:
        db.add(
            CallType(code=c["code"], name=c["name"], priority=c["priority"], required=c["required"])
        )
    db.flush()
    return {
        "regions": len(regions),
        "zones": len(zones),
        "stations": len(stations),
        "vehicles": vehicle_count,
        "crews": crew_count,
        "call_types": len(data["call_types"]),
    }
