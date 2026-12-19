"""Test harness: a real PostgreSQL database (exclusion constraints need it), migrated with the
real migrations, truncated between tests. Time is a FixedClock injected through the same
seam the API uses (get_clock), so tests never depend on the wall clock."""
from __future__ import annotations

import os

os.environ.setdefault("FG_DATABASE_URL", "postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear_test")
os.environ.setdefault("FG_REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("FG_BCRYPT_ROUNDS", "4")

from dataclasses import dataclass, field  # noqa: E402
from datetime import date, datetime, time, timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core import registry, users  # noqa: E402
from app.core.context import Context  # noqa: E402
from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.deps import get_clock  # noqa: E402
from app.core.models import Branch  # noqa: E402
from app.core.money import rupees  # noqa: E402
from app.core.principal import Role  # noqa: E402
from app.core.timeutil import FixedClock, ist_datetime  # noqa: E402
from app.modules.courses import service as courses  # noqa: E402
from app.modules.courses.schemas import CourseCreate, EnrollmentCreate  # noqa: E402
from app.modules.learners import service as learners  # noqa: E402
from app.modules.learners.schemas import LearnerCreate  # noqa: E402
from app.modules.lessons import service as lessons  # noqa: E402
from app.modules.lessons.schemas import InstructorCreate, VehicleCreate  # noqa: E402
from app.modules.licence import service as licence  # noqa: E402
from app.modules.licence.schemas import CaseCreate, IssueLLIn  # noqa: E402
from app.modules.progress import service as progress  # noqa: E402

PASSWORD = "Password@123"
# A Monday. Every test starts at 08:00 IST on this day.
DAY0 = date(2027, 3, 1)
TOMORROW = DAY0 + timedelta(days=1)
# Every world learner holds a learner's licence issued 40 days before DAY0 (on-road lessons need one):
# the test window opened on DAY0 - 10 and the LL expires on 2027-07-20.
LL_ISSUED_ON = DAY0 - timedelta(days=40)


@pytest.fixture(scope="session", autouse=True)
def _migrated_db():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    from app.manage import migrate
    migrate()
    yield


DATA_TABLES = ["processed_events", "outbox_events",
               "waitlist_offers", "waitlist_entries", "office_queue_items", "lesson_interruptions",
               "instructor_absences", "fines", "fuel_logs", "vehicle_fleet_profiles",
               "instructor_pay_configs", "test_release_overrides", "ledger_entries", "govt_fee_charges",
               "licence_expiry_alerts", "licence_suggestions", "licence_test_attempts", "licence_cases",
               "learner_reports", "skill_ratings", "practice_attempts", "practice_questions",
               "learner_documents", "enquiries", "lessons", "enrollments",
               "courses", "vehicles", "instructors", "learner_notifications", "learners", "users", "branches"]


@pytest.fixture(autouse=True)
def _clean_db():
    # audit_log is never truncated: it is append-only, and a trigger forbids TRUNCATE too.
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(DATA_TABLES)} CASCADE"))
    yield


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(ist_datetime(DAY0, time(8, 0)))


@pytest.fixture
def client(clock):
    from app.main import app
    app.dependency_overrides[get_clock] = lambda: clock
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@dataclass
class World:
    """Named handles to everything created; values are UUIDs (str for convenience in JSON)."""
    branch_id: object = None
    courses: dict = field(default_factory=dict)
    instructors: dict = field(default_factory=dict)
    vehicles: dict = field(default_factory=dict)
    learners: dict = field(default_factory=dict)
    enrollments: dict = field(default_factory=dict)
    emails: dict = field(default_factory=dict)
    licence_cases: dict = field(default_factory=dict)


def build_world(clock: FixedClock, *, branch_code: str = "MAIN", issue_ll: bool = True) -> World:
    """A small but complete school, created through the service layer."""
    registry.load_modules()
    w = World()
    with SessionLocal() as s:
        branch = Branch(code=branch_code, name=f"Branch {branch_code}")
        s.add(branch)
        s.flush()
        w.branch_id = branch.id
        ctx = Context.system(s, branch.id, clock)
        pfx = branch_code.lower()
        for role in (Role.owner, Role.office):
            email = f"{role.value}@{pfx}.firstgear.in"
            users.create_user(ctx, email=email, full_name=role.value.title(), password=PASSWORD, role=role)
            w.emails[role.value] = email

        specs = {
            "car": dict(code="CAR", name="Car Learner", vehicle_type="car", billing_mode="package", lesson_count=3,
                        lesson_minutes=45, package_price_paise=rupees(7500), extra_lesson_price_paise=rupees(450),
                        max_upcoming_bookings=10, max_lessons_per_day=2),
            "bike": dict(code="BIKE", name="Two-Wheeler", vehicle_type="two_wheeler", billing_mode="package",
                         lesson_count=10, lesson_minutes=30, package_price_paise=rupees(3500),
                         extra_lesson_price_paise=rupees(450), max_upcoming_bookings=10, max_lessons_per_day=3),
            "refresher": dict(code="REFRESHER", name="Refresher", vehicle_type="car", billing_mode="per_lesson",
                              lesson_minutes=60, per_lesson_price_paise=rupees(700),
                              extra_lesson_price_paise=rupees(700), max_upcoming_bookings=2, max_lessons_per_day=1),
        }
        for key, spec in specs.items():
            w.courses[key] = courses.create_course(ctx, CourseCreate(**spec)).id

        far = DAY0 + timedelta(days=365)
        instr = {
            "anita": ("female", ["car", "two_wheeler"], time(6), time(20), far),
            "deepa": ("female", ["car"], time(6), time(20), far),
            "rahul": ("male", ["car", "two_wheeler"], time(6), time(20), far),
            "joseph": ("male", ["car"], time(12), time(20), far),
        }
        for i, (key, (gender, teaches, s_, e_, exp)) in enumerate(instr.items()):
            email = f"{key}@{pfx}.firstgear.in"
            u = users.create_user(ctx, email=email, full_name=key.title(), password=PASSWORD, role=Role.instructor)
            w.emails[key] = email
            w.instructors[key] = lessons.create_instructor(ctx, InstructorCreate(
                full_name=key.title(), phone=f"+91 90000 0000{i}", gender=gender,
                licence_number=f"{pfx.upper()}-LIC-{i}", licence_expires_on=exp, teaches=teaches, shift_start=s_,
                shift_end=e_, user_id=u.id)).id

        veh = {"car1": "car", "car2": "car", "car3": "car", "car4": "car", "bike1": "two_wheeler"}
        for i, (key, vtype) in enumerate(veh.items()):
            w.vehicles[key] = lessons.create_vehicle(ctx, VehicleCreate(
                registration_number=f"KL {10 + i} {pfx[:2].upper()} {1000 + i}", make_model=key, vehicle_type=vtype,
                dual_control=vtype == "car", insurance_expires_on=far)).id

        people = {
            "aisha": ("female", "car", True, False),
            "priya": ("female", "car", False, True),
            "vikram": ("male", "car", False, False),
            "arjun": ("male", "bike", False, False),
            "neha": ("female", "refresher", False, False),
            "kiran": ("male", "car", False, False),
        }
        for i, (key, (gender, course_key, req, pref)) in enumerate(people.items()):
            email = f"{key}@{pfx}.firstgear.in"
            learner = learners.create_learner(ctx, LearnerCreate(
                full_name=key.title(), phone=f"+91 98000 0000{i}", gender=gender,
                requires_woman_instructor=req, prefers_woman_instructor=pref,
                login={"email": email, "password": PASSWORD}))
            w.emails[key] = email
            w.learners[key] = learner.id
            w.enrollments[key] = courses.enroll(ctx, EnrollmentCreate(
                learner_id=learner.id, course_id=w.courses[course_key])).id
            if issue_ll:
                case = licence.create_case(ctx, CaseCreate(enrollment_id=w.enrollments[key],
                                                           applied_on=LL_ISSUED_ON - timedelta(days=5)))
                licence.issue_ll(ctx, case.id, IssueLLIn(ll_number=f"KL07/{pfx.upper()}/{i:04d}",
                                                         ll_issue_date=LL_ISSUED_ON))
                w.licence_cases[key] = case.id
        progress.ensure_question_bank(ctx)
        s.commit()
    return w


@pytest.fixture
def world(clock) -> World:
    return build_world(clock)


def login(client: TestClient, email: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def at(day: date, hh: int, mm: int = 0) -> str:
    """IST wall-clock ISO string with explicit offset."""
    return datetime.combine(day, time(hh, mm)).isoformat() + "+05:30"


def book(client, headers, enrollment_id, starts_at: str, **kw):
    body = {"enrollment_id": str(enrollment_id), "starts_at": starts_at}
    body.update({k: (str(v) if k.endswith("_id") else v) for k, v in kw.items()})
    return client.post("/api/v1/lessons", json=body, headers=headers)


def code(resp) -> str:
    return resp.json()["error"]["code"]
