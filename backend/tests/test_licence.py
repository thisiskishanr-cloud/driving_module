"""Licence module: LL window, test-day vehicle reservation, results and verification, the
on-road LL policy, and the idempotent expiry-alert job."""
from __future__ import annotations

import uuid
from datetime import date, time, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.context import Context
from app.core.db import SessionLocal, engine
from app.core.events import dispatch_pending
from app.core.models import OutboxEvent
from app.core.timeutil import ist_datetime
from app.modules.courses import service as courses
from app.modules.courses.schemas import EnrollmentCreate
from app.modules.learners import service as learners
from app.modules.learners.models import LearnerNotification
from app.modules.learners.schemas import LearnerCreate
from app.modules.lessons.models import Lesson
from app.modules.licence import jobs, rules
from app.modules.licence import service as licence
from app.modules.licence.models import LicenceAlert, LicenceCase
from app.modules.licence.schemas import CaseCreate, IssueLLIn
from app.modules.licence.settings import settings as licence_settings
from tests.conftest import DAY0, LL_ISSUED_ON, PASSWORD, TOMORROW, at, book, code, login

EARLIEST = LL_ISSUED_ON + timedelta(days=30)          # 2027-02-19
EXPIRY = date(2027, 7, 20)                            # 2027-01-20 + 6 months


def _new_learner(world, clock, key: str, *, issued_on: date | None, applied: bool = True) -> dict:
    """A car learner with their own login; optionally an LL case, issued on `issued_on`."""
    with SessionLocal() as s:
        ctx = Context.system(s, world.branch_id, clock)
        email = f"{key}@main.firstgear.in"
        learner = learners.create_learner(ctx, LearnerCreate(
            full_name=key.title(), phone="+91 98000 11111", gender="male", login={"email": email,
                                                                                   "password": PASSWORD}))
        enrollment = courses.enroll(ctx, EnrollmentCreate(learner_id=learner.id, course_id=world.courses["car"]))
        case_id = None
        if applied:
            case = licence.create_case(ctx, CaseCreate(enrollment_id=enrollment.id,
                                                       applied_on=(issued_on or DAY0) - timedelta(days=3)))
            case_id = case.id
            if issued_on:
                licence.issue_ll(ctx, case.id, IssueLLIn(ll_number="KL07/2027/9999", ll_issue_date=issued_on))
        s.commit()
        return {"learner": learner.id, "enrollment": enrollment.id, "case": case_id, "email": email}


def _practise(client, world, clock, key: str, day: date, hh: int, vehicle: str = "car1",
              instructor: str = "anita") -> dict:
    """Book and complete one on-road lesson, so the learner has a practised vehicle. Restores the clock."""
    h = login(client, world.emails["office"])
    saved = clock.now()
    r = book(client, h, world.enrollments[key], at(day, hh), vehicle_id=world.vehicles[vehicle],
             instructor_id=world.instructors[instructor])
    assert r.status_code == 201, r.text
    clock.set(ist_datetime(day, time(hh, 50)))
    done = client.post(f"/api/v1/lessons/{r.json()['id']}/complete", headers=h, json={})
    assert done.status_code == 200, done.text
    clock.set(saved)
    return r.json()


def _book_test(client, h, case_id, starts: str, **kw):
    return client.post(f"/api/v1/licence/cases/{case_id}/book-test", headers=h, json={"starts_at": starts, **kw})


# ---- dates: computed, never typed --------------------------------------------------------
def test_ll_dates_are_computed_by_the_database_and_match_python(client, world):
    h = login(client, world.emails["office"])
    case = client.get(f"/api/v1/licence/cases/{world.licence_cases['vikram']}", headers=h).json()
    assert case["ll_issue_date"] == LL_ISSUED_ON.isoformat()
    assert case["earliest_test_date"] == EARLIEST.isoformat()
    assert case["ll_expiry_date"] == EXPIRY.isoformat()
    assert case["column"] == "waiting_30_days" and case["test_window_open"] is True

    # Month-end clamping is the same in PostgreSQL and in the Python mirror.
    with engine.connect() as conn:
        for issue in (date(2027, 8, 31), date(2027, 3, 31), date(2028, 2, 29), date(2027, 1, 15)):
            db_exp = conn.execute(text("SELECT (CAST(:d AS date) + interval '6 months')::date"), {"d": issue}).scalar()
            assert rules.ll_dates(issue) == (issue + timedelta(days=30), db_exp)

    # The API refuses typed dates, and the DB refuses to store them.
    r = client.post(f"/api/v1/licence/cases/{world.licence_cases['vikram']}/issue-ll", headers=h,
                    json={"ll_number": "X1234", "ll_issue_date": "2027-02-01", "ll_expiry_date": "2030-01-01"})
    assert r.status_code == 422
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(text("UPDATE licence_cases SET ll_expiry_date = '2030-01-01' WHERE id = :id"),
                         {"id": world.licence_cases["vikram"]})


# ---- the test window ---------------------------------------------------------------------
def test_test_date_before_issue_plus_30_days_is_blocked(client, world, clock):
    fresh = _new_learner(world, clock, "ravi", issued_on=DAY0 - timedelta(days=5))    # earliest = DAY0 + 25
    h = login(client, world.emails["office"])
    r = _book_test(client, h, fresh["case"], at(DAY0 + timedelta(days=24), 10))
    assert r.status_code == 422 and code(r) == "TEST_DATE_TOO_EARLY"
    details = r.json()["error"]["details"]
    assert details["earliest_test_date"] == (DAY0 + timedelta(days=25)).isoformat()
    assert details["test_date"] == (DAY0 + timedelta(days=24)).isoformat()
    # Nothing was reserved.
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Lesson).where(Lesson.lesson_type == "driving_test")) == 0

    # The database enforces the window too: a raw attempt row dated too early is refused.
    with pytest.raises(IntegrityError) as exc:
        with engine.begin() as conn:
            lesson_id = uuid.uuid4()
            conn.execute(text(
                "INSERT INTO licence_test_attempts (id, branch_id, case_id, attempt_no, lesson_id, vehicle_id, "
                "test_date, starts_at, result) VALUES (:id, :b, :c, 1, :l, :v, :d, now(), 'pending')"),
                {"id": uuid.uuid4(), "b": world.branch_id, "c": fresh["case"], "l": lesson_id,
                 "v": world.vehicles["car1"], "d": DAY0 + timedelta(days=24)})
    assert exc.value.orig.diag.constraint_name == "ck_licence_test_attempts_within_ll_window"


def test_test_date_after_ll_expiry_is_blocked(client, world, clock):
    _practise(client, world, clock, "vikram", TOMORROW, 9)
    h = login(client, world.emails["office"])
    r = _book_test(client, h, world.licence_cases["vikram"], at(EXPIRY + timedelta(days=1), 10))
    assert r.status_code == 422 and code(r) == "TEST_DATE_AFTER_EXPIRY"
    assert r.json()["error"]["details"]["ll_expiry_date"] == EXPIRY.isoformat()
    # The expiry day itself is still inside the closed window [issue + 30d, expiry].
    ok = _book_test(client, h, world.licence_cases["vikram"], at(EXPIRY, 10))
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "test_booked" and ok.json()["column"] == "test_booked"


def test_test_needs_an_issued_ll_and_a_practised_vehicle(client, world, clock):
    h = login(client, world.emails["office"])
    applied = _new_learner(world, clock, "meera", issued_on=None)
    r = _book_test(client, h, applied["case"], at(DAY0 + timedelta(days=3), 10))
    assert r.status_code == 422 and code(r) == "LL_NOT_ISSUED"
    r = _book_test(client, h, world.licence_cases["vikram"], at(DAY0 + timedelta(days=3), 10))
    assert r.status_code == 422 and code(r) == "NO_PRACTISED_VEHICLE"


# ---- test day blocks the practised vehicle -------------------------------------------------
def test_test_day_vehicle_cannot_be_booked_for_a_lesson_at_the_same_time(client, world, clock):
    _practise(client, world, clock, "vikram", TOMORROW, 9, vehicle="car3")
    h = login(client, world.emails["office"])
    test_day = DAY0 + timedelta(days=3)
    r = _book_test(client, h, world.licence_cases["vikram"], at(test_day, 10))
    assert r.status_code == 200, r.text
    attempt = r.json()["attempts"][0]
    assert attempt["vehicle_id"] == str(world.vehicles["car3"])        # the practised car, not any car

    # The test slot is a driving_test lesson blocking car3 from 10:00 to 12:00.
    slot = client.get(f"/api/v1/lessons/{attempt['lesson_id']}", headers=h).json()
    assert slot["lesson_type"] == "driving_test" and slot["duration_minutes"] == licence_settings.test_slot_minutes

    clash = book(client, h, world.enrollments["kiran"], at(test_day, 11), vehicle_id=world.vehicles["car3"])
    assert clash.status_code == 409 and code(clash) == "SLOT_CONFLICT_VEHICLE"
    assert clash.json()["error"]["details"]["conflicting_lesson_id"] == attempt["lesson_id"]
    # Auto-assignment simply picks another car.
    other = book(client, h, world.enrollments["kiran"], at(test_day, 11))
    assert other.status_code == 201 and other.json()["vehicle"]["id"] != str(world.vehicles["car3"])

    # The exclusion constraint holds even without the application.
    with SessionLocal() as s:
        twin = s.get(Lesson, uuid.UUID(other.json()["id"]))
        twin.vehicle_id = world.vehicles["car3"]
        with pytest.raises(IntegrityError) as exc:
            s.flush()
        assert "ex_lessons_vehicle_overlap" in str(exc.value)

    # The test slot belongs to the licence workflow: the ordinary cancel/complete calls refuse it.
    r = client.post(f"/api/v1/lessons/{attempt['lesson_id']}/cancel", headers=h, json={})
    assert r.status_code == 422 and code(r) == "TEST_SLOT_MANAGED_BY_LICENCE"

    # Cancelling the test through the case frees the car.
    r = client.post(f"/api/v1/licence/attempts/{attempt['id']}/cancel", headers=h, json={"reason": "RTO rescheduled"})
    assert r.status_code == 200 and r.json()["status"] == "ll_issued"
    again = book(client, h, world.enrollments["aisha"], at(test_day, 10), vehicle_id=world.vehicles["car3"])
    assert again.status_code == 201, again.text


# ---- results ------------------------------------------------------------------------------
def test_fail_creates_suggestion_and_retest_flow_pass_counts_only_after_verification(client, world, clock):
    _practise(client, world, clock, "vikram", TOMORROW, 9)
    office = login(client, world.emails["office"])
    owner = login(client, world.emails["owner"])
    learner = login(client, world.emails["vikram"])
    case_id = world.licence_cases["vikram"]
    d1 = DAY0 + timedelta(days=3)
    attempt = _book_test(client, office, case_id, at(d1, 10)).json()["attempts"][0]

    early = client.post(f"/api/v1/licence/attempts/{attempt['id']}/result", headers=office,
                        json={"result": "fail", "document_reference": "RTO/DT/1"})
    assert early.status_code == 422 and code(early) == "TEST_NOT_TAKEN_YET"

    clock.set(ist_datetime(d1, time(13)))
    # A result without its document reference is refused.
    r = client.post(f"/api/v1/licence/attempts/{attempt['id']}/result", headers=office, json={"result": "fail"})
    assert r.status_code == 422
    # Learners cannot record results.
    r = client.post(f"/api/v1/licence/attempts/{attempt['id']}/result", headers=learner,
                    json={"result": "pass", "document_reference": "MY-WORD"})
    assert r.status_code == 403 and code(r) == "PERMISSION_DENIED"

    failed = client.post(f"/api/v1/licence/attempts/{attempt['id']}/result", headers=office,
                         json={"result": "fail", "document_reference": "RTO-EKM/DT/2027/1001",
                               "notes": "Stalled on the incline"}).json()
    assert failed["status"] == "failed" and failed["column"] == "failed"
    assert failed["retest_not_before"] == (d1 + timedelta(days=7)).isoformat()
    [suggestion] = failed["suggestions"]
    assert suggestion["suggested_lessons"] >= 2 and suggestion["focus_skills"]
    slot = client.get(f"/api/v1/lessons/{attempt['lesson_id']}", headers=office).json()
    assert slot["status"] == "completed"

    # Retest flow: not before the 7-day gap, then a new attempt on the same case.
    r = _book_test(client, office, case_id, at(d1 + timedelta(days=6), 10))
    assert r.status_code == 422 and code(r) == "RETEST_TOO_EARLY"
    d2 = d1 + timedelta(days=7)
    retest = _book_test(client, office, case_id, at(d2, 10)).json()
    assert retest["status"] == "test_booked" and [a["attempt_no"] for a in retest["attempts"]] == [1, 2]
    a2 = retest["attempts"][1]

    clock.set(ist_datetime(d2, time(13)))
    # The learner's own report is stored, shown, and changes nothing.
    r = client.post(f"/api/v1/licence/cases/{case_id}/self-report", headers=learner, json={"result": "pass"})
    assert r.status_code == 200
    assert r.json()["status"] == "test_booked" and r.json()["attempts"][1]["learner_reported_result"] == "pass"
    assert r.json()["attempts"][1]["counts_as_pass"] is False

    passed = client.post(f"/api/v1/licence/attempts/{a2['id']}/result", headers=office,
                         json={"result": "pass", "document_reference": "RTO-EKM/DT/2027/1188"}).json()
    assert passed["status"] == "awaiting_verification" and passed["column"] == "test_booked"
    assert passed["attempts"][1]["counts_as_pass"] is False

    # Four eyes: the recorder cannot verify their own entry.
    r = client.post(f"/api/v1/licence/attempts/{a2['id']}/verify", headers=office, json={"dl_number": "KL0720270001"})
    assert r.status_code == 422 and code(r) == "FOUR_EYES_REQUIRED"
    r = client.post(f"/api/v1/licence/attempts/{a2['id']}/verify", headers=learner, json={"dl_number": "KL0720270001"})
    assert r.status_code == 403
    done = client.post(f"/api/v1/licence/attempts/{a2['id']}/verify", headers=owner,
                       json={"dl_number": "KL0720270001"}).json()
    assert done["status"] == "passed" and done["dl_number"] == "KL0720270001"
    assert done["attempts"][1]["counts_as_pass"] is True and done["expiry_badge"] is None

    dispatch_pending(SessionLocal, clock)
    inbox = client.get("/api/v1/learners/me/notifications", headers=learner).json()
    kinds = [n["kind"] for n in inbox]
    assert "test_passed" in kinds and kinds.count("test_result") == 2

    # The DB refuses a self-verified pass even without the service.
    with pytest.raises(IntegrityError) as exc:
        with engine.begin() as conn:
            conn.execute(text("UPDATE licence_test_attempts SET verified_by = recorded_by WHERE id = :id"),
                         {"id": a2["id"]})
    assert "ck_licence_test_attempts_four_eyes" in str(exc.value)


# ---- on-road lessons need a valid learner's licence ----------------------------------------
def test_on_road_lesson_without_valid_ll_is_blocked_theory_is_exempt(client, world, clock):
    h = login(client, world.emails["office"])
    none = _new_learner(world, clock, "sanju", issued_on=None, applied=False)
    r = book(client, h, none["enrollment"], at(TOMORROW, 9))
    assert r.status_code == 422 and code(r) == "LEARNER_LICENCE_REQUIRED"
    assert r.json()["error"]["details"]["policy"] == "require_ll_for_on_road"

    # Theory and simulator lessons are exempt and use no vehicle.
    theory = book(client, h, none["enrollment"], at(TOMORROW, 9), lesson_type="theory")
    assert theory.status_code == 201, theory.text
    assert theory.json()["vehicle"] is None and theory.json()["lesson_type"] == "theory"
    sim = book(client, h, none["enrollment"], at(TOMORROW, 11), lesson_type="simulator")
    assert sim.status_code == 201
    bad = book(client, h, none["enrollment"], at(TOMORROW, 15), lesson_type="theory", pickup=True,
               pickup_address="Somewhere")
    assert bad.status_code == 422

    # Applied but not yet issued: still blocked.
    applied = _new_learner(world, clock, "anu", issued_on=None)
    r = book(client, h, applied["enrollment"], at(TOMORROW, 9))
    assert r.status_code == 422 and code(r) == "LEARNER_LICENCE_REQUIRED"

    # Valid today, expired on the lesson date: blocked with the expiry in the details.
    clock.set(ist_datetime(EXPIRY - timedelta(days=1), time(8)))
    r = book(client, h, world.enrollments["vikram"], at(EXPIRY + timedelta(days=1), 9))
    assert r.status_code == 422 and code(r) == "LEARNER_LICENCE_EXPIRED"
    assert r.json()["error"]["details"]["ll_expiry_date"] == EXPIRY.isoformat()
    assert book(client, h, world.enrollments["vikram"], at(EXPIRY, 9)).status_code == 201


def test_ll_policy_flag_can_be_switched_off(client, world, clock, monkeypatch):
    h = login(client, world.emails["office"])
    none = _new_learner(world, clock, "sanju", issued_on=None, applied=False)
    monkeypatch.setattr(licence_settings, "require_ll_for_on_road", False)
    assert book(client, h, none["enrollment"], at(TOMORROW, 9)).status_code == 201


# ---- expiry alerts -------------------------------------------------------------------------
def _alert_events() -> int:
    with SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(OutboxEvent)
                        .where(OutboxEvent.event_type == "licence.ExpiryAlertDue"))


def test_expiry_alert_job_is_idempotent(client, world, clock):
    h = login(client, world.emails["office"])
    run = lambda: client.post("/api/v1/licence/jobs/expiry-alerts", headers=h).json()  # noqa: E731
    learners_n = len(world.licence_cases)

    assert run()["alerts_sent"] == 0                                    # DAY0: 141 days left, nothing due
    clock.set(ist_datetime(EXPIRY - timedelta(days=25), time(7)))
    first = run()
    assert first["alerts_sent"] == learners_n
    assert {a["threshold_days"] for a in first["sent"]} == {30} and first["sent"][0]["days_left"] == 25
    again = run()
    assert again["alerts_sent"] == 0 and again["already_sent"] == learners_n
    jobs.run_once(clock)                                                # the CLI entry point, same day
    assert _alert_events() == learners_n

    # Delivering twice still notifies each learner once.
    dispatch_pending(SessionLocal, clock)
    dispatch_pending(SessionLocal, clock)
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(LearnerNotification)
                        .where(LearnerNotification.kind == "ll_expiry_alert")) == learners_n

    # Next thresholds fire once each; a missed run only sends the tightest reached threshold.
    clock.set(ist_datetime(EXPIRY - timedelta(days=1), time(7)))
    tight = run()
    assert tight["alerts_sent"] == learners_n and {a["threshold_days"] for a in tight["sent"]} == {1}
    assert run()["alerts_sent"] == 0
    with SessionLocal() as s:
        rows = s.execute(select(LicenceAlert.threshold_days, func.count()).group_by(LicenceAlert.threshold_days)).all()
    assert dict(rows) == {30: learners_n, 1: learners_n}

    # After expiry nothing more is sent; the ledger's unique key also refuses a duplicate row.
    clock.set(ist_datetime(EXPIRY + timedelta(days=1), time(7)))
    assert run()["alerts_sent"] == 0
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO licence_expiry_alerts (id, branch_id, case_id, threshold_days, ll_expiry_date, "
                "days_left, sent_on) VALUES (:id, :b, :c, 30, :e, 25, :e)"),
                {"id": uuid.uuid4(), "b": world.branch_id, "c": world.licence_cases["vikram"], "e": EXPIRY})


def test_passed_cases_get_no_alerts_and_learners_see_only_their_case(client, world, clock):
    with SessionLocal() as s:
        case = s.get(LicenceCase, world.licence_cases["aisha"])
        case.status, case.dl_number, case.passed_on = "passed", "KL0720270002", DAY0
        s.commit()
    clock.set(ist_datetime(EXPIRY - timedelta(days=3), time(7)))
    office = login(client, world.emails["office"])
    sent = client.post("/api/v1/licence/jobs/expiry-alerts", headers=office).json()["sent"]
    assert str(world.learners["aisha"]) not in {a["learner_id"] for a in sent}

    me = login(client, world.emails["aisha"])
    mine = client.get("/api/v1/licence/me", headers=me).json()
    assert [c["id"] for c in mine] == [str(world.licence_cases["aisha"])]
    assert client.get(f"/api/v1/licence/cases/{world.licence_cases['vikram']}", headers=me).status_code == 404
    assert client.get("/api/v1/licence/board", headers=me).status_code == 403
    assert client.post("/api/v1/licence/jobs/expiry-alerts", headers=me).status_code == 403
    instr = login(client, world.emails["anita"])
    assert client.get("/api/v1/licence/board", headers=instr).status_code == 403

    board = client.get("/api/v1/licence/board", headers=office).json()
    assert len(board) == len(world.licence_cases)
    vikram = next(c for c in board if c["learner_id"] == str(world.learners["vikram"]))
    assert vikram["expiry_badge"] == {"ll_expiry_date": EXPIRY.isoformat(), "days_left": 3, "level": "critical"}
    assert vikram["readiness"]["formula_version"] == "readiness-v1"
