from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import BaseModel
from app.modules.learners.models import Learner

VEHICLE_TYPES = ("car", "two_wheeler")
BILLING_MODES = ("package", "per_lesson")


class Course(BaseModel):
    __tablename__ = "courses"

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    vehicle_type: Mapped[str] = mapped_column(String(20))
    billing_mode: Mapped[str] = mapped_column(String(20))
    lesson_count: Mapped[int | None] = mapped_column(Integer)          # package only
    lesson_minutes: Mapped[int] = mapped_column(Integer)
    package_price_paise: Mapped[int | None] = mapped_column(Integer)   # package only
    per_lesson_price_paise: Mapped[int | None] = mapped_column(Integer)  # per_lesson only
    extra_lesson_price_paise: Mapped[int] = mapped_column(Integer)     # package lessons beyond lesson_count
    includes_licence_test: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    max_upcoming_bookings: Mapped[int] = mapped_column(Integer, default=4, server_default="4")
    max_lessons_per_day: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (
        UniqueConstraint("branch_id", "code", name="uq_courses_branch_id_code"),
        # Target of lessons' composite FK: proves at DB level that a lesson's vehicle type == its course's.
        UniqueConstraint("id", "vehicle_type", name="uq_courses_id_vehicle_type"),
        CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="vehicle_type_valid"),
        CheckConstraint(
            "(billing_mode = 'package' AND lesson_count > 0 AND package_price_paise >= 0 "
            "AND per_lesson_price_paise IS NULL) OR "
            "(billing_mode = 'per_lesson' AND lesson_count IS NULL AND package_price_paise IS NULL "
            "AND per_lesson_price_paise >= 0)", name="billing_shape"),
        CheckConstraint("lesson_minutes BETWEEN 15 AND 180 AND lesson_minutes % 15 = 0", name="lesson_minutes_valid"),
        CheckConstraint("extra_lesson_price_paise >= 0", name="extra_price_non_negative"),
        CheckConstraint("max_upcoming_bookings > 0 AND max_lessons_per_day > 0", name="caps_positive"),
    )


class Enrollment(BaseModel):
    __tablename__ = "enrollments"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("courses.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Snapshots taken at enrollment: later course edits never change what the learner bought.
    package_price_paise: Mapped[int | None] = mapped_column(Integer)
    lessons_included: Mapped[int | None] = mapped_column(Integer)
    # Package usage counters, maintained in the same transaction as lesson state changes
    # (under a row lock on the enrollment). Only lessons covered by the package count here;
    # extra / pay-per-lesson lessons are billed individually.
    lessons_reserved: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lessons_consumed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    course_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    course: Mapped[Course] = relationship(lazy="joined", innerjoin=True)
    learner: Mapped[Learner] = relationship(lazy="joined", innerjoin=True)

    __table_args__ = (
        UniqueConstraint("id", "learner_id", "course_id", name="uq_enrollments_id_learner_id_course_id"),
        Index("uq_enrollments_one_active_per_course", "learner_id", "course_id", unique=True,
              postgresql_where=text("status = 'active' AND deleted_at IS NULL")),
        CheckConstraint("status IN ('active','completed','cancelled')", name="status_valid"),
        CheckConstraint("lessons_reserved >= 0 AND lessons_consumed >= 0", name="counters_non_negative"),
        # The package can never be over-used, whatever the application does.
        CheckConstraint("lessons_included IS NULL OR lessons_reserved + lessons_consumed <= lessons_included",
                        name="package_not_overdrawn"),
    )

    # --- countdown (computed, never stored) ---
    @property
    def lessons_remaining(self) -> int | None:
        """Package lessons still available to book."""
        if self.lessons_included is None:
            return None
        return self.lessons_included - self.lessons_consumed - self.lessons_reserved

    @property
    def lessons_left_to_take(self) -> int | None:
        """Package lessons not yet taken (includes ones already booked)."""
        if self.lessons_included is None:
            return None
        return self.lessons_included - self.lessons_consumed
