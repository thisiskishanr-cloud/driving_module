"""Core HTTP endpoints: auth, framework metadata, audit trail and outbox administration."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import events, permissions, registry, users
from app.core.context import Context
from app.core.deps import get_ctx, get_db
from app.core.errors import NotFound
from app.core.models import AuditLog, OutboxEvent
from app.core.principal import Role
from app.core.schemas import ERROR_RESPONSES, OutSchema, Page, UTCDateTime
from app.core.timeutil import SystemClock

router = APIRouter(responses=ERROR_RESPONSES)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class MeOut(OutSchema):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    branch_id: uuid.UUID


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginIn, db: Session = Depends(get_db)):
    # Token lifetimes use the real system clock (JWT exp is verified against wall time),
    # never the injectable business clock.
    token, user, effective_role = users.login(db, email=body.email, password=body.password, now=SystemClock().now())
    me_out = MeOut(
        id=user.id,
        email=f"parent.{user.email}" if effective_role == Role.parent else user.email,
        full_name=f"Parent of {user.full_name}" if effective_role == Role.parent else user.full_name,
        role=effective_role.value,
        branch_id=user.branch_id,
    )
    return TokenOut(access_token=token, user=me_out)


@router.get("/auth/me", response_model=MeOut, tags=["auth"])
def me(ctx: Context = Depends(get_ctx)):
    p = ctx.principal
    return MeOut(id=p.user_id, email=p.email, full_name=p.full_name, role=p.role.value, branch_id=p.branch_id)


class ModuleOut(BaseModel):
    name: str
    label: str
    depends_on: list[str]


@router.get("/meta/modules", response_model=list[ModuleOut], tags=["meta"])
def installed_modules():
    return [ModuleOut(name=m.name, label=m.label, depends_on=list(m.depends_on)) for m in registry.modules()]


@router.get("/meta/permissions", response_model=dict[str, list[str]], tags=["meta"])
def permission_matrix():
    return permissions.matrix()


class AuditOut(OutSchema):
    id: uuid.UUID
    seq: int
    occurred_at: UTCDateTime
    actor_id: uuid.UUID | None
    actor_role: str
    entity_type: str
    entity_id: uuid.UUID
    action: str
    changes: dict[str, Any]


@router.get("/audit", response_model=Page[AuditOut], tags=["audit"])
def audit_trail(entity_type: str | None = None, entity_id: uuid.UUID | None = None,
                limit: int = Query(50, le=500), offset: int = 0, ctx: Context = Depends(get_ctx)):
    ctx.require("core.audit.read")
    q = select(AuditLog)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if not ctx.principal.sees_all_branches:
        q = q.where(AuditLog.branch_id == ctx.principal.branch_id)
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = ctx.db.scalars(q.order_by(AuditLog.seq.desc()).limit(limit).offset(offset)).all()
    return Page(items=[AuditOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


class OutboxOut(OutSchema):
    id: uuid.UUID
    event_type: str
    aggregate_id: uuid.UUID
    status: str
    attempts: int
    occurred_at: UTCDateTime
    next_attempt_at: UTCDateTime
    processed_at: UTCDateTime | None
    last_error: str | None
    payload: dict[str, Any]


@router.get("/admin/outbox", response_model=Page[OutboxOut], tags=["admin"])
def list_outbox(status: str | None = Query(None, pattern="^(pending|done|dead)$"),
                limit: int = Query(50, le=500), offset: int = 0, ctx: Context = Depends(get_ctx)):
    ctx.require("core.outbox.manage")
    q = select(OutboxEvent)
    if status:
        q = q.where(OutboxEvent.status == status)
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = ctx.db.scalars(q.order_by(OutboxEvent.occurred_at.desc()).limit(limit).offset(offset)).all()
    return Page(items=[OutboxOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/admin/outbox/{event_id}/requeue", response_model=OutboxOut, tags=["admin"])
def requeue_event(event_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    ctx.require("core.outbox.manage")
    row = events.requeue(ctx.db, event_id, ctx.now)
    if row is None:
        raise NotFound("NOT_FOUND", "Event not found.")
    return OutboxOut.model_validate(row)


@router.get("/health", tags=["meta"])
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    redis_ok = True
    try:
        events._redis().ping()
    except Exception:
        redis_ok = False
    return {"status": "ok", "database": "ok", "redis": "ok" if redis_ok else "unavailable",
            "time_utc": datetime.now(UTC).isoformat()}
