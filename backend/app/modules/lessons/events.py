"""Public events of the lessons module. `event_type` strings are a stable contract."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import ClassVar

from app.core.events import DomainEvent


class _LessonEvent(DomainEvent):
    aggregate_type: ClassVar[str] = "lesson"

    learner_id: uuid.UUID
    enrollment_id: uuid.UUID
    instructor_id: uuid.UUID
    instructor_name: str
    vehicle_id: uuid.UUID | None          # None for theory/simulator lessons
    vehicle_registration: str | None
    lesson_type: str = "on_road"
    course_name: str
    starts_at: datetime
    ends_at: datetime
    pickup: bool


class LessonBooked(_LessonEvent):
    event_type: ClassVar[str] = "lessons.LessonBooked"
    is_extra: bool
    price_paise: int


class LessonCancelled(_LessonEvent):
    event_type: ClassVar[str] = "lessons.LessonCancelled"
    refunded: bool
    reason: str | None


class LessonCompleted(_LessonEvent):
    event_type: ClassVar[str] = "lessons.LessonCompleted"
    lessons_remaining: int | None


class LessonNoShow(_LessonEvent):
    event_type: ClassVar[str] = "lessons.LessonNoShow"
    lessons_remaining: int | None


class LessonReassigned(_LessonEvent):
    """The lesson keeps its time; its vehicle and/or instructor changed (breakdown, absence)."""
    event_type: ClassVar[str] = "lessons.LessonReassigned"
    previous_instructor_id: uuid.UUID
    previous_vehicle_id: uuid.UUID | None
    reason: str


def lesson_fields(lesson) -> dict:
    return dict(aggregate_id=lesson.id, learner_id=lesson.learner_id, enrollment_id=lesson.enrollment_id,
                instructor_id=lesson.instructor_id, instructor_name=lesson.instructor.full_name,
                vehicle_id=lesson.vehicle_id,
                vehicle_registration=lesson.vehicle.registration_number if lesson.vehicle else None,
                lesson_type=lesson.lesson_type,
                course_name=lesson.course.name, starts_at=lesson.starts_at, ends_at=lesson.ends_at,
                pickup=lesson.pickup)
