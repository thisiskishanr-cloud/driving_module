from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.core.schemas import InDateTime, OutSchema, Schema, UTCDateTime
from app.modules.lessons.schemas import LessonOut

Source = Literal["call", "walk_in", "whatsapp"]
WomanPreference = Literal["required", "preferred", "none"]
EnquiryStatus = Literal["new", "contacted", "trial_booked", "enrolled", "lost"]
Gender = Literal["female", "male", "other"]
DocType = Literal["id_proof", "address_proof", "photos"]
DocStatus = Literal["pending", "collected"]


def _normalize_source(v: object) -> object:
    if isinstance(v, str):
        norm = v.strip().lower().replace("-", "_")
        return norm
    return v


class EnquiryCreate(Schema):
    name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^\+?[0-9 -]{10,18}$")
    source: Source
    course_id: uuid.UUID
    preferred_time: str | None = Field(None, max_length=200)
    pickup_needed: bool = False
    pickup_address: str | None = Field(None, max_length=500)
    woman_instructor_preference: WomanPreference = "none"
    consent_to_message: bool = False
    notes: str | None = Field(None, max_length=2000)
    gender: Gender | None = None
    email: EmailStr | None = None
    date_of_birth: date | None = None
    address: str | None = Field(None, max_length=500)

    @field_validator("source", mode="before")
    @classmethod
    def _clean_source(cls, v: object) -> object:
        return _normalize_source(v)


class EnquiryUpdate(Schema):
    name: str | None = Field(None, min_length=2, max_length=200)
    preferred_time: str | None = Field(None, max_length=200)
    pickup_needed: bool | None = None
    pickup_address: str | None = Field(None, max_length=500)
    woman_instructor_preference: WomanPreference | None = None
    consent_to_message: bool | None = None
    notes: str | None = Field(None, max_length=2000)
    gender: Gender | None = None
    email: EmailStr | None = None
    date_of_birth: date | None = None
    address: str | None = Field(None, max_length=500)


class EnquiryMergeIn(Schema):
    name: str | None = Field(None, min_length=2, max_length=200)
    source: Source | None = None
    course_id: uuid.UUID | None = None
    preferred_time: str | None = Field(None, max_length=200)
    pickup_needed: bool | None = None
    pickup_address: str | None = Field(None, max_length=500)
    woman_instructor_preference: WomanPreference | None = None
    consent_to_message: bool | None = None
    notes: str | None = Field(None, max_length=2000)
    gender: Gender | None = None
    email: EmailStr | None = None
    date_of_birth: date | None = None
    address: str | None = Field(None, max_length=500)

    @field_validator("source", mode="before")
    @classmethod
    def _clean_source(cls, v: object) -> object:
        return _normalize_source(v)


class TransitionStatusIn(Schema):
    status: EnquiryStatus
    lost_reason: str | None = Field(None, max_length=500)
    date_of_birth: date | None = None


class BookTrialIn(Schema):
    starts_at: InDateTime = Field(description="ISO-8601. With offset, or naive = IST wall-clock time.")
    instructor_id: uuid.UUID | None = Field(None, description="Omit to auto-assign")
    vehicle_id: uuid.UUID | None = Field(None, description="Omit to auto-assign")
    pickup: bool | None = Field(None, description="Defaults to the enquiry's pickup_needed flag")
    pickup_address: str | None = Field(None, max_length=500)


class ConvertEnquiryIn(Schema):
    date_of_birth: date | None = None
    gender: Gender | None = None
    email: EmailStr | None = None
    address: str | None = Field(None, max_length=500)


class DocumentUpdateIn(Schema):
    status: DocStatus
    notes: str | None = Field(None, max_length=500)


class DocumentOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    doc_type: DocType
    status: DocStatus
    collected_at: UTCDateTime | None
    notes: str | None


class CourseSummaryOut(OutSchema):
    id: uuid.UUID
    code: str
    name: str
    vehicle_type: str
    lesson_minutes: int


class EnquiryOut(OutSchema):
    id: uuid.UUID
    branch_id: uuid.UUID
    name: str
    phone: str
    source: str
    course_id: uuid.UUID
    course: CourseSummaryOut
    preferred_time: str | None
    pickup_needed: bool
    pickup_address: str | None
    woman_instructor_preference: str
    consent_to_message: bool
    status: str
    lost_reason: str | None
    notes: str | None
    gender: str | None
    email: str | None
    date_of_birth: date | None
    address: str | None
    learner_id: uuid.UUID | None
    enrollment_id: uuid.UUID | None
    trial_lesson_id: uuid.UUID | None
    converted_at: UTCDateTime | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class EnquiryConvertOut(OutSchema):
    enquiry: EnquiryOut
    learner_id: uuid.UUID
    enrollment_id: uuid.UUID
    created_learner: bool
    created_enrollment: bool
    documents: list[DocumentOut]
    login_email: str | None = None
    temp_password: str | None = None


class BookTrialOut(OutSchema):
    enquiry: EnquiryOut
    lesson: LessonOut
