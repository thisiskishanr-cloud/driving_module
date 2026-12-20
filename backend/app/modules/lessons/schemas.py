from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import EmailStr, Field, model_validator

from app.core.money import format_inr
from app.core.schemas import InDateTime, OutSchema, Schema, UTCDateTime, ist_iso
from app.core.timeutil import fmt_ist
from app.modules.lessons import rules

VehicleType = Literal["car", "two_wheeler"]
# Bookable through POST /lessons. 'driving_test' slots are reserved by the licence module through
# service.reserve_test_slot, never booked directly.
BookableLessonType = Literal["on_road", "theory", "simulator"]


# ---- resources -------------------------------------------------------------------------
class InstructorLoginIn(Schema):
    email: EmailStr
    password: str = Field(min_length=8)


class InstructorCreate(Schema):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^\+?[0-9 ]{10,15}$")
    gender: Literal["female", "male", "other"]
    licence_number: str = Field(min_length=4, max_length=40)
    licence_expires_on: date
    teaches: list[VehicleType] = Field(min_length=1)
    shift_start: time
    shift_end: time
    weekly_off: int | None = Field(None, ge=0, le=6)
    user_id: uuid.UUID | None = None
    login: InstructorLoginIn | None = Field(None, description="Optionally create an instructor portal account")

    @model_validator(mode="after")
    def _shift(self):
        if self.shift_end <= self.shift_start:
            raise ValueError("shift_end must be after shift_start")
        return self


class InstructorUpdate(Schema):
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ]{10,15}$")
    licence_number: str | None = None
    licence_expires_on: date | None = None
    teaches: list[VehicleType] | None = Field(None, min_length=1)
    shift_start: time | None = None
    shift_end: time | None = None
    weekly_off: int | None = Field(None, ge=0, le=6)
    is_active: bool | None = None


class InstructorOut(OutSchema):
    id: uuid.UUID
    full_name: str
    phone: str
    gender: str
    licence_number: str
    licence_expires_on: date
    teaches: list[str]
    shift_start: time
    shift_end: time
    weekly_off: int | None
    is_active: bool
    user_id: uuid.UUID | None


class VehicleCreate(Schema):
    registration_number: str = Field(pattern=r"^[A-Z]{2} ?[0-9]{1,2} ?[A-Z]{0,3} ?[0-9]{1,4}$")
    make_model: str = Field(min_length=2, max_length=100)
    vehicle_type: VehicleType
    dual_control: bool = False
    transmission: Literal["manual", "automatic"] = "manual"
    insurance_expires_on: date


class VehicleUpdate(Schema):
    make_model: str | None = None
    insurance_expires_on: date | None = None
    is_active: bool | None = None


class VehicleOut(OutSchema):
    id: uuid.UUID
    registration_number: str
    make_model: str
    vehicle_type: str
    dual_control: bool
    transmission: str
    insurance_expires_on: date
    is_active: bool


# ---- lessons ---------------------------------------------------------------------------
class BookLessonIn(Schema):
    enrollment_id: uuid.UUID
    starts_at: InDateTime = Field(description="ISO-8601. With offset, or naive = IST wall-clock time.")
    instructor_id: uuid.UUID | None = Field(None, description="Omit to auto-assign")
    vehicle_id: uuid.UUID | None = Field(None, description="Omit to auto-assign")
    pickup: bool = False
    pickup_address: str | None = Field(None, max_length=500)
    lesson_type: BookableLessonType = Field(
        "on_road", description="theory/simulator lessons use no vehicle and cannot have a pickup")

    @model_validator(mode="after")
    def _pickup(self):
        if self.lesson_type != "on_road":
            if self.pickup:
                raise ValueError("pickup is only available for on-road lessons")
            if self.vehicle_id is not None:
                raise ValueError("theory/simulator lessons do not use a vehicle")
        if self.pickup and not (self.pickup_address or "").strip():
            raise ValueError("pickup_address is required for pickup lessons")
        if not self.pickup:
            self.pickup_address = None
        return self


class CancelIn(Schema):
    reason: str | None = Field(None, max_length=500)


class CompleteIn(Schema):
    notes: str | None = Field(None, max_length=2000)


class Ref(OutSchema):
    id: uuid.UUID
    name: str


class InstructorRef(Ref):
    gender: str


class VehicleRef(OutSchema):
    id: uuid.UUID
    registration_number: str
    vehicle_type: str


class Countdown(OutSchema):
    server_now: UTCDateTime
    seconds_until_start: int
    free_cancellation_until: UTCDateTime
    cancellation_outcome_now: Literal["refund", "consumed", "not_cancellable"]


class LessonOut(OutSchema):
    id: uuid.UUID
    enrollment_id: uuid.UUID
    learner: Ref
    course: Ref
    instructor: InstructorRef
    vehicle: VehicleRef | None
    lesson_type: str
    starts_at: UTCDateTime
    ends_at: UTCDateTime
    starts_at_local: str
    ends_at_local: str
    display_time: str
    block_start: UTCDateTime
    block_end: UTCDateTime
    duration_minutes: int
    pickup: bool
    pickup_address: str | None
    status: str
    covered_by_package: bool
    is_extra: bool
    price_paise: int
    price_display: str
    consumed: bool
    refunded: bool
    flags: list[str]
    cancelled_at: UTCDateTime | None
    cancellation_reason: str | None
    completed_at: UTCDateTime | None
    instructor_notes: str | None
    countdown: Countdown | None
    assignment_note: str | None = None

    @classmethod
    def build(cls, lesson, now: datetime, note: str | None = None) -> LessonOut:
        countdown = None
        if lesson.status == "scheduled":
            countdown = Countdown(
                server_now=now, seconds_until_start=int((lesson.starts_at - now).total_seconds()),
                free_cancellation_until=lesson.starts_at - rules.FREE_CANCELLATION_WINDOW,
                cancellation_outcome_now=rules.cancellation_outcome(lesson.starts_at, now))
        return cls(
            id=lesson.id, enrollment_id=lesson.enrollment_id,
            learner=Ref(id=lesson.learner.id, name=lesson.learner.full_name),
            course=Ref(id=lesson.course.id, name=lesson.course.name),
            instructor=InstructorRef(id=lesson.instructor.id, name=lesson.instructor.full_name,
                                     gender=lesson.instructor.gender),
            vehicle=VehicleRef.model_validate(lesson.vehicle) if lesson.vehicle else None,
            lesson_type=lesson.lesson_type,
            starts_at=lesson.starts_at, ends_at=lesson.ends_at,
            starts_at_local=ist_iso(lesson.starts_at), ends_at_local=ist_iso(lesson.ends_at),
            display_time=fmt_ist(lesson.starts_at),
            block_start=lesson.block_start, block_end=lesson.block_end, duration_minutes=lesson.duration_minutes,
            pickup=lesson.pickup, pickup_address=lesson.pickup_address, status=lesson.status,
            covered_by_package=lesson.covered_by_package, is_extra=lesson.is_extra, price_paise=lesson.price_paise,
            price_display=format_inr(lesson.price_paise) if lesson.price_paise else "Included in package",
            consumed=lesson.consumed, refunded=lesson.refunded, flags=list(lesson.flags or []),
            cancelled_at=lesson.cancelled_at, cancellation_reason=lesson.cancellation_reason,
            completed_at=lesson.completed_at, instructor_notes=lesson.instructor_notes,
            countdown=countdown, assignment_note=note)


class SlotOut(OutSchema):
    starts_at: UTCDateTime
    starts_at_local: str
    instructor: InstructorRef
    vehicle: VehicleRef
    note: str | None


class AvailabilityOut(OutSchema):
    date: date
    enrollment_id: uuid.UUID
    lesson_minutes: int
    pickup: bool
    blocked_reason: str | None
    slots: list[SlotOut]
