"""Persistent model: the country, its fire service, incidents, mutual aid, people and audit.

The country (regions, zones, stations and the travel times between them) is reference data.
Vehicles, incidents and mutual aid requests change during a shift. Every change to either is
written to the audit log by the service layer, never by the routes directly.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from brigade.db import Base


class Role(StrEnum):
    VIEWER = "viewer"
    DISPATCHER = "dispatcher"
    COMMANDER = "commander"
    COORDINATOR = "coordinator"
    ADMIN = "admin"


class VehicleType(StrEnum):
    PUMP = "pump"
    AERIAL = "aerial"
    RESCUE = "rescue"
    WATER_CARRIER = "water_carrier"


class VehicleStatus(StrEnum):
    AVAILABLE = "available"
    DISPATCHED = "dispatched"
    ON_SCENE = "on_scene"
    OUT_OF_SERVICE = "out_of_service"


class IncidentStatus(StrEnum):
    OPEN = "open"
    DISPATCHED = "dispatched"
    ON_SCENE = "on_scene"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class AidStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REFUSED = "refused"
    CANCELLED = "cancelled"
    RETURNED = "returned"


def _enum(kind: type[StrEnum]) -> Enum:
    return Enum(kind, native_enum=False, validate_strings=True, length=32)


class Region(Base):
    __tablename__ = "regions"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))

    stations: Mapped[list[Station]] = relationship(back_populates="region")
    zones: Mapped[list[Zone]] = relationship(back_populates="region")


class Zone(Base):
    """An area that produces calls. Demand is expected calls per year."""

    __tablename__ = "zones"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id"))
    demand: Mapped[float]
    x_km: Mapped[float]
    y_km: Mapped[float]

    region: Mapped[Region] = relationship(back_populates="zones")


class Station(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id"))
    x_km: Mapped[float]
    y_km: Mapped[float]

    region: Mapped[Region] = relationship(back_populates="stations")
    vehicles: Mapped[list[Vehicle]] = relationship(back_populates="station")


class TravelTime(Base):
    """Minutes from a station to a zone. The matrix is fixed per country, not per call."""

    __tablename__ = "travel_times"

    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"), primary_key=True)
    minutes: Mapped[float]


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    callsign: Mapped[str] = mapped_column(String(16), unique=True)
    type: Mapped[VehicleType] = mapped_column(_enum(VehicleType))
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    status: Mapped[VehicleStatus] = mapped_column(
        _enum(VehicleStatus), default=VehicleStatus.AVAILABLE
    )
    on_loan_to_region_id: Mapped[int | None] = mapped_column(ForeignKey("regions.id"))
    """Set while the vehicle serves another region under an approved mutual aid request."""

    station: Mapped[Station] = relationship(back_populates="vehicles")


class Crew(Base):
    """A watch at a station. Shift limits are enforced in a later session; here it is data."""

    __tablename__ = "crews"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    size: Mapped[int]
    shift_start_hour: Mapped[int]
    shift_hours: Mapped[int]

    __table_args__ = (UniqueConstraint("station_id", "name"),)


class CallType(Base):
    __tablename__ = "call_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    priority: Mapped[int]
    """1 is the most urgent."""
    required: Mapped[list[str]] = mapped_column(JSON)
    """Vehicle types the call needs, one entry per vehicle, e.g. ``["pump", "pump"]``."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role))
    region_id: Mapped[int | None] = mapped_column(ForeignKey("regions.id"))
    """Dispatchers and commanders act only in this region; national roles leave it empty."""
    active: Mapped[bool] = mapped_column(default=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]
    created_at: Mapped[datetime]

    region: Mapped[Region | None] = relationship()


class AuthSession(Base):
    """A signed-in browser. Only a hash of the token is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    revoked: Mapped[bool] = mapped_column(default=False)

    user: Mapped[User] = relationship()


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    call_type_id: Mapped[int] = mapped_column(ForeignKey("call_types.id"))
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id"))
    status: Mapped[IncidentStatus] = mapped_column(_enum(IncidentStatus))
    reported_at: Mapped[datetime]
    closed_at: Mapped[datetime | None]
    notes: Mapped[str] = mapped_column(String(500), default="")
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    call_type: Mapped[CallType] = relationship()
    zone: Mapped[Zone] = relationship()
    assignments: Mapped[list[Assignment]] = relationship(
        back_populates="incident", order_by="Assignment.id"
    )

    __table_args__ = (Index("ix_incidents_region_status", "region_id", "status"),)


class Assignment(Base):
    """A vehicle committed to an incident, from dispatch until it is released."""

    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    assigned_at: Mapped[datetime]
    assigned_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    released_at: Mapped[datetime | None]

    incident: Mapped[Incident] = relationship(back_populates="assignments")
    vehicle: Mapped[Vehicle] = relationship()


class MutualAidRequest(Base):
    __tablename__ = "mutual_aid_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    requesting_region_id: Mapped[int] = mapped_column(ForeignKey("regions.id"))
    lending_region_id: Mapped[int] = mapped_column(ForeignKey("regions.id"))
    vehicle_type: Mapped[VehicleType] = mapped_column(_enum(VehicleType))
    count: Mapped[int]
    reason: Mapped[str] = mapped_column(String(300))
    status: Mapped[AidStatus] = mapped_column(_enum(AidStatus))
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime]
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str] = mapped_column(String(300), default="")
    vehicle_ids: Mapped[list[int]] = mapped_column(JSON, default=list)


class AuditEntry(Base):
    """Append-only. The service layer writes one per change; nothing updates or deletes them."""

    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime]
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(48))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(32))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    __table_args__ = (Index("ix_audit_entity", "entity", "entity_id"),)
