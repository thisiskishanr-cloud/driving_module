"""Scheduling engine.

Booking pipeline (all inside one transaction):
  1. permission + record rule (learners may only book their own enrollment)
  2. lock learner row, then enrollment row   -> per-learner caps and package counters are race-free
  3. validate start (future, 15-min grid), compute window from course duration (+ pickup buffers)
  4. operating hours, booking caps
  5. load a snapshot of the day (resources + busy windows), then plan_slot():
       explicit instructor/vehicle -> must satisfy every rule, else that rule's error
       omitted -> auto-assign: hard constraints filter, soft preference orders
  6. price via courses (package / extra / per-lesson), insert inside a SAVEPOINT
       -> PostgreSQL exclusion constraints are the final arbiter for concurrent bookings
  7. update package counters, emit LessonBooked through the outbox
Lock order everywhere: learner -> enrollment -> lesson.

Lesson types: on_road (vehicle), theory / simulator (no vehicle, no pickup) and driving_test.
Driving-test slots are reserved through `reserve_test_slot` (used by the licence module): they go
through the same planner and the same exclusion constraints, so the test vehicle, the accompanying
instructor and the learner are blocked like any lesson. They can only be released or closed
through `release_test_slot` / `close_test_slot`, never through the ordinary cancel/complete calls.
Modules above lessons can refuse bookings synchronously through `policies.register_booking_guard`,
and take vehicles/instructors out of planning through `policies.register_resource_block_provider`.

Disruptions (used by the fleet module): `reassign_lesson` moves a scheduled lesson to another
vehicle and/or instructor through the same planner and the same exclusion constraints;
`interrupt_lesson` closes a lesson that was cut short (breakdown) without consuming it.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import false, func, select, update
from sqlalchemy.exc import IntegrityError

from app.core import users
from app.core.context import Context
from app.core.errors import DomainError, NotFound, RuleViolation, translate_integrity_error
from app.core.models import Base, User
from app.core.principal import Role
from app.core.timeutil import ist_date, ist_datetime, ist_day_bounds, to_ist, to_utc
from app.modules.courses import service as courses
from app.modules.courses.models import Enrollment
from app.modules.learners import service as learners
from app.modules.learners.models import Learner
from app.modules.lessons import policies, rules
from app.modules.lessons.events import (
    LessonBooked,
    LessonCancelled,
    LessonCompleted,
    LessonNoShow,
    LessonReassigned,
    lesson_fields,
)
from app.modules.lessons.models import ACTIVE_STATUSES, VEHICLE_FREE_LESSON_TYPES, Instructor, Lesson, Vehicle
from app.modules.lessons.schemas import BookLessonIn, InstructorCreate, InstructorUpdate, VehicleCreate, VehicleUpdate


# =========================================================================================
# Resources
# =========================================================================================
def instructor_for_user(ctx: Context) -> Instructor | None:
    if ctx.principal.user_id is None:
        return None
    return ctx.db.scalar(select(Instructor).where(Instructor.user_id == ctx.principal.user_id))


def list_instructors(ctx: Context, include_inactive: bool = False):
    ctx.require("lessons.resources.read")
    q = select(Instructor)
    if not include_inactive:
        q = q.where(Instructor.is_active.is_(True))
    return ctx.db.scalars(q.order_by(Instructor.full_name)).all()


def get_instructor(ctx: Context, instructor_id: uuid.UUID) -> Instructor:
    ctx.require("lessons.resources.read")
    obj = ctx.db.get(Instructor, instructor_id)
    if obj is None:
        raise NotFound("NOT_FOUND", "Instructor not found.")
    return obj


def create_instructor(ctx: Context, data: InstructorCreate) -> Instructor:
    ctx.require("lessons.instructors.write")
    user_id = data.user_id
    if data.login is not None:
        user = users.create_user(
            ctx,
            email=data.login.email,
            full_name=data.full_name,
            password=data.login.password,
            role=Role.instructor,
        )
        user_id = user.id
    obj = Instructor(user_id=user_id, **data.model_dump(exclude={"login", "user_id"}))
    ctx.db.add(obj)
    ctx.db.flush()
    return obj


def update_instructor(ctx: Context, instructor_id: uuid.UUID, data: InstructorUpdate) -> Instructor:
    ctx.require("lessons.instructors.write")
    obj = get_instructor(ctx, instructor_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    if obj.shift_end <= obj.shift_start:
        raise RuleViolation("VALIDATION_ERROR", "shift_end must be after shift_start.")
    ctx.db.flush()
    return obj


def delete_instructor(ctx: Context, instructor_id: uuid.UUID) -> None:
    ctx.require("lessons.instructors.write")
    obj = get_instructor(ctx, instructor_id)
    now = ctx.now
    obj.is_active = False

    if obj.user_id is not None:
        user = ctx.db.get(User, obj.user_id)
        if user is not None and user.deleted_at is None:
            user.is_active = False
            user.deleted_at = now
            user.email = f"{user.email}.deleted.{user.id}"[:254]

    scheduled = ctx.db.scalars(
        select(Lesson).where(Lesson.instructor_id == obj.id, Lesson.status == "scheduled")
    ).all()
    for ls in scheduled:
        cancel_lesson(ctx, ls.id, reason="Instructor removed")

    tables = Base.metadata.tables
    for name in ("instructor_absences", "office_queue_items", "slot_offers"):
        if name in tables:
            tbl = tables[name]
            if "instructor_id" in tbl.c and "deleted_at" in tbl.c:
                ctx.db.execute(
                    update(tbl)
                    .where(tbl.c.instructor_id == obj.id, tbl.c.deleted_at.is_(None))
                    .values(deleted_at=now)
                )

    ctx.db.flush()


def list_vehicles(ctx: Context, include_inactive: bool = False):
    ctx.require("lessons.resources.read")
    q = select(Vehicle)
    if not include_inactive:
        q = q.where(Vehicle.is_active.is_(True))
    return ctx.db.scalars(q.order_by(Vehicle.vehicle_type, Vehicle.registration_number)).all()


def get_vehicle(ctx: Context, vehicle_id: uuid.UUID) -> Vehicle:
    ctx.require("lessons.resources.read")
    obj = ctx.db.get(Vehicle, vehicle_id)
    if obj is None:
        raise NotFound("NOT_FOUND", "Vehicle not found.")
    return obj


def create_vehicle(ctx: Context, data: VehicleCreate) -> Vehicle:
    ctx.require("lessons.resources.write")
    obj = Vehicle(**data.model_dump())
    ctx.db.add(obj)
    ctx.db.flush()
    return obj


def update_vehicle(ctx: Context, vehicle_id: uuid.UUID, data: VehicleUpdate) -> Vehicle:
    ctx.require("lessons.resources.write")
    obj = get_vehicle(ctx, vehicle_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    ctx.db.flush()
    return obj


# =========================================================================================
# Planning (shared by booking and availability)
# =========================================================================================
@dataclass
class DaySnapshot:
    day: date
    instructors: list[Instructor]
    vehicles: list[Vehicle]
    busy_instructor: dict[uuid.UUID, list[rules.Busy]] = field(default_factory=lambda: defaultdict(list))
    busy_vehicle: dict[uuid.UUID, list[rules.Busy]] = field(default_factory=lambda: defaultdict(list))
    busy_learner: dict[uuid.UUID, list[rules.Busy]] = field(default_factory=lambda: defaultdict(list))
    # Vehicles / instructors taken out of planning by other modules (policies.resource_blocks).
    blocks: policies.ResourceBlocks = field(default_factory=policies.ResourceBlocks)


def load_day(ctx: Context, branch_id: uuid.UUID, day: date, *,
             exclude_lesson_id: uuid.UUID | None = None) -> DaySnapshot:
    """`exclude_lesson_id` leaves one lesson out of the busy windows (re-planning that lesson)."""
    lo, hi = ist_day_bounds(day)
    pad = rules.PICKUP_BUFFER
    instructors = ctx.db.scalars(select(Instructor).where(Instructor.branch_id == branch_id)
                                 .order_by(Instructor.full_name)).all()
    vehicles = ctx.db.scalars(select(Vehicle).where(Vehicle.branch_id == branch_id)
                              .order_by(Vehicle.registration_number)).all()
    snap = DaySnapshot(day, list(instructors), list(vehicles), blocks=policies.resource_blocks(ctx, branch_id, day))
    rows = ctx.db.execute(
        select(Lesson.id, Lesson.instructor_id, Lesson.vehicle_id, Lesson.learner_id, Lesson.block_start,
               Lesson.block_end)
        .where(Lesson.branch_id == branch_id, Lesson.status.in_(ACTIVE_STATUSES),
               Lesson.block_end > lo - pad, Lesson.block_start < hi + pad)).all()
    for r in rows:
        if r.id == exclude_lesson_id:
            continue
        b = rules.Busy(r.id, r.block_start, r.block_end)
        snap.busy_instructor[r.instructor_id].append(b)
        if r.vehicle_id is not None:
            snap.busy_vehicle[r.vehicle_id].append(b)
        snap.busy_learner[r.learner_id].append(b)
    return snap


@dataclass(frozen=True)
class Plan:
    window: rules.Window
    instructor: Instructor
    vehicle: Vehicle | None     # None for theory/simulator lessons
    note: str | None


def _conflict(code: str, what: str, busy: rules.Busy) -> rules.Violation:
    return rules.Violation(code, f"{what} is already booked at that time.",
                           {"conflicting_lesson_id": str(busy.lesson_id),
                            "busy_from": to_ist(busy.block_start).isoformat(),
                            "busy_until": to_ist(busy.block_end).isoformat()})


def plan_slot(snap: DaySnapshot, *, enrollment: Enrollment, starts_at: datetime, pickup: bool,
              instructor_id: uuid.UUID | None = None, vehicle_id: uuid.UUID | None = None,
              minutes: int | None = None, needs_vehicle: bool = True) -> Plan:
    """Choose (or validate) instructor and vehicle for one slot. Raises DomainError on refusal.

    `minutes` overrides the course's lesson length (driving tests); `needs_vehicle=False` plans an
    instructor only (theory/simulator)."""
    course, learner = enrollment.course, enrollment.learner
    w = rules.lesson_window(starts_at, minutes or course.lesson_minutes, pickup)
    if v := rules.check_operating_hours(w):
        raise v.error()
    if b := rules.find_overlap(snap.busy_learner[learner.id], w):
        raise _conflict("SLOT_CONFLICT_LEARNER", learner.full_name, b).error()

    requires_woman = learner.requires_woman_instructor
    wants_woman = requires_woman or learner.prefers_woman_instructor
    note = None

    def instructor_violation(i: Instructor) -> rules.Violation | None:
        if v := rules.check_instructor(i, vehicle_type=course.vehicle_type, w=w, requires_woman=requires_woman):
            return v
        if b := rules.find_overlap(snap.busy_instructor[i.id], w):
            return _conflict("SLOT_CONFLICT_INSTRUCTOR", i.full_name, b)
        for blk in snap.blocks.instructors.get(i.id, ()):
            if blk.starts_at < w.block_end and w.block_start < blk.ends_at:
                return blk.violation
        return None

    if instructor_id is not None:
        instr = next((i for i in snap.instructors if i.id == instructor_id), None)
        if instr is None:
            raise NotFound("INSTRUCTOR_NOT_FOUND", "Instructor not found in this branch.")
        if v := instructor_violation(instr):
            raise v.error()
        if wants_woman and not requires_woman and instr.gender != "female":
            note = "Learner prefers a woman instructor; a different instructor was chosen explicitly."
    else:
        # Hard constraints filter; the soft preference only orders. Then least-loaded first.
        ordered = sorted(snap.instructors, key=lambda i: (
            0 if (wants_woman and i.gender == "female") else 1, len(snap.busy_instructor[i.id]), i.full_name))
        reasons: dict[str, str] = {}
        instr = None
        for cand in ordered:
            v = instructor_violation(cand)
            if v is None:
                instr = cand
                break
            reasons[cand.full_name] = v.code
        if instr is None:
            raise rules.Violation("NO_INSTRUCTOR_AVAILABLE", "No eligible instructor is free for this slot.",
                                  {"reasons": reasons, "requires_woman_instructor": requires_woman}).error()
        if wants_woman and not requires_woman and instr.gender != "female":
            note = "Preferred a woman instructor, but none was free; assigned the next available instructor."

    def vehicle_violation(v_: Vehicle) -> rules.Violation | None:
        if v := rules.check_vehicle(v_, vehicle_type=course.vehicle_type, w=w):
            return v
        if v := snap.blocks.vehicles.get(v_.id):
            return v
        if b := rules.find_overlap(snap.busy_vehicle[v_.id], w):
            return _conflict("SLOT_CONFLICT_VEHICLE", v_.registration_number, b)
        return None

    if not needs_vehicle:
        return Plan(w, instr, None, note)
    if vehicle_id is not None:
        vehicle = next((v_ for v_ in snap.vehicles if v_.id == vehicle_id), None)
        if vehicle is None:
            raise NotFound("VEHICLE_NOT_FOUND", "Vehicle not found in this branch.")
        if v := vehicle_violation(vehicle):
            raise v.error()
    else:
        ordered_v = sorted(snap.vehicles, key=lambda v_: (len(snap.busy_vehicle[v_.id]), v_.registration_number))
        vreasons: dict[str, str] = {}
        vehicle = None
        for cand in ordered_v:
            v = vehicle_violation(cand)
            if v is None:
                vehicle = cand
                break
            vreasons[cand.registration_number] = v.code
        if vehicle is None:
            raise rules.Violation("NO_VEHICLE_AVAILABLE", "No suitable vehicle is free for this slot.",
                                  {"reasons": vreasons, "vehicle_type": course.vehicle_type}).error()
    return Plan(w, instr, vehicle, note)


def _check_caps(ctx: Context, enrollment: Enrollment, starts_at: datetime) -> rules.Violation | None:
    course = enrollment.course
    upcoming = ctx.db.scalar(select(func.count()).select_from(Lesson).where(
        Lesson.learner_id == enrollment.learner_id, Lesson.status == "scheduled", Lesson.starts_at > ctx.now))
    if upcoming >= course.max_upcoming_bookings:
        return rules.Violation("BOOKING_CAP_REACHED",
                               f"At most {course.max_upcoming_bookings} upcoming lessons may be booked at once.",
                               {"cap": "max_upcoming_bookings", "limit": course.max_upcoming_bookings,
                                "current": upcoming})
    lo, hi = ist_day_bounds(ist_date(starts_at))
    same_day = ctx.db.scalar(select(func.count()).select_from(Lesson).where(
        Lesson.learner_id == enrollment.learner_id, Lesson.status.in_(ACTIVE_STATUSES),
        Lesson.starts_at >= lo, Lesson.starts_at < hi))
    if same_day >= course.max_lessons_per_day:
        return rules.Violation("BOOKING_CAP_REACHED",
                               f"At most {course.max_lessons_per_day} lesson(s) per day for this course.",
                               {"cap": "max_lessons_per_day", "limit": course.max_lessons_per_day,
                                "current": same_day})
    return None


def booking_cap_violation(ctx: Context, enrollment: Enrollment, starts_at: datetime) -> rules.Violation | None:
    """The per-course booking caps, as book_lesson applies them (used for waitlist eligibility)."""
    return _check_caps(ctx, enrollment, starts_at)


# =========================================================================================
# Lesson lifecycle
# =========================================================================================
def _lock_learner(ctx: Context, learner_id: uuid.UUID) -> None:
    ctx.db.execute(select(Learner.id).where(Learner.id == learner_id).with_for_update())


def book_lesson(ctx: Context, data: BookLessonIn, *, trial: bool = False) -> tuple[Lesson, str | None]:
    """`trial` is set only by server code (enquiries' prospect trial drive), never by an API body."""
    ctx.require("lessons.book")
    probe = courses.get_enrollment(ctx, data.enrollment_id)          # applies learner record rule
    _lock_learner(ctx, probe.learner_id)
    enrollment = courses.get_enrollment(ctx, data.enrollment_id, for_update=True)
    if enrollment.status != "active":
        raise RuleViolation("ENROLLMENT_NOT_ACTIVE", f"Enrollment is {enrollment.status}.")
    learners.validate_age_eligibility(
        enrollment.learner.date_of_birth, ist_date(ctx.now), vehicle_type=enrollment.course.vehicle_type
    )

    starts_at = to_utc(data.starts_at)
    if v := rules.check_start(starts_at, ctx.now):
        raise v.error()
    if v := rules.check_operating_hours(rules.lesson_window(starts_at, enrollment.course.lesson_minutes, False)):
        raise v.error()
    policies.run_booking_guards(ctx, policies.BookingRequest(
        learner_id=enrollment.learner_id, enrollment_id=enrollment.id,
        course_vehicle_type=enrollment.course.vehicle_type, lesson_type=data.lesson_type,
        starts_at=starts_at, trial=trial))
    if v := _check_caps(ctx, enrollment, starts_at):
        raise v.error()

    snap = load_day(ctx, enrollment.branch_id, ist_date(starts_at))
    plan = plan_slot(snap, enrollment=enrollment, starts_at=starts_at, pickup=data.pickup,
                     instructor_id=data.instructor_id, vehicle_id=data.vehicle_id,
                     needs_vehicle=data.lesson_type not in VEHICLE_FREE_LESSON_TYPES)
    pricing = courses.price_next_lesson(enrollment)
    course = enrollment.course
    lesson = Lesson(
        branch_id=enrollment.branch_id, enrollment_id=enrollment.id, learner_id=enrollment.learner_id,
        course_id=course.id, instructor_id=plan.instructor.id,
        vehicle_id=plan.vehicle.id if plan.vehicle else None, lesson_type=data.lesson_type,
        vehicle_type=course.vehicle_type, instructor_gender=plan.instructor.gender,
        requires_woman_instructor=enrollment.learner.requires_woman_instructor,
        starts_at=plan.window.starts_at, ends_at=plan.window.ends_at, duration_minutes=course.lesson_minutes,
        block_start=plan.window.block_start, block_end=plan.window.block_end,
        pickup=data.pickup, pickup_address=data.pickup_address, status="scheduled",
        covered_by_package=pricing.covered_by_package, is_extra=pricing.is_extra, price_paise=pricing.price_paise,
        consumed=False, refunded=False,
        flags=(["EXTRA_LESSON"] if pricing.is_extra else []) + (["TRIAL"] if trial else []))
    try:
        with ctx.db.begin_nested():
            ctx.db.add(lesson)
            ctx.db.flush()
    except IntegrityError as exc:  # lost a race: the DB constraint speaks with the same error code
        raise translate_integrity_error(exc) from None

    if pricing.covered_by_package:
        courses.reserve(enrollment)
    ctx.db.flush()
    ctx.emit(LessonBooked(**lesson_fields(lesson), is_extra=lesson.is_extra, price_paise=lesson.price_paise))
    return lesson, plan.note


def _visible_lessons(ctx: Context):
    q = select(Lesson)
    if ctx.can("lessons.read_all"):
        return q
    ctx.require("lessons.read_own")
    if ctx.role == Role.learner:
        own = learners.require_own_learner(ctx)
        return q.where(Lesson.learner_id == own.id)
    if ctx.role == Role.instructor:
        me = instructor_for_user(ctx)
        if me is None:
            raise NotFound("INSTRUCTOR_PROFILE_MISSING", "No instructor profile is linked to this account.")
        return q.where(Lesson.instructor_id == me.id)
    return q.where(false())


def get_lesson(ctx: Context, lesson_id: uuid.UUID, *, for_update: bool = False) -> Lesson:
    q = _visible_lessons(ctx).where(Lesson.id == lesson_id)
    if for_update:
        q = q.with_for_update(of=Lesson).execution_options(populate_existing=True)
    lesson = ctx.db.scalar(q)
    if lesson is None:
        raise NotFound("NOT_FOUND", "Lesson not found.")
    return lesson


def list_lessons(ctx: Context, *, day_from: date | None = None, day_to: date | None = None,
                 instructor_id: uuid.UUID | None = None, learner_id: uuid.UUID | None = None,
                 enrollment_id: uuid.UUID | None = None, status: str | None = None, limit: int = 500):
    q = _visible_lessons(ctx)
    if day_from:
        q = q.where(Lesson.starts_at >= ist_day_bounds(day_from)[0])
    if day_to:
        q = q.where(Lesson.starts_at < ist_day_bounds(day_to)[1])
    if instructor_id:
        q = q.where(Lesson.instructor_id == instructor_id)
    if learner_id:
        q = q.where(Lesson.learner_id == learner_id)
    if enrollment_id:
        q = q.where(Lesson.enrollment_id == enrollment_id)
    if status:
        q = q.where(Lesson.status == status)
    return ctx.db.scalars(q.order_by(Lesson.starts_at).limit(limit)).all()


def _lock_for_transition(ctx: Context, lesson_id: uuid.UUID, *, test_slot: bool = False
                         ) -> tuple[Lesson, Enrollment]:
    """Lock enrollment then lesson (global lock order), re-reading the lesson under lock.

    Driving-test slots belong to the licence workflow: the ordinary cancel/complete/no-show calls
    refuse them (`test_slot=False`), and the test-slot calls refuse ordinary lessons."""
    probe = get_lesson(ctx, lesson_id)
    enrollment = ctx.db.scalar(select(Enrollment).where(Enrollment.id == probe.enrollment_id)
                               .with_for_update(of=Enrollment).execution_options(populate_existing=True))
    lesson = get_lesson(ctx, lesson_id, for_update=True)
    if (lesson.lesson_type == "driving_test") != test_slot:
        if test_slot:
            raise RuleViolation("NOT_A_TEST_SLOT", "This lesson is not a driving-test slot.")
        raise RuleViolation("TEST_SLOT_MANAGED_BY_LICENCE",
                            "Driving-test slots are rebooked or closed from the licence case, not here.",
                            details={"lesson_id": str(lesson.id)})
    if lesson.status != "scheduled":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Lesson is already {lesson.status}.",
                            details={"status": lesson.status})
    return lesson, enrollment


def cancel_lesson(ctx: Context, lesson_id: uuid.UUID, reason: str | None = None) -> Lesson:
    ctx.require("lessons.cancel")
    return _cancel(ctx, lesson_id, reason, test_slot=False)


def _cancel(ctx: Context, lesson_id: uuid.UUID, reason: str | None, *, test_slot: bool) -> Lesson:
    lesson, enrollment = _lock_for_transition(ctx, lesson_id, test_slot=test_slot)
    now = ctx.now  # server clock only
    outcome = rules.cancellation_outcome(lesson.starts_at, now)
    if outcome == "not_cancellable":
        raise RuleViolation("LESSON_ALREADY_STARTED",
                            "A lesson cannot be cancelled once it has started; mark it completed or no-show.")
    refunded = outcome == "refund"
    if lesson.covered_by_package:
        courses.release(enrollment, consumed=not refunded, ctx=ctx)
    lesson.status = "cancelled"
    lesson.cancelled_at = now
    lesson.cancellation_reason = reason
    lesson.refunded = refunded
    lesson.consumed = not refunded
    if not refunded:
        lesson.flags = [*lesson.flags, "LATE_CANCELLATION"]
    ctx.db.flush()
    ctx.emit(LessonCancelled(**lesson_fields(lesson), refunded=refunded, reason=reason))
    return lesson


def _finish(ctx: Context, lesson_id: uuid.UUID, *, no_show: bool, notes: str | None,
            test_slot: bool = False) -> Lesson:
    if not test_slot:
        ctx.require("lessons.complete")
    lesson, enrollment = _lock_for_transition(ctx, lesson_id, test_slot=test_slot)
    now = ctx.now
    if now < lesson.starts_at:
        raise RuleViolation("LESSON_NOT_STARTED", "A lesson can be closed only after its start time.",
                            details={"starts_at": lesson.starts_at.isoformat(), "server_now": now.isoformat()})
    if lesson.covered_by_package:
        courses.release(enrollment, consumed=True, ctx=ctx)
    lesson.status = "no_show" if no_show else "completed"
    lesson.completed_at = now
    lesson.consumed = True
    lesson.instructor_notes = notes
    if no_show:
        lesson.flags = [*lesson.flags, "NO_SHOW"]
    ctx.db.flush()
    evt = LessonNoShow if no_show else LessonCompleted
    ctx.emit(evt(**lesson_fields(lesson), lessons_remaining=enrollment.lessons_left_to_take))
    return lesson


def complete_lesson(ctx: Context, lesson_id: uuid.UUID, notes: str | None = None) -> Lesson:
    return _finish(ctx, lesson_id, no_show=False, notes=notes)


def mark_no_show(ctx: Context, lesson_id: uuid.UUID, notes: str | None = None) -> Lesson:
    return _finish(ctx, lesson_id, no_show=True, notes=notes)


# =========================================================================================
# Driving-test slots (used by the licence module)
# =========================================================================================
def reserve_test_slot(ctx: Context, *, enrollment_id: uuid.UUID, starts_at: datetime, minutes: int,
                      vehicle_id: uuid.UUID, instructor_id: uuid.UUID | None = None) -> Lesson:
    """Reserve the RTO test slot as a `driving_test` lesson on the given vehicle.

    Same planner and same exclusion constraints as a lesson, so the vehicle, the accompanying
    instructor and the learner cannot be double-booked. No caps, no package lesson, no price."""
    ctx.require("lessons.reserve_test")
    probe = courses.get_enrollment(ctx, enrollment_id)
    _lock_learner(ctx, probe.learner_id)
    enrollment = courses.get_enrollment(ctx, enrollment_id, for_update=True)
    if enrollment.status != "active":
        raise RuleViolation("ENROLLMENT_NOT_ACTIVE", f"Enrollment is {enrollment.status}.")
    learners.validate_age_eligibility(
        enrollment.learner.date_of_birth, ist_date(ctx.now), vehicle_type=enrollment.course.vehicle_type
    )
    starts_at = to_utc(starts_at)
    if v := rules.check_start(starts_at, ctx.now):
        raise v.error()
    snap = load_day(ctx, enrollment.branch_id, ist_date(starts_at))
    plan = plan_slot(snap, enrollment=enrollment, starts_at=starts_at, pickup=False, minutes=minutes,
                     instructor_id=instructor_id, vehicle_id=vehicle_id)
    course = enrollment.course
    lesson = Lesson(
        branch_id=enrollment.branch_id, enrollment_id=enrollment.id, learner_id=enrollment.learner_id,
        course_id=course.id, instructor_id=plan.instructor.id, vehicle_id=plan.vehicle.id,
        lesson_type="driving_test", vehicle_type=course.vehicle_type, instructor_gender=plan.instructor.gender,
        requires_woman_instructor=enrollment.learner.requires_woman_instructor,
        starts_at=plan.window.starts_at, ends_at=plan.window.ends_at, duration_minutes=minutes,
        block_start=plan.window.block_start, block_end=plan.window.block_end,
        pickup=False, pickup_address=None, status="scheduled", covered_by_package=False, is_extra=False,
        price_paise=0, consumed=False, refunded=False, flags=["DRIVING_TEST"])
    try:
        with ctx.db.begin_nested():
            ctx.db.add(lesson)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    ctx.emit(LessonBooked(**lesson_fields(lesson), is_extra=False, price_paise=0))
    return lesson


def release_test_slot(ctx: Context, lesson_id: uuid.UUID, reason: str) -> Lesson:
    """Free a reserved test slot (test rescheduled or case withdrawn)."""
    ctx.require("lessons.reserve_test")
    return _cancel(ctx, lesson_id, reason, test_slot=True)


def close_test_slot(ctx: Context, lesson_id: uuid.UUID, *, attended: bool, notes: str | None = None) -> Lesson:
    """Close the test slot once the result is recorded: completed if the learner sat the test."""
    ctx.require("lessons.reserve_test")
    return _finish(ctx, lesson_id, no_show=not attended, notes=notes, test_slot=True)


# =========================================================================================
# Availability search
# =========================================================================================
@dataclass(frozen=True)
class Slot:
    starts_at: datetime
    instructor: Instructor
    vehicle: Vehicle | None
    note: str | None


def availability(ctx: Context, enrollment_id: uuid.UUID, day: date, pickup: bool = False
                 ) -> tuple[list[Slot], str | None, Enrollment]:
    ctx.require("lessons.book")
    enrollment = courses.get_enrollment(ctx, enrollment_id)
    if enrollment.status != "active":
        return [], "ENROLLMENT_NOT_ACTIVE", enrollment
    minutes = enrollment.course.lesson_minutes
    probe_start = ist_datetime(day, rules.OPEN_TIME)
    if v := _check_caps(ctx, enrollment, max(probe_start, ctx.now)):
        return [], v.code, enrollment
    snap = load_day(ctx, enrollment.branch_id, day)
    slots: list[Slot] = []
    t = probe_start
    last = ist_datetime(day, rules.CLOSE_TIME) - timedelta(minutes=minutes)
    while t <= last:
        if rules.check_start(t, ctx.now) is None:
            try:
                plan = plan_slot(snap, enrollment=enrollment, starts_at=t, pickup=pickup)
                slots.append(Slot(t, plan.instructor, plan.vehicle, plan.note))
            except DomainError:  # a refused slot is simply not offered
                pass
        t += timedelta(minutes=rules.SLOT_STEP_MINUTES)
    return slots, None if slots else "NO_SLOTS", enrollment



# =========================================================================================
# Disruptions: reassignment and interruption (used by the fleet module)
# =========================================================================================
def plan_reassignment(ctx: Context, lesson: Lesson, *, instructor_id: uuid.UUID | None,
                      vehicle_id: uuid.UUID | None, snap: DaySnapshot | None = None) -> Plan:
    """Plan `lesson` again with the given resources (None = keep the current one).

    The lesson's own busy window is left out, so it does not conflict with itself; every other
    rule (shift, licence, papers, women-instructor requirement, overlaps) applies as for a booking."""
    snap = snap or load_day(ctx, lesson.branch_id, ist_date(lesson.starts_at), exclude_lesson_id=lesson.id)
    enrollment = lesson.enrollment
    return plan_slot(snap, enrollment=enrollment, starts_at=lesson.starts_at, pickup=lesson.pickup,
                     instructor_id=instructor_id or lesson.instructor_id,
                     vehicle_id=(vehicle_id or lesson.vehicle_id) if lesson.vehicle_id else None,
                     minutes=lesson.duration_minutes,
                     needs_vehicle=lesson.lesson_type not in VEHICLE_FREE_LESSON_TYPES)


def reassign_lesson(ctx: Context, lesson_id: uuid.UUID, *, instructor_id: uuid.UUID | None = None,
                    vehicle_id: uuid.UUID | None = None, reason: str) -> Lesson:
    """Move a future scheduled lesson (or test slot) to another vehicle and/or instructor.

    Same lock order (enrollment -> lesson), same planner, and the UPDATE runs in a SAVEPOINT so the
    exclusion constraints decide a race exactly as they do for a new booking."""
    ctx.require("lessons.reassign")
    if instructor_id is None and vehicle_id is None:
        raise RuleViolation("VALIDATION_ERROR", "Give a new vehicle and/or a new instructor.")
    probe = get_lesson(ctx, lesson_id)
    ctx.db.scalar(select(Enrollment).where(Enrollment.id == probe.enrollment_id)
                  .with_for_update(of=Enrollment).execution_options(populate_existing=True))
    lesson = get_lesson(ctx, lesson_id, for_update=True)
    if lesson.status != "scheduled":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Lesson is already {lesson.status}.",
                            details={"status": lesson.status})
    if lesson.starts_at <= ctx.now:
        raise RuleViolation("LESSON_ALREADY_STARTED", "Only lessons that have not started can be reassigned.")
    if vehicle_id is not None and lesson.vehicle_id is None:
        raise RuleViolation("VEHICLE_NOT_ALLOWED_FOR_LESSON_TYPE", "This lesson type uses no vehicle.")
    old_instructor, old_vehicle = lesson.instructor_id, lesson.vehicle_id
    plan = plan_reassignment(ctx, lesson, instructor_id=instructor_id, vehicle_id=vehicle_id)
    if plan.instructor.id == old_instructor and (plan.vehicle.id if plan.vehicle else None) == old_vehicle:
        raise RuleViolation("NOTHING_TO_CHANGE", "The lesson already uses these resources.")
    try:
        with ctx.db.begin_nested():
            lesson.instructor_id = plan.instructor.id
            lesson.instructor_gender = plan.instructor.gender
            lesson.vehicle_id = plan.vehicle.id if plan.vehicle else None
            lesson.flags = [*lesson.flags, "REASSIGNED"] if "REASSIGNED" not in lesson.flags else lesson.flags
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    ctx.db.refresh(lesson)
    ctx.emit(LessonReassigned(**lesson_fields(lesson), previous_instructor_id=old_instructor,
                              previous_vehicle_id=old_vehicle, reason=reason))
    return lesson


def interrupt_lesson(ctx: Context, lesson_id: uuid.UUID, *, at: datetime, reason: str) -> tuple[Lesson, int]:
    """Close a lesson cut short at `at` (e.g. vehicle breakdown). Returns (lesson, minutes_remaining).

    The lesson is NOT consumed: a package lesson goes back to the learner's balance and a paid extra
    is marked refunded. The lesson leaves the active set, so its resources are free again."""
    ctx.require("lessons.reassign")
    probe = get_lesson(ctx, lesson_id)
    enrollment = ctx.db.scalar(select(Enrollment).where(Enrollment.id == probe.enrollment_id)
                               .with_for_update(of=Enrollment).execution_options(populate_existing=True))
    lesson = get_lesson(ctx, lesson_id, for_update=True)
    if lesson.status != "scheduled":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Lesson is already {lesson.status}.",
                            details={"status": lesson.status})
    at = to_utc(at)
    if not (lesson.starts_at <= at < lesson.ends_at):
        raise RuleViolation("LESSON_NOT_IN_PROGRESS", "The lesson was not in progress at that time.",
                            details={"starts_at": lesson.starts_at.isoformat(), "ends_at": lesson.ends_at.isoformat(),
                                     "at": at.isoformat()})
    remaining = int((lesson.ends_at - at).total_seconds() // 60)
    if lesson.covered_by_package:
        courses.release(enrollment, consumed=False, ctx=ctx)
    lesson.status = "cancelled"
    lesson.cancelled_at = at
    lesson.cancellation_reason = reason
    lesson.refunded = True
    lesson.consumed = False
    lesson.flags = [*lesson.flags, "INTERRUPTED"]
    ctx.db.flush()
    ctx.emit(LessonCancelled(**lesson_fields(lesson), refunded=True, reason=reason))
    return lesson, remaining
