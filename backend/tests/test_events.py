"""Event backbone: transactional outbox, idempotent handlers, retry with backoff, dead-letter."""
import pytest
from sqlalchemy import func, select

from app.core import events
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.events import EventHandler, dispatch_pending
from app.core.models import OutboxEvent, ProcessedEvent
from app.modules.learners.models import LearnerNotification
from tests.conftest import TOMORROW, at, book, login


def _count(model, *where):
    with SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(model).where(*where))


@pytest.fixture
def extra_handler():
    """Temporarily subscribe a test handler; unsubscribed afterwards."""
    added = []

    def _add(name, fn):
        h = EventHandler(name, "lessons.LessonBooked", fn)
        events.subscribe(h)
        added.append(h)
        return h
    yield _add
    names = {h.name for h in added}
    events._HANDLERS["lessons.LessonBooked"] = [
        h for h in events._HANDLERS["lessons.LessonBooked"] if h.name not in names]


def test_booking_writes_outbox_in_same_transaction(client, world):
    h = login(client, world.emails["office"])
    lesson = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    with SessionLocal() as s:
        row = s.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == lesson["id"]))
    assert row.event_type == "lessons.LessonBooked" and row.status == "pending"
    assert row.payload["learner_id"] == str(world.learners["vikram"])
    # A refused booking rolls back: no event leaks out.
    book(client, h, world.enrollments["kiran"], at(TOMORROW, 5))
    assert _count(OutboxEvent) == 1


def test_dispatch_runs_handlers_and_is_idempotent(client, world, clock):
    h = login(client, world.emails["office"])
    book(client, h, world.enrollments["vikram"], at(TOMORROW, 9))
    stats = dispatch_pending(SessionLocal, clock)
    assert stats.done == 1
    assert _count(LearnerNotification, LearnerNotification.learner_id == world.learners["vikram"]) == 1
    # Re-delivering the same event (e.g. an operator requeue) must not duplicate effects.
    with SessionLocal() as s:
        ev = s.scalar(select(OutboxEvent))
        events.requeue(s, ev.id, clock.now())
        s.commit()
    assert dispatch_pending(SessionLocal, clock).done == 1
    assert _count(LearnerNotification) == 1

    lh = login(client, world.emails["vikram"])
    inbox = client.get("/api/v1/learners/me/notifications", headers=lh).json()
    assert inbox[0]["kind"] == "lesson_booked" and "IST" in inbox[0]["body"]


def test_failing_handler_retries_with_backoff_then_dead_letters(client, world, clock, extra_handler):
    calls = {"n": 0}

    def flaky(ctx, env):
        calls["n"] += 1
        raise RuntimeError("downstream unavailable")
    extra_handler("test.flaky", flaky)

    h = login(client, world.emails["office"])
    book(client, h, world.enrollments["vikram"], at(TOMORROW, 9))

    first = dispatch_pending(SessionLocal, clock)
    assert first.retried == 1
    with SessionLocal() as s:
        ev = s.scalar(select(OutboxEvent))
        assert ev.status == "pending" and ev.attempts == 1 and "downstream unavailable" in ev.last_error
        assert ev.next_attempt_at > clock.now()
    # Not due yet: nothing happens.
    assert dispatch_pending(SessionLocal, clock).retried == 0

    for _ in range(settings.outbox_max_attempts - 1):
        clock.advance(hours=1)
        dispatch_pending(SessionLocal, clock)
    with SessionLocal() as s:
        ev = s.scalar(select(OutboxEvent))
    assert ev.status == "dead" and ev.attempts == settings.outbox_max_attempts
    assert calls["n"] == settings.outbox_max_attempts
    # The healthy handler ran exactly once despite five deliveries: per-handler idempotency.
    assert _count(LearnerNotification) == 1
    assert _count(ProcessedEvent, ProcessedEvent.handler == "learners.notify_lesson_booked") == 1

    # Dead letters are visible to the owner and can be requeued once fixed.
    owner = login(client, world.emails["owner"])
    dead = client.get("/api/v1/admin/outbox", headers=owner, params={"status": "dead"}).json()
    assert dead["total"] == 1
    events._HANDLERS["lessons.LessonBooked"][-1] = EventHandler("test.flaky", "lessons.LessonBooked",
                                                                lambda ctx, env: None)
    r = client.post(f"/api/v1/admin/outbox/{dead['items'][0]['id']}/requeue", headers=owner)
    assert r.json()["status"] == "pending"
    assert dispatch_pending(SessionLocal, clock).done == 1
    assert _count(LearnerNotification) == 1


def test_handler_failure_rolls_back_its_own_partial_effects(client, world, clock, extra_handler):
    def half_done(ctx, env):
        ctx.db.add(LearnerNotification(branch_id=world.branch_id, learner_id=world.learners["vikram"],
                                       event_id=env.id, kind="x", title="partial", body="should vanish"))
        ctx.db.flush()
        raise RuntimeError("boom after writing")
    extra_handler("test.half_done", half_done)
    h = login(client, world.emails["office"])
    book(client, h, world.enrollments["vikram"], at(TOMORROW, 9))
    dispatch_pending(SessionLocal, clock)
    with SessionLocal() as s:
        titles = s.scalars(select(LearnerNotification.title)).all()
    assert titles == ["Lesson booked"]  # the SAVEPOINT discarded the partial write


def test_cancel_complete_noshow_events_emitted(client, world, clock):
    h = login(client, world.emails["office"])
    a = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    b = book(client, h, world.enrollments["kiran"], at(TOMORROW, 9)).json()
    c = book(client, h, world.enrollments["arjun"], at(TOMORROW, 9)).json()
    client.post(f"/api/v1/lessons/{a['id']}/cancel", headers=h, json={})
    clock.advance(days=1, hours=2)
    client.post(f"/api/v1/lessons/{b['id']}/complete", headers=h, json={})
    client.post(f"/api/v1/lessons/{c['id']}/no-show", headers=h, json={})
    with SessionLocal() as s:
        types = sorted(s.scalars(select(OutboxEvent.event_type)).all())
    assert types == ["lessons.LessonBooked"] * 3 + ["lessons.LessonCancelled", "lessons.LessonCompleted",
                                                    "lessons.LessonNoShow"]
    assert dispatch_pending(SessionLocal, clock).done == 6
    assert _count(LearnerNotification) == 6
