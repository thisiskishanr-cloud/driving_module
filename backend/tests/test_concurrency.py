"""Concurrency: the database, not the application, is the final arbiter of double-booking."""
import threading
import time as _time
import uuid
from datetime import time, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.db import SessionLocal
from app.core.errors import DomainError
from app.core.timeutil import FixedClock, ist_datetime
from app.modules.lessons import service as lessons
from app.modules.lessons.models import Lesson
from app.modules.lessons.schemas import BookLessonIn
from tests.conftest import TOMORROW


def _book_in_own_tx(world, clock, enrollment_key, instructor_key, vehicle_key, barrier, results):
    with SessionLocal() as s:
        ctx = Context.system(s, world.branch_id, FixedClock(clock.now()))
        try:
            barrier.wait()
            lessons.book_lesson(ctx, BookLessonIn(
                enrollment_id=world.enrollments[enrollment_key], starts_at=ist_datetime(TOMORROW, time(9)),
                instructor_id=world.instructors[instructor_key] if instructor_key else None,
                vehicle_id=world.vehicles[vehicle_key] if vehicle_key else None))
            s.commit()
            results.append("OK")
        except DomainError as e:
            s.rollback()
            results.append(e.code)


RACES = {
    # contended resource -> [(learner, instructor, vehicle)]; everything else is distinct per racer
    "instructor": [("vikram", "anita", "car1"), ("kiran", "anita", "car2"),
                   ("priya", "anita", "car3"), ("aisha", "anita", "car4")],
    "vehicle": [("vikram", "rahul", "car2"), ("kiran", "deepa", "car2"), ("priya", "anita", "car2")],
}


@pytest.mark.parametrize("contended", ["instructor", "vehicle"])
def test_parallel_booking_exactly_one_succeeds(world, clock, contended):
    """N learners race, at the same instant, for one instructor (or one vehicle) at 09:00."""
    racers = RACES[contended]
    barrier = threading.Barrier(len(racers))
    results: list[str] = []
    threads = [threading.Thread(target=_book_in_own_tx, args=(world, clock, who, instr, veh, barrier, results))
               for who, instr, veh in racers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    expected = "SLOT_CONFLICT_INSTRUCTOR" if contended == "instructor" else "SLOT_CONFLICT_VEHICLE"
    assert sorted(results) == sorted(["OK"] + [expected] * (len(racers) - 1)), results
    with SessionLocal() as s:
        col = Lesson.instructor_id if contended == "instructor" else Lesson.vehicle_id
        target = world.instructors["anita"] if contended == "instructor" else world.vehicles["car2"]
        assert s.scalar(select(func.count()).select_from(Lesson).where(col == target)) == 1


def test_lost_race_is_caught_by_exclusion_constraint(world, clock):
    """Deterministic interleaving: B's pre-check cannot see A's uncommitted lesson, so only the
    PostgreSQL exclusion constraint can stop B. B must still get SLOT_CONFLICT_INSTRUCTOR."""
    a = SessionLocal()
    ctx_a = Context.system(a, world.branch_id, FixedClock(clock.now()))
    lessons.book_lesson(ctx_a, BookLessonIn(enrollment_id=world.enrollments["vikram"],
                                            starts_at=ist_datetime(TOMORROW, time(9)),
                                            instructor_id=world.instructors["anita"]))
    # A has inserted (flushed) but not committed.
    outcome = {}

    def b_books():
        with SessionLocal() as b:
            ctx_b = Context.system(b, world.branch_id, FixedClock(clock.now()))
            try:
                lessons.book_lesson(ctx_b, BookLessonIn(enrollment_id=world.enrollments["kiran"],
                                                        starts_at=ist_datetime(TOMORROW, time(9, 15)),
                                                        instructor_id=world.instructors["anita"]))
                b.commit()
                outcome["b"] = "OK"
            except DomainError as e:
                outcome["b"] = e.code
                outcome["constraint"] = e.details.get("constraint")

    t = threading.Thread(target=b_books)
    t.start()
    _time.sleep(0.5)          # B is now blocked inside PostgreSQL waiting on A's row
    assert t.is_alive(), "B should be waiting on the exclusion constraint"
    a.commit()
    a.close()
    t.join(timeout=10)
    assert outcome == {"b": "SLOT_CONFLICT_INSTRUCTOR", "constraint": "ex_lessons_instructor_overlap"}


def test_exclusion_constraint_holds_without_the_application(world, clock):
    """Raw inserts that bypass the service layer are still rejected by PostgreSQL."""
    with SessionLocal() as s:
        Context.system(s, world.branch_id, clock)
        base = dict(branch_id=world.branch_id, course_id=world.courses["car"], vehicle_type="car",
                    instructor_id=world.instructors["rahul"], instructor_gender="male",
                    requires_woman_instructor=False, duration_minutes=45, pickup=False, status="scheduled",
                    covered_by_package=True, is_extra=False, price_paise=0, flags=[])
        start = ist_datetime(TOMORROW, time(9))
        win = dict(starts_at=start, ends_at=start + timedelta(minutes=45), block_start=start,
                   block_end=start + timedelta(minutes=45))
        s.add(Lesson(id=uuid.uuid4(), enrollment_id=world.enrollments["vikram"], learner_id=world.learners["vikram"],
                     vehicle_id=world.vehicles["car1"], **base, **win))
        s.flush()
        s.add(Lesson(id=uuid.uuid4(), enrollment_id=world.enrollments["kiran"], learner_id=world.learners["kiran"],
                     vehicle_id=world.vehicles["car2"], **base, **win))
        with pytest.raises(IntegrityError) as exc:
            s.flush()
        assert exc.value.orig.diag.constraint_name == "ex_lessons_instructor_overlap"
        s.rollback()


def test_cancelled_lessons_free_the_slot_at_db_level(client, world):
    from tests.conftest import at, book, login
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["rahul"])
    assert client.post(f"/api/v1/lessons/{r.json()['id']}/cancel", headers=h, json={}).status_code == 200
    again = book(client, h, world.enrollments["kiran"], at(TOMORROW, 9), instructor_id=world.instructors["rahul"])
    assert again.status_code == 201
