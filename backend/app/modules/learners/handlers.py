"""Event handlers: turn lesson events into learner inbox notifications.

Subscribes by event *name*: the learners module does not import the lessons module
(lessons depends on learners, never the other way round).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.context import Context
from app.core.events import EventEnvelope, EventHandler
from app.core.money import format_inr
from app.core.timeutil import fmt_ist
from app.modules.learners.models import Learner, LearnerNotification


def _when(payload: dict) -> str:
    return fmt_ist(datetime.fromisoformat(payload["starts_at"]))


def _notify(ctx: Context, env: EventEnvelope, kind: str, title: str, body: str) -> None:
    learner_id = uuid.UUID(env.payload["learner_id"])
    learner = ctx.db.scalar(select(Learner).where(Learner.id == learner_id)
                            .execution_options(include_deleted=True))
    if learner is None:
        raise LookupError(f"learner {learner_id} not found for event {env.id}")
    ctx.db.add(LearnerNotification(branch_id=learner.branch_id, learner_id=learner.id, event_id=env.id,
                                   kind=kind, title=title, body=body, related_id=env.aggregate_id))


def on_lesson_booked(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    kind = {"theory": "theory class", "simulator": "simulator session", "driving_test": "driving test slot"}.get(
        p.get("lesson_type", "on_road"), "lesson")
    vehicle = f" ({p['vehicle_registration']})" if p.get("vehicle_registration") else ""
    body = f"{p['course_name']} {kind} with {p['instructor_name']} on {_when(p)}{vehicle}."
    if p.get("pickup"):
        body += " Pickup from your address."
    if p.get("is_extra"):
        body += f" This is an extra lesson beyond your course: {format_inr(p['price_paise'])}."
    _notify(ctx, env, "lesson_booked", "Lesson booked", body)


def on_lesson_cancelled(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    outcome = ("Cancelled in time — the lesson was not consumed." if p["refunded"]
               else "Cancelled less than 3 hours before start — the lesson counts as taken.")
    _notify(ctx, env, "lesson_cancelled", "Lesson cancelled", f"Your lesson on {_when(p)} was cancelled. {outcome}")


def on_lesson_completed(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    remaining = p.get("lessons_remaining")
    tail = f" Lessons remaining in your course: {remaining}." if remaining is not None else ""
    _notify(ctx, env, "lesson_completed", "Lesson completed", f"Lesson on {_when(p)} marked complete.{tail}")


def on_lesson_no_show(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    _notify(ctx, env, "lesson_no_show", "Missed lesson",
            f"You were marked absent for the lesson on {_when(p)}. It counts as taken.")


HANDLERS = [
    EventHandler("learners.notify_lesson_booked", "lessons.LessonBooked", on_lesson_booked),
    EventHandler("learners.notify_lesson_cancelled", "lessons.LessonCancelled", on_lesson_cancelled),
    EventHandler("learners.notify_lesson_completed", "lessons.LessonCompleted", on_lesson_completed),
    EventHandler("learners.notify_lesson_no_show", "lessons.LessonNoShow", on_lesson_no_show),
]
