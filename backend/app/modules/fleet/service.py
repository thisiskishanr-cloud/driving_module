"""Fleet services: vehicle records, disruptions, waitlist, fines and the office queue.

Every scheduling decision goes through the scheduling engine (lessons.service): suggestions are
dry runs of `plan_reassignment`, reassignment is `reassign_lesson`, a waitlist claim is
`book_lesson`. The fleet module never writes lesson rows itself, so the lesson exclusion
constraints and the fleet's own lesson trigger decide every race.

Disruption flow
  * report_breakdown flags the vehicle (blocking new bookings at once) and emits VehicleBrokeDown
    in the same transaction. The handler interrupts the lesson in progress (not consumed, undriven
    minutes re-credited) and opens one office-queue item per upcoming lesson on that vehicle.
  * report_absence records the absence (blocking the instructor at once) and emits
    InstructorUnavailable. The handler opens one office-queue item per affected lesson; items with
    no eligible replacement are critical. Nothing leaves the queue until the lesson is reassigned,
    cancelled, or an office member resolves it with a note.
  * LessonCancelled offers the freed instructor/vehicle to the first eligible waitlisted learner.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.errors import Conflict, DomainError, NotFound, RuleViolation, translate_integrity_error
from app.core.models import Branch
from app.core.principal import Role
from app.core.timeutil import fmt_ist, ist_date, ist_day_bounds, to_utc
from app.modules.courses import service as courses
from app.modules.courses.models import Enrollment
from app.modules.fleet import rules
from app.modules.fleet.events import (
    InstructorUnavailable,
    LessonInterrupted,
    VehicleBrokeDown,
    VehicleRestored,
    WaitlistOfferMade,
)
from app.modules.fleet.models import (
    Fine,
    FuelLog,
    InstructorAbsence,
    LessonInterruption,
    OfficeQueueItem,
    VehicleFleetProfile,
    WaitlistEntry,
    WaitlistOffer,
)
from app.modules.fleet.settings import settings
from app.modules.learners import service as learners
from app.modules.lessons import policies
from app.modules.lessons import rules as lesson_rules
from app.modules.lessons import service as lessons
from app.modules.lessons.models import ACTIVE_STATUSES, VEHICLE_FREE_LESSON_TYPES, Instructor, Lesson, Vehicle
from app.modules.lessons.schemas import BookLessonIn, VehicleUpdate

FULL_SLOT_CODES = {"NO_INSTRUCTOR_AVAILABLE", "NO_VEHICLE_AVAILABLE"}


def today(ctx: Context) -> date:
    return ist_date(ctx.now)


def _save(ctx: Context, obj) -> None:
    try:
        with ctx.db.begin_nested():
            ctx.db.add(obj)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None


def branches(db) -> list[uuid.UUID]:
    return list(db.scalars(select(Branch.id).order_by(Branch.code)).all())


# =========================================================================================
# Office queue
# =========================================================================================
def _queue(ctx: Context, *, kind: str, severity: str, title: str, detail: str, dedupe_key: str,
           branch_id: uuid.UUID, vehicle_id: uuid.UUID | None = None, instructor_id: uuid.UUID | None = None,
           lesson_id: uuid.UUID | None = None, fine_id: uuid.UUID | None = None,
           due_on: date | None = None) -> tuple[OfficeQueueItem, bool]:
    """Idempotent by dedupe_key (UNIQUE): returns (item, created_or_reopened)."""
    q = select(OfficeQueueItem).where(OfficeQueueItem.dedupe_key == dedupe_key).execution_options(
        include_deleted=True, all_branches=True)
    existing = ctx.db.scalar(q)
    if existing is not None:
        if existing.status != "open" or existing.deleted_at is not None:
            existing.status = "open"
            existing.deleted_at = None
            existing.resolved_at = None
            existing.resolved_by = None
            existing.resolution = None
            existing.severity = severity
            existing.title = title[:200]
            existing.detail = detail
            existing.due_on = due_on
            ctx.db.flush()
            return existing, True
        return existing, False
    item = OfficeQueueItem(branch_id=branch_id, kind=kind, severity=severity, title=title[:200], detail=detail,
                           dedupe_key=dedupe_key, vehicle_id=vehicle_id, instructor_id=instructor_id,
                           lesson_id=lesson_id, fine_id=fine_id, due_on=due_on, status="open")
    try:
        with ctx.db.begin_nested():
            ctx.db.add(item)
            ctx.db.flush()
    except IntegrityError:          # a concurrent writer queued it first
        return ctx.db.scalar(q), False
    return item, True


def _close(ctx: Context, item: OfficeQueueItem, resolution: str) -> None:
    item.status = "resolved"
    item.resolved_at = ctx.now
    item.resolved_by = ctx.principal.user_id
    item.resolution = resolution


def list_queue(ctx: Context, *, status: str | None = "open", kind: str | None = None) -> list[OfficeQueueItem]:
    ctx.require("fleet.queue")
    q = select(OfficeQueueItem)
    if status:
        q = q.where(OfficeQueueItem.status == status)
    if kind:
        q = q.where(OfficeQueueItem.kind == kind)
    order = func.array_position(["critical", "warning", "info"], OfficeQueueItem.severity)
    return list(ctx.db.scalars(q.order_by(OfficeQueueItem.status, order, OfficeQueueItem.created_at)).all())


def resolve_item(ctx: Context, item_id: uuid.UUID, resolution: str) -> OfficeQueueItem:
    ctx.require("fleet.queue")
    item = ctx.db.scalar(select(OfficeQueueItem).where(OfficeQueueItem.id == item_id).with_for_update()
                         .execution_options(populate_existing=True))
    if item is None:
        raise NotFound("NOT_FOUND", "Queue item not found.")
    if item.status != "open":
        raise RuleViolation("INVALID_STATE_TRANSITION", "This item is already resolved.")
    _close(ctx, item, resolution)
    ctx.db.flush()
    if item.kind == "vehicle_breakdown" and item.vehicle_id is not None:
        remaining = ctx.db.scalar(select(func.count()).select_from(OfficeQueueItem).where(
            OfficeQueueItem.vehicle_id == item.vehicle_id,
            OfficeQueueItem.kind == "vehicle_breakdown",
            OfficeQueueItem.status == "open",
        ))
        if not remaining:
            p = get_profile(ctx, item.vehicle_id, for_update=True)
            if p is not None and p.status == "broken_down":
                p.status = "available"
                p.unavailable_since = None
                p.unavailable_reason = None
                vehicle = _vehicle(ctx, item.vehicle_id)
                ctx.db.flush()
                ctx.emit(VehicleRestored(aggregate_id=vehicle.id, registration_number=vehicle.registration_number))
    return item


def resolve_lesson_items(ctx: Context, lesson: Lesson, *, cancelled: bool) -> int:
    """Close disruption items whose cause no longer applies to the lesson."""
    items = ctx.db.scalars(select(OfficeQueueItem).where(
        OfficeQueueItem.lesson_id == lesson.id, OfficeQueueItem.status == "open",
        OfficeQueueItem.kind.in_(("vehicle_breakdown", "instructor_unavailable")))).all()
    n = 0
    for item in items:
        if cancelled:
            _close(ctx, item, "Lesson cancelled.")
        elif item.kind == "vehicle_breakdown" and lesson.vehicle_id != item.vehicle_id:
            reg = lesson.vehicle.registration_number if lesson.vehicle else "no vehicle"
            _close(ctx, item, f"Reassigned to {reg}.")
        elif item.kind == "instructor_unavailable" and lesson.instructor_id != item.instructor_id:
            _close(ctx, item, f"Reassigned to {lesson.instructor.full_name}.")
        else:
            continue
        n += 1
    ctx.db.flush()
    return n


# =========================================================================================
# Vehicle records: papers, service, availability
# =========================================================================================
def _vehicle(ctx: Context, vehicle_id: uuid.UUID) -> Vehicle:
    return lessons.get_vehicle(ctx, vehicle_id)


def get_profile(ctx: Context, vehicle_id: uuid.UUID, *, for_update: bool = False) -> VehicleFleetProfile | None:
    q = select(VehicleFleetProfile).where(VehicleFleetProfile.vehicle_id == vehicle_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    return ctx.db.scalar(q)


def _require_profile(ctx: Context, vehicle_id: uuid.UUID, *, for_update: bool = False) -> VehicleFleetProfile:
    _vehicle(ctx, vehicle_id)
    p = get_profile(ctx, vehicle_id, for_update=for_update)
    if p is None:
        raise RuleViolation("FLEET_RECORD_MISSING", "Record this vehicle's papers and service plan first.",
                            details={"vehicle_id": str(vehicle_id)})
    return p


def _state(v: Vehicle, p: VehicleFleetProfile) -> rules.VehicleState:
    return rules.VehicleState(str(v.id), v.registration_number, p.status, p.fitness_expires_on, p.puc_expires_on,
                              p.service_due_on, p.service_due_km, p.odometer_km)


def save_papers(ctx: Context, vehicle_id: uuid.UUID, data) -> VehicleFleetProfile:
    """Create or update a vehicle's papers and service plan. Insurance is a vehicle field owned by
    the scheduling module, so renewing it goes through lessons.update_vehicle (owner only)."""
    ctx.require("fleet.manage")
    vehicle = _vehicle(ctx, vehicle_id)
    fields = data.model_dump(exclude_unset=True)
    insurance = fields.pop("insurance_expires_on", None)
    if insurance is not None and insurance != vehicle.insurance_expires_on:
        lessons.update_vehicle(ctx, vehicle_id, VehicleUpdate(insurance_expires_on=insurance))
    p = get_profile(ctx, vehicle_id, for_update=True)
    if p is None:
        missing = [k for k in ("fitness_expires_on", "puc_expires_on", "service_due_on", "service_due_km")
                   if fields.get(k) is None]
        if missing:
            raise RuleViolation("VALIDATION_ERROR", "A new fleet record needs every paper and the service plan.",
                                details={"missing": missing})
        p = VehicleFleetProfile(branch_id=vehicle.branch_id, vehicle_id=vehicle.id, odometer_km=0, status="available")
        for k, v in fields.items():
            setattr(p, k, v)
        _save(ctx, p)
    else:
        for k, v in fields.items():
            if v is not None:
                setattr(p, k, v)
        try:
            with ctx.db.begin_nested():
                ctx.db.flush()
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from None
    _resolve_stale_due_items(ctx, vehicle, p)
    _sync_vehicle_due_alerts(ctx, vehicle, p, today(ctx))
    return p


def record_service(ctx: Context, vehicle_id: uuid.UUID, data) -> VehicleFleetProfile:
    ctx.require("fleet.manage")
    p = _require_profile(ctx, vehicle_id, for_update=True)
    if data.odometer_km < p.odometer_km:
        raise RuleViolation("ODOMETER_WENT_BACKWARDS", f"Odometer reads {p.odometer_km} km already.",
                            details={"odometer_km": p.odometer_km})
    if data.next_due_km <= data.odometer_km:
        raise RuleViolation("VALIDATION_ERROR", "The next service must be due beyond the current odometer.")
    if data.next_due_on <= data.serviced_on:
        raise RuleViolation("VALIDATION_ERROR", "The next service date must be after the service date.")
    if data.serviced_on > today(ctx):
        raise RuleViolation("VALIDATION_ERROR", "A service cannot be recorded in the future.")
    p.odometer_km = data.odometer_km
    p.last_serviced_on = data.serviced_on
    p.service_due_on = data.next_due_on
    p.service_due_km = data.next_due_km
    ctx.db.flush()
    _resolve_stale_due_items(ctx, _vehicle(ctx, vehicle_id), p)
    _sync_vehicle_due_alerts(ctx, _vehicle(ctx, vehicle_id), p, today(ctx))
    return p


def _due_dates(v: Vehicle, p: VehicleFleetProfile) -> dict[str, date]:
    return {"insurance": v.insurance_expires_on, "fitness": p.fitness_expires_on, "puc": p.puc_expires_on,
            "service": p.service_due_on}


def _resolve_stale_due_items(ctx: Context, v: Vehicle, p: VehicleFleetProfile) -> None:
    """A renewed paper or a done service makes its open alerts moot."""
    current = _due_dates(v, p)
    items = ctx.db.scalars(select(OfficeQueueItem).where(
        OfficeQueueItem.vehicle_id == v.id, OfficeQueueItem.status == "open",
        OfficeQueueItem.kind.in_(("paper_due", "service_due")))).all()
    for item in items:
        what = item.dedupe_key.split(":")[2]
        if what == "km":
            if p.service_due_km != int(item.dedupe_key.split(":")[3]):
                _close(ctx, item, "Service recorded.")
        elif current.get(what) != item.due_on:
            _close(ctx, item, f"{rules.PAPER_LABEL[what]} renewed to {current[what].isoformat()}.")
    ctx.db.flush()


def block_provider(ctx: Context, branch_id: uuid.UUID, day: date) -> policies.ResourceBlocks:
    """Registered with the scheduling engine: vehicles that cannot run on `day`, instructor absences."""
    blocks = policies.ResourceBlocks()
    rows = ctx.db.execute(select(Vehicle, VehicleFleetProfile).join(
        VehicleFleetProfile, VehicleFleetProfile.vehicle_id == Vehicle.id).where(Vehicle.branch_id == branch_id)).all()
    for v, p in rows:
        if violation := rules.vehicle_block(_state(v, p), day):
            blocks.vehicles[v.id] = violation
    lo, hi = ist_day_bounds(day)
    pad = lesson_rules.PICKUP_BUFFER
    absences = ctx.db.scalars(select(InstructorAbsence).where(
        InstructorAbsence.branch_id == branch_id,
        InstructorAbsence.status == "approved",
        InstructorAbsence.starts_at < hi + pad,
        InstructorAbsence.ends_at > lo - pad)).all()
    for a in absences:
        blocks.instructors.setdefault(a.instructor_id, []).append(policies.InstructorBlock(
            a.starts_at, a.ends_at, lesson_rules.Violation(
                "INSTRUCTOR_UNAVAILABLE", f"The instructor is unavailable ({a.reason}) "
                f"from {fmt_ist(a.starts_at)} to {fmt_ist(a.ends_at)}.",
                {"instructor_id": str(a.instructor_id), "absence_id": str(a.id)})))
    return blocks


@dataclass
class VehicleCard:
    vehicle: Vehicle
    profile: VehicleFleetProfile | None
    badges: dict[str, str]
    blocked: lesson_rules.Violation | None
    upcoming_lessons: int
    last_km_per_litre: Decimal | None
    open_items: int


def _badges(v: Vehicle, p: VehicleFleetProfile | None, day: date) -> dict[str, str]:
    soon = settings.due_soon_days
    out = {"insurance": rules.due_badge(v.insurance_expires_on, day, soon)}
    if p is None:
        out.update(fitness="missing", puc="missing", service="missing")
        return out
    out["fitness"] = rules.due_badge(p.fitness_expires_on, day, soon)
    out["puc"] = rules.due_badge(p.puc_expires_on, day, soon)
    out["service"] = rules.service_badge(p.service_due_on, p.service_due_km, p.odometer_km, day, soon,
                                         settings.service_warn_km)
    return out


def _card(ctx: Context, v: Vehicle, p: VehicleFleetProfile | None) -> VehicleCard:
    day = today(ctx)
    blocked = lesson_rules.check_vehicle(v, vehicle_type=v.vehicle_type,
                                         w=lesson_rules.lesson_window(ctx.now, 1, False))
    if blocked is None and p is not None:
        blocked = rules.vehicle_block(_state(v, p), day)
    upcoming = ctx.db.scalar(select(func.count()).select_from(Lesson).where(
        Lesson.vehicle_id == v.id, Lesson.status == "scheduled", Lesson.starts_at > ctx.now))
    last = ctx.db.scalar(select(FuelLog.km_per_litre).where(FuelLog.vehicle_id == v.id,
                                                            FuelLog.km_per_litre.is_not(None))
                         .order_by(FuelLog.odometer_km.desc()).limit(1))
    open_items = ctx.db.scalar(select(func.count()).select_from(OfficeQueueItem).where(
        OfficeQueueItem.vehicle_id == v.id, OfficeQueueItem.status == "open"))
    return VehicleCard(v, p, _badges(v, p, day), blocked, upcoming, last, open_items)


def fleet_overview(ctx: Context) -> list[VehicleCard]:
    ctx.require("fleet.read")
    vehicles = lessons.list_vehicles(ctx, include_inactive=True)
    profiles = {p.vehicle_id: p for p in ctx.db.scalars(select(VehicleFleetProfile)).all()}
    return [_card(ctx, v, profiles.get(v.id)) for v in vehicles]


def vehicle_card(ctx: Context, vehicle_id: uuid.UUID) -> VehicleCard:
    ctx.require("fleet.read")
    v = _vehicle(ctx, vehicle_id)
    return _card(ctx, v, get_profile(ctx, vehicle_id))


def fuel_logs(ctx: Context, vehicle_id: uuid.UUID, limit: int = 50) -> list[FuelLog]:
    ctx.require("fleet.read")
    return list(ctx.db.scalars(select(FuelLog).where(FuelLog.vehicle_id == vehicle_id)
                               .order_by(FuelLog.odometer_km.desc()).limit(limit)).all())


# =========================================================================================
# Fuel log
# =========================================================================================
def log_fuel(ctx: Context, vehicle_id: uuid.UUID, data) -> FuelLog:
    """Odometer is mandatory and never goes backwards; km/l outside the configured band is flagged."""
    ctx.require("fleet.fuel")
    p = _require_profile(ctx, vehicle_id, for_update=True)   # serialises fills per vehicle
    vehicle = _vehicle(ctx, vehicle_id)
    filled_at = to_utc(data.filled_at) if data.filled_at else ctx.now
    if filled_at > ctx.now:
        raise RuleViolation("VALIDATION_ERROR", "A fuel fill cannot be in the future.")
    previous = ctx.db.scalar(select(func.max(FuelLog.odometer_km)).where(FuelLog.vehicle_id == vehicle_id))
    floor = max(previous or 0, p.odometer_km if previous is not None else 0)
    if previous is not None and data.odometer_km < floor:
        raise RuleViolation("ODOMETER_WENT_BACKWARDS",
                            f"Odometer {data.odometer_km} km is below the last reading ({floor} km).",
                            details={"last_odometer_km": floor})
    m = rules.mileage(previous, data.odometer_km, Decimal(str(data.litres)), settings.kmpl_band(vehicle.vehicle_type))
    log = FuelLog(branch_id=vehicle.branch_id, vehicle_id=vehicle.id, filled_at=filled_at,
                  litres=Decimal(str(data.litres)), odometer_km=data.odometer_km, amount_paise=data.amount_paise,
                  km_since_last=m.km_since_last, km_per_litre=m.km_per_litre,
                  anomaly=m.anomaly_reason is not None, anomaly_reason=m.anomaly_reason)
    _save(ctx, log)
    p.odometer_km = max(p.odometer_km, data.odometer_km)
    ctx.db.flush()
    if m.anomaly_reason:
        _queue(ctx, kind="fuel_anomaly", severity="warning", branch_id=vehicle.branch_id, vehicle_id=vehicle.id,
               title=f"Mileage anomaly on {vehicle.registration_number}",
               detail=f"Fill of {data.litres} l at {data.odometer_km} km: {m.anomaly_reason}.",
               dedupe_key=f"fuel:{log.id}")
    _service_km_alert(ctx, vehicle, p)
    return log


def _service_km_alert(ctx: Context, v: Vehicle, p: VehicleFleetProfile) -> int:
    left = p.service_due_km - p.odometer_km
    if left <= 0:
        _, created = _queue(
            ctx, kind="service_due", severity="critical", branch_id=v.branch_id, vehicle_id=v.id,
            title=f"{v.registration_number} is due for service",
            detail=f"Odometer {p.odometer_km} km reached the service reading of {p.service_due_km} km. "
                   "The vehicle cannot be scheduled until the service is recorded.",
            dedupe_key=f"due:{v.id}:km:{p.service_due_km}:due")
        return int(created)
    elif left <= settings.service_warn_km:
        _, created = _queue(
            ctx, kind="service_due", severity="warning", branch_id=v.branch_id, vehicle_id=v.id,
            title=f"{v.registration_number}: service in {left} km",
            detail=f"Odometer {p.odometer_km} km; service due at {p.service_due_km} km.",
            dedupe_key=f"due:{v.id}:km:{p.service_due_km}:warn")
        return int(created)
    return 0


def _sync_vehicle_due_alerts(ctx: Context, v: Vehicle, p: VehicleFleetProfile, day: date) -> int:
    """Create or reopen due/expired paper & service queue items for one vehicle."""
    created = 0
    for what, due in _due_dates(v, p).items():
        days_left = (due - day).days
        lapsed = days_left <= 0 if what == "service" else days_left < 0
        label = rules.PAPER_LABEL[what]
        kind = "service_due" if what == "service" else "paper_due"
        if lapsed:
            tag, severity = "lapsed", "critical"
            title = (f"{v.registration_number}: service due since {due:%d %b}" if what == "service"
                     else f"{v.registration_number}: {rules.PAPER_NOUN[what]} expired on {due:%d %b}")
            detail = "The vehicle cannot be scheduled until this is renewed."
        else:
            threshold = rules.alert_threshold(days_left, settings.alert_days)
            if threshold is None:
                continue
            tag, severity = str(threshold), ("warning" if threshold <= 7 else "info")
            when = "tomorrow" if days_left == 1 else f"in {days_left} days"
            title = f"{v.registration_number}: {rules.PAPER_NOUN[what]} due {when}"
            detail = (f"{label} {'due' if what == 'service' else 'expires'} on {due:%d %b %Y}. "
                      "After that the vehicle is blocked from scheduling.")
        _, new = _queue(ctx, kind=kind, severity=severity, branch_id=v.branch_id, vehicle_id=v.id, title=title,
                        detail=detail, dedupe_key=f"due:{v.id}:{what}:{due.isoformat()}:{tag}", due_on=due)
        created += int(new)
    created += _service_km_alert(ctx, v, p)
    return created


# =========================================================================================
# Alerts before due dates (job)
# =========================================================================================
def run_due_alerts(ctx: Context) -> dict:
    """Queue the tightest reached 30/7/1-day alert per paper and service date; 'expired'/'due' once
    passed. Idempotent: one dedupe key per (vehicle, paper, due date, threshold)."""
    ctx.require("fleet.run_jobs")
    day = today(ctx)
    rows = ctx.db.execute(select(Vehicle, VehicleFleetProfile).join(
        VehicleFleetProfile, VehicleFleetProfile.vehicle_id == Vehicle.id).where(Vehicle.is_active.is_(True))).all()
    created = sum(_sync_vehicle_due_alerts(ctx, v, p, day) for v, p in rows)
    return {"run_on": day, "vehicles_checked": len(rows), "alerts_created": created}


# =========================================================================================
# Reassignment suggestions
# =========================================================================================
@dataclass
class Candidate:
    id: uuid.UUID
    label: str
    ok: bool
    reason_code: str | None
    reason: str | None


def _try(ctx: Context, lesson: Lesson, snap, **kw) -> DomainError | None:
    try:
        lessons.plan_reassignment(ctx, lesson, snap=snap, **kw)
    except DomainError as exc:
        return exc
    return None


def suggest_vehicles(ctx: Context, lesson: Lesson) -> list[Candidate]:
    """Free, right type, papers valid, not broken down: every vehicle the planner accepts."""
    snap = lessons.load_day(ctx, lesson.branch_id, ist_date(lesson.starts_at), exclude_lesson_id=lesson.id)
    out = []
    for v in snap.vehicles:
        if v.id == lesson.vehicle_id or v.vehicle_type != lesson.vehicle_type:
            continue
        err = _try(ctx, lesson, snap, instructor_id=None, vehicle_id=v.id)
        out.append(Candidate(v.id, f"{v.registration_number} · {v.make_model}", err is None,
                             err.code if err else None, err.message if err else None))
    return sorted(out, key=lambda c: (not c.ok, c.label))


def suggest_instructors(ctx: Context, lesson: Lesson) -> list[Candidate]:
    """Every instructor the planner accepts: shift, licence, vehicle class, absences, overlaps and
    the learner's woman-instructor requirement are all hard filters there."""
    snap = lessons.load_day(ctx, lesson.branch_id, ist_date(lesson.starts_at), exclude_lesson_id=lesson.id)
    out = []
    for i in snap.instructors:
        if i.id == lesson.instructor_id:
            continue
        err = _try(ctx, lesson, snap, instructor_id=i.id, vehicle_id=None)
        out.append(Candidate(i.id, i.full_name, err is None, err.code if err else None, err.message if err else None))
    return sorted(out, key=lambda c: (not c.ok, c.label))


def affected_by_vehicle(ctx: Context, vehicle_id: uuid.UUID) -> list[Lesson]:
    ctx.require("fleet.manage")
    _vehicle(ctx, vehicle_id)
    return list(ctx.db.scalars(select(Lesson).where(
        Lesson.vehicle_id == vehicle_id, Lesson.status == "scheduled", Lesson.starts_at > ctx.now)
        .order_by(Lesson.starts_at)).all())


def _absence(ctx: Context, absence_id: uuid.UUID) -> InstructorAbsence:
    a = ctx.db.get(InstructorAbsence, absence_id)
    if a is None:
        raise NotFound("NOT_FOUND", "Absence not found.")
    return a


def _lessons_in_absence(ctx: Context, a: InstructorAbsence) -> list[Lesson]:
    return list(ctx.db.scalars(select(Lesson).where(
        Lesson.instructor_id == a.instructor_id, Lesson.status == "scheduled", Lesson.starts_at > ctx.now,
        Lesson.block_start < a.ends_at, Lesson.block_end > a.starts_at).order_by(Lesson.starts_at)).all())


def affected_by_absence(ctx: Context, absence_id: uuid.UUID) -> list[Lesson]:
    ctx.require("fleet.manage")
    return _lessons_in_absence(ctx, _absence(ctx, absence_id))


def reassign(ctx: Context, lesson_id: uuid.UUID, *, vehicle_id: uuid.UUID | None, instructor_id: uuid.UUID | None,
             reason: str) -> Lesson:
    """One-click reassignment: re-checked by the scheduling service, then by the DB constraints."""
    ctx.require("fleet.manage")
    lesson = lessons.reassign_lesson(ctx, lesson_id, vehicle_id=vehicle_id, instructor_id=instructor_id,
                                     reason=reason)
    resolve_lesson_items(ctx, lesson, cancelled=False)
    return lesson


# =========================================================================================
# Breakdown
# =========================================================================================
def report_breakdown(ctx: Context, vehicle_id: uuid.UUID, *, reason: str, at: datetime | None = None
                     ) -> VehicleFleetProfile:
    """Flag the vehicle unavailable and emit VehicleBrokeDown in the same transaction."""
    ctx.require("fleet.breakdown")
    p = _require_profile(ctx, vehicle_id, for_update=True)
    at = to_utc(at) if at else ctx.now
    if at > ctx.now:
        raise RuleViolation("VALIDATION_ERROR", "A breakdown cannot be reported in the future.")
    if p.status != "available":
        raise Conflict("VEHICLE_ALREADY_UNAVAILABLE", "This vehicle is already reported broken down.")
    p.status = "broken_down"
    p.unavailable_since = at
    p.unavailable_reason = reason
    ctx.db.flush()
    vehicle = _vehicle(ctx, vehicle_id)
    ctx.emit(VehicleBrokeDown(aggregate_id=vehicle.id, registration_number=vehicle.registration_number,
                              at=at, reason=reason))
    return p


def restore_vehicle(ctx: Context, vehicle_id: uuid.UUID, note: str) -> VehicleFleetProfile:
    ctx.require("fleet.manage")
    p = _require_profile(ctx, vehicle_id, for_update=True)
    if p.status == "available":
        raise RuleViolation("INVALID_STATE_TRANSITION", "This vehicle is not reported broken down.")
    p.status = "available"
    p.unavailable_since = None
    p.unavailable_reason = None
    ctx.db.flush()
    vehicle = _vehicle(ctx, vehicle_id)
    for item in ctx.db.scalars(select(OfficeQueueItem).where(
            OfficeQueueItem.vehicle_id == vehicle_id, OfficeQueueItem.kind == "vehicle_breakdown",
            OfficeQueueItem.status == "open")).all():
        _close(ctx, item, f"Vehicle back in service: {note}")
    ctx.db.flush()
    ctx.emit(VehicleRestored(aggregate_id=vehicle.id, registration_number=vehicle.registration_number))
    return p


def handle_breakdown(ctx: Context, event_id: uuid.UUID, vehicle_id: uuid.UUID, at: datetime, reason: str) -> dict:
    """VehicleBrokeDown handler. Idempotent: the interruption row is unique per lesson and every
    queue item has a dedupe key derived from the event, so a redelivery changes nothing."""
    vehicle = ctx.db.get(Vehicle, vehicle_id)
    interrupted = None
    running = ctx.db.scalar(select(Lesson).where(
        Lesson.vehicle_id == vehicle_id, Lesson.status == "scheduled", Lesson.starts_at <= at, Lesson.ends_at > at))
    if running is not None and ctx.db.scalar(select(LessonInterruption.id).where(
            LessonInterruption.lesson_id == running.id)) is None:
        lesson, remaining = lessons.interrupt_lesson(ctx, running.id, at=at, reason=f"Vehicle breakdown: {reason}")
        driven = lesson.duration_minutes - remaining
        _save(ctx, LessonInterruption(
            branch_id=lesson.branch_id, lesson_id=lesson.id, vehicle_id=vehicle_id, learner_id=lesson.learner_id,
            enrollment_id=lesson.enrollment_id, interrupted_at=at, minutes_driven=driven,
            minutes_credited=remaining, reason=reason))
        ctx.emit(LessonInterrupted(aggregate_id=lesson.id, learner_id=lesson.learner_id,
                                   vehicle_registration=vehicle.registration_number, starts_at=lesson.starts_at,
                                   interrupted_at=at, minutes_credited=remaining))
        interrupted = lesson.id
    upcoming = list(ctx.db.scalars(select(Lesson).where(
        Lesson.vehicle_id == vehicle_id, Lesson.status == "scheduled", Lesson.starts_at > at)
        .order_by(Lesson.starts_at)).all())
    for lesson in upcoming:
        free = [c for c in suggest_vehicles(ctx, lesson) if c.ok]
        _queue(ctx, kind="vehicle_breakdown", severity="warning" if free else "critical",
               branch_id=lesson.branch_id, vehicle_id=vehicle_id, lesson_id=lesson.id,
               title=f"{vehicle.registration_number} broke down: reassign {lesson.learner.full_name}'s lesson",
               detail=f"Lesson on {fmt_ist(lesson.starts_at)} with {lesson.instructor.full_name}. "
                      + (f"{len(free)} replacement vehicle(s) free." if free
                         else "No replacement vehicle is free: reschedule or cancel."),
               dedupe_key=f"breakdown:{event_id}:{lesson.id}")
    return {"interrupted_lesson_id": interrupted, "upcoming": len(upcoming)}


# =========================================================================================
# Instructor unavailable
# =========================================================================================
def report_absence(ctx: Context, instructor_id: uuid.UUID, *, starts_at: datetime, ends_at: datetime,
                   reason: str) -> InstructorAbsence:
    ctx.require("fleet.manage")
    instr = lessons.get_instructor(ctx, instructor_id)
    starts_at, ends_at = to_utc(starts_at), to_utc(ends_at)
    if ends_at <= starts_at:
        raise RuleViolation("VALIDATION_ERROR", "The absence must end after it starts.")
    if ends_at <= ctx.now:
        raise RuleViolation("VALIDATION_ERROR", "The absence is already over.")
    a = InstructorAbsence(branch_id=instr.branch_id, instructor_id=instr.id, starts_at=starts_at, ends_at=ends_at,
                          reason=reason, status="approved")
    _save(ctx, a)
    ctx.emit(InstructorUnavailable(aggregate_id=a.id, instructor_id=instr.id, instructor_name=instr.full_name,
                                   starts_at=starts_at, ends_at=ends_at, reason=reason))
    return a


def request_leave(ctx: Context, *, starts_at: datetime, ends_at: datetime, reason: str) -> InstructorAbsence:
    """Instructor applies for leave; stays pending (not blocking scheduling) until office approves."""
    ctx.require("fleet.leave_request")
    instr = ctx.db.scalar(select(Instructor).where(Instructor.user_id == ctx.principal.user_id))
    if instr is None:
        raise NotFound("NOT_FOUND", "Instructor profile not found for this account.")
    starts_at, ends_at = to_utc(starts_at), to_utc(ends_at)
    if ends_at <= starts_at:
        raise RuleViolation("VALIDATION_ERROR", "The leave must end after it starts.")
    if ends_at <= ctx.now:
        raise RuleViolation("VALIDATION_ERROR", "The leave is already over.")
    a = InstructorAbsence(branch_id=instr.branch_id, instructor_id=instr.id, starts_at=starts_at, ends_at=ends_at,
                          reason=reason, status="pending")
    _save(ctx, a)
    return a


def list_my_absences(ctx: Context) -> list[InstructorAbsence]:
    ctx.require("fleet.leave_request")
    instr = ctx.db.scalar(select(Instructor).where(Instructor.user_id == ctx.principal.user_id))
    if instr is None:
        return []
    return list(ctx.db.scalars(
        select(InstructorAbsence)
        .where(InstructorAbsence.instructor_id == instr.id, InstructorAbsence.ends_at > ctx.now)
        .order_by(InstructorAbsence.starts_at)
    ).all())


def approve_absence(ctx: Context, absence_id: uuid.UUID) -> InstructorAbsence:
    ctx.require("fleet.manage")
    a = _absence(ctx, absence_id)
    if a.status != "pending":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Leave request is already {a.status}.")
    a.status = "approved"
    ctx.db.flush()
    instr = lessons.get_instructor(ctx, a.instructor_id)
    ctx.emit(InstructorUnavailable(aggregate_id=a.id, instructor_id=instr.id, instructor_name=instr.full_name,
                                   starts_at=a.starts_at, ends_at=a.ends_at, reason=a.reason))
    return a


def reject_absence(ctx: Context, absence_id: uuid.UUID) -> InstructorAbsence:
    ctx.require("fleet.manage")
    a = _absence(ctx, absence_id)
    if a.status != "pending":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Leave request is already {a.status}.")
    a.status = "rejected"
    ctx.db.flush()
    return a


def delete_absence(ctx: Context, absence_id: uuid.UUID) -> None:
    """Remove an absence when the instructor becomes present; unblocks scheduling & resolves open alerts."""
    ctx.require("fleet.manage")
    a = _absence(ctx, absence_id)
    affected_ids = [ls.id for ls in _lessons_in_absence(ctx, a)]
    if affected_ids:
        open_items = ctx.db.scalars(
            select(OfficeQueueItem).where(
                OfficeQueueItem.kind == "instructor_unavailable",
                OfficeQueueItem.instructor_id == a.instructor_id,
                OfficeQueueItem.lesson_id.in_(affected_ids),
                OfficeQueueItem.status == "open",
            )
        ).all()
        for item in open_items:
            item.status = "resolved"
            item.resolved_at = ctx.now
            item.resolved_by = ctx.principal.user_id
            item.resolution_note = "Instructor returned / absence removed"
    a.deleted_at = ctx.now
    ctx.db.flush()


def list_absences(ctx: Context, *, upcoming_only: bool = True) -> list[InstructorAbsence]:
    ctx.require("fleet.manage")
    q = select(InstructorAbsence)
    if upcoming_only:
        q = q.where(InstructorAbsence.ends_at > ctx.now)
    return list(ctx.db.scalars(q.order_by(InstructorAbsence.starts_at)).all())


def handle_instructor_unavailable(ctx: Context, event_id: uuid.UUID, absence_id: uuid.UUID) -> dict:
    """Every affected lesson becomes an office-queue item; none is dropped or silently moved."""
    a = ctx.db.get(InstructorAbsence, absence_id)
    if a is None:          # absence withdrawn before the handler ran: nothing to escalate
        return {"affected": 0}
    instr = ctx.db.get(Instructor, a.instructor_id)
    affected = _lessons_in_absence(ctx, a)
    for lesson in affected:
        free = [c for c in suggest_instructors(ctx, lesson) if c.ok]
        need = " (woman instructor required)" if lesson.requires_woman_instructor else ""
        _queue(ctx, kind="instructor_unavailable", severity="warning" if free else "critical",
               branch_id=lesson.branch_id, instructor_id=instr.id, lesson_id=lesson.id,
               title=f"{instr.full_name} unavailable: reassign {lesson.learner.full_name}'s lesson",
               detail=f"Lesson on {fmt_ist(lesson.starts_at)}{need}. "
                      + (f"Eligible replacements: {', '.join(c.label for c in free[:4])}." if free
                         else "No eligible replacement instructor: reschedule or cancel."),
               dedupe_key=f"absence:{event_id}:{lesson.id}")
    return {"affected": len(affected)}


# =========================================================================================
# Fines
# =========================================================================================
def lessons_holding_vehicle(ctx: Context, vehicle_id: uuid.UUID, at: datetime) -> list[Lesson]:
    """Lessons that had the vehicle at `at`: an active lesson's blocking window (pickup travel
    included), or the driven part of a lesson interrupted by a breakdown. The vehicle exclusion
    constraint means at most one active lesson can match."""
    return list(ctx.db.scalars(select(Lesson).where(
        Lesson.vehicle_id == vehicle_id,
        or_(and_(Lesson.status.in_(ACTIVE_STATUSES), Lesson.block_start <= at, Lesson.block_end > at),
            and_(Lesson.status == "cancelled", Lesson.flags.any("INTERRUPTED"),
                 Lesson.starts_at <= at, Lesson.cancelled_at > at)))).all())


def record_fine(ctx: Context, data) -> Fine:
    ctx.require("fleet.fines")
    vehicle = _vehicle(ctx, data.vehicle_id)
    at = to_utc(data.occurred_at)
    if at > ctx.now:
        raise RuleViolation("VALIDATION_ERROR", "A fine cannot be dated in the future.")
    matches = lessons_holding_vehicle(ctx, vehicle.id, at)
    fine = Fine(branch_id=vehicle.branch_id, vehicle_id=vehicle.id, occurred_at=at, amount_paise=data.amount_paise,
                offence=data.offence, challan_number=data.challan_number, status="unattributed")
    if len(matches) == 1:
        lesson = matches[0]
        fine.status = "attributed"
        fine.lesson_id = lesson.id
        fine.instructor_id = lesson.instructor_id
        fine.learner_id = None if lesson.status == "no_show" else lesson.learner_id
    _save(ctx, fine)
    if fine.status == "unattributed":
        why = ("no lesson had this vehicle at that time" if not matches
               else f"{len(matches)} lessons match; refusing to guess")
        _queue(ctx, kind="fine_unattributed", severity="critical", branch_id=vehicle.branch_id,
               vehicle_id=vehicle.id, fine_id=fine.id,
               title=f"Fine {fine.challan_number} on {vehicle.registration_number} needs a driver",
               detail=f"{fine.offence} at {fmt_ist(at)}: {why}. Find out who had the vehicle.",
               dedupe_key=f"fine:{fine.id}")
    return fine


def list_fines(ctx: Context, *, vehicle_id: uuid.UUID | None = None) -> list[Fine]:
    ctx.require("fleet.fines")
    q = select(Fine)
    if vehicle_id:
        q = q.where(Fine.vehicle_id == vehicle_id)
    return list(ctx.db.scalars(q.order_by(Fine.occurred_at.desc())).all())


# =========================================================================================
# Waitlist
# =========================================================================================
def _visible_entries(ctx: Context):
    q = select(WaitlistEntry)
    if ctx.can("fleet.waitlist.read_all"):
        return q
    ctx.require("fleet.waitlist")
    own = learners.require_own_learner(ctx)
    return q.where(WaitlistEntry.learner_id == own.id)


def join_waitlist(ctx: Context, *, enrollment_id: uuid.UUID, starts_at: datetime, lesson_type: str
                  ) -> WaitlistEntry:
    """Only a slot that is genuinely full can be waitlisted: if it can be booked, book it."""
    ctx.require("fleet.waitlist")
    enrollment = courses.get_enrollment(ctx, enrollment_id)          # learner record rule
    if enrollment.status != "active":
        raise RuleViolation("ENROLLMENT_NOT_ACTIVE", f"Enrollment is {enrollment.status}.")
    starts_at = to_utc(starts_at)
    if v := lesson_rules.check_start(starts_at, ctx.now):
        raise v.error()
    snap = lessons.load_day(ctx, enrollment.branch_id, ist_date(starts_at))
    try:
        lessons.plan_slot(snap, enrollment=enrollment, starts_at=starts_at, pickup=False,
                          needs_vehicle=lesson_type not in VEHICLE_FREE_LESSON_TYPES)
    except DomainError as exc:
        if exc.code not in FULL_SLOT_CODES:
            raise
    else:
        raise Conflict("SLOT_AVAILABLE", "This slot can be booked right now; book it instead of waitlisting.")
    entry = WaitlistEntry(branch_id=enrollment.branch_id, learner_id=enrollment.learner_id,
                          enrollment_id=enrollment.id, starts_at=starts_at, lesson_type=lesson_type, status="waiting")
    _save(ctx, entry)
    return entry


def list_waitlist(ctx: Context, *, day_from: date | None = None, day_to: date | None = None,
                  live_only: bool = True) -> list[WaitlistEntry]:
    q = _visible_entries(ctx)
    if live_only:
        q = q.where(WaitlistEntry.status.in_(("waiting", "offered")))
    if day_from:
        q = q.where(WaitlistEntry.starts_at >= ist_day_bounds(day_from)[0])
    if day_to:
        q = q.where(WaitlistEntry.starts_at < ist_day_bounds(day_to)[1])
    return list(ctx.db.scalars(q.order_by(WaitlistEntry.starts_at, WaitlistEntry.seq)).all())


def open_offer_for(ctx: Context, entry: WaitlistEntry) -> WaitlistOffer | None:
    return ctx.db.scalar(select(WaitlistOffer).where(WaitlistOffer.entry_id == entry.id,
                                                     WaitlistOffer.status == "open"))


def waitlist_position(ctx: Context, entry: WaitlistEntry) -> int:
    return 1 + ctx.db.scalar(select(func.count()).select_from(WaitlistEntry).where(
        WaitlistEntry.branch_id == entry.branch_id, WaitlistEntry.starts_at == entry.starts_at,
        WaitlistEntry.status.in_(("waiting", "offered")), WaitlistEntry.seq < entry.seq))


def _get_entry(ctx: Context, entry_id: uuid.UUID, *, for_update: bool = False) -> WaitlistEntry:
    q = _visible_entries(ctx).where(WaitlistEntry.id == entry_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    e = ctx.db.scalar(q)
    if e is None:
        raise NotFound("NOT_FOUND", "Waitlist entry not found.")
    return e


def withdraw(ctx: Context, entry_id: uuid.UUID) -> WaitlistEntry:
    ctx.require("fleet.waitlist")
    entry = _get_entry(ctx, entry_id, for_update=True)
    if entry.status not in ("waiting", "offered"):
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Entry is already {entry.status}.")
    offer = open_offer_for(ctx, entry)
    entry.status = "withdrawn"
    if offer is not None:
        offer.status, offer.closed_at = "declined", ctx.now
    ctx.db.flush()
    if offer is not None:
        offer_next(ctx, source_lesson_id=offer.source_lesson_id, starts_at=offer.starts_at,
                   instructor_id=offer.instructor_id, vehicle_id=offer.vehicle_id, branch_id=offer.branch_id)
    return entry


@dataclass(frozen=True)
class _Fit:
    instructor: Instructor
    vehicle: Vehicle | None


def _fits(ctx: Context, snap, entry: WaitlistEntry, instructor_id: uuid.UUID,
          vehicle_id: uuid.UUID | None) -> _Fit | None:
    """Can this entry take the freed instructor (and vehicle, if it can use it)? Same planner and
    booking guards as a real booking; the claim re-checks everything inside book_lesson."""
    enrollment = ctx.db.get(Enrollment, entry.enrollment_id)
    if enrollment.status != "active":
        return None
    if lessons.booking_cap_violation(ctx, enrollment, entry.starts_at) is not None:
        return None
    needs_vehicle = entry.lesson_type not in VEHICLE_FREE_LESSON_TYPES
    pinned = vehicle_id if needs_vehicle else None
    for vid in ((pinned, None) if pinned else (None,)):
        try:
            plan = lessons.plan_slot(snap, enrollment=enrollment, starts_at=entry.starts_at, pickup=False,
                                     instructor_id=instructor_id, vehicle_id=vid, needs_vehicle=needs_vehicle)
            policies.run_booking_guards(ctx, policies.BookingRequest(
                learner_id=enrollment.learner_id, enrollment_id=enrollment.id,
                course_vehicle_type=enrollment.course.vehicle_type, lesson_type=entry.lesson_type,
                starts_at=entry.starts_at, trial=False))
        except DomainError:
            continue
        return _Fit(plan.instructor, plan.vehicle)
    return None


def offer_next(ctx: Context, *, source_lesson_id: uuid.UUID, starts_at: datetime, instructor_id: uuid.UUID,
               vehicle_id: uuid.UUID | None, branch_id: uuid.UUID) -> WaitlistOffer | None:
    """Offer a freed slot to the first eligible waitlisted learner (FIFO). Idempotent: while an
    offer for this slot is open or claimed, nothing happens (uq_waitlist_offers_one_live_per_slot),
    and an entry is never offered the same freed slot twice."""
    starts_at = to_utc(starts_at)
    if starts_at <= ctx.now:
        return None
    if ctx.db.scalar(select(WaitlistOffer.id).where(WaitlistOffer.source_lesson_id == source_lesson_id,
                                                    WaitlistOffer.status.in_(("open", "claimed")))):
        return None
    tried = select(WaitlistOffer.entry_id).where(WaitlistOffer.source_lesson_id == source_lesson_id)
    entries = ctx.db.scalars(select(WaitlistEntry).where(
        WaitlistEntry.branch_id == branch_id, WaitlistEntry.starts_at == starts_at,
        WaitlistEntry.status == "waiting", WaitlistEntry.id.not_in(tried))
        .order_by(WaitlistEntry.seq).with_for_update(skip_locked=True)).all()
    if not entries:
        return None
    snap = lessons.load_day(ctx, branch_id, ist_date(starts_at))
    for entry in entries:
        fit = _fits(ctx, snap, entry, instructor_id, vehicle_id)
        if fit is None:
            continue
        expires = min(ctx.now + timedelta(minutes=settings.waitlist_offer_minutes), starts_at)
        offer = WaitlistOffer(branch_id=branch_id, entry_id=entry.id, learner_id=entry.learner_id,
                              source_lesson_id=source_lesson_id, starts_at=starts_at, instructor_id=fit.instructor.id,
                              vehicle_id=fit.vehicle.id if fit.vehicle else None, expires_at=expires, status="open")
        try:
            with ctx.db.begin_nested():
                ctx.db.add(offer)
                entry.status = "offered"
                ctx.db.flush()
        except IntegrityError:      # another worker made the offer for this slot first
            return None
        ctx.emit(WaitlistOfferMade(aggregate_id=offer.id, learner_id=entry.learner_id, starts_at=starts_at,
                                   expires_at=expires, instructor_name=fit.instructor.full_name,
                                   vehicle_registration=fit.vehicle.registration_number if fit.vehicle else None))
        return offer
    return None


def _get_offer(ctx: Context, offer_id: uuid.UUID) -> WaitlistOffer:
    offer = ctx.db.scalar(select(WaitlistOffer).where(WaitlistOffer.id == offer_id).with_for_update()
                          .execution_options(populate_existing=True))
    if offer is None:
        raise NotFound("NOT_FOUND", "Offer not found.")
    if not ctx.can("fleet.waitlist.read_all"):
        own = learners.require_own_learner(ctx)
        if offer.learner_id != own.id:
            raise NotFound("NOT_FOUND", "Offer not found.")
    return offer


def claim_offer(ctx: Context, offer_id: uuid.UUID) -> tuple[WaitlistOffer, Lesson]:
    """Book the offered slot. The offer row lock serialises double clicks; the booking itself is an
    ordinary book_lesson, so against anyone else the lesson exclusion constraints pick one winner."""
    ctx.require("fleet.waitlist")
    offer = _get_offer(ctx, offer_id)
    if offer.status != "open":
        raise Conflict("OFFER_NOT_OPEN", f"This offer is {offer.status}.", details={"status": offer.status})
    if offer.expires_at <= ctx.now:
        raise Conflict("OFFER_EXPIRED", "This offer has expired.", details={"expired_at": offer.expires_at.isoformat()})
    entry = ctx.db.scalar(select(WaitlistEntry).where(WaitlistEntry.id == offer.entry_id).with_for_update()
                          .execution_options(populate_existing=True))
    lesson, _ = lessons.book_lesson(ctx, BookLessonIn(
        enrollment_id=entry.enrollment_id, starts_at=offer.starts_at, instructor_id=offer.instructor_id,
        vehicle_id=offer.vehicle_id, lesson_type=entry.lesson_type))
    try:
        with ctx.db.begin_nested():
            offer.status, offer.lesson_id, offer.closed_at = "claimed", lesson.id, ctx.now
            entry.status, entry.lesson_id = "booked", lesson.id
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return offer, lesson


def decline_offer(ctx: Context, offer_id: uuid.UUID) -> WaitlistOffer:
    ctx.require("fleet.waitlist")
    offer = _get_offer(ctx, offer_id)
    if offer.status != "open":
        raise Conflict("OFFER_NOT_OPEN", f"This offer is {offer.status}.", details={"status": offer.status})
    offer.status, offer.closed_at = "declined", ctx.now
    entry = ctx.db.get(WaitlistEntry, offer.entry_id)
    entry.status = "waiting"
    ctx.db.flush()
    offer_next(ctx, source_lesson_id=offer.source_lesson_id, starts_at=offer.starts_at,
               instructor_id=offer.instructor_id, vehicle_id=offer.vehicle_id, branch_id=offer.branch_id)
    return offer


def expire_waitlist(ctx: Context) -> dict:
    """Job: lapse unclaimed offers (passing the slot on) and entries whose time has gone."""
    ctx.require("fleet.run_jobs")
    lapsed = ctx.db.scalars(select(WaitlistOffer).where(
        WaitlistOffer.status == "open", WaitlistOffer.expires_at <= ctx.now)
        .with_for_update(skip_locked=True)).all()
    passed_on = 0
    for offer in lapsed:
        offer.status, offer.closed_at = "expired", ctx.now
        entry = ctx.db.get(WaitlistEntry, offer.entry_id)
        entry.status = "waiting" if entry.starts_at > ctx.now else "expired"
        ctx.db.flush()
        passed_on += offer_next(ctx, source_lesson_id=offer.source_lesson_id, starts_at=offer.starts_at,
                                instructor_id=offer.instructor_id, vehicle_id=offer.vehicle_id,
                                branch_id=offer.branch_id) is not None
    stale = ctx.db.scalars(select(WaitlistEntry).where(
        WaitlistEntry.status == "waiting", WaitlistEntry.starts_at <= ctx.now)).all()
    for e in stale:
        e.status = "expired"
    ctx.db.flush()
    return {"offers_expired": len(lapsed), "offers_passed_on": passed_on, "entries_expired": len(stale)}


def run_jobs(ctx: Context) -> dict:
    return {**run_due_alerts(ctx), **expire_waitlist(ctx)}


def is_staff(ctx: Context) -> bool:
    return ctx.role in (Role.owner, Role.office)
