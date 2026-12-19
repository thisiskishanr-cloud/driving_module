"""Learner notifications for licence events (log + in-app inbox).

The alert "channel" is the learners module's inbox plus a log line; an SMS/WhatsApp sender would be
one more handler here. Idempotent twice over: the framework's processed-event ledger, and the unique
`learner_notifications.event_id`.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date

from sqlalchemy import select

from app.core.context import Context
from app.core.events import EventEnvelope, EventHandler
from app.modules.learners.models import Learner, LearnerNotification

log = logging.getLogger("firstgear.licence")


def _notify(ctx: Context, env: EventEnvelope, kind: str, title: str, body: str) -> None:
    learner_id = uuid.UUID(env.payload["learner_id"])
    learner = ctx.db.scalar(select(Learner).where(Learner.id == learner_id).execution_options(include_deleted=True))
    if learner is None:
        raise LookupError(f"learner {learner_id} not found for event {env.id}")
    if ctx.db.scalar(select(LearnerNotification.id).where(LearnerNotification.event_id == env.id)):
        return
    ctx.db.add(LearnerNotification(branch_id=learner.branch_id, learner_id=learner.id, event_id=env.id,
                                   kind=kind, title=title, body=body, related_id=env.aggregate_id))


def on_expiry_alert(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    expiry = date.fromisoformat(p["ll_expiry_date"])
    days = p["days_left"]
    when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
    body = (f"Your learner's licence {p['ll_number']} expires {when} ({expiry:%d %b %Y}). "
            "Book your driving test before then, or ask the office about renewing it.")
    log.warning("LL expiry alert (%s-day threshold) for learner %s: %s", p["threshold_days"], p["learner_id"], body)
    _notify(ctx, env, "ll_expiry_alert", f"Learner's licence expires {when}", body)


def on_result_recorded(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    if p["result"] == "pass":
        body = "Your test result is recorded. It counts once the office has verified the RTO document."
        _notify(ctx, env, "test_result", "Test result recorded", body)
        return
    retest = date.fromisoformat(p["retest_not_before"]) if p.get("retest_not_before") else None
    body = "Your driving test was not passed." if p["result"] == "fail" else "You missed your driving test."
    if p.get("suggested_lessons"):
        skills = ", ".join(s.replace("_", " ") for s in p.get("focus_skills") or []) or "general driving"
        body += f" We suggest {p['suggested_lessons']} extra lessons focusing on {skills}."
    if retest:
        body += f" You can retake the test from {retest:%d %b %Y}."
    _notify(ctx, env, "test_result", "Driving test result", body)


def on_pass_verified(ctx: Context, env: EventEnvelope) -> None:
    _notify(ctx, env, "test_passed", "Congratulations, you passed!",
            f"The office has verified your result. Driving licence number: {env.payload['dl_number']}.")


HANDLERS = [
    EventHandler("licence.notify_ll_expiry", "licence.ExpiryAlertDue", on_expiry_alert),
    EventHandler("licence.notify_test_result", "licence.TestResultRecorded", on_result_recorded),
    EventHandler("licence.notify_pass_verified", "licence.PassVerified", on_pass_verified),
]
