"""Framework models.

BaseModel is what every domain record inherits:
  * UUID primary key
  * branch_id            (multi-branch isolation, enforced automatically on reads)
  * created/updated at/by (stamped automatically from the acting principal)
  * deleted_at           (soft delete; soft-deleted rows are hidden from reads automatically;
                          hard deletes of BaseModel rows are refused)
Every insert/update/soft-delete of a BaseModel row writes an AuditLog row in the same
transaction (see app.core.audit). AuditLog is append-only, enforced by a DB trigger.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, Session, declared_attr, mapped_column, with_loader_criteria

from app.core.db import Base


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BaseModel(Base):
    __abstract__ = True
    # Columns whose values must never be copied into the audit log.
    __audit_redact__: frozenset[str] = frozenset()

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    @declared_attr
    def branch_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(UUID(as_uuid=True), ForeignKey("branches.id"), index=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class User(BaseModel):
    __tablename__ = "users"
    __audit_redact__ = frozenset({"password_hash"})

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (CheckConstraint("role IN ('owner','office','instructor','learner')", name="role_valid"),)


class AuditLog(Base):
    """Append-only. UPDATE/DELETE are rejected by trigger `audit_log_append_only`."""
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Monotonic commit-independent order of writes, even when timestamps tie.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_role: Mapped[str] = mapped_column(String(20))
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(20))  # create | update | delete | restore
    changes: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)


class OutboxEvent(Base):
    """Transactional outbox: written in the same transaction as the state change."""
    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(100))
    aggregate_type: Mapped[str] = mapped_column(String(100))
    aggregate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict] = mapped_column(JSONB)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")  # pending|done|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_outbox_events_status_next_attempt_at", "status", "next_attempt_at"),
        CheckConstraint("status IN ('pending','done','dead')", name="status_valid"),
    )


class ProcessedEvent(Base):
    """Idempotency ledger: one row per (handler, event) that completed successfully.
    Written in the same savepoint as the handler's own side effects."""
    __tablename__ = "processed_events"

    handler: Mapped[str] = mapped_column(String(150), primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("outbox_events.id"), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------------------
# Automatic read scoping: soft-delete filter + branch isolation, for every ORM SELECT.
# Opt out per statement with .execution_options(include_deleted=True) / all_branches=True.
# --------------------------------------------------------------------------------------
@event.listens_for(Session, "do_orm_execute")
def _apply_read_scopes(state):
    if not state.is_select or state.is_column_load or state.is_relationship_load:
        return
    opts = state.execution_options
    if not opts.get("include_deleted", False):
        state.statement = state.statement.options(
            with_loader_criteria(BaseModel, lambda cls: cls.deleted_at.is_(None), include_aliases=True))
    branch_scope = state.session.info.get("branch_scope")
    if branch_scope is not None and not opts.get("all_branches", False):
        state.statement = state.statement.options(
            with_loader_criteria(BaseModel, lambda cls: cls.branch_id == branch_scope, include_aliases=True))
