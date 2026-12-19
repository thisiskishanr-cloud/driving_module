"""Pure scheduling rules: plain data in, Violation (or None) out. No I/O.

Both booking and the availability search evaluate slots through these functions, so
"what the UI offers" and "what booking accepts" can never drift apart. The database
constraints in models.py are the final arbiter under concurrency.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from app.core.errors import DomainError
from app.core.timeutil import ist_date, to_ist

OPEN_TIME = time(6, 0)
CLOSE_TIME = time(20, 0)
SLOT_STEP_MINUTES = 15
PICKUP_BUFFER = timedelta(minutes=30)
FREE_CANCELLATION_WINDOW = timedelta(hours=3)

# Rule code -> HTTP status. Resource clashes are 409 Conflict; other refusals are 422.
_STATUS = {
    "SLOT_CONFLICT_INSTRUCTOR": 409,
    "SLOT_CONFLICT_VEHICLE": 409,
    "SLOT_CONFLICT_LEARNER": 409,
    "NO_INSTRUCTOR_AVAILABLE": 409,
    "NO_VEHICLE_AVAILABLE": 409,
}


@dataclass(frozen=True)
class Violation:
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def error(self) -> DomainError:
        return DomainError(self.code, self.message, status_code=_STATUS.get(self.code, 422), details=self.details)


@dataclass(frozen=True)
class Window:
    starts_at: datetime
    ends_at: datetime
    block_start: datetime
    block_end: datetime

    @property
    def ist_date(self) -> date:
        return ist_date(self.starts_at)


@dataclass(frozen=True)
class Busy:
    lesson_id: uuid.UUID
    block_start: datetime
    block_end: datetime


def lesson_window(starts_at: datetime, minutes: int, pickup: bool) -> Window:
    ends_at = starts_at + timedelta(minutes=minutes)
    buffer = PICKUP_BUFFER if pickup else timedelta(0)
    return Window(starts_at, ends_at, starts_at - buffer, ends_at + buffer)


def check_start(starts_at: datetime, now: datetime) -> Violation | None:
    if starts_at <= now:
        return Violation("LESSON_IN_PAST", "Lessons can only be booked for a future time.",
                         {"starts_at": starts_at.isoformat(), "server_now": now.isoformat()})
    local = to_ist(starts_at)
    if local.second or local.microsecond or local.minute % SLOT_STEP_MINUTES:
        return Violation("INVALID_START_TIME", f"Lessons start on {SLOT_STEP_MINUTES}-minute boundaries.",
                         {"starts_at_local": local.isoformat()})
    return None


def check_operating_hours(w: Window) -> Violation | None:
    s, e = to_ist(w.starts_at), to_ist(w.ends_at)
    if s.date() != e.date() or s.time() < OPEN_TIME or e.time() > CLOSE_TIME or e.time() == time(0):
        return Violation("OUTSIDE_OPERATING_HOURS", "Lessons run between 06:00 and 20:00 IST only.",
                         {"starts_at_local": s.isoformat(), "ends_at_local": e.isoformat(),
                          "open": OPEN_TIME.isoformat(), "close": CLOSE_TIME.isoformat()})
    return None


def check_instructor(instr, *, vehicle_type: str, w: Window, requires_woman: bool) -> Violation | None:
    name = instr.full_name
    d = w.ist_date
    if not instr.is_active:
        return Violation("INSTRUCTOR_INACTIVE", f"{name} is not active.", {"instructor_id": str(instr.id)})
    if requires_woman and instr.gender != "female":
        return Violation("WOMAN_INSTRUCTOR_REQUIRED", "This learner may only be taught by a woman instructor.",
                         {"instructor_id": str(instr.id)})
    if vehicle_type not in instr.teaches:
        return Violation("INSTRUCTOR_NOT_QUALIFIED", f"{name} does not teach {vehicle_type.replace('_', '-')}.",
                         {"instructor_id": str(instr.id), "teaches": list(instr.teaches)})
    if instr.licence_expires_on < d:
        return Violation("INSTRUCTOR_LICENCE_EXPIRED",
                         f"{name}'s instructor licence expired on {instr.licence_expires_on.isoformat()}.",
                         {"instructor_id": str(instr.id), "licence_expires_on": instr.licence_expires_on.isoformat()})
    if instr.weekly_off is not None and d.weekday() == instr.weekly_off:
        return Violation("OUTSIDE_INSTRUCTOR_SHIFT", f"{d.strftime('%A')} is {name}'s weekly off.",
                         {"instructor_id": str(instr.id), "weekly_off": instr.weekly_off})
    bs, be = to_ist(w.block_start), to_ist(w.block_end)
    if bs.date() != d or be.date() != d or bs.time() < instr.shift_start or be.time() > instr.shift_end:
        return Violation("OUTSIDE_INSTRUCTOR_SHIFT",
                         f"{name}'s shift is {instr.shift_start:%H:%M}–{instr.shift_end:%H:%M} IST"
                         + (" (pickup travel buffer included)" if w.block_start != w.starts_at else "") + ".",
                         {"instructor_id": str(instr.id), "shift_start": instr.shift_start.isoformat(),
                          "shift_end": instr.shift_end.isoformat(), "block_start_local": bs.isoformat(),
                          "block_end_local": be.isoformat()})
    return None


def check_vehicle(vehicle, *, vehicle_type: str, w: Window) -> Violation | None:
    reg = vehicle.registration_number
    if not vehicle.is_active:
        return Violation("VEHICLE_INACTIVE", f"{reg} is out of service.", {"vehicle_id": str(vehicle.id)})
    if vehicle.vehicle_type != vehicle_type:
        return Violation("VEHICLE_TYPE_MISMATCH",
                         f"{reg} is a {vehicle.vehicle_type.replace('_', '-')}; this course needs a "
                         f"{vehicle_type.replace('_', '-')}.",
                         {"vehicle_id": str(vehicle.id), "vehicle_type": vehicle.vehicle_type,
                          "required_vehicle_type": vehicle_type})
    if vehicle.insurance_expires_on < w.ist_date:
        return Violation("VEHICLE_INSURANCE_EXPIRED",
                         f"{reg}'s insurance expired on {vehicle.insurance_expires_on.isoformat()}.",
                         {"vehicle_id": str(vehicle.id),
                          "insurance_expires_on": vehicle.insurance_expires_on.isoformat()})
    return None


def find_overlap(busy: list[Busy], w: Window) -> Busy | None:
    for b in busy:
        if b.block_start < w.block_end and w.block_start < b.block_end:  # half-open [) ranges, like tstzrange
            return b
    return None


def cancellation_outcome(starts_at: datetime, now: datetime) -> str:
    """'refund' strictly before start-3h; 'consumed' from start-3h until start; then 'not_cancellable'."""
    if now >= starts_at:
        return "not_cancellable"
    return "refund" if now < starts_at - FREE_CANCELLATION_WINDOW else "consumed"
