from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import EmailStr, Field

from app.core.schemas import OutSchema, Schema, UTCDateTime

Gender = Literal["female", "male", "other"]


class LearnerLoginIn(Schema):
    email: EmailStr
    password: str = Field(min_length=8)


class LearnerCreate(Schema):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^\+?[0-9 ]{10,15}$")
    email: EmailStr | None = None
    gender: Gender
    date_of_birth: date | None = None
    address: str | None = None
    learner_licence_number: str | None = None
    requires_woman_instructor: bool = False
    prefers_woman_instructor: bool = False
    notes: str | None = None
    login: LearnerLoginIn | None = Field(None, description="Optionally create a learner portal account")


class LearnerUpdate(Schema):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ]{10,15}$")
    email: EmailStr | None = None
    address: str | None = None
    learner_licence_number: str | None = None
    requires_woman_instructor: bool | None = None
    prefers_woman_instructor: bool | None = None
    notes: str | None = None


class CourseReviewIn(Schema):
    rating: int = Field(ge=1, le=5)
    text: str = Field(min_length=1, max_length=2000)


class LearnerOut(OutSchema):
    id: uuid.UUID
    branch_id: uuid.UUID
    user_id: uuid.UUID | None
    full_name: str
    phone: str
    email: str | None
    gender: str
    date_of_birth: date | None
    address: str | None
    learner_licence_number: str | None
    requires_woman_instructor: bool
    prefers_woman_instructor: bool
    notes: str | None
    course_review_rating: int | None = None
    course_review_text: str | None = None
    course_review_at: UTCDateTime | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class NotificationOut(OutSchema):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    related_id: uuid.UUID | None
    read_at: UTCDateTime | None
    created_at: UTCDateTime
