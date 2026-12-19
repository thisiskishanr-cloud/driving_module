"""Scheduling resources (Instructor, Vehicle) and the Lesson itself.

Hard rules enforced by PostgreSQL, independent of application code:
  * ex_lessons_instructor_overlap / ex_lessons_vehicle_overlap / ex_lessons_learner_overlap
      GiST exclusion constraints over `slot` = tstzrange(block_start, block_end) for every
      *active* lesson (scheduled/completed/no_show, not soft-deleted). block_* include the
      pickup travel buffer, so travel time is protected too.
  * ck_lessons_operating_hours   lesson lies within 06:00–20:00 Asia/Kolkata on one day.
  * fk_lessons_course_vehicle_type + fk_lessons_vehicle_vehicle_type
      composite FKs (course_id, vehicle_type) and (vehicle_id, vehicle_type): the vehicle's
      type must equal the course's type.
  * fk_lessons_enrollment_learner_course  the lesson's learner/course match its enrollment.
  * fk_lessons_instructor_gender + ck_lessons_woman_instructor_required
      a lesson that requires a woman instructor can only reference a female instructor.
  * ck_vehicles_car_dual_control  training cars must be dual-control.
  * ck_lessons_lesson_type_valid + ck_lessons_vehicle_matches_lesson_type
      theory/simulator lessons hold no vehicle; on-road lessons and driving tests always do.
  * ck_lessons_pickup_on_road_only  pickups exist only for on-road lessons.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSTZRANGE, UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import BaseModel
from app.modules.courses.models import Course, Enrollment
from app.modules.learners.models import Learner

ACTIVE_STATUSES = ("scheduled", "completed", "no_show")
ACTIVE_LESSON_SQL = "status IN ('scheduled','completed','no_show') AND deleted_at IS NULL"
IST_ZONE = "Asia/Kolkata"

# on_road: a practical lesson on a training vehicle. theory/simulator: classroom work, no vehicle.
# driving_test: the RTO test slot, reserved by `reserve_test_slot` so the practised vehicle is blocked.
LESSON_TYPES = ("on_road", "theory", "simulator", "driving_test")
VEHICLE_FREE_LESSON_TYPES = ("theory", "simulator")


class Instructor(BaseModel):
    __tablename__ = "instructors"

    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20))
    gender: Mapped[str] = mapped_column(String(10))
    licence_number: Mapped[str] = mapped_column(String(40))
    licence_expires_on: Mapped[date] = mapped_column(Date)
    teaches: Mapped[list[str]] = mapped_column(ARRAY(String(20)))   # vehicle types
    shift_start: Mapped[time] = mapped_column(Time)                  # IST wall clock
    shift_end: Mapped[time] = mapped_column(Time)
    weekly_off: Mapped[int | None] = mapped_column(SmallInteger)     # 0=Mon … 6=Sun
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (
        UniqueConstraint("id", "gender", name="uq_instructors_id_gender"),
        CheckConstraint("gender IN ('female','male','other')", name="gender_valid"),
        CheckConstraint("shift_end > shift_start", name="shift_order"),
        CheckConstraint("weekly_off IS NULL OR weekly_off BETWEEN 0 AND 6", name="weekly_off_valid"),
        CheckConstraint("teaches <@ ARRAY['car','two_wheeler']::varchar[] AND cardinality(teaches) > 0",
                        name="teaches_valid"),
    )


class Vehicle(BaseModel):
    __tablename__ = "vehicles"

    registration_number: Mapped[str] = mapped_column(String(20), unique=True)
    make_model: Mapped[str] = mapped_column(String(100))
    vehicle_type: Mapped[str] = mapped_column(String(20))
    dual_control: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    transmission: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    insurance_expires_on: Mapped[date] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (
        UniqueConstraint("id", "vehicle_type", name="uq_vehicles_id_vehicle_type"),
        CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="vehicle_type_valid"),
        CheckConstraint("vehicle_type <> 'car' OR dual_control", name="car_dual_control"),
        CheckConstraint("transmission IN ('manual','automatic')", name="transmission_valid"),
    )


class Lesson(BaseModel):
    __tablename__ = "lessons"

    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    lesson_type: Mapped[str] = mapped_column(String(20), default="on_road", server_default="on_road")
    # Denormalised for DB-level enforcement through composite foreign keys:
    vehicle_type: Mapped[str] = mapped_column(String(20))
    instructor_gender: Mapped[str] = mapped_column(String(10))
    requires_woman_instructor: Mapped[bool] = mapped_column(Boolean)

    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    # Resource blocking window: equals the lesson, widened by travel buffers for pickups.
    block_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    block_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    slot = mapped_column(TSTZRANGE, Computed("tstzrange(block_start, block_end, '[)')", persisted=True))

    pickup: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    pickup_address: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(20), default="scheduled", server_default="scheduled")
    covered_by_package: Mapped[bool] = mapped_column(Boolean)
    is_extra: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    price_paise: Mapped[int] = mapped_column(Integer)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    refunded: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    flags: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, server_default="{}")

    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    instructor_notes: Mapped[str | None] = mapped_column(Text)

    learner: Mapped[Learner] = relationship(lazy="joined", innerjoin=True, foreign_keys=[learner_id])
    instructor: Mapped[Instructor] = relationship(
        lazy="joined", innerjoin=True, primaryjoin="Lesson.instructor_id == Instructor.id",
        foreign_keys=[instructor_id])
    vehicle: Mapped[Vehicle | None] = relationship(
        lazy="joined", primaryjoin="Lesson.vehicle_id == Vehicle.id", foreign_keys=[vehicle_id])
    course: Mapped[Course] = relationship(
        lazy="joined", innerjoin=True, primaryjoin="Lesson.course_id == Course.id", foreign_keys=[course_id])
    enrollment: Mapped[Enrollment] = relationship(
        lazy="select", primaryjoin="Lesson.enrollment_id == Enrollment.id", foreign_keys=[enrollment_id])

    __table_args__ = (
        ExcludeConstraint(("instructor_id", "="), ("slot", "&&"), name="ex_lessons_instructor_overlap",
                          using="gist", where=text(ACTIVE_LESSON_SQL)),
        ExcludeConstraint(("vehicle_id", "="), ("slot", "&&"), name="ex_lessons_vehicle_overlap",
                          using="gist", where=text(ACTIVE_LESSON_SQL)),
        ExcludeConstraint(("learner_id", "="), ("slot", "&&"), name="ex_lessons_learner_overlap",
                          using="gist", where=text(ACTIVE_LESSON_SQL)),
        ForeignKeyConstraint(["enrollment_id", "learner_id", "course_id"],
                             ["enrollments.id", "enrollments.learner_id", "enrollments.course_id"],
                             name="fk_lessons_enrollment_learner_course"),
        ForeignKeyConstraint(["course_id", "vehicle_type"], ["courses.id", "courses.vehicle_type"],
                             name="fk_lessons_course_vehicle_type"),
        ForeignKeyConstraint(["vehicle_id", "vehicle_type"], ["vehicles.id", "vehicles.vehicle_type"],
                             name="fk_lessons_vehicle_vehicle_type"),
        ForeignKeyConstraint(["instructor_id", "instructor_gender"], ["instructors.id", "instructors.gender"],
                             name="fk_lessons_instructor_gender"),
        CheckConstraint("NOT requires_woman_instructor OR instructor_gender = 'female'",
                        name="woman_instructor_required"),
        CheckConstraint(
            f"(starts_at AT TIME ZONE '{IST_ZONE}')::date = (ends_at AT TIME ZONE '{IST_ZONE}')::date "
            f"AND (starts_at AT TIME ZONE '{IST_ZONE}')::time >= '06:00' "
            f"AND (ends_at AT TIME ZONE '{IST_ZONE}')::time <= '20:00'", name="operating_hours"),
        CheckConstraint("ends_at = starts_at + make_interval(mins => duration_minutes)", name="duration_matches"),
        CheckConstraint("block_start <= starts_at AND block_end >= ends_at", name="block_covers_lesson"),
        CheckConstraint("status IN ('scheduled','completed','cancelled','no_show')", name="status_valid"),
        CheckConstraint("price_paise >= 0", name="price_non_negative"),
        CheckConstraint("NOT (covered_by_package AND is_extra)", name="extra_not_covered"),
        CheckConstraint("pickup = (pickup_address IS NOT NULL)", name="pickup_address_present"),
        CheckConstraint("lesson_type IN ('on_road','theory','simulator','driving_test')",
                        name="lesson_type_valid"),
        CheckConstraint("(vehicle_id IS NULL) = (lesson_type IN ('theory','simulator'))",
                        name="vehicle_matches_lesson_type"),
        CheckConstraint("NOT pickup OR lesson_type = 'on_road'", name="pickup_on_road_only"),
        Index("ix_lessons_starts_at", "starts_at"),
    )
