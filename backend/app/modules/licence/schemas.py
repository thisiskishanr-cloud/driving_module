from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import InDateTime, OutSchema, Schema, UTCDateTime


class CaseCreate(Schema):
    enrollment_id: uuid.UUID
    applied_on: date
    application_number: str | None = Field(None, max_length=40)


class IssueLLIn(Schema):
    ll_number: str = Field(min_length=4, max_length=40)
    ll_issue_date: date = Field(description="Earliest test date and expiry are computed from this, never typed")


class BookTestIn(Schema):
    starts_at: InDateTime = Field(description="ISO-8601. With offset, or naive = IST wall-clock time.")
    instructor_id: uuid.UUID | None = Field(None, description="Accompanying instructor; omit to auto-assign")


class CancelTestIn(Schema):
    reason: str = Field(min_length=3, max_length=500)


class RecordResultIn(Schema):
    result: Literal["pass", "fail", "absent"]
    document_reference: str = Field(min_length=3, max_length=100,
                                    description="RTO result sheet / Sarathi application reference")
    notes: str | None = Field(None, max_length=1000)


class VerifyPassIn(Schema):
    dl_number: str = Field(min_length=6, max_length=40)


class SelfReportIn(Schema):
    result: Literal["pass", "fail"]


class AttemptOut(OutSchema):
    id: uuid.UUID
    attempt_no: int
    lesson_id: uuid.UUID
    vehicle_id: uuid.UUID
    vehicle_registration: str | None = None
    test_date: date
    starts_at: UTCDateTime
    starts_at_local: str | None = None
    result: str
    document_reference: str | None
    result_notes: str | None
    recorded_by: uuid.UUID | None
    recorded_at: UTCDateTime | None
    verified_by: uuid.UUID | None
    verified_at: UTCDateTime | None
    learner_reported_result: str | None
    learner_reported_at: UTCDateTime | None
    cancelled_at: UTCDateTime | None
    cancellation_reason: str | None
    counts_as_pass: bool


class SuggestionOut(OutSchema):
    id: uuid.UUID
    attempt_id: uuid.UUID
    suggested_lessons: int
    focus_skills: list[str]
    retest_not_before: date
    reason: str
    created_at: UTCDateTime


class CaseOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    learner_name: str
    enrollment_id: uuid.UUID
    course_name: str
    vehicle_class: str
    status: str
    column: str
    applied_on: date
    application_number: str | None
    ll_number: str | None
    ll_issue_date: date | None
    earliest_test_date: date | None
    ll_expiry_date: date | None
    test_window_open: bool
    retest_not_before: date | None
    dl_number: str | None
    passed_on: date | None
    expiry_badge: dict[str, Any] | None
    attempts: list[AttemptOut]
    suggestions: list[SuggestionOut]
    readiness: dict[str, Any] | None = None


class AlertRunOut(OutSchema):
    run_on: date
    cases_checked: int
    alerts_sent: int
    already_sent: int
    sent: list[dict[str, Any]]
