"""Licence pipeline: learner's licence (LL) case, RTO test attempts, expiry alerts, extra-lesson suggestions.

Dates are IST calendar dates. Hard rules enforced by PostgreSQL:
  * earliest_test_date and ll_expiry_date are GENERATED columns (issue + 30 days, issue + 6 months):
        nobody can type them, not even with a raw UPDATE.
  * ck_licence_cases_ll_fields_together   LL number and issue date are set together.
  * ck_licence_cases_issued_before_test   every status after 'll_applied' has an issued LL.
  * ck_licence_cases_passed_has_dl        a passed case carries the driving-licence number.
  * uq_licence_cases_enrollment_id        one licence case per enrollment.
  * trigger trg_licence_test_attempts_window (ck_licence_test_attempts_within_ll_window)
        a test attempt's date lies in [earliest_test_date, ll_expiry_date] of its case.
  * ck_licence_test_attempts_result_recorded  a recorded result has a document reference, recorder
        and time; a pending one has none.
  * ck_licence_test_attempts_verify_pass_only / ck_licence_test_attempts_four_eyes
        only a pass is verified, and by someone other than the person who recorded it.
  * uq_licence_test_attempts_one_open     at most one open (pending, not cancelled) attempt per case.
  * uq_licence_test_attempts_lesson_id    one attempt per reserved test slot.
  * uq_licence_expiry_alerts_case_id_threshold_days_ll_expiry_date
        each alert threshold fires once per LL expiry date: re-running the job cannot double-send.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel

CASE_STATUSES = ("ll_applied", "ll_issued", "test_booked", "awaiting_verification", "failed", "passed")
EARLIEST_TEST_AFTER_DAYS = 30
LL_VALIDITY_MONTHS = 6
ALERT_THRESHOLDS = (30, 7, 1)


class LicenceCase(BaseModel):
    __tablename__ = "licence_cases"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"), unique=True)
    vehicle_class: Mapped[str] = mapped_column(String(20))           # the course's vehicle type
    status: Mapped[str] = mapped_column(String(30), default="ll_applied", server_default="ll_applied")
    applied_on: Mapped[date] = mapped_column(Date)
    application_number: Mapped[str | None] = mapped_column(String(40))
    ll_number: Mapped[str | None] = mapped_column(String(40))
    ll_issue_date: Mapped[date | None] = mapped_column(Date)
    earliest_test_date: Mapped[date | None] = mapped_column(
        Date, Computed("ll_issue_date + 30", persisted=True))
    ll_expiry_date: Mapped[date | None] = mapped_column(
        Date, Computed("(ll_issue_date + interval '6 months')::date", persisted=True))
    retest_not_before: Mapped[date | None] = mapped_column(Date)
    dl_number: Mapped[str | None] = mapped_column(String(40))
    passed_on: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (
        CheckConstraint("status IN ('ll_applied','ll_issued','test_booked','awaiting_verification','failed','passed')",
                        name="status_valid"),
        CheckConstraint("vehicle_class IN ('car','two_wheeler')", name="vehicle_class_valid"),
        CheckConstraint("(ll_number IS NULL) = (ll_issue_date IS NULL)", name="ll_fields_together"),
        CheckConstraint("status = 'll_applied' OR ll_issue_date IS NOT NULL", name="issued_before_test"),
        CheckConstraint("ll_issue_date IS NULL OR ll_issue_date >= applied_on", name="issued_after_applied"),
        CheckConstraint("status <> 'passed' OR (dl_number IS NOT NULL AND passed_on IS NOT NULL)",
                        name="passed_has_dl"),
    )


class TestAttempt(BaseModel):
    __tablename__ = "licence_test_attempts"
    __test__ = False      # not a pytest class

    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("licence_cases.id"), index=True)
    attempt_no: Mapped[int] = mapped_column(SmallInteger)
    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"), unique=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"))
    test_date: Mapped[date] = mapped_column(Date)                       # IST date of starts_at
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    document_reference: Mapped[str | None] = mapped_column(String(100))
    result_notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the learner said in their portal. Shown to the office, never counted.
    learner_reported_result: Mapped[str | None] = mapped_column(String(10))
    learner_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("case_id", "attempt_no", name="uq_licence_test_attempts_case_id_attempt_no"),
        CheckConstraint("result IN ('pending','pass','fail','absent')", name="result_valid"),
        CheckConstraint(
            "(result = 'pending') = (recorded_at IS NULL) AND (recorded_at IS NULL) = (recorded_by IS NULL) "
            "AND (result = 'pending' OR document_reference IS NOT NULL)", name="result_recorded"),
        CheckConstraint("(verified_at IS NULL) = (verified_by IS NULL)", name="verified_fields_together"),
        CheckConstraint("verified_at IS NULL OR result = 'pass'", name="verify_pass_only"),
        CheckConstraint("verified_by IS NULL OR verified_by <> recorded_by", name="four_eyes"),
        CheckConstraint("cancelled_at IS NULL OR result = 'pending'", name="cancel_only_pending"),
        CheckConstraint("learner_reported_result IS NULL OR learner_reported_result IN ('pass','fail')",
                        name="learner_report_valid"),
        Index("uq_licence_test_attempts_one_open", "case_id", unique=True,
              postgresql_where=text("result = 'pending' AND cancelled_at IS NULL AND deleted_at IS NULL")),
    )


class LicenceAlert(BaseModel):
    """One row per (case, threshold, expiry date) ever sent: the idempotency ledger of the alert job."""
    __tablename__ = "licence_expiry_alerts"

    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("licence_cases.id"), index=True)
    threshold_days: Mapped[int] = mapped_column(SmallInteger)
    ll_expiry_date: Mapped[date] = mapped_column(Date)
    days_left: Mapped[int] = mapped_column(SmallInteger)
    sent_on: Mapped[date] = mapped_column(Date)

    __table_args__ = (
        UniqueConstraint("case_id", "threshold_days", "ll_expiry_date",
                         name="uq_licence_expiry_alerts_case_id_threshold_days_ll_expiry_date"),
        CheckConstraint("threshold_days IN (30, 7, 1)", name="threshold_valid"),
        CheckConstraint("days_left BETWEEN 0 AND threshold_days", name="days_left_within_threshold"),
    )


class ExtraLessonSuggestion(BaseModel):
    """Created when a test is failed (or missed): what to practise before the retest."""
    __tablename__ = "licence_suggestions"

    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("licence_cases.id"), index=True)
    attempt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("licence_test_attempts.id"),
                                                  unique=True)
    suggested_lessons: Mapped[int] = mapped_column(SmallInteger)
    focus_skills: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list, server_default="{}")
    retest_not_before: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("suggested_lessons BETWEEN 1 AND 10", name="suggested_lessons_range"),
    )
