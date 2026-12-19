"""Licence pipeline: LL case -> waiting 30 days -> test booked -> passed / failed (-> retest).

Rules (each also enforced in the database where it can be, see models.py):
  * earliest test date = LL issue + 30 days; LL expiry = issue + 6 months. Computed, never typed.
  * a test may only be booked inside [earliest test date, LL expiry] (and >= 7 days after a fail).
  * booking a test reserves the learner's practised vehicle as a `driving_test` slot through the
    scheduling service, so the vehicle (and the accompanying instructor) cannot be double-booked.
  * the office records pass/fail with the RTO document reference; a fail creates an extra-lesson
    suggestion and opens the retest flow; a pass counts only after a second staff member verifies it.
    A learner's own report is stored for the office to see, and never changes the case.
  * on-road lessons need an LL valid on the lesson date (policy flag, default on): `learner_licence_guard`
    is registered with the scheduling engine as a booking guard.
  * expiry alerts at 30/7/1 days before expiry, idempotent through `licence_expiry_alerts`.
Lock order: case -> attempt, then the scheduling service's own learner -> enrollment -> lesson.
"""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.errors import Conflict, DomainError, NotFound, RuleViolation, translate_integrity_error
from app.core.models import Branch
from app.core.principal import Role
from app.core.timeutil import ist_date
from app.modules.courses import service as courses
from app.modules.learners import service as learners
from app.modules.lessons import policies
from app.modules.lessons import service as lessons
from app.modules.licence import rules
from app.modules.licence.events import (
    LicenceExpiryAlertDue,
    LicencePassVerified,
    LicenceTestBooked,
    LicenceTestResultRecorded,
)
from app.modules.licence.models import ExtraLessonSuggestion, LicenceAlert, LicenceCase, TestAttempt
from app.modules.licence.schemas import BookTestIn, CaseCreate, IssueLLIn, RecordResultIn
from app.modules.licence.settings import settings
from app.modules.progress import service as progress

ALERTABLE_STATUSES = ("ll_issued", "test_booked", "failed")


def today(ctx: Context) -> date:
    return ist_date(ctx.now)


# =========================================================================================
# Booking guard: on-road lessons need a valid learner's licence
# =========================================================================================
def learner_licence_guard(ctx: Context, req: policies.BookingRequest) -> None:
    """Registered with lessons.policies from module.py. Runs inside book_lesson's transaction."""
    if not settings.require_ll_for_on_road or req.lesson_type != "on_road" or req.trial:
        return
    lesson_day = ist_date(req.starts_at)
    cases = ctx.db.scalars(select(LicenceCase).where(
        LicenceCase.learner_id == req.learner_id, LicenceCase.vehicle_class == req.course_vehicle_type)).all()
    if any(c.status == "passed" for c in cases):
        return                                    # holds a driving licence for this class
    issued = [c for c in cases if c.ll_issue_date is not None]
    if any(c.ll_issue_date <= lesson_day <= c.ll_expiry_date for c in issued):
        return
    if issued:
        latest = max(issued, key=lambda c: c.ll_expiry_date)
        raise RuleViolation("LEARNER_LICENCE_EXPIRED",
                            f"The learner's licence expired on {latest.ll_expiry_date:%d %b %Y}; "
                            "on-road lessons need a valid LL.",
                            details={"ll_expiry_date": latest.ll_expiry_date.isoformat(),
                                     "lesson_date": lesson_day.isoformat(), "policy": "require_ll_for_on_road"})
    raise RuleViolation("LEARNER_LICENCE_REQUIRED",
                        "On-road lessons need a valid learner's licence on file. Theory and simulator "
                        "lessons can be booked without one.",
                        details={"learner_id": str(req.learner_id), "vehicle_class": req.course_vehicle_type,
                                 "lesson_date": lesson_day.isoformat(), "policy": "require_ll_for_on_road"})


# =========================================================================================
# Record rules
# =========================================================================================
def _visible_cases(ctx: Context):
    q = select(LicenceCase)
    if ctx.can("licence.read_all"):
        return q
    ctx.require("licence.read_own")
    if ctx.role == Role.learner:
        return q.where(LicenceCase.learner_id == learners.require_own_learner(ctx).id)
    raise NotFound("NOT_FOUND", "Licence case not found.")


def get_case(ctx: Context, case_id: uuid.UUID, *, for_update: bool = False) -> LicenceCase:
    q = _visible_cases(ctx).where(LicenceCase.id == case_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    case = ctx.db.scalar(q)
    if case is None:
        raise NotFound("NOT_FOUND", "Licence case not found.")
    return case


def _get_attempt(ctx: Context, attempt_id: uuid.UUID) -> tuple[LicenceCase, TestAttempt]:
    """Lock case then attempt (lock order). Visibility comes from the case."""
    probe = ctx.db.scalar(select(TestAttempt).where(TestAttempt.id == attempt_id))
    if probe is None:
        raise NotFound("NOT_FOUND", "Test attempt not found.")
    case = get_case(ctx, probe.case_id, for_update=True)
    attempt = ctx.db.scalar(select(TestAttempt).where(TestAttempt.id == attempt_id)
                            .with_for_update().execution_options(populate_existing=True))
    return case, attempt


def attempts_for(ctx: Context, case: LicenceCase) -> list[TestAttempt]:
    return list(ctx.db.scalars(select(TestAttempt).where(TestAttempt.case_id == case.id)
                               .order_by(TestAttempt.attempt_no)).all())


def suggestions_for(ctx: Context, case: LicenceCase) -> list[ExtraLessonSuggestion]:
    return list(ctx.db.scalars(select(ExtraLessonSuggestion).where(ExtraLessonSuggestion.case_id == case.id)
                               .order_by(ExtraLessonSuggestion.created_at)).all())


def _open_attempt(ctx: Context, case: LicenceCase) -> TestAttempt | None:
    return ctx.db.scalar(select(TestAttempt).where(
        TestAttempt.case_id == case.id, TestAttempt.result == "pending", TestAttempt.cancelled_at.is_(None)))


def _save(ctx: Context, obj) -> None:
    try:
        with ctx.db.begin_nested():
            ctx.db.add(obj)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None


# =========================================================================================
# LL application and issue
# =========================================================================================
def create_case(ctx: Context, data: CaseCreate) -> LicenceCase:
    ctx.require("licence.manage")
    enrollment = courses.get_enrollment(ctx, data.enrollment_id)
    if data.applied_on > today(ctx):
        raise RuleViolation("DATE_IN_FUTURE", "The LL application date cannot be in the future.",
                            details={"applied_on": data.applied_on.isoformat(), "today": today(ctx).isoformat()})
    if ctx.db.scalar(select(LicenceCase.id).where(LicenceCase.enrollment_id == enrollment.id)):
        raise Conflict("LICENCE_CASE_EXISTS", "This enrollment already has a licence case.")
    case = LicenceCase(learner_id=enrollment.learner_id, enrollment_id=enrollment.id,
                       vehicle_class=enrollment.course.vehicle_type, status="ll_applied",
                       applied_on=data.applied_on, application_number=data.application_number)
    _save(ctx, case)
    return case


def issue_ll(ctx: Context, case_id: uuid.UUID, data: IssueLLIn) -> LicenceCase:
    """Record the issued LL. Allowed once from 'll_applied', or again (renewal) when the LL has expired."""
    ctx.require("licence.manage")
    case = get_case(ctx, case_id, for_update=True)
    renewal = (case.status in ("ll_issued", "failed") and case.ll_expiry_date is not None
               and case.ll_expiry_date < today(ctx))
    if case.status != "ll_applied" and not renewal:
        raise RuleViolation("INVALID_STATE_TRANSITION",
                            "An LL can be recorded for a new application, or renewed once it has expired.",
                            details={"status": case.status})
    if data.ll_issue_date > today(ctx):
        raise RuleViolation("DATE_IN_FUTURE", "The LL issue date cannot be in the future.",
                            details={"ll_issue_date": data.ll_issue_date.isoformat()})
    if data.ll_issue_date < case.applied_on:
        raise RuleViolation("LL_ISSUED_BEFORE_APPLICATION", "The LL cannot be issued before it was applied for.",
                            details={"applied_on": case.applied_on.isoformat()})
    case.ll_number = data.ll_number
    case.ll_issue_date = data.ll_issue_date
    case.status = "ll_issued"
    case.retest_not_before = None
    ctx.db.flush()
    ctx.db.refresh(case, ["earliest_test_date", "ll_expiry_date"])     # generated by PostgreSQL
    return case


# =========================================================================================
# Test booking
# =========================================================================================
def practised_vehicle(ctx: Context, case: LicenceCase) -> uuid.UUID:
    """The vehicle the learner has completed the most on-road lessons in (ties: most recently used)."""
    done = [ls for ls in lessons.list_lessons(ctx, learner_id=case.learner_id, status="completed")
            if ls.lesson_type == "on_road" and ls.vehicle_type == case.vehicle_class and ls.vehicle_id]
    if not done:
        raise RuleViolation("NO_PRACTISED_VEHICLE",
                            "The learner has no completed on-road lesson, so there is no practised vehicle "
                            "to take to the test.", details={"vehicle_class": case.vehicle_class})
    counts = Counter(ls.vehicle_id for ls in done)
    last_used = {ls.vehicle_id: ls.starts_at for ls in done}       # list is ordered by start time
    return max(counts, key=lambda v: (counts[v], last_used[v]))


def book_test(ctx: Context, case_id: uuid.UUID, data: BookTestIn) -> tuple[LicenceCase, TestAttempt]:
    ctx.require("licence.manage")
    case = get_case(ctx, case_id, for_update=True)
    if case.status == "ll_applied":
        raise RuleViolation("LL_NOT_ISSUED", "Record the issued learner's licence before booking a test.")
    if case.status == "test_booked":
        raise Conflict("TEST_ALREADY_BOOKED", "A test is already booked; cancel it to rebook.")
    if case.status not in ("ll_issued", "failed"):
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Cannot book a test for a case that is {case.status}.",
                            details={"status": case.status})
    test_day = ist_date(data.starts_at)
    if v := rules.check_test_date(test_day, earliest=case.earliest_test_date, expiry=case.ll_expiry_date,
                                  retest_not_before=case.retest_not_before):
        raise v.error()
    vehicle_id = practised_vehicle(ctx, case)
    lesson = lessons.reserve_test_slot(ctx, enrollment_id=case.enrollment_id, starts_at=data.starts_at,
                                       minutes=settings.test_slot_minutes, vehicle_id=vehicle_id,
                                       instructor_id=data.instructor_id)
    previous = ctx.db.scalar(select(TestAttempt.attempt_no).where(TestAttempt.case_id == case.id)
                             .order_by(TestAttempt.attempt_no.desc()).limit(1)) or 0
    attempt = TestAttempt(case_id=case.id, attempt_no=previous + 1, lesson_id=lesson.id, vehicle_id=vehicle_id,
                          test_date=test_day, starts_at=lesson.starts_at, result="pending")
    _save(ctx, attempt)
    case.status = "test_booked"
    ctx.db.flush()
    ctx.emit(LicenceTestBooked(aggregate_id=case.id, learner_id=case.learner_id, attempt_id=attempt.id,
                               attempt_no=attempt.attempt_no, starts_at=attempt.starts_at,
                               vehicle_registration=lesson.vehicle.registration_number))
    return case, attempt


def cancel_test(ctx: Context, attempt_id: uuid.UUID, reason: str) -> tuple[LicenceCase, TestAttempt]:
    ctx.require("licence.manage")
    case, attempt = _get_attempt(ctx, attempt_id)
    if attempt.result != "pending" or attempt.cancelled_at is not None:
        raise RuleViolation("INVALID_STATE_TRANSITION", "Only an open test booking can be cancelled.")
    lessons.release_test_slot(ctx, attempt.lesson_id, reason)
    attempt.cancelled_at = ctx.now
    attempt.cancellation_reason = reason
    case.status = "failed" if case.retest_not_before else "ll_issued"
    ctx.db.flush()
    return case, attempt


# =========================================================================================
# Results
# =========================================================================================
def _focus_skills(ctx: Context, case: LicenceCase) -> tuple[list[str], int]:
    """(focus skills, number of weak skills). Weak = below the readiness minimum; with none weak, focus
    on the two lowest-rated skills (ties broken by name, so the result is deterministic)."""
    ready = progress.readiness(ctx, case.learner_id, case.vehicle_class)
    weak = [s["skill"] for s in ready["skills"] if not s["meets_minimum"]]
    if weak:
        return weak, len(weak)
    ranked = sorted(ready["skills"], key=lambda s: (s["mean"] if s["mean"] is not None else 0, s["skill"]))
    return [s["skill"] for s in ranked[:2]], 0


def record_result(ctx: Context, attempt_id: uuid.UUID, data: RecordResultIn) -> tuple[LicenceCase, TestAttempt]:
    ctx.require("licence.record_result")
    case, attempt = _get_attempt(ctx, attempt_id)
    if attempt.cancelled_at is not None or attempt.result != "pending":
        raise RuleViolation("INVALID_STATE_TRANSITION", "The result of this test is already recorded.",
                            details={"result": attempt.result})
    if ctx.now < attempt.starts_at:
        raise RuleViolation("TEST_NOT_TAKEN_YET", "A result can be recorded only after the test has started.",
                            details={"starts_at": attempt.starts_at.isoformat()})
    lessons.close_test_slot(ctx, attempt.lesson_id, attended=data.result != "absent", notes=data.notes)
    attempt.result = data.result
    attempt.document_reference = data.document_reference
    attempt.result_notes = data.notes
    attempt.recorded_by = ctx.principal.user_id
    attempt.recorded_at = ctx.now
    suggestion = None
    if data.result == "pass":
        case.status = "awaiting_verification"         # counts only after verify_pass
    else:
        gap = rules.RETEST_GAP_DAYS if data.result == "fail" else 1
        case.retest_not_before = attempt.test_date + timedelta(days=gap)
        case.status = "failed"
        if data.result == "fail":
            focus, weak_count = _focus_skills(ctx, case)
            count = rules.suggested_extra_lessons(weak_count)
            reason = (f"Failed RTO test on {attempt.test_date:%d %b %Y}. Practise "
                      f"{', '.join(s.replace('_', ' ') for s in focus)} before the retest.")
            if case.retest_not_before > case.ll_expiry_date:
                reason += " The learner's licence expires before a retest is allowed: renew the LL first."
            suggestion = ExtraLessonSuggestion(case_id=case.id, attempt_id=attempt.id, suggested_lessons=count,
                                               focus_skills=focus, retest_not_before=case.retest_not_before,
                                               reason=reason)
            _save(ctx, suggestion)
    ctx.db.flush()
    ctx.emit(LicenceTestResultRecorded(
        aggregate_id=case.id, learner_id=case.learner_id, attempt_id=attempt.id, result=data.result,
        retest_not_before=case.retest_not_before if data.result != "pass" else None,
        suggested_lessons=suggestion.suggested_lessons if suggestion else None,
        focus_skills=list(suggestion.focus_skills) if suggestion else []))
    return case, attempt


def verify_pass(ctx: Context, attempt_id: uuid.UUID, dl_number: str) -> tuple[LicenceCase, TestAttempt]:
    ctx.require("licence.verify")
    case, attempt = _get_attempt(ctx, attempt_id)
    if attempt.result != "pass" or attempt.verified_at is not None:
        raise RuleViolation("INVALID_STATE_TRANSITION", "Only a recorded, unverified pass can be verified.",
                            details={"result": attempt.result, "verified": attempt.verified_at is not None})
    if attempt.recorded_by == ctx.principal.user_id:
        raise RuleViolation("FOUR_EYES_REQUIRED",
                            "A pass must be verified by a different staff member than the one who recorded it.")
    attempt.verified_by = ctx.principal.user_id
    attempt.verified_at = ctx.now
    case.status = "passed"
    case.dl_number = dl_number
    case.passed_on = attempt.test_date
    ctx.db.flush()
    ctx.emit(LicencePassVerified(aggregate_id=case.id, learner_id=case.learner_id, attempt_id=attempt.id,
                                 dl_number=dl_number))
    return case, attempt


def self_report(ctx: Context, case_id: uuid.UUID, result: str) -> tuple[LicenceCase, TestAttempt]:
    """The learner tells us how their test went. Stored for the office; it never changes the case."""
    ctx.require("licence.self_report")
    case = get_case(ctx, case_id, for_update=True)
    attempt = ctx.db.scalar(select(TestAttempt).where(
        TestAttempt.case_id == case.id, TestAttempt.cancelled_at.is_(None))
        .order_by(TestAttempt.attempt_no.desc()).limit(1).with_for_update())
    if attempt is None or ctx.now < attempt.starts_at:
        raise RuleViolation("NO_TEST_TAKEN", "There is no test to report on yet.")
    attempt.learner_reported_result = result
    attempt.learner_reported_at = ctx.now
    ctx.db.flush()
    return case, attempt


# =========================================================================================
# Board
# =========================================================================================
COLUMNS = {"ll_applied": "ll_applied", "ll_issued": "waiting_30_days", "test_booked": "test_booked",
           "awaiting_verification": "test_booked", "failed": "failed", "passed": "passed"}


def list_cases(ctx: Context, *, learner_id: uuid.UUID | None = None) -> list[LicenceCase]:
    q = _visible_cases(ctx)
    if learner_id:
        q = q.where(LicenceCase.learner_id == learner_id)
    return list(ctx.db.scalars(q.order_by(LicenceCase.ll_expiry_date.asc().nulls_last(),
                                          LicenceCase.applied_on)).all())


def readiness_for_case(ctx: Context, case: LicenceCase) -> dict | None:
    try:
        return progress.readiness(ctx, case.learner_id, case.vehicle_class)
    except DomainError:
        return None


# =========================================================================================
# Expiry alert job
# =========================================================================================
def run_expiry_alerts(ctx: Context) -> dict:
    """Send the tightest reached 30/7/1-day alert for every LL that is still needed.

    Idempotent: each (case, threshold, expiry date) is written once to licence_expiry_alerts, guarded by
    a unique constraint, and the event is emitted only when that row is new. Re-running the same day,
    or running two jobs at once, sends nothing twice."""
    ctx.require("licence.run_jobs")
    run_on = today(ctx)
    cases = ctx.db.scalars(select(LicenceCase).where(
        LicenceCase.status.in_(ALERTABLE_STATUSES), LicenceCase.ll_expiry_date.is_not(None))
        .order_by(LicenceCase.ll_expiry_date)).all()
    sent, already = [], 0
    for case in cases:
        threshold = rules.alert_threshold_due(case.ll_expiry_date, run_on)
        if threshold is None:
            continue
        exists = ctx.db.scalar(select(LicenceAlert.id).where(
            LicenceAlert.case_id == case.id, LicenceAlert.threshold_days == threshold,
            LicenceAlert.ll_expiry_date == case.ll_expiry_date))
        if exists:
            already += 1
            continue
        days_left = (case.ll_expiry_date - run_on).days
        alert = LicenceAlert(branch_id=case.branch_id, case_id=case.id, threshold_days=threshold,
                             ll_expiry_date=case.ll_expiry_date, days_left=days_left, sent_on=run_on)
        try:
            with ctx.db.begin_nested():
                ctx.db.add(alert)
                ctx.db.flush()
        except IntegrityError:            # a concurrent run won the race: it sent this alert
            already += 1
            continue
        ctx.emit(LicenceExpiryAlertDue(aggregate_id=case.id, learner_id=case.learner_id, threshold_days=threshold,
                                       days_left=days_left, ll_expiry_date=case.ll_expiry_date,
                                       ll_number=case.ll_number))
        sent.append({"case_id": str(case.id), "learner_id": str(case.learner_id), "threshold_days": threshold,
                     "days_left": days_left, "ll_expiry_date": case.ll_expiry_date.isoformat()})
    return {"run_on": run_on, "cases_checked": len(cases), "alerts_sent": len(sent), "already_sent": already,
            "sent": sent}


def branches(db) -> list[uuid.UUID]:
    return list(db.scalars(select(Branch.id).order_by(Branch.code)).all())


def board(ctx: Context) -> list[tuple[LicenceCase, dict | None]]:
    """Kanban data for the office: every case, with the learner's readiness next to it."""
    ctx.require("licence.read_all")
    return [(c, readiness_for_case(ctx, c)) for c in list_cases(ctx)]


def my_cases(ctx: Context) -> list[LicenceCase]:
    ctx.require("licence.read_own")
    return list_cases(ctx, learner_id=learners.require_own_learner(ctx).id)
