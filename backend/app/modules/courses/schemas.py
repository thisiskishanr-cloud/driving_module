from __future__ import annotations

import uuid
from typing import Literal

from pydantic import Field, computed_field, model_validator

from app.core.money import format_inr
from app.core.schemas import OutSchema, Schema, UTCDateTime

VehicleType = Literal["car", "two_wheeler"]
BillingMode = Literal["package", "per_lesson"]


class CourseCreate(Schema):
    code: str = Field(pattern=r"^[A-Z0-9_]{2,40}$")
    name: str = Field(min_length=2, max_length=200)
    vehicle_type: VehicleType
    billing_mode: BillingMode
    lesson_count: int | None = Field(None, gt=0)
    lesson_minutes: int = Field(ge=15, le=180, multiple_of=15)
    package_price_paise: int | None = Field(None, ge=0)
    per_lesson_price_paise: int | None = Field(None, ge=0)
    extra_lesson_price_paise: int = Field(ge=0)
    includes_licence_test: bool = False
    max_upcoming_bookings: int = Field(4, gt=0, le=50)
    max_lessons_per_day: int = Field(1, gt=0, le=4)

    @model_validator(mode="after")
    def _billing_shape(self):
        if self.billing_mode == "package":
            if self.lesson_count is None or self.package_price_paise is None or self.per_lesson_price_paise is not None:
                raise ValueError("package courses need lesson_count and package_price_paise, no per_lesson_price_paise")
        else:
            if (self.per_lesson_price_paise is None or self.lesson_count is not None
                    or self.package_price_paise is not None):
                raise ValueError("per_lesson courses need per_lesson_price_paise only")
        return self


class CourseUpdate(Schema):
    name: str | None = Field(None, min_length=2, max_length=200)
    extra_lesson_price_paise: int | None = Field(None, ge=0)
    max_upcoming_bookings: int | None = Field(None, gt=0, le=50)
    max_lessons_per_day: int | None = Field(None, gt=0, le=4)
    is_active: bool | None = None


class CourseOut(OutSchema):
    id: uuid.UUID
    code: str
    name: str
    vehicle_type: str
    billing_mode: str
    lesson_count: int | None
    lesson_minutes: int
    package_price_paise: int | None
    per_lesson_price_paise: int | None
    extra_lesson_price_paise: int
    includes_licence_test: bool
    max_upcoming_bookings: int
    max_lessons_per_day: int
    is_active: bool

    @computed_field
    @property
    def price_display(self) -> str:
        if self.billing_mode == "package":
            return f"{format_inr(self.package_price_paise)} ({self.lesson_count} × {self.lesson_minutes} min)"
        return f"{format_inr(self.per_lesson_price_paise)} per lesson ({self.lesson_minutes} min)"

    @computed_field
    @property
    def extra_lesson_price_display(self) -> str:
        return format_inr(self.extra_lesson_price_paise)


class EnrollmentCreate(Schema):
    learner_id: uuid.UUID
    course_id: uuid.UUID


class EnrollmentOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    learner_name: str
    course: CourseOut
    status: str
    enrolled_at: UTCDateTime
    package_price_paise: int | None
    lessons_included: int | None
    lessons_reserved: int
    lessons_consumed: int
    lessons_remaining: int | None
    lessons_left_to_take: int | None
    course_completed_at: UTCDateTime | None

    @computed_field
    @property
    def package_price_display(self) -> str | None:
        return format_inr(self.package_price_paise)

    @computed_field
    @property
    def countdown_display(self) -> str:
        if self.lessons_included is None:
            return f"Pay per lesson · {self.lessons_consumed} taken"
        return (f"{self.lessons_left_to_take} of {self.lessons_included} lessons left "
                f"({self.lessons_reserved} booked, {self.lessons_remaining} to book)")

    @classmethod
    def build(cls, e) -> EnrollmentOut:
        return cls.model_validate({
            **{k: getattr(e, k) for k in ("id", "learner_id", "status", "enrolled_at", "package_price_paise",
                                           "lessons_included", "lessons_reserved", "lessons_consumed",
                                           "lessons_remaining", "lessons_left_to_take", "course_completed_at")},
            "learner_name": e.learner.full_name,
            "course": CourseOut.model_validate(e.course),
        })
