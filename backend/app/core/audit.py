"""Automatic audit stamping + append-only audit log, driven by the ORM unit of work.

Nothing in a domain module has to remember to audit: any BaseModel row that is
inserted, updated or soft-deleted through a Session produces an AuditLog row in the
same flush (hence the same transaction). Hard deletes of BaseModel rows are refused.
"""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.models import AuditLog, BaseModel
from app.core.principal import Principal
from app.core.timeutil import SystemClock

REDACTED = "***"
_IGNORED_IN_DIFF = {"updated_at", "updated_by"}


def jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str, float)):
        return value
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    return str(value)


def _snapshot(obj: BaseModel) -> dict[str, Any]:
    mapper = inspect(obj).mapper
    out = {}
    for attr in mapper.column_attrs:
        if attr.columns[0].computed is not None:
            continue
        key = attr.key
        out[key] = REDACTED if key in obj.__audit_redact__ else jsonable(getattr(obj, key))
    return out


def _diff(obj: BaseModel) -> dict[str, list[Any]]:
    state = inspect(obj)
    changes: dict[str, list[Any]] = {}
    for attr in state.mapper.column_attrs:
        key = attr.key
        if key in _IGNORED_IN_DIFF:
            continue
        hist = state.attrs[key].history
        if not hist.has_changes():
            continue
        old = hist.deleted[0] if hist.deleted else None
        new = hist.added[0] if hist.added else None
        if old == new:
            continue
        if key in obj.__audit_redact__:
            changes[key] = [REDACTED, REDACTED]
        else:
            changes[key] = [jsonable(old), jsonable(new)]
    return changes


@event.listens_for(Session, "before_flush")
def _audit_before_flush(session: Session, flush_context, instances) -> None:
    actor: Principal = session.info.get("actor") or Principal.system()
    clock = session.info.get("clock") or SystemClock()
    now = clock.now()
    default_branch = session.info.get("default_branch_id")

    for obj in list(session.deleted):
        if isinstance(obj, BaseModel):
            raise DomainError("HARD_DELETE_FORBIDDEN",
                              f"{type(obj).__name__} rows are soft-deleted, never hard-deleted.",
                              status_code=409)

    for obj in list(session.new):
        if not isinstance(obj, BaseModel):
            continue
        if obj.id is None:
            obj.id = uuid.uuid4()
        if obj.branch_id is None:
            obj.branch_id = default_branch
        obj.created_at = obj.created_at or now
        obj.updated_at = now
        obj.created_by = obj.created_by or actor.user_id
        obj.updated_by = actor.user_id
        session.add(AuditLog(
            id=uuid.uuid4(), occurred_at=now, branch_id=obj.branch_id, actor_id=actor.user_id,
            actor_role=actor.role.value, entity_type=obj.__tablename__, entity_id=obj.id,
            action="create", changes=_snapshot(obj)))

    for obj in list(session.dirty):
        if not isinstance(obj, BaseModel) or not session.is_modified(obj, include_collections=False):
            continue
        changes = _diff(obj)
        if not changes:
            continue
        action = "update"
        if "deleted_at" in changes:
            old, new = changes["deleted_at"]
            action = "delete" if old is None and new is not None else "restore" if new is None else "update"
        obj.updated_at = now
        obj.updated_by = actor.user_id
        session.add(AuditLog(
            id=uuid.uuid4(), occurred_at=now, branch_id=obj.branch_id, actor_id=actor.user_id,
            actor_role=actor.role.value, entity_type=obj.__tablename__, entity_id=obj.id,
            action=action, changes=changes))
