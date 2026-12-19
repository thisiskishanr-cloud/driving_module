"""Booking guards: the one synchronous extension point of the scheduling engine.

A module that sits *above* lessons (it depends on lessons, so lessons cannot import it) may need to
refuse a booking synchronously, in the same transaction, e.g. "on-road lessons need a valid learner
licence". Events are too late for that, so such a module registers a guard from its `module.py`:

    from app.modules.lessons.policies import register_booking_guard
    register_booking_guard("licence.learner_licence_required", my_guard)

`book_lesson` calls every registered guard after the learner and enrollment rows are locked and the
start time is validated, and before any slot is planned. A guard raises a DomainError to refuse.
Guards never run for `reserve_test_slot` (the licence module validates its own test window).

The second extension point, resource block providers (below), lets a module take a vehicle or an
instructor out of planning; see `register_resource_block_provider`.
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime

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


# =========================================================================================
# Resource blocks: the second extension point (used by the fleet module)
# =========================================================================================
# A module above lessons may know that a vehicle cannot be used on a day (papers expired, service
# due, broken down) or that an instructor is away for a period. It registers a provider; the
# scheduling engine asks every provider while loading a day snapshot, and the planner refuses
# blocked resources exactly like it refuses a busy one. Booking, availability search, test-slot
# reservation and reassignment all plan through the same snapshot, so they can never disagree.
# Providers return rules.Violation objects (the error the planner raises when a resource was
# requested explicitly). They are UX: the owning module also enforces them in the database.
@dataclass(frozen=True)
class InstructorBlock:
    starts_at: datetime          # UTC, half-open [starts_at, ends_at)
    ends_at: datetime
    violation: object            # lessons.rules.Violation


@dataclass
class ResourceBlocks:
    vehicles: dict[uuid.UUID, object] = field(default_factory=dict)              # vehicle_id -> Violation
    instructors: dict[uuid.UUID, list[InstructorBlock]] = field(default_factory=dict)

    def merge(self, other: ResourceBlocks) -> None:
        for vid, v in other.vehicles.items():
            self.vehicles.setdefault(vid, v)
        for iid, blocks in other.instructors.items():
            self.instructors.setdefault(iid, []).extend(blocks)


ResourceBlockProvider = Callable[[Context, uuid.UUID, date], ResourceBlocks]

_BLOCK_PROVIDERS: dict[str, ResourceBlockProvider] = {}


def register_resource_block_provider(name: str, provider: ResourceBlockProvider) -> None:
    """Idempotent by name. provider(ctx, branch_id, ist_day) -> ResourceBlocks."""
    _BLOCK_PROVIDERS[name] = provider


def resource_blocks(ctx: Context, branch_id: uuid.UUID, day: date) -> ResourceBlocks:
    blocks = ResourceBlocks()
    for name in sorted(_BLOCK_PROVIDERS):
        blocks.merge(_BLOCK_PROVIDERS[name](ctx, branch_id, day))
    return blocks


def registered_block_providers() -> list[str]:
    return sorted(_BLOCK_PROVIDERS)
