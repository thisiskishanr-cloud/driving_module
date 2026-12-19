"""Fleet event handlers.

Idempotency, three layers deep: the framework's processed-event ledger (per handler + event id);
each handler's own checks (offer per freed slot, interruption per lesson, queue item per dedupe key,
notification per event id); and the UNIQUE constraints behind those checks. An outbox retry, a
redelivery after a crash, or two workers racing cannot double-notify or double-book.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.context import Context
from app.core.events import EventEnvelope, EventHandler
from app.core.timeutil import fmt_ist
from app.modules.fleet import service
from app.modules.fleet.notifications import notifier
from app.modules.lessons.models import Lesson


def _dt(v: str) -> datetime:
    return datetime.fromisoformat(v)


def on_vehicle_broke_down(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    service.handle_breakdown(ctx, env.id, env.aggregate_id, _dt(p["at"]), p["reason"])


def on_instructor_unavailable(ctx: Context, env: EventEnvelope) -> None:
    service.handle_instructor_unavailable(ctx, env.id, env.aggregate_id)


def on_lesson_cancelled_autofill(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    if p.get("lesson_type") == "driving_test":
        return
    service.offer_next(ctx, source_lesson_id=env.aggregate_id, starts_at=_dt(p["starts_at"]),
                       instructor_id=uuid.UUID(p["instructor_id"]),
                       vehicle_id=uuid.UUID(p["vehicle_id"]) if p.get("vehicle_id") else None,
                       branch_id=env.branch_id)


def _lesson(ctx: Context, lesson_id: uuid.UUID) -> Lesson | None:
    return ctx.db.scalar(select(Lesson).where(Lesson.id == lesson_id).execution_options(populate_existing=True))


def on_lesson_cancelled_resolve(ctx: Context, env: EventEnvelope) -> None:
    lesson = _lesson(ctx, env.aggregate_id)
    if lesson is not None:
        service.resolve_lesson_items(ctx, lesson, cancelled=True)


def on_lesson_reassigned(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    lesson = _lesson(ctx, env.aggregate_id)
    if lesson is not None:
        service.resolve_lesson_items(ctx, lesson, cancelled=False)
    changes = []
    if p["instructor_id"] != p["previous_instructor_id"]:
        changes.append(f"your instructor is now {p['instructor_name']}")
    if p.get("vehicle_id") != p.get("previous_vehicle_id") and p.get("vehicle_registration"):
        changes.append(f"you will drive {p['vehicle_registration']}")
    body = (f"Your lesson on {fmt_ist(_dt(p['starts_at']))} stays at the same time; "
            f"{' and '.join(changes) or 'its resources changed'}. Reason: {p['reason']}.")
    notifier().notify(ctx, learner_id=uuid.UUID(p["learner_id"]), event_id=env.id, kind="lesson_reassigned",
                      title="Lesson updated", body=body, related_id=env.aggregate_id)


def on_lesson_interrupted(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    body = (f"Your lesson on {fmt_ist(_dt(p['starts_at']))} was cut short because {p['vehicle_registration']} "
            f"broke down. It does not count as taken, and the {p['minutes_credited']} undriven minutes are "
            "credited back to you. Please book a new slot.")
    notifier().notify(ctx, learner_id=uuid.UUID(p["learner_id"]), event_id=env.id, kind="lesson_interrupted",
                      title="Lesson interrupted: not counted", body=body, related_id=env.aggregate_id)


def on_waitlist_offer(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    vehicle = f" in {p['vehicle_registration']}" if p.get("vehicle_registration") else ""
    body = (f"A slot you waitlisted is free: {fmt_ist(_dt(p['starts_at']))} with {p['instructor_name']}{vehicle}. "
            f"Claim it before {fmt_ist(_dt(p['expires_at']))}; after that it goes to the next learner.")
    notifier().notify(ctx, learner_id=uuid.UUID(p["learner_id"]), event_id=env.id, kind="waitlist_offer",
                      title="Waitlisted slot available", body=body, related_id=env.aggregate_id)


HANDLERS = [
    EventHandler("fleet.handle_breakdown", "fleet.VehicleBrokeDown", on_vehicle_broke_down),
    EventHandler("fleet.handle_instructor_unavailable", "fleet.InstructorUnavailable", on_instructor_unavailable),
    EventHandler("fleet.waitlist_autofill", "lessons.LessonCancelled", on_lesson_cancelled_autofill),
    EventHandler("fleet.resolve_queue_on_cancel", "lessons.LessonCancelled", on_lesson_cancelled_resolve),
    EventHandler("fleet.notify_lesson_reassigned", "lessons.LessonReassigned", on_lesson_reassigned),
    EventHandler("fleet.notify_lesson_interrupted", "fleet.LessonInterrupted", on_lesson_interrupted),
    EventHandler("fleet.notify_waitlist_offer", "fleet.WaitlistOfferMade", on_waitlist_offer),
]
