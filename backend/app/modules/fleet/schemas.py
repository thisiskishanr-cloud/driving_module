from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.schemas import InDateTime, OutSchema, Schema, UTCDateTime


class PapersIn(Schema):
    insurance_expires_on: date | None = Field(None, description="Renewing insurance needs the owner role")
    fitness_expires_on: date | None = None
    puc_expires_on: date | None = None
    service_due_on: date | None = None
    service_due_km: int | None = Field(None, gt=0)


class ServiceIn(Schema):
    serviced_on: date
    odometer_km: int = Field(ge=0)
    next_due_on: date
    next_due_km: int = Field(gt=0)


class FuelIn(Schema):
    litres: Decimal = Field(gt=0, le=200, max_digits=7, decimal_places=2)
    odometer_km: int = Field(gt=0, description="Required: mileage is computed from it")
    amount_paise: int = Field(ge=0)
    filled_at: InDateTime | None = Field(None, description="Defaults to now")


class BreakdownIn(Schema):
    reason: str = Field(min_length=3, max_length=500)
    at: InDateTime | None = Field(None, description="When it broke down; defaults to now")


class NoteIn(Schema):
    note: str = Field(min_length=3, max_length=500)


class ReassignIn(Schema):
    vehicle_id: uuid.UUID | None = None
    instructor_id: uuid.UUID | None = None
    reason: str = Field("Disruption", min_length=3, max_length=300)


class AbsenceIn(Schema):
    starts_at: InDateTime
    ends_at: InDateTime
    reason: str = Field(min_length=3, max_length=300)


class FineIn(Schema):
    vehicle_id: uuid.UUID
    occurred_at: InDateTime
    amount_paise: int = Field(gt=0)
    offence: str = Field(min_length=3, max_length=200)
    challan_number: str = Field(min_length=3, max_length=40)


class WaitlistIn(Schema):
    enrollment_id: uuid.UUID
    starts_at: InDateTime
    lesson_type: Literal["on_road", "theory", "simulator"] = "on_road"


class ResolveIn(Schema):
    resolution: str = Field(min_length=3, max_length=500)


# ---- output ----------------------------------------------------------------------------
class ProfileOut(OutSchema):
    fitness_expires_on: date
    puc_expires_on: date
    service_due_on: date
    service_due_km: int
    odometer_km: int
    last_serviced_on: date | None
    status: str
    unavailable_since: UTCDateTime | None
    unavailable_reason: str | None


class BlockOut(OutSchema):
    code: str
    message: str


class VehicleCardOut(OutSchema):
    id: uuid.UUID
    registration_number: str
    make_model: str
    vehicle_type: str
    transmission: str
    is_active: bool
    insurance_expires_on: date
    profile: ProfileOut | None
    badges: dict[str, str]
    schedulable: bool
    blocked: BlockOut | None
    upcoming_lessons: int
    last_km_per_litre: Decimal | None
    open_items: int


class FuelLogOut(OutSchema):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    filled_at: UTCDateTime
    litres: Decimal
    odometer_km: int
    amount_paise: int
    km_since_last: int | None
    km_per_litre: Decimal | None
    anomaly: bool
    anomaly_reason: str | None
    queue_status: str | None = None
    queue_resolution: str | None = None


class CandidateOut(OutSchema):
    id: uuid.UUID
    label: str
    ok: bool
    reason_code: str | None
    reason: str | None


class AffectedLessonOut(OutSchema):
    lesson_id: uuid.UUID
    starts_at: UTCDateTime
    starts_at_local: str
    learner_name: str
    requires_woman_instructor: bool
    instructor_id: uuid.UUID
    instructor_name: str
    vehicle_id: uuid.UUID | None
    vehicle_registration: str | None
    lesson_type: str
    vehicles: list[CandidateOut]
    instructors: list[CandidateOut]


class AbsenceOut(OutSchema):
    id: uuid.UUID
    instructor_id: uuid.UUID
    instructor_name: str
    starts_at: UTCDateTime
    ends_at: UTCDateTime
    reason: str


class FineOut(OutSchema):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    vehicle_registration: str
    occurred_at: UTCDateTime
    occurred_at_local: str
    amount_paise: int
    offence: str
    challan_number: str
    status: str
    lesson_id: uuid.UUID | None
    instructor_name: str | None
    learner_name: str | None
    queue_status: str | None = None
    queue_resolution: str | None = None


class QueueItemOut(OutSchema):
    id: uuid.UUID
    kind: str
    severity: str
    title: str
    detail: str
    vehicle_id: uuid.UUID | None
    instructor_id: uuid.UUID | None
    lesson_id: uuid.UUID | None
    fine_id: uuid.UUID | None
    due_on: date | None
    status: str
    created_at: UTCDateTime
    resolved_at: UTCDateTime | None
    resolution: str | None


class OfferOut(OutSchema):
    id: uuid.UUID
    starts_at: UTCDateTime
    expires_at: UTCDateTime
    instructor_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    status: str


class WaitlistEntryOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    learner_name: str
    enrollment_id: uuid.UUID
    starts_at: UTCDateTime
    starts_at_local: str
    lesson_type: str
    status: str
    position: int | None
    lesson_id: uuid.UUID | None
    offer: OfferOut | None


class ClaimOut(OutSchema):
    offer_id: uuid.UUID
    lesson_id: uuid.UUID
    starts_at: UTCDateTime


class JobRunOut(OutSchema):
    run_on: date
    vehicles_checked: int
    alerts_created: int
    offers_expired: int
    offers_passed_on: int
    entries_expired: int


class LessonRefOut(OutSchema):
    id: uuid.UUID
    starts_at: UTCDateTime
    instructor_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    status: str
    flags: list[str]


class InterruptionOut(OutSchema):
    lesson_id: uuid.UUID
    interrupted_at: datetime
    minutes_driven: int
    minutes_credited: int
