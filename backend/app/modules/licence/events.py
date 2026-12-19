"""Public events of the licence module. `event_type` strings are a stable contract."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import ClassVar

from app.core.events import DomainEvent


class _CaseEvent(DomainEvent):
    aggregate_type: ClassVar[str] = "licence_case"
    learner_id: uuid.UUID


class LicenceTestBooked(_CaseEvent):
    event_type: ClassVar[str] = "licence.TestBooked"
    attempt_id: uuid.UUID
    attempt_no: int
    starts_at: datetime
    vehicle_registration: str


class LicenceTestResultRecorded(_CaseEvent):
    event_type: ClassVar[str] = "licence.TestResultRecorded"
    attempt_id: uuid.UUID
    result: str                      # pass (awaiting verification) | fail | absent
    retest_not_before: date | None
    suggested_lessons: int | None
    focus_skills: list[str]


class LicencePassVerified(_CaseEvent):
    event_type: ClassVar[str] = "licence.PassVerified"
    attempt_id: uuid.UUID
    dl_number: str


class LicenceExpiryAlertDue(_CaseEvent):
    event_type: ClassVar[str] = "licence.ExpiryAlertDue"
    threshold_days: int
    days_left: int
    ll_expiry_date: date
    ll_number: str
