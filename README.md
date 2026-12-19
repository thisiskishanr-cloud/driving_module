# FirstGear: driving school management (framework core, scheduling engine, licence & progress)

A modular monolith with an event backbone. A small ERP-style framework core (`backend/app/core`)
sits under the domain modules `learners`, `courses`, `lessons`, `enquiries`, `progress` and `licence`.
`lessons` holds the scheduling engine and is the exemplar every future module copies (see
**[PATTERN.md](PATTERN.md)**). `progress` and `licence` (phase 2) are described in
[Licence & progress](#licence--progress-phase-2).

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
container dispatches outbox events, and `licence-alerts` runs the LL expiry-alert job every hour (it is idempotent). Data persists in the `pgdata` volume; `docker compose down -v` resets it.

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

## Licence & progress (phase 2)

Two modules, added by the PATTERN.md recipe with **no change under `app/core/`**.
`progress` depends on learners, courses, lessons; `licence` depends on those and on progress.

### Licence pipeline (`app/modules/licence`)

`LL applied → waiting 30 days → test booked → passed / failed (→ retest)`

| Rule | Service | Database |
|---|---|---|
| Earliest test date = LL issue + 30 days; expiry = issue + 6 months; computed, never typed | `IssueLLIn` only accepts number + issue date | `GENERATED ALWAYS` columns `earliest_test_date`, `ll_expiry_date` |
| Test only inside `[issue + 30d, expiry]` | `TEST_DATE_TOO_EARLY` / `TEST_DATE_AFTER_EXPIRY` (422, details give the window) | trigger `ck_licence_test_attempts_within_ll_window` |
| Retest at least 7 days after a fail | `RETEST_TOO_EARLY` | — |
| Test day reserves the **practised vehicle** (most completed on-road lessons, ties → most recent) | `lessons.reserve_test_slot` books a 120-min `driving_test` lesson through the normal planner | the existing `ex_lessons_vehicle_overlap` / instructor / learner exclusion constraints |
| Result recorded by office/owner with a document reference | `DOCUMENT_REFERENCE_REQUIRED` | `ck_licence_test_attempts_result_recorded` |
| Pass counts only after verification by a **different** staff member | status `awaiting_verification` until `verify`; `FOUR_EYES_REQUIRED` | `ck_licence_test_attempts_four_eyes`, `verify_pass_only` |
| Learner self-report is never counted | stored in `learner_reported_result`, shown to the office | — |
| Fail → extra-lesson suggestion | focus = skills below the readiness minimum (else the two lowest); count = 2 + weak skills, max 6 | `licence_suggestions` |
| On-road lessons need a valid LL on the lesson date, or a passed test for that vehicle class. Theory/simulator lessons and enquiry trial drives are exempt | booking guard → `LEARNER_LICENCE_REQUIRED` / `LEARNER_LICENCE_EXPIRED`; flag `FG_LICENCE_REQUIRE_LL_FOR_ON_ROAD` (default `true`) | — |
| Expiry alerts at 30 / 7 / 1 days, never twice | `run_expiry_alerts` sends only the tightest threshold reached, emits `licence.ExpiryAlertDue` via the outbox; the handler logs + writes a learner notification | `uq_licence_expiry_alerts_case_id_threshold_days_ll_expiry_date`, plus `learner_notifications.event_id` |

Run the alert job: `POST /api/v1/licence/jobs/expiry-alerts` (office/owner), `python -m app.modules.licence.jobs`
(cron, daily), or the `licence-alerts` compose service (hourly loop).

### Progress (`app/modules/progress`)

- **Skill ratings**: one per completed on-road or simulator lesson; clutch, brake, steering, hill start,
  parking, road awareness, each 1–5 (two-wheelers are gearless scooters, so no clutch). **Only the instructor
  who taught the lesson** can rate it: another instructor gets 404 (the lesson is hidden by the lessons
  record rule), office/owner/learner get 403, and a DB trigger (`ck_skill_ratings_lesson_consistent`) refuses
  a raw insert for someone else's lesson.
- **Visibility**: office and owner see everything; the learner sees their own (the parent uses the learner's
  portal login); an instructor sees only ratings they entered, and no readiness or practice results.
- **Practice tests**: 30 road-sign and rules questions (`progress/question_bank.py`, seeded idempotently by code).
  Each attempt draws 15 in a fresh random order (stored on the attempt), runs for 10 minutes on the **server**
  clock (15 s grace), hides the answer key until it is finished, and stores answers and score. An abandoned
  attempt is closed as expired (score 0) when the next one starts.

### Readiness score (`progress/rules.py`, formula `readiness-v1`)

Pure function: no I/O, no clock, no randomness, **no LLM**. Exact `Fraction` arithmetic.

```
applicable skills  car: all six · two_wheeler: all but clutch
skill_mean(s)      mean of the 3 most recent ratings of skill s (by lesson start time)
normalised(s)      (skill_mean(s) − 1) / 4          (never rated → 0)
skill_component    mean of normalised(s) over applicable skills          ∈ [0, 1]
practice_component best score of the 3 most recent finished attempts / 100 (none → 0)
score              round_half_up(100 × (0.7 × skill_component + 0.3 × practice_component))

ready_for_test  ⇔  G1 score ≥ 70
                 ∧  G2 every applicable skill rated, skill_mean ≥ 3
                 ∧  G3 best recent practice score ≥ 60
```

Instructor ratings weigh 0.7 and the practice test 0.3. `GET /api/v1/progress/learners/{id}/readiness`
returns every input (the exact ratings and attempts used), each skill's mean, the gates, the exact fraction
(`exact_score`) and a SHA-256 `inputs_hash`, so a reviewer can recompute it by hand. Worked example (tested):
all six skills rated 4 and a best practice score of 80 give 100 × (0.7 × 0.75 + 0.3 × 0.8) = 76.5 → **77**, ready.

### Scheduling changes (the one deviation from "don't touch scheduling")

The spec needs lesson types (theory/simulator are exempt from the LL rule) and a test-day vehicle block
"through the scheduling service", so `lessons` gained, additively (migration `lessons_0002`):
`lesson_type` (`on_road` default, `theory`, `simulator`, `driving_test`); a nullable `vehicle_id` for
theory/simulator (with a check tying the two together); pickups only on on-road lessons;
`reserve_test_slot` / `release_test_slot` / `close_test_slot`; and `policies.register_booking_guard`, a
synchronous hook so a module *above* lessons can refuse a booking without lessons importing it.
Existing rows become `on_road`, and every phase-1 test passes unchanged. Nothing under `app/core/` changed.

### Demo (after `docker compose up --build`, password `FirstGear@123`)

1. **office@firstgear.in → Licence.** Every column has a card. Karthik: LL applied. Aisha/Arjun: waiting (badge
   "test from …"). Priya: eligible now. Vikram: test booked on his practised car, **LL expires in ~18 days**
   (amber badge), readiness **93 · ready**. Kiran: failed, retest in 4 days, a suggestion of 6 extra
   lessons on the four skills where his ratings are below 3. Neha: passed, DL verified.
2. Click **Run expiry alerts** twice: the first run sends Vikram's 30-day alert, the second sends 0 ("already sent").
3. Karthik → **Issue LL** with today's date; the server computes the window. Try **Book test** for Priya
   → `NO_PRACTISED_VEHICLE`. Try any date before the window → `TEST_DATE_TOO_EARLY`; after expiry → `TEST_DATE_AFTER_EXPIRY`.
4. **Book lesson** for Karthik (on-road) → `LEARNER_LICENCE_REQUIRED`; switch the type to *Theory* → booked, no vehicle.
   Book any lesson on Vikram's car at his test time → `SLOT_CONFLICT_VEHICLE`.
5. **Progress** → pick Vikram: skill chart, every rating, and readiness with each input and gate.
6. **kiran@learner.in → Progress**: take the timed practice test; answers are revealed after submit. **Licence**:
   see the suggestion and retest date.
7. **anita@firstgear.in → Progress**: rate her own completed lessons. Other instructors' lessons are not listed.
8. Record and verify a result: Vikram's test is in the future (`TEST_NOT_TAKEN_YET`). The API tests walk the
   whole fail → retest → pass → self-report → four-eyes verify flow (`tests/test_licence.py`).

### New error codes

`LEARNER_LICENCE_REQUIRED`, `LEARNER_LICENCE_EXPIRED`, `TEST_DATE_TOO_EARLY`, `TEST_DATE_AFTER_EXPIRY`,
`RETEST_TOO_EARLY`, `LL_NOT_ISSUED`, `NO_PRACTISED_VEHICLE`, `TEST_ALREADY_BOOKED`, `TEST_NOT_TAKEN_YET`,
`FOUR_EYES_REQUIRED`, `DOCUMENT_REFERENCE_REQUIRED`, `TEST_SLOT_MANAGED_BY_LICENCE`, `NO_TEST_TAKEN`,
`LICENCE_CASE_EXISTS`, `NOT_LESSON_INSTRUCTOR`, `LESSON_NOT_COMPLETED`, `LESSON_ALREADY_RATED`,
`SKILL_NOT_APPLICABLE`, `SKILL_RATING_NOT_APPLICABLE`, `ATTEMPT_ALREADY_FINISHED`, `ANSWER_COUNT_MISMATCH`,
`INVALID_ANSWER`, `QUESTION_BANK_EMPTY`.

### Left out of phase 2

- No separate **parent** role or account: parents use the learner's portal login. A linked guardian
  login would be a new role plus a record rule.
- Document **uploads** (LL/DL scans, RTO result sheets): only the reference string is stored.
- Real **SMS/WhatsApp** delivery of alerts: log + in-app inbox only, behind the event handler.
- Sarathi/RTO integration: LL and test dates are entered by the office.
- Booking the suggested extra lessons is still a manual step on the Book screen; editing a submitted
  rating isn't supported; question images (signs are described in words).

## Fleet & disruptions (phase 3)

### Migration graph fix (done first)

Upgrading a database stamped at `enquiries_0001` + `licence_0001` to include money failed. The cause
was that `money_0001.depends_on` (and others) listed revisions that were already ancestors of other
listed ones. Alembic then removes the same head twice, which raises `KeyError` in `update_to_step`, or
reports "overlaps with other requested revisions" once the version table holds a revision and its
ancestor. The fixes:

- Every `depends_on` is now **minimal**, and `test_every_depends_on_is_minimal` enforces it.
- `python -m app.manage migrate` first drops redundant ancestor rows from `alembic_version` (logged),
  so databases stamped by the old graph upgrade cleanly.
- `tests/test_migrations.py` upgrades a pre-money database to head, a pre-fleet (money-head) database,
  databases with redundant rows (raw Alembic still fails, `migrate()` repairs), and a database migrated
  with the old money dependency.

### What was built (`app/modules/fleet`)

| Area | Behaviour | DB guarantee |
|---|---|---|
| **Vehicle record** | Papers: insurance (on `vehicles`), fitness, PUC. Service due by date *or* odometer. Badges: ok / due soon (30 days, 500 km) / expired. An expired paper, due service or breakdown takes the vehicle out of planning: an explicit request gets `VEHICLE_*`, and auto-assign and availability skip it. | `trg_fleet_lessons_resource_guard` on `lessons` (insurance, fitness, PUC, service, availability) |
| **Alerts** | `fleet.jobs` (compose `fleet-jobs`, every 5 min) queues the tightest reached 30/7/1-day alert per paper/service date, then "lapsed". Renewing a paper or recording a service resolves its alerts. | `uq_office_queue_items_dedupe_key`: one alert per key |
| **Fuel log** | Odometer is required and can't go backwards. Mileage uses the full-tank method (km since last fill ÷ litres). Outside the band (car 8–22, two-wheeler 25–75 km/l, `FG_FLEET_*`) it is flagged and queued. Fills update the odometer, which can make service due. | `trg_fleet_fuel_odometer` |
| **Breakdown** | `POST /fleet/vehicles/{id}/breakdown` flags the vehicle and emits `fleet.VehicleBrokeDown` in one transaction. The handler interrupts the lesson in progress and queues every upcoming lesson. The screen lists them with replacement vehicles (free, same type, papers valid) and one-click Reassign, which goes through `lessons.reassign_lesson`, so conflicts are re-checked. The learner is notified through the notification interface. | lesson exclusion constraints + resource trigger |
| **Interrupted lesson** | Not consumed: the package lesson returns to the learner's balance (a paid extra is marked refunded). A `lesson_interruptions` row records minutes driven and minutes re-credited, and the learner is told. | `uq_lesson_interruptions_lesson_id` |
| **InstructorUnavailable** | Recording an absence blocks the instructor at once. The handler queues every affected lesson, marked critical when no eligible replacement exists. Suggestions are planner dry runs, so the woman-instructor requirement, shift, licence, vehicle class and overlaps all apply. Items stay open until the lesson is reassigned, cancelled, or resolved with a note: never silently dropped. | `ck_lessons_woman_instructor_required` (existing), `ex_instructor_absences_overlap`, resource trigger |
| **Waitlist** | Only a genuinely full slot can be waitlisted (`SLOT_AVAILABLE` otherwise). `LessonCancelled` offers the freed instructor (and vehicle, if usable) to the first eligible learner in FIFO order: planner, booking guards (licence) and caps all apply. The offer lasts 30 min (capped at the slot start). Decline or expiry passes it on. Claiming is an ordinary `book_lesson`. | `uq_waitlist_offers_one_live_per_slot`, `uq_waitlist_entries_live`, lesson exclusion constraints pick one winner |
| **Fines** | A fine (vehicle + time) is traced to the lesson that held the vehicle at that minute: the blocking window including pickup travel, or the driven part of an interrupted lesson. A no-show attributes to the instructor only. With no match (or an impossible double match) it is `unattributed`, and a critical item goes to the office queue. The system never guesses. | `trg_fleet_fine_attribution` refuses a lesson that didn't have the vehicle then |
| **Idempotency** | Handlers are keyed by event ID through the framework ledger. Each handler is also idempotent on its own (offer per freed slot, interruption per lesson, queue item per dedupe key, notification per event ID), so even a lost ledger plus full redelivery changes nothing (tested). | unique keys above + `learner_notifications.event_id` |

**Frontend** (existing tokens: cream, deep teal, amber, pastel status colours, rounded cards):

- **Fleet** screen (owner/office; instructors read-only plus fuel logging): vehicle cards with
  insurance/fitness/PUC/service badges and schedulable/blocked/broken-down state. The vehicle panel
  has papers, service, the fuel form and log, and the breakdown action with its reassignment list.
- **Office queue** tab: severity, kind, "Show replacements" with one-click reassign, resolve with a note.
- **Instructor absences** tab with per-absence reassignment lists, and a **Fines** tab that records and traces fines.
- **Timetable:** a waitlist strip per full slot. Staff see who is in line and live offers; learners
  can claim, pass or leave. **Book lesson** offers "Join waitlist" when the slot is full.

### Touches to core/ and scheduling (and why)

- `core/`: none. `app/manage.py` (the migrate entry point) gained the version-table normalisation.
- `lessons` (scheduling):
  1. `policies.register_resource_block_provider`, a second extension point next to booking guards.
     `load_day` collects the blocks and `plan_slot` refuses blocked vehicles and instructors with the
     provider's code. Without it, fleet could only refuse explicit vehicle requests: auto-assign and the
     availability search would still offer a car with expired papers.
  2. `reassign_lesson` (same lock order, re-plans through `plan_slot` with the lesson excluded,
     UPDATE in a SAVEPOINT so the exclusion constraints arbitrate) and `interrupt_lesson` (close
     without consuming). Fleet must never write lesson rows itself.
  3. `load_day(..., exclude_lesson_id)`, a `LessonReassigned` event, a `lessons.reassign` permission,
     and `booking_cap_violation` (a public wrapper of the cap check) for waitlist eligibility.

  No existing constraint was changed. The fleet trigger on `lessons` only *adds* refusals.
- The money module's tests had two broken assertions (`AuditLog.table_name`, `clock.set(str)`); both
  are fixed. Ruff still reports line-length/naming nits in the imported money code and the seed's
  enquiry block; that code is otherwise untouched.

### Demo (after `docker compose up --build`, password `FirstGear@123`)

1. `office@firstgear.in` → **Fleet**:
   - KL 07 CC 3303 is *Blocked* (fitness expired yesterday).
   - CD 4404 shows *PUC due soon*, CB 2202 and SB 6606 show *Service due soon*.
   - CA 1101's last fill is a mileage anomaly.
2. **Office queue** tab: the seeded items are
   - an untraced parking fine, while the seat-belt fine was traced to Vikram's lesson;
   - Joseph's absence escalating Priya's lesson (critical, no woman/any instructor free at 17:00);
   - the paper, service and mileage alerts.
3. Select **KL 07 CA 1101** → *Report breakdown*. Its four upcoming lessons appear.
   - Aisha's 07:00 shows "No free replacement · escalated", because the 07:00 block is full.
   - Neha's 10:00 can be moved with one click.
   - Booking CA 1101 now fails with `VEHICLE_UNAVAILABLE`.
4. **Timetable** (tomorrow): Kiran (#1) and Arjun (#2) are waitlisted for the full 07:00 block.
   Cancel Priya's 07:00 lesson, and within seconds the worker offers it to Kiran.
5. As `kiran@learner.in`, the timetable shows *Claim until …*. Claim it: the 07:00 lesson appears with
   Deepa on a two-wheeler.
6. **Fines** tab: enter a challan for a time with no lesson → "No lesson · office to trace".

### New error codes

`VEHICLE_FITNESS_EXPIRED`, `VEHICLE_PUC_EXPIRED`, `VEHICLE_SERVICE_DUE`, `VEHICLE_UNAVAILABLE`,
`INSTRUCTOR_UNAVAILABLE`, `FLEET_RECORD_MISSING`, `FLEET_RECORD_EXISTS`, `ODOMETER_WENT_BACKWARDS`,
`VEHICLE_ALREADY_UNAVAILABLE`, `ABSENCE_OVERLAPS`, `NOTHING_TO_CHANGE`, `LESSON_NOT_IN_PROGRESS`,
`SLOT_AVAILABLE`, `ALREADY_WAITLISTED`, `OFFER_NOT_OPEN`, `OFFER_EXPIRED`, `OFFER_ALREADY_MADE`,
`FINE_ALREADY_RECORDED`, `FINE_ATTRIBUTION_INVALID`.

### Left out of phase 3

- A vehicle with **no fleet record yet** is still schedulable under the original rules (insurance
  only) and shows "Not recorded" badges. Making a record mandatory would block every existing vehicle
  until the office fills in its papers.
- **Withdrawing an absence** early, and manual **attribution of an untraced fine** (the office resolves
  the queue item with a note). Fines are not charged to anyone's ledger.
- **Partial-lesson time credit** is recorded (minutes re-credited) but not bookable as a short lesson.
  The whole package lesson is returned instead.
- Offers go to one learner at a time (no broadcast). SMS/WhatsApp delivery stays behind the
  `LearnerNotifier` interface (in-app inbox + log today).
- The absence trigger and a concurrent booking for the same instructor are not serialised. The
  handler lists affected lessons at handling time, so a lesson that slips in is still escalated.

## Test results

**126 passed** (phase 3), all against real PostgreSQL 16 migrated by the real migrations
(`docker compose --profile test run --rm tests` runs the same suite; the phase 3 run was on a local
PostgreSQL + Redis, not inside Docker). `ruff check` is clean for everything except the nits in the
imported money code noted above. The frontend passes `tsc` and `next build`.

| File | Covers |
|---|---|
| `test_scheduling.py` (20) | instructor/vehicle/learner double-booking, back-to-back allowed, hours incl. IST vs UTC, course duration, vehicle-type mismatch, qualification, shift, pickup buffer (and buffer vs shift), insurance/licence expiry (incl. expiry-day boundary), woman hard/soft, caps, past/off-grid, availability == booking |
| `test_concurrency.py` (4) | threaded races: exactly one of N wins for an instructor and for a vehicle; deterministic lost race caught by the exclusion constraint; raw SQL inserts rejected; cancel frees slot |
| `test_lifecycle.py` (11) | cancel at start−3h−1s refunds; at exactly start−3h consumed; after start refused; client-supplied clock rejected; countdown follows server clock; package countdown + extra-lesson flag; refund returns credit; per-lesson pricing; no-show consumed + flagged; course completion |
| `test_rbac.py` (10) | 401s, deactivated users, learner isolation (404 not 403), learner can't book or cancel others', instructor sees and closes only own, office vs owner, **branch isolation**, published matrix |
| `test_audit.py` (6) | create/update/soft-delete audited with actor and diffs; booking and counter changes audited; secrets redacted; UPDATE/DELETE/TRUNCATE on audit_log rejected by DB; hard delete refused |
| `test_events.py` (5) | outbox row in same tx (none on rollback); idempotent redelivery; retry/backoff → dead-letter → requeue; handler partial writes rolled back by savepoint; all four event types |
| `test_licence.py` (10) | LL dates computed in DB == Python (month-end clamping), typed dates refused; test before issue + 30d blocked (service and DB trigger); after expiry blocked, expiry day allowed; LL/practised-vehicle prerequisites; **test-day vehicle can't be booked for a lesson at the same time** (API + exclusion constraint), test slot protected from ordinary cancel; fail → suggestion → retest gate → pass → self-report ignored → four-eyes verify (service + DB); **on-road without valid LL blocked**, theory/simulator exempt, expired LL, policy flag off; **expiry alert job idempotent** (re-run, CLI run, double dispatch, thresholds, DB unique key); learner/instructor access |
| `test_progress.py` (9) | **instructor cannot rate another instructor's lesson** (404, plus 403 for other roles, plus DB trigger); rating rules; **RBAC on progress** for all four roles; 30-question bank; practice flow (no answer leak, resume, random order, scoring, server-side timeout); **readiness recomputes identically** (shuffled inputs, repeated API reads); worked example and weighting |
| `test_enquiries.py` (7) | the enquiries pipeline (two pre-existing failures fixed: `ctx.branch_id`, `OutboxEvent.created_at`) |
| `test_fleet.py` (17) | **expired-insurance vehicle unschedulable** (explicit, auto-assign, availability, raw insert vs trigger); fitness/PUC/service-date/odometer blocking (service + DB); fuel odometer + anomaly; alerts once per threshold; **breakdown reassign respects conflicts and hard constraints**; **parallel reassign race → one winner**; **interrupted lesson not consumed** (counters, minutes, notification); **instructor absence keeps the woman-instructor rule** and escalates; waitlist full-slot-only, FIFO offer, decline, expiry pass-on; **parallel claims + direct booking = exactly one winner**; **duplicate delivery (ledger wiped, all events re-queued) = no double notification/booking**; **fine with no active lesson flagged, not attributed** (DB refuses a guess); interrupted-lesson fines; permissions |
| `test_migrations.py` (6) | **pre-money stamped DB → head**, pre-fleet DB → head, redundant version rows repaired, old money dependency, minimal `depends_on`, graph order |
| `test_money.py` (7) | imported money module (two broken assertions fixed) |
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
