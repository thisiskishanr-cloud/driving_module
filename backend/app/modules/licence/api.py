from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, ist_iso
from app.modules.courses import service as courses
from app.modules.learners import service as learners
from app.modules.lessons import service as lessons
from app.modules.licence import rules, service
from app.modules.licence.schemas import (
    AlertRunOut,
    AttemptOut,
    BookTestIn,
    CancelTestIn,
    CaseCreate,
    CaseOut,
    IssueLLIn,
    RecordResultIn,
    SelfReportIn,
    SuggestionOut,
    VerifyPassIn,
)

router = APIRouter(prefix="/licence", tags=["licence"], responses=ERROR_RESPONSES)


def _attempt_out(ctx: Context, a) -> AttemptOut:
    return AttemptOut(
        id=a.id, attempt_no=a.attempt_no, lesson_id=a.lesson_id, vehicle_id=a.vehicle_id,
        vehicle_registration=lessons.get_vehicle(ctx, a.vehicle_id).registration_number,
        test_date=a.test_date, starts_at=a.starts_at, starts_at_local=ist_iso(a.starts_at), result=a.result,
        document_reference=a.document_reference, result_notes=a.result_notes, recorded_by=a.recorded_by,
        recorded_at=a.recorded_at, verified_by=a.verified_by, verified_at=a.verified_at,
        learner_reported_result=a.learner_reported_result, learner_reported_at=a.learner_reported_at,
        cancelled_at=a.cancelled_at, cancellation_reason=a.cancellation_reason,
        counts_as_pass=a.result == "pass" and a.verified_at is not None)


def _case_out(ctx: Context, case, readiness: dict | None = None) -> CaseOut:
    today = service.today(ctx)
    learner = learners.get_learner(ctx, case.learner_id)
    enrollment = courses.get_enrollment(ctx, case.enrollment_id)
    window_open = (case.earliest_test_date is not None and case.earliest_test_date <= today
                   <= case.ll_expiry_date)
    return CaseOut(
        id=case.id, learner_id=case.learner_id, learner_name=learner.full_name, enrollment_id=case.enrollment_id,
        course_name=enrollment.course.name, vehicle_class=case.vehicle_class, status=case.status,
        column=service.COLUMNS[case.status], applied_on=case.applied_on, application_number=case.application_number,
        ll_number=case.ll_number, ll_issue_date=case.ll_issue_date, earliest_test_date=case.earliest_test_date,
        ll_expiry_date=case.ll_expiry_date, test_window_open=window_open, retest_not_before=case.retest_not_before,
        dl_number=case.dl_number, passed_on=case.passed_on,
        expiry_badge=rules.expiry_badge(case.ll_expiry_date, today) if case.status != "passed" else None,
        attempts=[_attempt_out(ctx, a) for a in service.attempts_for(ctx, case)],
        suggestions=[SuggestionOut.model_validate(s) for s in service.suggestions_for(ctx, case)],
        readiness=readiness)


@router.get("/board", response_model=list[CaseOut], summary="Licence pipeline Kanban (office)")
def board(ctx: Context = Depends(get_ctx)):
    return [_case_out(ctx, c, r) for c, r in service.board(ctx)]


@router.get("/me", response_model=list[CaseOut], summary="The calling learner's licence cases")
def my_cases(ctx: Context = Depends(get_ctx)):
    return [_case_out(ctx, c) for c in service.my_cases(ctx)]


@router.post("/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED,
             summary="Open a licence case (LL applied)")
def create_case(body: CaseCreate, ctx: Context = Depends(get_ctx)):
    return _case_out(ctx, service.create_case(ctx, body))


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(case_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _case_out(ctx, service.get_case(ctx, case_id))


@router.post("/cases/{case_id}/issue-ll", response_model=CaseOut, summary="Record the issued learner's licence")
def issue_ll(case_id: uuid.UUID, body: IssueLLIn, ctx: Context = Depends(get_ctx)):
    return _case_out(ctx, service.issue_ll(ctx, case_id, body))


@router.post("/cases/{case_id}/book-test", response_model=CaseOut,
             summary="Book the RTO test; reserves the practised vehicle")
def book_test(case_id: uuid.UUID, body: BookTestIn, ctx: Context = Depends(get_ctx)):
    case, _ = service.book_test(ctx, case_id, body)
    return _case_out(ctx, case)


@router.post("/cases/{case_id}/self-report", response_model=CaseOut,
             summary="Learner reports their result (informational only)")
def self_report(case_id: uuid.UUID, body: SelfReportIn, ctx: Context = Depends(get_ctx)):
    case, _ = service.self_report(ctx, case_id, body.result)
    return _case_out(ctx, case)


@router.post("/attempts/{attempt_id}/cancel", response_model=CaseOut)
def cancel_test(attempt_id: uuid.UUID, body: CancelTestIn, ctx: Context = Depends(get_ctx)):
    case, _ = service.cancel_test(ctx, attempt_id, body.reason)
    return _case_out(ctx, case)


@router.post("/attempts/{attempt_id}/result", response_model=CaseOut,
             summary="Record the RTO result with its document reference")
def record_result(attempt_id: uuid.UUID, body: RecordResultIn, ctx: Context = Depends(get_ctx)):
    case, _ = service.record_result(ctx, attempt_id, body)
    return _case_out(ctx, case)


@router.post("/attempts/{attempt_id}/verify", response_model=CaseOut,
             summary="Verify a recorded pass (a different staff member)")
def verify_pass(attempt_id: uuid.UUID, body: VerifyPassIn, ctx: Context = Depends(get_ctx)):
    case, _ = service.verify_pass(ctx, attempt_id, body.dl_number)
    return _case_out(ctx, case)


@router.post("/jobs/expiry-alerts", response_model=AlertRunOut,
             summary="Run the LL expiry alert job now (idempotent)")
def run_expiry_alerts(ctx: Context = Depends(get_ctx)):
    return service.run_expiry_alerts(ctx)
