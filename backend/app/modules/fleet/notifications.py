"""Notification interface used by fleet handlers.

Handlers call `notifier().notify(...)`; the default implementation writes the learner's in-app inbox
(learner_notifications) and logs. An SMS/WhatsApp sender would implement the same protocol and be
installed with `set_notifier`. Every notification is keyed by the event that caused it, so a
redelivered event cannot notify twice (learner_notifications.event_id is UNIQUE as well).
"""
from __future__ import annotations

import logging
import uuid
from typing import Protocol

from sqlalchemy import select

from app.core.context import Context
from app.modules.learners.models import Learner, LearnerNotification

log = logging.getLogger("firstgear.fleet.notify")


class LearnerNotifier(Protocol):
    def notify(self, ctx: Context, *, learner_id: uuid.UUID, event_id: uuid.UUID, kind: str, title: str,
               body: str, related_id: uuid.UUID | None) -> bool:
        """Deliver once per event_id. Returns False when this event already produced its notification."""


class InboxNotifier:
    def notify(self, ctx: Context, *, learner_id: uuid.UUID, event_id: uuid.UUID, kind: str, title: str,
               body: str, related_id: uuid.UUID | None) -> bool:
        if ctx.db.scalar(select(LearnerNotification.id).where(LearnerNotification.event_id == event_id)):
            return False
        learner = ctx.db.scalar(select(Learner).where(Learner.id == learner_id)
                                .execution_options(include_deleted=True))
        if learner is None:
            raise LookupError(f"learner {learner_id} not found for event {event_id}")
        ctx.db.add(LearnerNotification(branch_id=learner.branch_id, learner_id=learner.id, event_id=event_id,
                                       kind=kind, title=title, body=body, related_id=related_id))
        ctx.db.flush()
        log.info("notified learner %s (%s): %s", learner_id, kind, title)
        return True


_notifier: LearnerNotifier = InboxNotifier()


def notifier() -> LearnerNotifier:
    return _notifier


def set_notifier(n: LearnerNotifier) -> None:
    global _notifier
    _notifier = n
