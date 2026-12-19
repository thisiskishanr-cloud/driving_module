"""Public events of the fleet module. `event_type` strings are a stable contract."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import ClassVar

from app.core.events import DomainEvent


class VehicleBrokeDown(DomainEvent):
    event_type: ClassVar[str] = "fleet.VehicleBrokeDown"
    aggregate_type: ClassVar[str] = "vehicle"
    registration_number: str
    at: datetime
    reason: str


class VehicleRestored(DomainEvent):
    event_type: ClassVar[str] = "fleet.VehicleRestored"
    aggregate_type: ClassVar[str] = "vehicle"
    registration_number: str


class InstructorUnavailable(DomainEvent):
    """aggregate_id = the instructor_absences row."""
    event_type: ClassVar[str] = "fleet.InstructorUnavailable"
    aggregate_type: ClassVar[str] = "instructor_absence"
    instructor_id: uuid.UUID
    instructor_name: str
    starts_at: datetime
    ends_at: datetime
    reason: str


class WaitlistOfferMade(DomainEvent):
    """aggregate_id = the waitlist_offers row."""
    event_type: ClassVar[str] = "fleet.WaitlistOfferMade"
    aggregate_type: ClassVar[str] = "waitlist_offer"
    learner_id: uuid.UUID
    starts_at: datetime
    expires_at: datetime
    instructor_name: str
    vehicle_registration: str | None


class LessonInterrupted(DomainEvent):
    """aggregate_id = the lesson. Not consumed; `minutes_credited` were not driven."""
    event_type: ClassVar[str] = "fleet.LessonInterrupted"
    aggregate_type: ClassVar[str] = "lesson"
    learner_id: uuid.UUID
    vehicle_registration: str
    starts_at: datetime
    interrupted_at: datetime
    minutes_credited: int
