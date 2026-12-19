# FirstGear: driving school management (phase 1: framework core + scheduling engine)

A modular monolith with an event backbone. A small ERP-style framework core (`backend/app/core`)
sits under three domain modules (`learners`, `courses`, `lessons`). `lessons` holds the scheduling
engine and is the exemplar every future module copies (see **[PATTERN.md](PATTERN.md)**).

Stack: Python 3.13 · FastAPI · SQLAlchemy 2 · Alembic · Pydantic 2 · PostgreSQL 16 (btree_gist exclusion
constraints) · Redis · Next.js 16 + TypeScript + Tailwind 4 · Docker Compose · Pytest.

## Run it

```bash
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:3000 | Web app |
| http://localhost:8000/api/v1/docs | OpenAPI / Swagger UI |
| http://localhost:8000/api/v1/openapi.json | OpenAPI spec |

On every start the API container runs `migrate`, then the idempotent `seed`, then serves. The `worker`
container dispatches outbox events. Data persists in the `pgdata` volume; `docker compose down -v` resets it.

Run the test suite inside Docker (uses a separate `firstgear_test` database):

```bash
docker compose --profile test run --rm tests
```

<details><summary>Without Docker (local Postgres 16 + Redis)</summary>

```bash
cd backend
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export FG_DATABASE_URL=postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear
python -m app.manage migrate && python -m app.manage seed
uvicorn app.main:app --port 8000 &   python -m app.manage worker &
FG_DATABASE_URL=postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear_test pytest
cd ../frontend && npm ci && npm run dev
```
</details>

## Demo logins

The password for every account is **`FirstGear@123`**.

| Role | Email | What to try |
|---|---|---|
| Owner | `owner@firstgear.in` | everything; audit trail `/api/v1/audit`; dead letters `/api/v1/admin/outbox` |
| Office | `office@firstgear.in` | timetable, book for any learner, learners list |
| Instructor | `anita@firstgear.in`, `rahul@…`, `deepa@…`, `joseph@…` | sees only own lessons; completes or marks no-show after start |
| Learner | `aisha@learner.in` (woman instructor **required**), `priya@…` (prefers woman), `vikram@…` (package used up), `arjun@…`, `neha@…` (pay per lesson), `kiran@…` | sees and books only own lessons |

**Seed data:** the 4 courses exactly as specified; 4 instructors (2 women; staggered shifts, one weekly
off); 4 dual-control cars and 2 scooters; 6 learners with enrollments. History is back-dated through the
real service layer: Vikram has 18 completed lessons and 1 no-show, and Kiran has 2 completed and 1 late
cancellation. **Tomorrow 07:00 IST is fully booked**: every instructor on shift has a lesson (Aisha with
Anita, required; Priya with Deepa, preferred; Vikram with Rahul). There is also a pickup lesson at 09:00
(travel buffer blocks 08:30–10:00), a ₹700 refresher, and an evening lesson where Priya's soft preference
falls back to a male instructor.

**Two-minute demo (office login):**
1. Timetable → tomorrow: the busy 07:00 row, hatched pickup buffers, shaded off-shift hours.
2. Book lesson → Kiran, tomorrow 07:00, instructor Anita → `SLOT_CONFLICT_INSTRUCTOR`, with the clashing lesson.
3. Same, but Auto-assign → `NO_INSTRUCTOR_AVAILABLE`, with a reason per instructor
   (`SLOT_CONFLICT_INSTRUCTOR`, `INSTRUCTOR_NOT_QUALIFIED`, `OUTSIDE_INSTRUCTOR_SHIFT`).
4. "Show free slots" → only slots the booking rules accept.
5. Vikram, any free day → booked as **EXTRA LESSON ₹450** (20/20 used).
6. Click a lesson → countdown to start, free-cancellation deadline (start − 3 h), and the outcome of cancelling now.

## Architecture

```
backend/app/
├── core/                    framework; knows no module by name
│   ├── models.py            BaseModel (UUID, branch_id, audit fields, soft delete), User, Branch,
│   │                        AuditLog (append-only), OutboxEvent, ProcessedEvent; automatic read scoping
│   ├── audit.py             ORM before_flush hook: stamps created/updated_by, writes audit rows, refuses hard deletes
│   ├── context.py           Context = db + principal + server clock; ctx.require(), ctx.emit()
│   ├── permissions.py       permission registry (modules declare; undeclared permission = crash, not deny)
│   ├── events.py            DomainEvent, outbox enqueue, dispatcher (SKIP LOCKED, savepoint per handler,
│   │                        idempotency ledger, exponential backoff, dead-letter), Redis wake-up
│   ├── registry.py          discovers app/modules/*/module.py, validates deps, topo-sorts, wires everything
│   ├── errors.py            DomainError(code, message, details); DB constraint name -> error code
│   ├── money.py, timeutil.py   integer paise + ₹ Indian grouping; UTC storage, IST input/display, Clock
│   └── migrations/          Alembic env; core branch
├── modules/
│   ├── learners/            Learner, LearnerNotification (filled by event handlers)
│   ├── courses/             Course, Enrollment (+ package counters, countdown, pricing)
│   └── lessons/             Instructor, Vehicle, Lesson, rules.py (pure), service.py (engine)
├── manage.py                migrate | seed | worker | makemigration <module> | modules
└── seed.py
```

**Each module owns one Alembic branch** (`branch_labels=("lessons",)`, `depends_on=` upstream modules).
`manage.py migrate` collects every module's `migrations/` folder, so a new module needs no config edits.

### Hard rules: service layer and database

| Rule | Service check (error code) | Database guarantee |
|---|---|---|
| No overlapping lessons per instructor | `SLOT_CONFLICT_INSTRUCTOR` | `EXCLUDE USING gist (instructor_id WITH =, slot WITH &&) WHERE active` |
| … per vehicle | `SLOT_CONFLICT_VEHICLE` | same, on `vehicle_id` |
| … per learner | `SLOT_CONFLICT_LEARNER` | same, on `learner_id` |
| Pickup travel buffer (30 min each side) | included in `block_start/block_end` | `slot = tstzrange(block_start, block_end)`; `ck_lessons_block_covers_lesson` |
| 06:00–20:00 IST | `OUTSIDE_OPERATING_HOURS` | `ck_lessons_operating_hours` (`AT TIME ZONE 'Asia/Kolkata'`) |
| Duration from course | computed server-side; client can't send an end time | `ck_lessons_duration_matches` |
| Vehicle type = course type | `VEHICLE_TYPE_MISMATCH` | composite FKs `(course_id, vehicle_type)` and `(vehicle_id, vehicle_type)` |
| Woman instructor when required | `WOMAN_INSTRUCTOR_REQUIRED`; auto-assign filters | FK `(instructor_id, instructor_gender)` + `ck_lessons_woman_instructor_required` |
| Instructor shift / weekly off | `OUTSIDE_INSTRUCTOR_SHIFT` | service only (cross-table, time-varying) |
| Instructor teaches vehicle type | `INSTRUCTOR_NOT_QUALIFIED` | service only |
| Insurance / instructor licence valid on lesson date | `VEHICLE_INSURANCE_EXPIRED`, `INSTRUCTOR_LICENCE_EXPIRED` | service only (expiry changes over time) |
| Booking caps (upcoming, per IST day) | `BOOKING_CAP_REACHED` | learner + enrollment row locks serialize a learner's bookings |
| Package never over-used | counters under row lock | `ck_enrollments_package_not_overdrawn` |
| One active enrollment per course | `ALREADY_ENROLLED` | partial unique index |
| Training cars are dual-control | — | `ck_vehicles_car_dual_control` |
| Audit log immutable | — | triggers reject UPDATE / DELETE / TRUNCATE |

When a request loses a race, the DB constraint fires and the error is translated to the **same code**
the pre-check would have returned (`test_lost_race_is_caught_by_exclusion_constraint`).

### Scheduling semantics
- **Active** lesson = `scheduled | completed | no_show`, not soft-deleted. A cancelled lesson frees its slot.
- **Auto-assign** (instructor and/or vehicle omitted): hard constraints filter; the soft woman preference only
  orders candidates (then least-loaded). Falling back is reported in `assignment_note`. A hard constraint is never relaxed.
- **Cancellation:** `now < start − 3h` → refunded (package credit returned). From `start − 3h` until start →
  consumed and flagged `LATE_CANCELLATION`. After start → `LESSON_ALREADY_STARTED`. `now` is always the server clock;
  request bodies reject unknown fields, so a client can't send one.
- **No-show** → consumed and flagged `NO_SHOW`. Complete or no-show only after start (`LESSON_NOT_STARTED`).
- **Countdown:** enrollment `lessons_left_to_take`, `lessons_remaining` (still bookable), `countdown_display`;
  lesson `countdown.{seconds_until_start, free_cancellation_until, cancellation_outcome_now}`.
- **Extra lessons:** once a package's lessons are all booked or taken, the next booking is
  `is_extra`, flagged `EXTRA_LESSON`, ₹450, and doesn't touch package counters. Refresher is ₹700 per lesson.
- **Events:** `lessons.LessonBooked | LessonCancelled | LessonCompleted | LessonNoShow`. `learners` turns them
  into an in-app inbox (`GET /api/v1/learners/me/notifications`) without importing `lessons`.

### Error contract
Every error is `{"error": {"code": "UPPER_SNAKE", "message": "...", "details": {...}}}`.
Status: 401 auth · 403 `PERMISSION_DENIED` · 404 `NOT_FOUND` (also for rows outside your record rules,
so existence isn't leaked) · 409 resource conflicts (`SLOT_CONFLICT_*`, `NO_*_AVAILABLE`) · 422 validation
(`VALIDATION_ERROR`) and business rules · 429 `AUTH_RATE_LIMITED`.

### Roles

| Permission | owner | office | instructor | learner |
|---|---|---|---|---|
| read all lessons / learners / enrollments | ✓ (all branches) | ✓ (own branch) | own lessons; branch learners | own only |
| book / cancel | ✓ | ✓ | — | own only |
| complete / no-show | ✓ | ✓ | own lessons | — |
| courses, instructors, vehicles: write | ✓ | — | — | — |
| audit trail, dead-letter queue | ✓ | — | — | — |

Live matrix: `GET /api/v1/meta/permissions`.

## Test results

**65 passed**, all against real PostgreSQL migrated by the real migrations. They also pass inside Docker
(`docker compose --profile test run --rm tests`). `ruff check` is clean, and the frontend passes `tsc` and `next build`.

| File | Covers |
|---|---|
| `test_scheduling.py` (20) | instructor/vehicle/learner double-booking, back-to-back allowed, hours incl. IST vs UTC, course duration, vehicle-type mismatch, qualification, shift, pickup buffer (and buffer vs shift), insurance/licence expiry (incl. expiry-day boundary), woman hard/soft, caps, past/off-grid, availability == booking |
| `test_concurrency.py` (5) | threaded races: exactly one of N wins for an instructor and for a vehicle; deterministic lost race caught by the exclusion constraint; raw SQL inserts rejected; cancel frees slot |
| `test_lifecycle.py` (11) | cancel at start−3h−1s refunds; at exactly start−3h consumed; after start refused; client-supplied clock rejected; countdown follows server clock; package countdown + extra-lesson flag; refund returns credit; per-lesson pricing; no-show consumed + flagged; course completion |
| `test_rbac.py` (10) | 401s, deactivated users, learner isolation (404 not 403), learner can't book or cancel others', instructor sees and closes only own, office vs owner, **branch isolation**, published matrix |
| `test_audit.py` (6) | create/update/soft-delete audited with actor and diffs; booking and counter changes audited; secrets redacted; UPDATE/DELETE/TRUNCATE on audit_log rejected by DB; hard delete refused |
| `test_events.py` (5) | outbox row in same tx (none on rollback); idempotent redelivery; retry/backoff → dead-letter → requeue; handler partial writes rolled back by savepoint; all four event types |
| `test_framework.py` (8) | **migrations == models** (Alembic autogenerate diff is empty), module discovery order, undeclared permission crashes, paise/₹ formatting, UTC/IST, OpenAPI error docs, validation error shape, **seed idempotent** |

The pattern was also checked: a `payments` module copied from PATTERN.md's code blocks, with no core
changes, migrated and passed its own tests plus the full suite (68 passed). It isn't shipped, since it's out of scope for this phase.

## Defaults I chose

- **Branches:** every record has `branch_id`. Office, instructors and learners are confined to their branch automatically.
  Owners see all branches. The seed creates one branch, "Kochi (Main)".
- **Slot grid:** 15 minutes. **Pickup buffer:** 30 min before and after, and it must fit the instructor's shift.
- **Caps (per course, editable):** 4 upcoming lessons; per day 2 for two-wheeler and 1 for car courses.
  Refresher: 3 upcoming, 1 per day.
- **Learner overlap** is also a hard DB constraint. The spec didn't ask for it, but a learner can't be in two cars.
- **Extra flag is decided at booking time.** If an earlier covered lesson is later refunded, an already-booked extra
  stays extra (it was quoted ₹450). The next new booking uses the returned credit.
- **Insurance/licence** are valid through their expiry date, checked against the lesson's IST date.
- **Naive datetimes in the API are read as IST.** Responses are UTC (`Z`) plus `*_local` IST strings.
- **JWT** (HS256, 12 h). Token issue time uses the real clock; business rules use the injectable `Clock`.
  Login is rate-limited in Redis (10 attempts per 5 min per email, skipped if Redis is down).
- **Redis** is an accelerator: it wakes the worker instantly after commit. The worker also polls every 2 s,
  so losing Redis loses no events.
- **Audit log** is never truncated, even by the tests. It has a monotonic `seq`, so order is exact even when timestamps tie.

## Deliberately left out of phase 1

- Billing, invoices and payment collection (prices are recorded in paise; nothing is charged). Licence-test
  booking, documents (LL/DL uploads), SMS/WhatsApp, reports and dashboards.
- Admin UI for courses, instructors, vehicles and users (the API exists; the UI is limited to the four required screens).
  Learner self-registration and password reset.
- Rescheduling as one operation (do cancel + book), recurring lessons, holidays/branch calendars, per-day shift
  exceptions, instructor leave.
- Travel-time estimates between pickup addresses (a fixed buffer is used).
- Refresh tokens / token revocation lists. Multi-tenant (multiple schools); branches exist, tenants don't.
- Distributed tracing and metrics. Logs only.
