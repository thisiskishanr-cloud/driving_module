"""Fleet module: papers/service blocking, fuel, breakdowns, absences, waitlist, fines, idempotency."""
from __future__ import annotations

import threading
import uuid
from datetime import time, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.db import SessionLocal
from app.core.errors import DomainError, translate_integrity_error
from app.core.events import EventEnvelope, dispatch_pending
from app.core.models import OutboxEvent
from app.core.timeutil import FixedClock, ist_datetime
from app.modules.courses.models import Enrollment
from app.modules.fleet import handlers, service
from app.modules.fleet.models import (
    Fine,
    LessonInterruption,
    OfficeQueueItem,
    WaitlistOffer,
)
from app.modules.fleet.schemas import PapersIn
from app.modules.learners.models import LearnerNotification
from app.modules.lessons import service as lessons
from app.modules.lessons.models import Lesson
from app.modules.lessons.schemas import BookLessonIn
from tests.conftest import DAY0, TOMORROW, at, book, code, login

FAR = DAY0 + timedelta(days=300)


@pytest.fixture
def fleet(world, clock):
    """Every world vehicle gets a valid fleet record: papers far ahead, service at 50 000 km."""
    with SessionLocal() as s:
        ctx = Context.system(s, world.branch_id, clock)
        for vid in world.vehicles.values():
            service.save_papers(ctx, vid, PapersIn(fitness_expires_on=FAR, puc_expires_on=FAR,
                                                   service_due_on=FAR, service_due_km=50_000))
        s.commit()
    return world


def _sys(s, world, clock) -> Context:
    return Context.system(s, world.branch_id, clock)


def _dispatch(clock) -> None:
    for _ in range(5):       # handlers emit follow-up events (offers, interruptions): drain them
        if dispatch_pending(SessionLocal, clock).done == 0:
            return


def _notifications(learner_id, kind: str) -> int:
    with SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(LearnerNotification).where(
            LearnerNotification.learner_id == learner_id, LearnerNotification.kind == kind))


def _queue(kind: str, **where) -> list[OfficeQueueItem]:
    with SessionLocal() as s:
        q = select(OfficeQueueItem).where(OfficeQueueItem.kind == kind)
        for k, v in where.items():
            q = q.where(getattr(OfficeQueueItem, k) == v)
        return list(s.scalars(q).all())


def _raw_lesson_insert(world, clock, *, vehicle_key: str, instructor_key: str, learner_key: str, hh: int):
    """Write a lesson row directly, bypassing every service check: only the DB can refuse it."""
    with SessionLocal() as s:
        ctx = _sys(s, world, clock)
        enr = s.get(Enrollment, world.enrollments[learner_key])
        instr = lessons.get_instructor(ctx, world.instructors[instructor_key])
        start = ist_datetime(TOMORROW, time(hh))
        s.add(Lesson(branch_id=world.branch_id, enrollment_id=enr.id, learner_id=enr.learner_id,
                     course_id=enr.course_id, instructor_id=instr.id, vehicle_id=world.vehicles[vehicle_key],
                     lesson_type="on_road", vehicle_type="car", instructor_gender=instr.gender,
                     requires_woman_instructor=False, starts_at=start, ends_at=start + timedelta(minutes=45),
                     duration_minutes=45, block_start=start, block_end=start + timedelta(minutes=45),
                     pickup=False, status="scheduled", covered_by_package=False, is_extra=False, price_paise=0,
                     consumed=False, refunded=False, flags=[]))
        try:
            s.flush()
        except IntegrityError as exc:
            return translate_integrity_error(exc).code
        return "OK"


# =========================================================================================
# Papers and service: blocking in the planner AND in the database
# =========================================================================================
def test_expired_insurance_vehicle_unschedulable(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    owner = login(client, fleet.emails["owner"])
    r = client.put(f"/api/v1/fleet/vehicles/{fleet.vehicles['car1']}/papers", headers=owner,
                   json={"insurance_expires_on": DAY0.isoformat()})          # valid today, expired tomorrow
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["badges"]["insurance"] == "due_soon"

    # Explicit request: refused with the rule's code.
    r = book(client, office, fleet.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=fleet.vehicles["car1"])
    assert r.status_code == 422 and code(r) == "VEHICLE_INSURANCE_EXPIRED"
    # Auto-assignment never picks it, even when it is the least-used vehicle.
    for who, hh in (("vikram", 9), ("kiran", 9), ("priya", 9)):
        r = book(client, office, fleet.enrollments[who], at(TOMORROW, hh))
        assert r.status_code == 201, r.text
        assert r.json()["vehicle"]["id"] != str(fleet.vehicles["car1"])
    # The availability search does not offer it either.
    slots = client.get("/api/v1/lessons/availability", headers=office,
                       params={"enrollment_id": str(fleet.enrollments["aisha"]), "date": TOMORROW.isoformat()}).json()
    assert all(s["vehicle"]["id"] != str(fleet.vehicles["car1"]) for s in slots["slots"] if s.get("vehicle"))
    # And the database refuses it whatever writes the row.
    assert _raw_lesson_insert(fleet, clock, vehicle_key="car1", instructor_key="rahul", learner_key="neha",
                              hh=15) == "VEHICLE_INSURANCE_EXPIRED"
    # Today it is still valid.
    clock.set(ist_datetime(DAY0, time(6)))
    r = book(client, office, fleet.enrollments["neha"], at(DAY0, 15), vehicle_id=fleet.vehicles["car1"])
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("papers,expected", [
    ({"fitness_expires_on": DAY0.isoformat()}, "VEHICLE_FITNESS_EXPIRED"),
    ({"puc_expires_on": DAY0.isoformat()}, "VEHICLE_PUC_EXPIRED"),
    ({"service_due_on": TOMORROW.isoformat()}, "VEHICLE_SERVICE_DUE"),
])
def test_expired_papers_or_service_due_block_scheduling(client, fleet, clock, papers, expected):
    office = login(client, fleet.emails["office"])
    r = client.put(f"/api/v1/fleet/vehicles/{fleet.vehicles['car2']}/papers", headers=office, json=papers)
    assert r.status_code == 200 and r.json()["schedulable"] is True          # still fine today
    r = book(client, office, fleet.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=fleet.vehicles["car2"])
    assert r.status_code == 422 and code(r) == expected
    assert _raw_lesson_insert(fleet, clock, vehicle_key="car2", instructor_key="rahul", learner_key="neha",
                              hh=15) == expected


def test_service_due_by_odometer_from_fuel_log(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    anita = login(client, fleet.emails["anita"])
    vid = fleet.vehicles["car3"]
    url = f"/api/v1/fleet/vehicles/{vid}"
    r = client.post(f"{url}/fuel", headers=anita, json={"litres": "30", "odometer_km": 49_600, "amount_paise": 300000})
    assert r.status_code == 201 and r.json()["km_per_litre"] is None          # first fill: no mileage yet
    assert client.get(url, headers=office).json()["badges"]["service"] == "due_soon"
    assert len(_queue("service_due", vehicle_id=vid)) == 1                    # warned within 500 km
    r = client.post(f"{url}/fuel", headers=anita, json={"litres": "30", "odometer_km": 50_020, "amount_paise": 300000})
    assert r.status_code == 201 and float(r.json()["km_per_litre"]) == 14.0
    card = client.get(url, headers=office).json()
    assert card["badges"]["service"] == "due" and card["schedulable"] is False
    assert card["blocked"]["code"] == "VEHICLE_SERVICE_DUE"
    r = book(client, office, fleet.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=vid)
    assert code(r) == "VEHICLE_SERVICE_DUE"
    assert {i.severity for i in _queue("service_due", vehicle_id=vid)} == {"warning", "critical"}
    # Recording the service clears the block and the alerts.
    r = client.post(f"{url}/service", headers=office, json={"serviced_on": DAY0.isoformat(), "odometer_km": 50_030,
                                                             "next_due_on": FAR.isoformat(), "next_due_km": 60_000})
    assert r.status_code == 200 and r.json()["schedulable"] is True
    assert all(i.status == "resolved" for i in _queue("service_due", vehicle_id=vid))
    assert book(client, office, fleet.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=vid).status_code == 201


def test_fuel_log_requires_odometer_and_flags_mileage_anomaly(client, fleet):
    office = login(client, fleet.emails["office"])
    url = f"/api/v1/fleet/vehicles/{fleet.vehicles['car1']}/fuel"
    r = client.post(url, headers=office, json={"litres": "20", "amount_paise": 200000})
    assert r.status_code == 422                                                # odometer is mandatory
    assert client.post(url, headers=office, json={"litres": "20", "odometer_km": 12_000,
                                                  "amount_paise": 200000}).status_code == 201
    r = client.post(url, headers=office, json={"litres": "20", "odometer_km": 11_900, "amount_paise": 1})
    assert r.status_code == 422 and code(r) == "ODOMETER_WENT_BACKWARDS"
    r = client.post(url, headers=office, json={"litres": "30", "odometer_km": 12_150, "amount_paise": 300000})
    body = r.json()
    assert r.status_code == 201 and body["anomaly"] is True and float(body["km_per_litre"]) == 5.0
    assert "below the expected" in body["anomaly_reason"]
    assert len(_queue("fuel_anomaly", vehicle_id=fleet.vehicles["car1"])) == 1
    r = client.post(url, headers=office, json={"litres": "25", "odometer_km": 12_550, "amount_paise": 250000})
    assert r.json()["anomaly"] is False                                        # 16 km/l is inside the band


def test_alerts_before_due_dates_are_sent_once(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    vid = fleet.vehicles["car4"]
    client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office,
               json={"puc_expires_on": (DAY0 + timedelta(days=5)).isoformat()})
    r = client.post("/api/v1/fleet/jobs/run", headers=office)
    assert r.status_code == 200 and r.json()["alerts_created"] == 1
    assert client.post("/api/v1/fleet/jobs/run", headers=office).json()["alerts_created"] == 0   # idempotent
    [item] = _queue("paper_due", vehicle_id=vid)
    assert item.severity == "warning" and "in 5 days" in item.title
    clock.advance(days=4)
    assert client.post("/api/v1/fleet/jobs/run", headers=office).json()["alerts_created"] == 1   # 1-day alert
    clock.advance(days=2)
    client.post("/api/v1/fleet/jobs/run", headers=office)
    assert any(i.severity == "critical" for i in _queue("paper_due", vehicle_id=vid))
    # Renewal closes every alert for the old date.
    client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"puc_expires_on": FAR.isoformat()})
    assert all(i.status == "resolved" for i in _queue("paper_due", vehicle_id=vid))


# =========================================================================================
# Breakdown
# =========================================================================================
def test_breakdown_reassign_respects_conflicts_and_hard_constraints(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    aisha = book(client, office, w.enrollments["aisha"], at(TOMORROW, 10), instructor_id=w.instructors["anita"],
                 vehicle_id=w.vehicles["car1"]).json()
    assert book(client, office, w.enrollments["vikram"], at(TOMORROW, 10), instructor_id=w.instructors["rahul"],
                vehicle_id=w.vehicles["car2"]).status_code == 201
    client.put(f"/api/v1/fleet/vehicles/{w.vehicles['car4']}/papers", headers=office,
               json={"puc_expires_on": DAY0.isoformat()})

    r = client.post(f"/api/v1/fleet/vehicles/{w.vehicles['car1']}/breakdown", headers=office,
                    json={"reason": "Clutch failure"})
    assert r.status_code == 200 and r.json()["profile"]["status"] == "broken_down"
    assert r.json()["blocked"]["code"] == "VEHICLE_UNAVAILABLE"
    # Flagged at once: new bookings on it are refused (service, then DB).
    r = book(client, office, w.enrollments["kiran"], at(TOMORROW, 15), vehicle_id=w.vehicles["car1"])
    assert r.status_code == 422 and code(r) == "VEHICLE_UNAVAILABLE"
    assert _raw_lesson_insert(w, clock, vehicle_key="car1", instructor_key="joseph", learner_key="neha",
                              hh=16) == "VEHICLE_UNAVAILABLE"

    _dispatch(clock)
    [item] = _queue("vehicle_breakdown", lesson_id=uuid.UUID(aisha["id"]))
    assert item.status == "open"
    affected = client.get(f"/api/v1/fleet/vehicles/{w.vehicles['car1']}/affected-lessons", headers=office).json()
    assert [a["lesson_id"] for a in affected] == [aisha["id"]]
    cands = {c["id"]: c for c in affected[0]["vehicles"]}
    assert cands[str(w.vehicles["car3"])]["ok"] is True                        # free, car, papers valid
    assert cands[str(w.vehicles["car2"])]["reason_code"] == "SLOT_CONFLICT_VEHICLE"
    assert cands[str(w.vehicles["car4"])]["reason_code"] == "VEHICLE_PUC_EXPIRED"
    assert str(w.vehicles["bike1"]) not in cands                              # wrong type: never suggested

    url = f"/api/v1/fleet/lessons/{aisha['id']}/reassign"
    r = client.post(url, headers=office, json={"vehicle_id": str(w.vehicles["car2"])})
    assert r.status_code == 409 and code(r) == "SLOT_CONFLICT_VEHICLE"
    r = client.post(url, headers=office, json={"vehicle_id": str(w.vehicles["car4"])})
    assert r.status_code == 422 and code(r) == "VEHICLE_PUC_EXPIRED"
    r = client.post(url, headers=office, json={"vehicle_id": str(w.vehicles["car3"]), "reason": "Car 1 broke down"})
    assert r.status_code == 200, r.text
    assert r.json()["vehicle_id"] == str(w.vehicles["car3"]) and "REASSIGNED" in r.json()["flags"]
    assert _queue("vehicle_breakdown")[0].status == "resolved"
    _dispatch(clock)
    assert _notifications(w.learners["aisha"], "lesson_reassigned") == 1


def test_reassign_loses_race_to_constraint(fleet, clock):
    """Two office members reassign two lessons onto the same free car at once: the vehicle exclusion
    constraint lets exactly one through."""
    w = fleet
    with SessionLocal() as s:
        ctx = _sys(s, w, clock)
        a = lessons.book_lesson(ctx, BookLessonIn(enrollment_id=w.enrollments["vikram"],
                                                  starts_at=ist_datetime(TOMORROW, time(10)),
                                                  vehicle_id=w.vehicles["car1"]))[0].id
        b = lessons.book_lesson(ctx, BookLessonIn(enrollment_id=w.enrollments["kiran"],
                                                  starts_at=ist_datetime(TOMORROW, time(10)),
                                                  vehicle_id=w.vehicles["car2"]))[0].id
        s.commit()
    barrier, results = threading.Barrier(2), []

    def go(lesson_id):
        with SessionLocal() as s:
            try:
                barrier.wait()
                service.reassign(_sys(s, w, FixedClock(clock.now())), lesson_id, vehicle_id=w.vehicles["car3"],
                                 instructor_id=None, reason="race")
                s.commit()
                results.append("OK")
            except DomainError as e:
                s.rollback()
                results.append(e.code)

    threads = [threading.Thread(target=go, args=(x,)) for x in (a, b)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["OK", "SLOT_CONFLICT_VEHICLE"], results


def test_interrupted_lesson_not_consumed(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    lesson = book(client, office, w.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=w.vehicles["car1"]).json()
    with SessionLocal() as s:
        before = s.get(Enrollment, w.enrollments["vikram"])
        assert (before.lessons_reserved, before.lessons_consumed) == (1, 0)
    clock.set(ist_datetime(TOMORROW, time(9, 20)))
    r = client.post(f"/api/v1/fleet/vehicles/{w.vehicles['car1']}/breakdown", headers=office,
                    json={"reason": "Flat tyre"})
    assert r.status_code == 200
    _dispatch(clock)
    with SessionLocal() as s:
        ls = s.get(Lesson, uuid.UUID(lesson["id"]))
        assert ls.status == "cancelled" and ls.consumed is False and ls.refunded is True
        assert "INTERRUPTED" in ls.flags
        enr = s.get(Enrollment, w.enrollments["vikram"])
        assert (enr.lessons_reserved, enr.lessons_consumed) == (0, 0)             # nothing consumed
        assert enr.lessons_left_to_take == 3                                      # the lesson is back
        intr = s.scalar(select(LessonInterruption).where(LessonInterruption.lesson_id == ls.id))
        assert (intr.minutes_driven, intr.minutes_credited) == (20, 25)
    assert _notifications(w.learners["vikram"], "lesson_interrupted") == 1
    # Money: an interrupted lesson pays the instructor nothing and is not an attended lesson.
    lessons_view = client.get(f"/api/v1/lessons/{lesson['id']}", headers=office).json()
    assert lessons_view["status"] == "cancelled" and lessons_view["consumed"] is False


# =========================================================================================
# Instructor unavailable
# =========================================================================================
def test_instructor_unavailable_preserves_woman_constraint_and_escalates(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    aisha = book(client, office, w.enrollments["aisha"], at(TOMORROW, 10), instructor_id=w.instructors["anita"]).json()
    kiran = book(client, office, w.enrollments["kiran"], at(TOMORROW, 10), instructor_id=w.instructors["deepa"]).json()
    r = client.post(f"/api/v1/fleet/instructors/{w.instructors['anita']}/absences", headers=office,
                    json={"starts_at": at(TOMORROW, 6), "ends_at": at(TOMORROW, 20), "reason": "Fever"})
    assert r.status_code == 201, r.text
    absence_id = r.json()["id"]
    # Blocked at once for new bookings (service and DB).
    r = book(client, office, w.enrollments["priya"], at(TOMORROW, 15), instructor_id=w.instructors["anita"])
    assert r.status_code == 422 and code(r) == "INSTRUCTOR_UNAVAILABLE"
    assert _raw_lesson_insert(w, clock, vehicle_key="car4", instructor_key="anita", learner_key="neha",
                              hh=16) == "INSTRUCTOR_UNAVAILABLE"

    _dispatch(clock)
    affected = client.get(f"/api/v1/fleet/absences/{absence_id}/affected-lessons", headers=office).json()
    assert [a["lesson_id"] for a in affected] == [aisha["id"]]
    cands = {c["label"]: c for c in affected[0]["instructors"]}
    assert cands["Rahul"]["reason_code"] == "WOMAN_INSTRUCTOR_REQUIRED"
    assert cands["Deepa"]["reason_code"] == "SLOT_CONFLICT_INSTRUCTOR"
    assert not any(c["ok"] for c in cands.values())
    [item] = _queue("instructor_unavailable")
    assert item.severity == "critical" and item.status == "open"              # escalated, not dropped
    r = client.post(f"/api/v1/fleet/lessons/{aisha['id']}/reassign", headers=office,
                    json={"instructor_id": str(w.instructors["rahul"])})
    assert r.status_code == 422 and code(r) == "WOMAN_INSTRUCTOR_REQUIRED"
    assert _queue("instructor_unavailable")[0].status == "open"
    # Deepa becomes free: now the reassignment goes through.
    client.post(f"/api/v1/lessons/{kiran['id']}/cancel", headers=office, json={"reason": "Rescheduling"})
    r = client.post(f"/api/v1/fleet/lessons/{aisha['id']}/reassign", headers=office,
                    json={"instructor_id": str(w.instructors["deepa"])})
    assert r.status_code == 200 and r.json()["instructor_id"] == str(w.instructors["deepa"])
    assert _queue("instructor_unavailable")[0].status == "resolved"
    # The woman-instructor rule stays a DB constraint too.
    with SessionLocal() as s, pytest.raises(IntegrityError):
        s.execute(text("UPDATE lessons SET instructor_id = :i, instructor_gender = 'male' WHERE id = :l"),
                  {"i": w.instructors["rahul"], "l": aisha["id"]})


# =========================================================================================
# Waitlist
# =========================================================================================
def _fill_nine(client, office, w):
    """At 09:00 tomorrow every car instructor on shift is taken (Joseph starts at 12:00)."""
    ids = {}
    for who, instr in (("aisha", "anita"), ("priya", "deepa"), ("vikram", "rahul")):
        r = book(client, office, w.enrollments[who], at(TOMORROW, 9), instructor_id=w.instructors[instr])
        assert r.status_code == 201, r.text
        ids[who] = r.json()
    return ids


def test_waitlist_only_for_full_slots_and_offer_goes_to_first_eligible(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    kiran = login(client, fleet.emails["kiran"])
    neha = login(client, fleet.emails["neha"])
    w = fleet
    body = {"enrollment_id": str(w.enrollments["kiran"]), "starts_at": at(TOMORROW, 9)}
    r = client.post("/api/v1/fleet/waitlist", headers=kiran, json=body)
    assert r.status_code == 409 and code(r) == "SLOT_AVAILABLE"
    booked = _fill_nine(client, office, w)
    r = client.post("/api/v1/fleet/waitlist", headers=kiran, json=body)
    assert r.status_code == 201 and r.json()["position"] == 1
    assert code(client.post("/api/v1/fleet/waitlist", headers=kiran, json=body)) == "ALREADY_WAITLISTED"
    r = client.post("/api/v1/fleet/waitlist", headers=neha,
                    json={"enrollment_id": str(w.enrollments["neha"]), "starts_at": at(TOMORROW, 9)})
    assert r.status_code == 201 and r.json()["position"] == 2
    # A learner cannot waitlist someone else's enrollment.
    r = client.post("/api/v1/fleet/waitlist", headers=kiran,
                    json={"enrollment_id": str(w.enrollments["neha"]), "starts_at": at(TOMORROW, 9)})
    assert r.status_code == 404

    client.post(f"/api/v1/lessons/{booked['vikram']['id']}/cancel", headers=office, json={"reason": "Exam"})
    _dispatch(clock)
    mine = client.get("/api/v1/fleet/waitlist", headers=kiran).json()
    assert mine[0]["status"] == "offered" and mine[0]["offer"]["instructor_id"] == str(w.instructors["rahul"])
    assert client.get("/api/v1/fleet/waitlist", headers=neha).json()[0]["status"] == "waiting"
    assert _notifications(w.learners["kiran"], "waitlist_offer") == 1
    # Neha cannot claim Kiran's offer.
    offer_id = mine[0]["offer"]["id"]
    assert client.post(f"/api/v1/fleet/waitlist/offers/{offer_id}/claim", headers=neha).status_code == 404
    # Kiran declines: the slot moves to Neha.
    assert client.post(f"/api/v1/fleet/waitlist/offers/{offer_id}/decline", headers=kiran).status_code == 200
    _dispatch(clock)
    nehas = client.get("/api/v1/fleet/waitlist", headers=neha).json()[0]
    assert nehas["status"] == "offered"
    r = client.post(f"/api/v1/fleet/waitlist/offers/{nehas['offer']['id']}/claim", headers=neha)
    assert r.status_code == 200, r.text
    lesson = client.get(f"/api/v1/lessons/{r.json()['lesson_id']}", headers=office).json()
    assert lesson["instructor"]["id"] == str(w.instructors["rahul"])


def test_offer_expires_and_passes_on(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    booked = _fill_nine(client, office, w)
    for who in ("kiran", "neha"):
        h = login(client, w.emails[who])
        assert client.post("/api/v1/fleet/waitlist", headers=h, json={
            "enrollment_id": str(w.enrollments[who]), "starts_at": at(TOMORROW, 9)}).status_code == 201
    client.post(f"/api/v1/lessons/{booked['vikram']['id']}/cancel", headers=office, json={"reason": "Exam"})
    _dispatch(clock)
    clock.advance(minutes=31)
    r = client.post("/api/v1/fleet/jobs/run", headers=office).json()
    assert r["offers_expired"] == 1 and r["offers_passed_on"] == 1
    kiran = login(client, w.emails["kiran"])
    k = client.get("/api/v1/fleet/waitlist", headers=kiran).json()[0]
    assert k["status"] == "waiting" and k["offer"] is None
    with SessionLocal() as s:
        offers = s.scalars(select(WaitlistOffer).order_by(WaitlistOffer.created_at)).all()
        assert [o.status for o in offers] == ["expired", "open"]
        assert offers[1].learner_id == w.learners["neha"]


def test_waitlist_autofill_parallel_claims_exactly_one_winner(client, fleet, clock):
    """Kiran double-clicks Claim twice while Neha books the freed instructor and car directly:
    exactly one lesson exists for that slot afterwards."""
    office = login(client, fleet.emails["office"])
    w = fleet
    booked = _fill_nine(client, office, w)
    kiran = login(client, w.emails["kiran"])
    assert client.post("/api/v1/fleet/waitlist", headers=kiran, json={
        "enrollment_id": str(w.enrollments["kiran"]), "starts_at": at(TOMORROW, 9)}).status_code == 201
    freed_vehicle = booked["vikram"]["vehicle"]["id"]
    client.post(f"/api/v1/lessons/{booked['vikram']['id']}/cancel", headers=office, json={"reason": "Exam"})
    _dispatch(clock)
    with SessionLocal() as s:
        offer = s.scalar(select(WaitlistOffer))
        offer_id = offer.id
        assert str(offer.vehicle_id) == freed_vehicle

    barrier, results = threading.Barrier(3), []

    def claim():
        with SessionLocal() as s:
            try:
                barrier.wait()
                service.claim_offer(_sys(s, w, FixedClock(clock.now())), offer_id)
                s.commit()
                results.append("OK")
            except DomainError as e:
                s.rollback()
                results.append(e.code)

    def direct():
        with SessionLocal() as s:
            try:
                barrier.wait()
                lessons.book_lesson(_sys(s, w, FixedClock(clock.now())), BookLessonIn(
                    enrollment_id=w.enrollments["neha"], starts_at=ist_datetime(TOMORROW, time(9)),
                    instructor_id=w.instructors["rahul"], vehicle_id=freed_vehicle))
                s.commit()
                results.append("OK")
            except DomainError as e:
                s.rollback()
                results.append(e.code)

    threads = [threading.Thread(target=f) for f in (claim, claim, direct)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count("OK") == 1, results
    with SessionLocal() as s:
        active = s.scalar(select(func.count()).select_from(Lesson).where(
            Lesson.instructor_id == w.instructors["rahul"], Lesson.status == "scheduled",
            Lesson.starts_at == ist_datetime(TOMORROW, time(9))))
        assert active == 1
        offer = s.get(WaitlistOffer, offer_id)
        kiran_lessons = s.scalar(select(func.count()).select_from(Lesson).where(
            Lesson.learner_id == w.learners["kiran"], Lesson.status == "scheduled"))
        assert kiran_lessons == (1 if offer.status == "claimed" else 0)
        assert kiran_lessons <= 1


# =========================================================================================
# Duplicate delivery: no double notification, no double booking
# =========================================================================================
def _redeliver_everything() -> None:
    """Simulate the worst redelivery: the processed-event ledger is lost and every event is re-queued."""
    with SessionLocal() as s:
        s.execute(text("DELETE FROM processed_events"))
        s.execute(text("UPDATE outbox_events SET status = 'pending', attempts = 0, next_attempt_at = occurred_at"))
        s.commit()


def test_duplicate_event_delivery_no_double_notification_or_booking(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    booked = _fill_nine(client, office, w)
    kiran = login(client, w.emails["kiran"])
    client.post("/api/v1/fleet/waitlist", headers=kiran,
                json={"enrollment_id": str(w.enrollments["kiran"]), "starts_at": at(TOMORROW, 9)})
    client.post(f"/api/v1/lessons/{booked['vikram']['id']}/cancel", headers=office, json={"reason": "Exam"})
    # A lesson in progress when its car breaks down, and an instructor absence, for the same replay.
    clock.set(ist_datetime(DAY0, time(6)))
    running = book(client, office, w.enrollments["neha"], at(DAY0, 12), vehicle_id=w.vehicles["car4"]).json()
    clock.set(ist_datetime(DAY0, time(12, 10)))
    client.post(f"/api/v1/fleet/vehicles/{w.vehicles['car4']}/breakdown", headers=office, json={"reason": "Engine"})
    client.post(f"/api/v1/fleet/instructors/{w.instructors['deepa']}/absences", headers=office,
                json={"starts_at": at(TOMORROW, 6), "ends_at": at(TOMORROW, 20), "reason": "Leave"})
    _dispatch(clock)

    def snapshot():
        with SessionLocal() as s:
            return dict(
                offers=s.scalar(select(func.count()).select_from(WaitlistOffer)),
                notes=s.scalar(select(func.count()).select_from(LearnerNotification)),
                lessons=s.scalar(select(func.count()).select_from(Lesson)),
                queue=s.scalar(select(func.count()).select_from(OfficeQueueItem)),
                interruptions=s.scalar(select(func.count()).select_from(LessonInterruption)),
                outbox=s.scalar(select(func.count()).select_from(OutboxEvent)))

    first = snapshot()
    assert first["offers"] == 1 and first["interruptions"] == 1 and first["queue"] >= 1
    assert _notifications(w.learners["kiran"], "waitlist_offer") == 1
    assert _notifications(w.learners["neha"], "lesson_interrupted") == 1

    _redeliver_everything()
    _dispatch(clock)
    assert snapshot() == first
    # And calling a handler by hand with the same envelope is a no-op as well.
    with SessionLocal() as s:
        row = s.scalar(select(OutboxEvent).where(OutboxEvent.event_type == "lessons.LessonCancelled",
                                                 OutboxEvent.aggregate_id == uuid.UUID(
                                                     booked["vikram"]["id"])))
        env = EventEnvelope(row.id, row.event_type, row.aggregate_id, row.branch_id, row.occurred_at, row.payload)
        ctx = _sys(s, w, clock)
        for _ in range(2):
            handlers.on_lesson_cancelled_autofill(ctx, env)
        s.commit()
    assert snapshot() == first
    # The claim books once; claiming again is refused.
    offer_id = client.get("/api/v1/fleet/waitlist", headers=kiran).json()[0]["offer"]["id"]
    assert client.post(f"/api/v1/fleet/waitlist/offers/{offer_id}/claim", headers=kiran).status_code == 200
    r = client.post(f"/api/v1/fleet/waitlist/offers/{offer_id}/claim", headers=kiran)
    assert r.status_code == 409 and code(r) == "OFFER_NOT_OPEN"
    with SessionLocal() as s:
        assert s.get(Lesson, uuid.UUID(running["id"])).status == "cancelled"


# =========================================================================================
# Fines
# =========================================================================================
def test_fine_with_no_active_lesson_flagged_not_attributed(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    clock.set(ist_datetime(DAY0, time(6)))
    lesson = book(client, office, w.enrollments["vikram"], at(DAY0, 10), vehicle_id=w.vehicles["car1"],
                  pickup=True, pickup_address="MG Road").json()
    clock.set(ist_datetime(DAY0, time(18)))
    fine = {"vehicle_id": str(w.vehicles["car1"]), "amount_paise": 50000, "offence": "Signal jump"}

    r = client.post("/api/v1/fleet/fines", headers=office, json={**fine, "challan_number": "KL-001",
                                                                 "occurred_at": at(DAY0, 14)})
    assert r.status_code == 201 and r.json()["status"] == "unattributed"
    assert r.json()["lesson_id"] is None and r.json()["instructor_name"] is None
    [item] = _queue("fine_unattributed")
    assert item.severity == "critical" and item.status == "open"

    # 09:40 is inside the pickup travel buffer of the 10:00 lesson: the vehicle was with that lesson.
    r = client.post("/api/v1/fleet/fines", headers=office, json={**fine, "challan_number": "KL-002",
                                                                 "occurred_at": at(DAY0, 9, 40)})
    assert r.json()["status"] == "attributed" and r.json()["lesson_id"] == lesson["id"]
    assert r.json()["instructor_name"] == lesson["instructor"]["name"] and r.json()["learner_name"] == "Vikram"
    assert code(client.post("/api/v1/fleet/fines", headers=office, json={
        **fine, "challan_number": "KL-002", "occurred_at": at(DAY0, 9, 40)})) == "FINE_ALREADY_RECORDED"
    assert len(_queue("fine_unattributed")) == 1

    # The database refuses a guessed attribution.
    with SessionLocal() as s:
        f = s.scalar(select(Fine).where(Fine.challan_number == "KL-001"))
        f.status, f.lesson_id, f.instructor_id = "attributed", lesson["id"], lesson["instructor"]["id"]
        with pytest.raises(IntegrityError) as exc:
            s.flush()
        assert translate_integrity_error(exc.value).code == "FINE_ATTRIBUTION_INVALID"


def test_fine_during_interrupted_lesson_is_attributed_to_driven_part(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    w = fleet
    clock.set(ist_datetime(DAY0, time(6)))
    lesson = book(client, office, w.enrollments["kiran"], at(DAY0, 10), vehicle_id=w.vehicles["car2"]).json()
    clock.set(ist_datetime(DAY0, time(10, 15)))
    client.post(f"/api/v1/fleet/vehicles/{w.vehicles['car2']}/breakdown", headers=office, json={"reason": "Battery"})
    _dispatch(clock)
    clock.set(ist_datetime(DAY0, time(12)))
    base = {"vehicle_id": str(w.vehicles["car2"]), "amount_paise": 50000, "offence": "Speeding"}
    r = client.post("/api/v1/fleet/fines", headers=office, json={**base, "challan_number": "KL-100",
                                                                 "occurred_at": at(DAY0, 10, 5)})
    assert r.json()["status"] == "attributed" and r.json()["lesson_id"] == lesson["id"]
    r = client.post("/api/v1/fleet/fines", headers=office, json={**base, "challan_number": "KL-101",
                                                                 "occurred_at": at(DAY0, 10, 30)})
    assert r.json()["status"] == "unattributed"                               # after the breakdown: not guessed


# =========================================================================================
# Access
# =========================================================================================
def test_fleet_permissions(client, fleet):
    learner = login(client, fleet.emails["kiran"])
    instructor = login(client, fleet.emails["rahul"])
    assert client.get("/api/v1/fleet/queue", headers=learner).status_code == 403
    assert client.get("/api/v1/fleet/vehicles", headers=learner).status_code == 403
    assert client.get("/api/v1/fleet/vehicles", headers=instructor).status_code == 200
    assert client.post(f"/api/v1/fleet/vehicles/{fleet.vehicles['car1']}/breakdown", headers=instructor,
                       json={"reason": "x" * 5}).status_code == 403
    assert client.post(f"/api/v1/fleet/vehicles/{fleet.vehicles['car1']}/fuel", headers=instructor,
                       json={"litres": "10", "odometer_km": 100, "amount_paise": 1000}).status_code == 201
    office = login(client, fleet.emails["office"])
    r = client.put(f"/api/v1/fleet/vehicles/{fleet.vehicles['car1']}/papers", headers=office,
                   json={"insurance_expires_on": FAR.isoformat()})
    assert r.status_code == 403                                               # insurance stays owner-only


def test_vehicle_without_fleet_record_is_reported(client, world):
    office = login(client, world.emails["office"])
    cards = client.get("/api/v1/fleet/vehicles", headers=office).json()
    assert all(c["badges"]["fitness"] == "missing" for c in cards)
    assert all(c["schedulable"] for c in cards)
    # A vehicle with no fleet record yet is governed by the scheduling rules alone (insurance).
    assert book(client, office, world.enrollments["vikram"], at(TOMORROW, 9)).status_code == 201


def test_fines_list_and_create_for_office_and_owner(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    owner = login(client, fleet.emails["owner"])
    w = fleet
    clock.set(ist_datetime(DAY0, time(6)))
    book(client, office, w.enrollments["vikram"], at(DAY0, 10), vehicle_id=w.vehicles["car1"]).json()
    clock.set(ist_datetime(DAY0, time(18)))

    r_empty = client.get("/api/v1/fleet/fines", headers=office)
    assert r_empty.status_code == 200 and r_empty.json() == []

    r_create = client.post("/api/v1/fleet/fines", headers=office, json={
        "vehicle_id": str(w.vehicles["car1"]), "amount_paise": 50000,
        "offence": "No parking", "challan_number": "KL-FINE-200", "occurred_at": at(DAY0, 14),
    })
    assert r_create.status_code == 201 and r_create.json()["status"] == "unattributed"
    assert len(_queue("fine_unattributed")) == 1

    r_list_office = client.get("/api/v1/fleet/fines", headers=office)
    r_list_owner = client.get("/api/v1/fleet/fines", headers=owner)
    assert r_list_office.status_code == 200 and len(r_list_office.json()) == 1
    assert r_list_owner.status_code == 200 and r_list_owner.json()[0]["challan_number"] == "KL-FINE-200"

    r_card = client.get(f"/api/v1/fleet/vehicles/{w.vehicles['car1']}", headers=office)
    assert r_card.status_code == 200 and r_card.json()["open_items"] >= 1


def test_service_due_soon_on_off_on_cycle_reopens_queue_item(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    vid = fleet.vehicles["car1"]
    due_soon = (DAY0 + timedelta(days=5)).isoformat()
    far = (DAY0 + timedelta(days=90)).isoformat()

    r1 = client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"service_due_on": due_soon})
    assert r1.status_code == 200
    items_on = _queue("service_due", vehicle_id=vid)
    assert len(items_on) == 1 and items_on[0].status == "open"

    r2 = client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"service_due_on": far})
    assert r2.status_code == 200
    items_off = _queue("service_due", vehicle_id=vid)
    assert len(items_off) == 1 and items_off[0].status == "resolved"

    r3 = client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"service_due_on": due_soon})
    assert r3.status_code == 200
    items_reopened = _queue("service_due", vehicle_id=vid)
    assert len(items_reopened) == 1 and items_reopened[0].status == "open"
    assert items_reopened[0].resolution is None and items_reopened[0].resolved_at is None


def test_resolve_queue_item_while_condition_true_reopens_on_jobs_run(client, fleet, clock):
    office = login(client, fleet.emails["office"])
    vid = fleet.vehicles["car1"]
    due_soon = (DAY0 + timedelta(days=5)).isoformat()

    client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"service_due_on": due_soon})
    [item] = _queue("service_due", vehicle_id=vid)
    assert item.status == "open"

    r_res = client.post(f"/api/v1/fleet/queue/{item.id}/resolve", headers=office,
                        json={"resolution": "Acknowledged by office"})
    assert r_res.status_code == 200 and r_res.json()["status"] == "resolved"

    r_job1 = client.post("/api/v1/fleet/jobs/run", headers=office)
    assert r_job1.status_code == 200 and r_job1.json()["alerts_created"] == 1
    items = _queue("service_due", vehicle_id=vid)
    assert len(items) == 1 and items[0].status == "open"

    r_job2 = client.post("/api/v1/fleet/jobs/run", headers=office)
    assert r_job2.status_code == 200 and r_job2.json()["alerts_created"] == 0
    assert len(_queue("service_due", vehicle_id=vid)) == 1


def test_expired_fitness_blocks_vehicle_and_creates_queue_item_immediately(client, fleet):
    office = login(client, fleet.emails["office"])
    vid = fleet.vehicles["car1"]
    yesterday = (DAY0 - timedelta(days=1)).isoformat()

    r = client.put(f"/api/v1/fleet/vehicles/{vid}/papers", headers=office, json={"fitness_expires_on": yesterday})
    assert r.status_code == 200
    assert r.json()["schedulable"] is False
    assert r.json()["blocked"]["code"] == "VEHICLE_FITNESS_EXPIRED"

    items = _queue("paper_due", vehicle_id=vid)
    assert any(i.status == "open" and i.severity == "critical" for i in items)
