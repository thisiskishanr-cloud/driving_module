"""Courses, enrollments and package accounting.

Package accounting functions (`price_next_lesson`, `reserve`, `release`, `consume_reserved`)
are the public API that the lessons module calls *downward*; they must be called while
holding the enrollment row lock (get_enrollment(..., for_update=True)).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select

from app.core.context import Context
from app.core.errors import Conflict, NotFound, RuleViolation
from app.core.principal import Role
from app.core.timeutil import ist_date
from app.modules.courses.models import Course, Enrollment
from app.modules.courses.schemas import CourseCreate, CourseUpdate, EnrollmentCreate
from app.modules.learners import service as learners


# ---- courses ---------------------------------------------------------------------------
def list_courses(ctx: Context, *, include_inactive: bool = False):
    ctx.require("courses.read")
    q = select(Course)
    if not include_inactive:
        q = q.where(Course.is_active.is_(True))
    return ctx.db.scalars(q.order_by(Course.vehicle_type.desc(), Course.code)).all()


def get_course(ctx: Context, course_id: uuid.UUID) -> Course:
    ctx.require("courses.read")
    course = ctx.db.get(Course, course_id)
    if course is None:
        raise NotFound("NOT_FOUND", "Course not found.")
    return course


def create_course(ctx: Context, data: CourseCreate) -> Course:
    ctx.require("courses.write")
    course = Course(**data.model_dump())
    ctx.db.add(course)
    ctx.db.flush()
    return course


def update_course(ctx: Context, course_id: uuid.UUID, data: CourseUpdate) -> Course:
    ctx.require("courses.write")
    course = get_course(ctx, course_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(course, k, v)
    ctx.db.flush()
    return course


# ---- enrollments -----------------------------------------------------------------------
def _visible_enrollments(ctx: Context):
    q = select(Enrollment)
    if ctx.role in (Role.learner, Role.parent):
        ctx.require("courses.enrollments.read_own")
        own = learners.require_own_learner(ctx)
        return q.where(Enrollment.learner_id == own.id)
    ctx.require("courses.enrollments.read")
    return q


def get_enrollment(ctx: Context, enrollment_id: uuid.UUID, *, for_update: bool = False) -> Enrollment:
    q = _visible_enrollments(ctx).where(Enrollment.id == enrollment_id)
    if for_update:
        q = q.with_for_update(of=Enrollment).execution_options(populate_existing=True)
    enrollment = ctx.db.scalar(q)
    if enrollment is None:
        raise NotFound("NOT_FOUND", "Enrollment not found.")
    return enrollment


def list_enrollments(ctx: Context, *, learner_id: uuid.UUID | None = None, status: str | None = None):
    q = _visible_enrollments(ctx)
    if learner_id:
        q = q.where(Enrollment.learner_id == learner_id)
    if status:
        q = q.where(Enrollment.status == status)
    return ctx.db.scalars(q.order_by(Enrollment.enrolled_at.desc())).all()


def enroll(ctx: Context, data: EnrollmentCreate) -> Enrollment:
    ctx.require("courses.enrollments.write")
    learner = learners.get_learner(ctx, data.learner_id)
    course = get_course(ctx, data.course_id)
    if not course.is_active:
        raise RuleViolation("COURSE_INACTIVE", "This course is not open for enrollment.")
    learners.validate_age_eligibility(learner.date_of_birth, ist_date(ctx.now), vehicle_type=course.vehicle_type)
    already = ctx.db.scalar(select(func.count()).select_from(Enrollment).where(
        Enrollment.learner_id == learner.id, Enrollment.course_id == course.id, Enrollment.status == "active"))
    if already:
        raise Conflict("ALREADY_ENROLLED", f"{learner.full_name} already has an active {course.name} enrollment.")
    enrollment = Enrollment(learner_id=learner.id, course_id=course.id, status="active", enrolled_at=ctx.now,
                            package_price_paise=course.package_price_paise, lessons_included=course.lesson_count,
                            lessons_reserved=0, lessons_consumed=0)
    ctx.db.add(enrollment)
    ctx.db.flush()
    ctx.db.refresh(enrollment)
    return enrollment


def cancel_enrollment(ctx: Context, enrollment_id: uuid.UUID) -> Enrollment:
    ctx.require("courses.enrollments.write")
    enrollment = get_enrollment(ctx, enrollment_id, for_update=True)
    if enrollment.status != "active":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Enrollment is already {enrollment.status}.")
    if enrollment.lessons_reserved:
        raise RuleViolation("ENROLLMENT_HAS_BOOKINGS", "Cancel the booked lessons first.",
                            details={"lessons_reserved": enrollment.lessons_reserved})
    enrollment.status = "cancelled"
    ctx.db.flush()
    return enrollment


# ---- package accounting (called by lessons, under the enrollment row lock) -------------
@dataclass(frozen=True)
class LessonPricing:
    covered_by_package: bool
    is_extra: bool
    price_paise: int


def price_next_lesson(enrollment: Enrollment) -> LessonPricing:
    course = enrollment.course
    if course.billing_mode == "per_lesson":
        return LessonPricing(covered_by_package=False, is_extra=False, price_paise=course.per_lesson_price_paise)
    if enrollment.lessons_remaining > 0:
        return LessonPricing(covered_by_package=True, is_extra=False, price_paise=0)
    return LessonPricing(covered_by_package=False, is_extra=True, price_paise=course.extra_lesson_price_paise)


def reserve(enrollment: Enrollment) -> None:
    enrollment.lessons_reserved += 1


def release(enrollment: Enrollment, *, consumed: bool, ctx: Context) -> None:
    """A reserved package lesson leaves 'reserved': either consumed or handed back."""
    enrollment.lessons_reserved -= 1
    if consumed:
        enrollment.lessons_consumed += 1
        if enrollment.lessons_left_to_take == 0 and enrollment.course_completed_at is None:
            enrollment.course_completed_at = ctx.now
