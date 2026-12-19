"""Booking guards: the one synchronous extension point of the scheduling engine.

A module that sits *above* lessons (it depends on lessons, so lessons cannot import it) may need to
refuse a booking synchronously, in the same transaction, e.g. "on-road lessons need a valid learner
licence". Events are too late for that, so such a module registers a guard from its `module.py`:

    from app.modules.lessons.policies import register_booking_guard
    register_booking_guard("licence.learner_licence_required", my_guard)

`book_lesson` calls every registered guard after the learner and enrollment rows are locked and the
start time is validated, and before any slot is planned. A guard raises a DomainError to refuse.
Guards never run for `reserve_test_slot` (the licence module validates its own test window).
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.core.context import Context


@dataclass(frozen=True)
class BookingRequest:
    learner_id: uuid.UUID
    enrollment_id: uuid.UUID
    course_vehicle_type: str
    lesson_type: str
    starts_at: datetime          # UTC
    trial: bool                  # prospect trial drive booked by the enquiries module


BookingGuard = Callable[[Context, BookingRequest], None]

_GUARDS: dict[str, BookingGuard] = {}


def register_booking_guard(name: str, guard: BookingGuard) -> None:
    """Idempotent by name, so re-importing a module.py does not register a guard twice."""
    _GUARDS[name] = guard


def run_booking_guards(ctx: Context, request: BookingRequest) -> None:
    for name in sorted(_GUARDS):
        _GUARDS[name](ctx, request)


def registered_guards() -> list[str]:
    return sorted(_GUARDS)
