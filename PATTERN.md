# PATTERN.md — how to add a domain module to FirstGear

This is the recipe every new module follows. Copy it literally. The `lessons` module is the
reference implementation: when in doubt, open the same file in `app/modules/lessons/` and copy its shape.

**Golden rule: a new module is a new folder. Do not edit anything under `app/core/`.**
If you think you need a core change, you are probably putting a business rule in the wrong place.

---

## 0. Mental model (read once)

```
HTTP (api.py)  ──►  service.py  ──►  models.py  ──►  PostgreSQL
   parse/serialize    ALL business rules     tables + DB constraints
   no rules           permission checks      (final arbiter)
                      record rules
                      ctx.emit(events) ─────► outbox ─► worker ─► other modules' handlers.py
```

| Thing | Where it lives | Never put it in |
|---|---|---|
| Permission check (`ctx.require(...)`) | `service.py`, first line of every public function | `api.py` |
| Record rule ("learners see only their own rows") | `service.py` `_visible_*()` query builder | `api.py`, frontend |
| Business rule (hours, caps, pricing) | `service.py` (or a pure `rules.py` when it is shared/complex) | `api.py`, `schemas.py` |
| Hard invariant that the DB can express | **also** as a constraint in `models.py` + migration | only in Python |
| "Now" | `ctx.now` (server clock) | `datetime.now()`, request body |
| Money | `int` paise, columns named `*_paise` | float, Decimal, rupees |
| Datetimes | `DateTime(timezone=True)`, stored UTC | naive datetimes |
| Cross-module reaction | event handler subscribed by event *name* | importing an upstream module |

What you get for free by inheriting `BaseModel` (do not re-implement any of it):
UUID `id`, `branch_id` (auto-filled from the actor), `created_at/by`, `updated_at/by`,
soft delete `deleted_at` (soft-deleted rows vanish from all ORM reads), branch isolation on all
ORM reads, an **audit log row for every insert/update/soft-delete** (same transaction), and
refusal of hard deletes.

---

## 1. Folder layout

Example: a `payments` module that records fees, including the ₹450 extra lessons that `lessons` flags.

```
backend/app/modules/payments/
├── __init__.py            # empty
├── module.py              # manifest: name, deps, permissions, handlers, constraint→error map
├── models.py              # SQLAlchemy models (inherit BaseModel)
├── schemas.py             # Pydantic in/out schemas
├── service.py             # business logic + permission checks
├── api.py                 # FastAPI router (thin)
├── events.py              # events this module PUBLISHES (optional)
├── handlers.py            # events this module CONSUMES (optional)
└── migrations/
    └── payments_0001_initial.py
backend/tests/test_payments.py
```

The registry discovers the folder automatically. Folder name == `module.name`.

## 2. `models.py`

```python
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel


class Payment(BaseModel):
    __tablename__ = "payments"                      # plural snake_case

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"))
    kind: Mapped[str] = mapped_column(String(20))   # 'package' | 'extra_lesson' | 'per_lesson'
    amount_paise: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="due", server_default="due")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # Short names: the naming convention turns name="amount_positive" into
        # "ck_payments_amount_positive". That full name is what you map to an error code.
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("status IN ('due','paid','void')", name="status_valid"),
        CheckConstraint("(status = 'paid') = (paid_at IS NOT NULL)", name="paid_at_matches_status"),
        UniqueConstraint("lesson_id", name="uq_payments_lesson_id"),  # one charge per lesson
    )
```

Rules:
- Inherit `BaseModel`. Never declare `id`, `branch_id`, `created_*`, `updated_*`, `deleted_at` yourself.
- Express every invariant the DB *can* check as a constraint: `CheckConstraint`, `UniqueConstraint`,
  partial unique `Index(..., unique=True, postgresql_where=...)`, composite `ForeignKeyConstraint`
  (see `lessons/models.py` for composite FKs that enforce "vehicle type == course type"), and
  `ExcludeConstraint` for no-overlap rules on time ranges.
- Secrets: list the columns in `__audit_redact__ = frozenset({...})` so the audit log stores `***`.
- Status values are short strings plus a `CheckConstraint`, not Postgres ENUMs (easier migrations).

## 3. Migration `migrations/payments_0001_initial.py`

Each module owns one Alembic **branch**. Hand-write the first migration; it must match `models.py`
exactly (a test enforces this; see step 9).

```python
"""payments: payments

Revision ID: payments_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "payments_0001"
down_revision = None                       # first revision of this module's branch
branch_labels = ("payments",)              # == module name
depends_on = ("lessons_0001",)             # MINIMAL set of revisions you need (see below)

# depends_on must be minimal: list only revisions that are not already ancestors
# of another listed one (lessons_0001 -> courses_0001 -> learners_0001 -> core_0001,
# so lessons_0001 alone covers all of them). A redundant entry makes Alembic fail
# with KeyError on a fresh DB or "overlaps with other requested revisions" when
# upgrading an existing one. tests/test_migrations.py enforces this, and
# `python -m app.manage migrate` repairs version tables stamped by older graphs.


def upgrade() -> None:
    op.create_table(
        "payments",
        *base_columns("payments"),          # id, branch_id, audit columns, PK — always first
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_payments_learner_id_learners"), nullable=False),
        sa.Column("lesson_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("lessons.id", name="fk_payments_lesson_id_lessons")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount_paise", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), server_default="due", nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("amount_paise > 0", name="ck_payments_amount_positive"),
        sa.CheckConstraint("status IN ('due','paid','void')", name="ck_payments_status_valid"),
        sa.CheckConstraint("(status = 'paid') = (paid_at IS NOT NULL)", name="ck_payments_paid_at_matches_status"),
        sa.UniqueConstraint("lesson_id", name="uq_payments_lesson_id"),
    )
    create_branch_index(op, "payments")
    op.create_index("ix_payments_learner_id", "payments", ["learner_id"])   # for index=True columns


def downgrade() -> None:
    op.drop_table("payments")
```

Name every constraint explicitly in the migration, using the full name the convention produces:

| Model declares | DB name |
|---|---|
| `CheckConstraint(..., name="x")` | `ck_<table>_x` |
| `mapped_column(..., unique=True)` on col `c` | `uq_<table>_c` |
| `mapped_column(..., index=True)` on col `c` | `ix_<table>_c` |
| `ForeignKey` on col `c` to table `t` | `fk_<table>_c_<t>` |
| explicit `name=` on `UniqueConstraint`/`ForeignKeyConstraint`/`Index`/`ExcludeConstraint` | used verbatim |

Later changes: `python -m app.manage makemigration payments "add refunds"` autogenerates the next
revision on the `payments` branch. Review it, and add by hand anything autogenerate misses
(exclusion constraints, triggers, data migrations). Never edit a migration that has been released.

## 4. `schemas.py`

```python
import uuid
from typing import Literal

from pydantic import Field, computed_field

from app.core.money import format_inr
from app.core.schemas import OutSchema, Schema, UTCDateTime


class PaymentCreate(Schema):                  # Schema = extra="forbid": unknown fields -> 422
    learner_id: uuid.UUID
    kind: Literal["package", "extra_lesson", "per_lesson"]
    amount_paise: int = Field(gt=0)


class PaymentOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    lesson_id: uuid.UUID | None
    kind: str
    amount_paise: int
    status: str
    paid_at: UTCDateTime | None               # UTC out, always with 'Z'
    created_at: UTCDateTime

    @computed_field
    @property
    def amount_display(self) -> str:          # "₹450.00": display text next to the raw paise
        return format_inr(self.amount_paise)
```

- Input datetimes: use `InDateTime` (aware → UTC; naive → read as IST wall clock).
- Output datetimes: `UTCDateTime`. Add `*_local` IST strings (`ist_iso(...)`) when a UI needs them.
- Never accept "now", "branch_id", "created_by" or prices that the server computes from the client.

## 5. `service.py`

```python
import uuid

from sqlalchemy import select

from app.core.context import Context
from app.core.errors import NotFound, RuleViolation
from app.core.principal import Role
from app.modules.learners import service as learners          # downward dependency: allowed
from app.modules.payments.models import Payment
from app.modules.payments.schemas import PaymentCreate


def _visible(ctx: Context):
    """Record rule. Branch isolation and soft-delete filtering are already automatic."""
    q = select(Payment)
    if ctx.role == Role.learner:
        ctx.require("payments.read_own")
        return q.where(Payment.learner_id == learners.require_own_learner(ctx).id)
    ctx.require("payments.read")
    return q


def get_payment(ctx: Context, payment_id: uuid.UUID, *, for_update: bool = False) -> Payment:
    q = _visible(ctx).where(Payment.id == payment_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    payment = ctx.db.scalar(q)
    if payment is None:
        raise NotFound("NOT_FOUND", "Payment not found.")       # 404, never 403, for hidden rows
    return payment


def record_payment(ctx: Context, data: PaymentCreate) -> Payment:
    ctx.require("payments.write")                               # FIRST line, always
    learner = learners.get_learner(ctx, data.learner_id)        # reuse upstream services, not raw queries
    payment = Payment(learner_id=learner.id, kind=data.kind, amount_paise=data.amount_paise, status="due")
    ctx.db.add(payment)
    ctx.db.flush()                                              # surface DB errors here, not at commit
    return payment


def mark_paid(ctx: Context, payment_id: uuid.UUID) -> Payment:
    ctx.require("payments.write")
    payment = get_payment(ctx, payment_id, for_update=True)     # lock before a state transition
    if payment.status != "due":
        raise RuleViolation("INVALID_STATE_TRANSITION", f"Payment is already {payment.status}.",
                            details={"status": payment.status})
    payment.status = "paid"
    payment.paid_at = ctx.now                                   # server clock only
    ctx.db.flush()
    return payment
```

Rules:
- Every public function takes `ctx: Context` first and starts with `ctx.require("<module>.<perm>")`.
- Raise `DomainError` subclasses with an UPPER_SNAKE `code`: `NotFound` (404), `PermissionDenied` (403),
  `Conflict` (409, resource clash), `RuleViolation` (422, a business rule said no). Put machine-usable
  context in `details` (ids, limits, current values).
- Don't commit. The request's unit of work (`get_db`) commits or rolls back. Do `flush()`.
- Concurrency: lock the parent row (`with_for_update()`) before you check-then-write a counter or a
  state. Use one global lock order (see the `lessons/service.py` docstring). If a DB constraint can
  lose a race, wrap the insert in `with ctx.db.begin_nested():` and convert with
  `translate_integrity_error(exc)` so the loser gets the same error code as the pre-check.
- Soft delete = `obj.deleted_at = ctx.now`. Never `db.delete(obj)` (refused for BaseModel).
- Complex or shared rule logic goes in a pure `rules.py` (plain data in, `Violation | None` out),
  like `lessons/rules.py`, so it is unit-testable and reused by search and booking.

## 6. `events.py` and `handlers.py`

Publish (in the module that owns the state change):

```python
from typing import ClassVar
import uuid
from app.core.events import DomainEvent

class PaymentReceived(DomainEvent):
    event_type: ClassVar[str] = "payments.PaymentReceived"   # "<module>.<PastTense>"; a public contract
    aggregate_type: ClassVar[str] = "payment"
    learner_id: uuid.UUID
    amount_paise: int

# in service.mark_paid, after the change:
#     ctx.emit(PaymentReceived(aggregate_id=payment.id, learner_id=payment.learner_id,
#                              amount_paise=payment.amount_paise))
```

Consume (by event *name*, so this works for any module, including upstream ones):

```python
import uuid
from sqlalchemy import select
from app.core.context import Context
from app.core.events import EventEnvelope, EventHandler
from app.modules.payments.models import Payment


def bill_extra_lesson(ctx: Context, env: EventEnvelope) -> None:
    p = env.payload
    if not p["is_extra"]:
        return
    lesson_id = uuid.UUID(str(env.aggregate_id))
    if ctx.db.scalar(select(Payment.id).where(Payment.lesson_id == lesson_id)):
        return                                      # belt and braces; the framework already dedupes
    ctx.db.add(Payment(branch_id=env.branch_id, learner_id=uuid.UUID(p["learner_id"]), lesson_id=lesson_id,
                       kind="extra_lesson", amount_paise=p["price_paise"], status="due"))


HANDLERS = [EventHandler("payments.bill_extra_lesson", "lessons.LessonBooked", bill_extra_lesson)]
```

Handler rules:
- The handler `name` is the idempotency key: globally unique and **never renamed**.
- It runs in a SAVEPOINT together with its "processed" marker. Raising an exception rolls back its
  writes and schedules a retry with backoff; after 5 attempts the event is dead-lettered
  (`GET /api/v1/admin/outbox?status=dead`, then `POST .../requeue`).
- `ctx` is a system context scoped to the event's branch. Don't call `ctx.require` in handlers.
- Don't call external services directly from a service function. Emit an event and do it in a handler.
- Add a DB unique key on the source id where you can (`uq_payments_lesson_id` above,
  `learner_notifications.event_id` in `learners`) as a second idempotency guard.

### 6b. Refusing another module's operation synchronously (booking guards)

Events run after commit, so they cannot say "no". When a module above `lessons` must refuse a booking
inside the booking transaction, register a guard from its `module.py` (see `licence/module.py`):

```python
from app.modules.lessons.policies import register_booking_guard
register_booking_guard("licence.learner_licence_required", learner_licence_guard)   # fn(ctx, BookingRequest)
```

The guard raises a `DomainError` to refuse. `lessons` never imports the guarding module.

### 6c. Taking a vehicle or instructor out of planning (resource block providers)

A guard refuses a *request*. When a module knows a *resource* is unusable (papers expired, broken
down, instructor away), register a block provider instead (see `fleet/module.py`):

```python
from app.modules.lessons.policies import register_resource_block_provider
register_resource_block_provider("fleet.vehicle_and_instructor_availability", block_provider)
# block_provider(ctx, branch_id, ist_day) -> policies.ResourceBlocks(vehicles={id: Violation},
#                                                                    instructors={id: [InstructorBlock]})
```

The scheduling engine reads the providers while loading a day snapshot, so booking, the availability
search, test slots and reassignment all skip blocked resources, and an explicit request for one fails
with the provider's error code. Back it with a DB constraint or trigger where you can (fleet adds a
trigger on `lessons`); the lesson exclusion constraints stay the guarantee against double booking.

## 7. `api.py`

```python
import uuid
from fastapi import APIRouter, Depends, status
from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES
from app.modules.payments import service
from app.modules.payments.schemas import PaymentCreate, PaymentOut

router = APIRouter(prefix="/payments", tags=["payments"], responses=ERROR_RESPONSES)


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def record_payment(body: PaymentCreate, ctx: Context = Depends(get_ctx)):
    return service.record_payment(ctx, body)


@router.post("/{payment_id}/mark-paid", response_model=PaymentOut)
def mark_paid(payment_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.mark_paid(ctx, payment_id)
```

The router is mounted under `/api/v1` by the registry. Endpoints are three lines: parse, call the
service, return. No `if role == ...` and no queries here. State transitions are `POST /{id}/<verb>`.

## 8. `module.py`

```python
from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.payments import models  # noqa: F401   (registers tables in metadata — required)
from app.modules.payments.api import router
from app.modules.payments.handlers import HANDLERS

module = Module(
    name="payments",                         # == folder name == migration branch label
    label="Payments",
    depends_on=("learners", "lessons"),      # modules you import from or FK into
    router=router,
    permissions={                            # must be prefixed "payments."
        "payments.read": {Role.owner, Role.office},
        "payments.read_own": {Role.learner},
        "payments.write": {Role.owner, Role.office},
    },
    handlers=HANDLERS,
    constraint_errors={                      # DB constraint name -> API error code
        "uq_payments_lesson_id": ConstraintMessage("LESSON_ALREADY_BILLED", "This lesson already has a charge."),
        "ck_payments_amount_positive": ConstraintMessage("VALIDATION_ERROR", "Amount must be positive.", 422),
    },
)
```

Dependency direction: you may import from modules listed in `depends_on`, and they must never import
you. Talk upward only through events. The registry rejects missing dependencies and cycles at startup.

## 9. Tests `tests/test_payments.py`

Use the shared fixtures in `tests/conftest.py`: `client`, `clock` (a `FixedClock` injected as the
server clock), `world` (a full school built through the services), `login()`, `book()`, `at()`, `code()`.

```python
from app.core.db import SessionLocal
from app.core.events import dispatch_pending
from tests.conftest import TOMORROW, at, book, code, login


def test_extra_lesson_is_billed_once(client, world, clock):
    h = login(client, world.emails["office"])
    for d in range(3):                                   # the test car course has 3 lessons
        book(client, h, world.enrollments["vikram"], at(TOMORROW, 9 + 2 * d))
    extra = book(client, h, world.enrollments["vikram"], at(TOMORROW, 15)).json()
    dispatch_pending(SessionLocal, clock)
    dispatch_pending(SessionLocal, clock)                # idempotent
    ...assert exactly one 45000-paise 'extra_lesson' payment for extra["id"]


def test_learner_cannot_record_payments(client, world):
    h = login(client, world.emails["vikram"])
    r = client.post("/api/v1/payments", headers=h,
                    json={"learner_id": str(world.learners["vikram"]), "kind": "package", "amount_paise": 100})
    assert r.status_code == 403 and code(r) == "PERMISSION_DENIED"
```

Minimum test set for every module:
1. Happy path through the API.
2. Each business rule rejects with its exact error `code`.
3. RBAC: each role that must not act gets 403, and rows it must not see give 404.
4. Each DB constraint rejects a raw insert that bypasses the service (see `test_concurrency.py`).
5. Audit: an update produces an `audit_log` row with the right diff (see `test_audit.py`).
6. If you consume events: dispatch twice, effect happens once.
7. If two requests can race: a threaded test where exactly one wins (see `test_concurrency.py`).

Also add your new tables to `DATA_TABLES` in `tests/conftest.py` (truncation between tests).
`test_migrations_match_models_exactly` will fail if your migration and models disagree. Fix the migration.

## 10. Done checklist

- [ ] Folder `app/modules/<name>/` with the files above; nothing under `app/core/` changed
- [ ] `python -m app.manage modules` lists the module in the right order
- [ ] `python -m app.manage migrate` applies the branch; `pytest` passes, including the drift test
- [ ] Every service function starts with `ctx.require`; record rules in `_visible_*()`
- [ ] Every DB-expressible invariant is a named constraint, mapped in `constraint_errors`
- [ ] Money in `*_paise` ints; datetimes tz-aware; "now" from `ctx.now`
- [ ] Error codes are UPPER_SNAKE, documented in the README error table if user-facing
- [ ] `ruff check app tests` is clean
- [ ] If the module needs demo data: extend `app/seed.py` **through your service functions**,
      keyed on natural keys so re-running is a no-op
