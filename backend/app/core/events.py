"""Event backbone: domain events, transactional outbox, idempotent handlers, retry + dead-letter.

Flow
  1. A service calls ctx.emit(SomeEvent(...)). An OutboxEvent row is added to the SAME
     transaction as the state change: an event exists iff the change committed.
  2. After commit, a Redis pub/sub nudge wakes the worker (best effort; the worker also polls).
  3. The worker (dispatch_pending) claims pending rows with FOR UPDATE SKIP LOCKED, so many
     workers can run safely. For every subscribed handler not yet in processed_events, it
     runs the handler inside a SAVEPOINT together with the processed_events insert:
     a handler's effects and its idempotency marker commit or roll back together.
  4. If any handler fails, the event is retried with exponential backoff; handlers that
     already succeeded are not re-run. After `outbox_max_attempts` the event is moved to
     status 'dead' (dead-letter) and can be inspected / re-queued via the admin API.

Handlers receive an EventEnvelope (plain data), so a module can subscribe to another
module's events by name without importing it.
"""
from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, ClassVar

import pydantic
from sqlalchemy import event as sa_event
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.models import OutboxEvent, ProcessedEvent
from app.core.timeutil import Clock, SystemClock

log = logging.getLogger("firstgear.events")
OUTBOX_CHANNEL = "firstgear:outbox"


class DomainEvent(pydantic.BaseModel):
    """Subclass per event. `event_type` is the stable public name, e.g. 'lessons.LessonBooked'."""
    event_type: ClassVar[str]
    aggregate_type: ClassVar[str]

    aggregate_id: uuid.UUID


@dataclass(frozen=True)
class EventEnvelope:
    id: uuid.UUID
    event_type: str
    aggregate_id: uuid.UUID
    branch_id: uuid.UUID | None
    occurred_at: datetime
    payload: dict[str, Any]


@dataclass(frozen=True)
class EventHandler:
    name: str                      # globally unique, stable: used as the idempotency key
    event_type: str
    fn: Callable[[Any, EventEnvelope], None]  # fn(ctx, envelope)


_HANDLERS: dict[str, list[EventHandler]] = defaultdict(list)


def subscribe(handler: EventHandler) -> None:
    for existing in _HANDLERS[handler.event_type]:
        if existing.name == handler.name:
            raise RuntimeError(f"Handler {handler.name!r} registered twice")
    _HANDLERS[handler.event_type].append(handler)


def handlers_for(event_type: str) -> list[EventHandler]:
    return list(_HANDLERS.get(event_type, ()))


def enqueue(ctx, event: DomainEvent) -> OutboxEvent:
    now = ctx.now
    row = OutboxEvent(
        id=uuid.uuid4(), event_type=event.event_type, aggregate_type=event.aggregate_type,
        aggregate_id=event.aggregate_id, branch_id=ctx.principal.branch_id or ctx.db.info.get("default_branch_id"),
        actor_id=ctx.principal.user_id, payload=event.model_dump(mode="json"), occurred_at=now,
        status="pending", attempts=0, next_attempt_at=now)
    ctx.db.add(row)
    ctx.db.info["outbox_dirty"] = True
    return row


# ---- post-commit wake-up ----------------------------------------------------------------
def _redis():
    import redis
    return redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)


@sa_event.listens_for(Session, "after_commit")
def _nudge_worker(session: Session) -> None:
    if session.info.pop("outbox_dirty", False):
        try:
            _redis().publish(OUTBOX_CHANNEL, "1")
        except Exception:  # Redis is an accelerator, not a dependency: the worker polls anyway.
            log.debug("outbox nudge skipped (redis unavailable)")


@sa_event.listens_for(Session, "after_rollback")
def _clear_nudge(session: Session) -> None:
    session.info.pop("outbox_dirty", None)


# ---- dispatcher ------------------------------------------------------------------------
@dataclass
class DispatchStats:
    done: int = 0
    retried: int = 0
    dead: int = 0


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=settings.outbox_base_backoff_seconds * (2 ** max(attempts - 1, 0)))


def dispatch_pending(session_factory: sessionmaker, clock: Clock | None = None, limit: int = 100) -> DispatchStats:
    from app.core.context import Context

    clock = clock or SystemClock()
    stats = DispatchStats()
    with session_factory() as db:
        now = clock.now()
        rows = db.execute(
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending", OutboxEvent.next_attempt_at <= now)
            .order_by(OutboxEvent.occurred_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).scalars().all()

        for row in rows:
            envelope = EventEnvelope(id=row.id, event_type=row.event_type, aggregate_id=row.aggregate_id,
                                     branch_id=row.branch_id, occurred_at=row.occurred_at, payload=row.payload)
            errors: list[str] = []
            for handler in handlers_for(row.event_type):
                if db.get(ProcessedEvent, (handler.name, row.id)) is not None:
                    continue  # already applied on an earlier attempt: idempotent skip
                try:
                    with db.begin_nested():
                        ctx = Context.system(db, branch_id=row.branch_id, clock=clock)
                        handler.fn(ctx, envelope)
                        db.add(ProcessedEvent(handler=handler.name, event_id=row.id, processed_at=now))
                        db.flush()
                except Exception as exc:  # noqa: BLE001 — any handler failure is retried
                    log.warning("handler %s failed for event %s: %r", handler.name, row.id, exc)
                    errors.append(f"{handler.name}: {exc!r}")

            if errors:
                row.attempts += 1
                row.last_error = "; ".join(errors)[:4000]
                if row.attempts >= settings.outbox_max_attempts:
                    row.status = "dead"
                    stats.dead += 1
                else:
                    row.next_attempt_at = now + _backoff(row.attempts)
                    stats.retried += 1
            else:
                row.status = "done"
                row.processed_at = now
                stats.done += 1
        db.commit()
    return stats


def requeue(db: Session, event_id: uuid.UUID, now: datetime) -> OutboxEvent | None:
    row = db.get(OutboxEvent, event_id)
    if row is None:
        return None
    row.status = "pending"
    row.attempts = 0
    row.next_attempt_at = now
    return row
