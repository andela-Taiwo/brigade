"""Coverage, the Erlang calculator, the dashboard and the audit log."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from brigade.api.deps import AppSettings, Db, needs
from brigade.api.schemas import AuditOut, CoverageOut, DashboardOut, ErlangIn, ErlangOut
from brigade.models import (
    AidStatus,
    AuditEntry,
    Incident,
    MutualAidRequest,
    User,
    Vehicle,
)
from brigade.queueing import erlang_b, erlang_c, mean_wait, servers_needed
from brigade.rbac import Permission
from brigade.services import coverage_view
from brigade.services.incidents import ACTIVE

router = APIRouter(prefix="/api", tags=["insight"])

CoverageReader = Annotated[User, Depends(needs(Permission.READ_COVERAGE))]
AuditReader = Annotated[User, Depends(needs(Permission.READ_AUDIT))]


@router.get("/coverage")
def coverage(
    _: CoverageReader,
    db: Db,
    settings: AppSettings,
    target_min: Annotated[float | None, Query(gt=0, le=120)] = None,
    region_id: int | None = None,
) -> CoverageOut:
    report = coverage_view.report(db, target_min or settings.coverage_target_min, region_id)
    return CoverageOut.model_validate(report)


@router.post("/erlang")
def erlang(body: ErlangIn, _: CoverageReader) -> ErlangOut:
    """What queueing theory says a station of ``engines`` should see. No database involved."""
    hours = body.mean_service_min / 60.0
    load = body.calls_per_hour * hours
    stable = load < body.engines
    return ErlangOut(
        load_erlangs=load,
        loss_probability=erlang_b(load, body.engines),
        wait_probability=erlang_c(load, body.engines) if stable else None,
        mean_wait_min=mean_wait(body.calls_per_hour, hours, body.engines) * 60.0
        if stable
        else None,
        engines_for_target=servers_needed(load, body.target_wait_probability),
        stable=stable,
    )


@router.get("/dashboard")
def dashboard(_: CoverageReader, db: Db, settings: AppSettings) -> DashboardOut:
    by_status = {
        status.value: count
        for status, count in db.execute(
            select(Vehicle.status, func.count()).group_by(Vehicle.status)
        )
    }
    report = coverage_view.report(db, settings.coverage_target_min)
    return DashboardOut(
        active_incidents=db.scalar(
            select(func.count()).select_from(Incident).where(Incident.status.in_(ACTIVE))
        )
        or 0,
        vehicles_by_status=by_status,
        pending_aid=db.scalar(
            select(func.count())
            .select_from(MutualAidRequest)
            .where(MutualAidRequest.status == AidStatus.PENDING)
        )
        or 0,
        covered_share=report.covered_share,
        target_min=report.target_min,
    )


@router.get("/audit")
def audit_log(
    _: AuditReader,
    db: Db,
    entity: str | None = None,
    entity_id: str | None = None,
    actor_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before_id: int | None = None,
) -> list[AuditOut]:
    """Newest first. Page with ``before_id`` (the smallest id on the previous page)."""
    query = select(AuditEntry).order_by(AuditEntry.id.desc())
    if entity is not None:
        query = query.where(AuditEntry.entity == entity)
    if entity_id is not None:
        query = query.where(AuditEntry.entity_id == entity_id)
    if actor_id is not None:
        query = query.where(AuditEntry.actor_id == actor_id)
    if before_id is not None:
        query = query.where(AuditEntry.id < before_id)
    return [AuditOut.model_validate(e) for e in db.scalars(query.limit(limit))]
