"""The audit log: who changed what, when, and what it looked like before and after."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from brigade.db import Base
from brigade.models import AuditEntry, User

_HIDDEN = {"password_hash", "token_hash", "csrf_token"}


def snapshot(row: Base) -> dict[str, Any]:
    """Column values as plain JSON, without secrets."""
    values: dict[str, Any] = {}
    for column in inspect(row).mapper.column_attrs:
        if column.key in _HIDDEN:
            continue
        value = getattr(row, column.key)
        if isinstance(value, Enum):
            value = value.value
        elif isinstance(value, datetime):
            value = value.isoformat()
        values[column.key] = value
    return values


def record(
    db: Session,
    *,
    actor: User | None,
    action: str,
    entity: str,
    entity_id: object,
    at: datetime,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditEntry:
    entry = AuditEntry(
        at=at,
        actor_id=actor.id if actor is not None else None,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        before=before,
        after=after,
    )
    db.add(entry)
    return entry
