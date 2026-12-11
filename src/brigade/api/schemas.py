"""What the API accepts and returns. Input models validate shape; services validate rules."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from brigade.models import (
    AidStatus,
    IncidentStatus,
    Role,
    VehicleStatus,
    VehicleType,
)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth and users ---------------------------------------------------------------------


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=200)


class UserOut(Out):
    id: int
    email: str
    name: str
    role: Role
    region_id: int | None
    active: bool


class MeOut(BaseModel):
    user: UserOut
    permissions: list[str]
    csrf_token: str


class UserCreateIn(BaseModel):
    email: str = Field(min_length=3, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=80)
    role: Role
    region_id: int | None = None
    password: str = Field(min_length=1, max_length=200)


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    role: Role | None = None
    region_id: int | None = None
    clear_region: bool = False
    active: bool | None = None


class PasswordResetIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class PasswordChangeIn(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=1, max_length=200)


# --- reference data ---------------------------------------------------------------------


class RegionOut(Out):
    id: int
    code: str
    name: str


class ZoneOut(Out):
    id: int
    code: str
    name: str
    region_id: int
    demand: float
    x_km: float
    y_km: float


class ZoneUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    demand: float | None = Field(default=None, ge=0)


class StationOut(Out):
    id: int
    code: str
    name: str
    region_id: int
    x_km: float
    y_km: float


class StationUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)


class VehicleOut(Out):
    id: int
    callsign: str
    type: VehicleType
    station_id: int
    status: VehicleStatus
    on_loan_to_region_id: int | None


class VehicleCreateIn(BaseModel):
    callsign: str = Field(min_length=2, max_length=16, pattern=r"^[A-Za-z0-9-]+$")
    type: VehicleType
    station_id: int


class VehicleMoveIn(BaseModel):
    station_id: int


class VehicleStatusIn(BaseModel):
    status: VehicleStatus


class CrewOut(Out):
    id: int
    name: str
    station_id: int
    size: int
    shift_start_hour: int
    shift_hours: int


class CrewIn(BaseModel):
    station_id: int
    name: str = Field(min_length=1, max_length=40)
    size: int = Field(ge=1, le=12)
    shift_start_hour: int = Field(ge=0, le=23)
    shift_hours: int = Field(ge=1, le=24)


class CallTypeOut(Out):
    id: int
    code: str
    name: str
    priority: int
    required: list[str]


class CallTypeIn(BaseModel):
    code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Za-z0-9_]+$")
    name: str = Field(min_length=1, max_length=80)
    priority: int = Field(ge=1, le=5)
    required: list[VehicleType] = Field(min_length=1, max_length=8)


# --- incidents --------------------------------------------------------------------------


class IncidentIn(BaseModel):
    call_type_id: int
    zone_id: int
    notes: str = Field(default="", max_length=500)


class AssignIn(BaseModel):
    vehicle_id: int


class AssignmentOut(Out):
    id: int
    vehicle_id: int
    callsign: str
    vehicle_type: VehicleType
    assigned_at: datetime
    released_at: datetime | None


class IncidentOut(BaseModel):
    id: int
    reference: str
    call_type_id: int
    call_type: str
    priority: int
    zone_id: int
    zone: str
    region_id: int
    status: IncidentStatus
    reported_at: datetime
    closed_at: datetime | None
    notes: str
    assignments: list[AssignmentOut]
    shortfall: list[str]


# --- mutual aid -------------------------------------------------------------------------


class AidRequestIn(BaseModel):
    lending_region_id: int
    vehicle_type: VehicleType
    count: int = Field(ge=1, le=5)
    reason: str = Field(min_length=1, max_length=300)
    requesting_region_id: int | None = None


class AidApproveIn(BaseModel):
    vehicle_ids: list[int] = Field(min_length=1, max_length=5)
    note: str = Field(default="", max_length=300)


class AidRefuseIn(BaseModel):
    note: str = Field(min_length=1, max_length=300)


class AidOut(Out):
    id: int
    requesting_region_id: int
    lending_region_id: int
    vehicle_type: VehicleType
    count: int
    reason: str
    status: AidStatus
    requested_by_id: int
    requested_at: datetime
    decided_by_id: int | None
    decided_at: datetime | None
    decision_note: str
    vehicle_ids: list[int]


# --- insight ----------------------------------------------------------------------------


class ZoneCoverOut(Out):
    id: int
    code: str
    name: str
    region_id: int
    x_km: float
    y_km: float
    demand: float
    stations_in_reach: int


class StationCoverOut(Out):
    id: int
    code: str
    name: str
    region_id: int
    x_km: float
    y_km: float
    free_pumps: int


class CoverageOut(Out):
    target_min: float
    covered_share: float
    backup_share: float
    uncovered: list[ZoneCoverOut]
    zones: list[ZoneCoverOut]
    stations: list[StationCoverOut]


class ErlangIn(BaseModel):
    calls_per_hour: float = Field(ge=0, le=10_000)
    mean_service_min: float = Field(gt=0, le=24 * 60)
    engines: int = Field(ge=1, le=500)
    target_wait_probability: float = Field(default=0.1, gt=0, lt=1)


class ErlangOut(BaseModel):
    load_erlangs: float
    loss_probability: float
    """Erlang B: share of calls that find every engine busy, if those calls are lost."""
    wait_probability: float | None
    """Erlang C: share of calls that wait, if they queue. None when the load is unstable."""
    mean_wait_min: float | None
    engines_for_target: int
    stable: bool


class AuditOut(Out):
    id: int
    at: datetime
    actor_id: int | None
    action: str
    entity: str
    entity_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class DashboardOut(BaseModel):
    active_incidents: int
    vehicles_by_status: dict[str, int]
    pending_aid: int
    covered_share: float
    target_min: float
