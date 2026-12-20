"""Idempotent demo seed.

Everything is created THROUGH THE SERVICE LAYER, so seed data obeys exactly the same rules
as user input (no rule bypass). Historical lessons are booked and completed with a
back-dated FixedClock. Natural keys make re-runs no-ops:
  branch code, user email, course code, vehicle registration, instructor licence number,
  learner phone; lessons are seeded only for learners that have none yet; licence cases are keyed
  on the enrollment; skill ratings on the lesson; practice attempts only for learners with none.
"""
from __future__ import annotations

import logging
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core import registry, users
from app.core.context import Context
from app.core.db import SessionLocal
from app.core.errors import DomainError
from app.core.models import Branch, User
from app.core.money import rupees
from app.core.principal import Principal, Role
from app.core.timeutil import FixedClock, SystemClock, ist_date, ist_datetime
from app.modules.courses import service as courses
from app.modules.courses.models import Course, Enrollment
from app.modules.courses.schemas import CourseCreate, EnrollmentCreate
from app.modules.enquiries import service as enquiries
from app.modules.enquiries.models import Enquiry
from app.modules.enquiries.schemas import (
    ConvertEnquiryIn,
    EnquiryCreate,
    TransitionStatusIn,
)
from app.modules.fleet import service as fleet
from app.modules.fleet.models import Fine, FuelLog, InstructorAbsence, VehicleFleetProfile, WaitlistEntry
from app.modules.fleet.schemas import FineIn, FuelIn, PapersIn
from app.modules.learners import service as learners
from app.modules.learners.models import Learner
from app.modules.learners.schemas import LearnerCreate
from app.modules.lessons import service as lessons
from app.modules.lessons.models import Instructor, Lesson, Vehicle
from app.modules.lessons.schemas import BookLessonIn, InstructorCreate, VehicleCreate
from app.modules.licence import service as licence
from app.modules.licence.models import LicenceCase
from app.modules.licence.schemas import BookTestIn, CaseCreate, IssueLLIn, RecordResultIn
from app.modules.progress import service as progress
from app.modules.progress.models import SKILLS, PracticeAttempt, SkillRating
from app.modules.progress.rules import applicable_skills
from app.modules.progress.schemas import SkillRatingIn

log = logging.getLogger("firstgear.seed")
DEMO_PASSWORD = "FirstGear@123"


def _savepoint_step(db, label: str, fn) -> None:
    """Run one seed step inside a SAVEPOINT so an already-populated DB never rolls back the whole seed."""
    try:
        with db.begin_nested():
            fn()
    except (DomainError, IntegrityError) as exc:
        log.warning("seed step %s skipped (%s)", label, exc)

COURSES = [
    dict(code="TWO_WHEELER", name="Two-Wheeler", vehicle_type="two_wheeler", billing_mode="package",
         lesson_count=10, lesson_minutes=30, package_price_paise=rupees(3500), extra_lesson_price_paise=rupees(450),
         max_upcoming_bookings=4, max_lessons_per_day=2),
    dict(code="CAR_LEARNER", name="Car Learner", vehicle_type="car", billing_mode="package",
         lesson_count=20, lesson_minutes=45, package_price_paise=rupees(7500), extra_lesson_price_paise=rupees(450),
         max_upcoming_bookings=4, max_lessons_per_day=1),
    dict(code="CAR_LICENCE", name="Car + Licence", vehicle_type="car", billing_mode="package",
         lesson_count=20, lesson_minutes=45, package_price_paise=rupees(10500), extra_lesson_price_paise=rupees(450),
         includes_licence_test=True, max_upcoming_bookings=4, max_lessons_per_day=1),
    dict(code="REFRESHER", name="Refresher", vehicle_type="car", billing_mode="per_lesson",
         lesson_minutes=60, per_lesson_price_paise=rupees(700), extra_lesson_price_paise=rupees(700),
         max_upcoming_bookings=3, max_lessons_per_day=1),
]

INSTRUCTORS = [  # (name, email, gender, teaches, shift, weekly_off) — 10 instructors covering 06:00–20:00
    ("Anita Menon", "anita@firstgear.in", "female", ["car", "two_wheeler"], (time(6), time(14)), None),
    ("Rahul Nair", "rahul@firstgear.in", "male", ["car"], (time(6), time(14)), None),
    ("Deepa Krishnan", "deepa@firstgear.in", "female", ["car", "two_wheeler"], (time(7), time(15)), None),
    ("Joseph Mathew", "joseph@firstgear.in", "male", ["car", "two_wheeler"], (time(12), time(20)), 1),
    ("Snehal Kulkarni", "snehal@firstgear.in", "female", ["car", "two_wheeler"], (time(6), time(14)), 2),
    ("Vikrant Deshmukh", "vikrant@firstgear.in", "male", ["car"], (time(7), time(15)), 3),
    ("Pooja Joshi", "pooja@firstgear.in", "female", ["car", "two_wheeler"], (time(11), time(19)), 4),
    ("Sandeep Patil", "sandeep@firstgear.in", "male", ["car", "two_wheeler"], (time(12), time(20)), 5),
    ("Nikhil Gokhale", "nikhil@firstgear.in", "male", ["car"], (time(6), time(14)), 0),
    ("Kavita Bhosale", "kavita@firstgear.in", "female", ["two_wheeler"], (time(10), time(18)), 3),
]

VEHICLES = [  # 12 dual-control cars + 6 scooters (Pune MH 12)
    ("MH 12 CA 1101", "Maruti Suzuki Dzire", "car", True, "manual"),
    ("MH 12 CB 2202", "Hyundai Grand i10", "car", True, "manual"),
    ("MH 12 CC 3303", "Maruti Suzuki Baleno", "car", True, "manual"),
    ("MH 12 CD 4404", "Tata Tiago AMT", "car", True, "automatic"),
    ("MH 12 CE 5505", "Maruti Suzuki Swift", "car", True, "manual"),
    ("MH 12 CF 6606", "Maruti Suzuki Swift", "car", True, "manual"),
    ("MH 12 CG 7707", "Toyota Yaris", "car", True, "automatic"),
    ("MH 12 CH 8808", "Maruti Suzuki S-Presso", "car", True, "manual"),
    ("MH 12 CJ 9909", "Maruti Suzuki Alto K10", "car", True, "manual"),
    ("MH 12 CK 1010", "Toyota Etios Liva", "car", True, "manual"),
    ("MH 12 CL 1212", "Hyundai Grand i10", "car", True, "manual"),
    ("MH 12 CM 1313", "Maruti Suzuki Dzire", "car", True, "manual"),
    ("MH 12 SA 5505", "Honda Activa 6G", "two_wheeler", False, "automatic"),
    ("MH 12 SB 6606", "TVS Jupiter", "two_wheeler", False, "automatic"),
    ("MH 12 SC 7707", "Honda Activa 6G", "two_wheeler", False, "automatic"),
    ("MH 12 SD 8808", "Suzuki Access 125", "two_wheeler", False, "automatic"),
    ("MH 12 SE 9909", "TVS Jupiter", "two_wheeler", False, "automatic"),
    ("MH 12 SF 1010", "Honda Activa 6G", "two_wheeler", False, "automatic"),
]

LEARNERS = [  # (name, phone, email, gender, course code, requires_woman, prefers_woman)
    ("Aisha Rahman", "+91 98470 11111", "aisha@learner.in", "female", "CAR_LEARNER", True, False),
    ("Arjun Das", "+91 98470 22222", "arjun@learner.in", "male", "TWO_WHEELER", False, False),
    ("Priya Varghese", "+91 98470 33333", "priya@learner.in", "female", "CAR_LICENCE", False, True),
    ("Vikram Iyer", "+91 98470 44444", "vikram@learner.in", "male", "CAR_LEARNER", False, False),
    ("Neha Thomas", "+91 98470 55555", "neha@learner.in", "female", "REFRESHER", False, False),
    ("Kiran Joseph", "+91 98470 66666", "kiran@learner.in", "male", "TWO_WHEELER", False, False),
    ("Riya Deshpande", "+91 98220 11001", "riya@learner.in", "female", "CAR_LEARNER", True, False),
    ("Siddharth Kulkarni", "+91 98220 11002", "siddharth@learner.in", "male", "CAR_LICENCE", False, False),
    ("Tanvi Joshi", "+91 98220 11003", "tanvi@learner.in", "female", "TWO_WHEELER", False, True),
    ("Omkar Patil", "+91 98220 11004", "omkar@learner.in", "male", "CAR_LEARNER", False, False),
    ("Aditi Patwardhan", "+91 98220 11005", "aditi@learner.in", "female", "CAR_LICENCE", False, True),
    ("Harshvardhan Kale", "+91 98220 11006", "harsh@learner.in", "male", "REFRESHER", False, False),
    ("Meenal Shinde", "+91 98220 11007", "meenal@learner.in", "female", "CAR_LEARNER", False, False),
    ("Pranav Chavan", "+91 98220 11008", "pranav@learner.in", "male", "TWO_WHEELER", False, False),
]


def _user(ctx: Context, email: str, name: str, role: Role) -> User:
    existing = ctx.db.scalar(select(User).where(User.email == email))
    return existing or users.create_user(ctx, email=email, full_name=name, password=DEMO_PASSWORD, role=role)


def _book(db, branch_id, clock, enrollment: Enrollment, day: date, at: time, **kw) -> Lesson:
    ctx = Context.system(db, branch_id, clock)
    lesson, _ = lessons.book_lesson(ctx, BookLessonIn(enrollment_id=enrollment.id,
                                                      starts_at=ist_datetime(day, at), **kw))
    return lesson


def _history(db, branch_id, enrollment: Enrollment, day: date, at: time, outcome: str) -> None:
    """Book a past lesson with the clock set to the day before, then close it after it started."""
    starts = ist_datetime(day, at)
    lesson = _book(db, branch_id, FixedClock(starts - timedelta(days=1)), enrollment, day, at)
    if outcome == "late_cancel":
        lessons.cancel_lesson(Context.system(db, branch_id, FixedClock(starts - timedelta(hours=2))), lesson.id,
                              "Learner unwell")
        return
    after = Context.system(db, branch_id, FixedClock(starts + timedelta(minutes=lesson.duration_minutes)))
    if outcome == "no_show":
        lessons.mark_no_show(after, lesson.id, "Learner did not turn up")
    else:
        lessons.complete_lesson(after, lesson.id, "Good progress")


# Learner's licence issue dates, in days before today. They are chosen so the Kanban shows every column:
#   Aisha/Arjun wait out the 30 days, Priya's test window is open, Vikram's LL expires in ~18 days with a
#   test booked, Kiran failed last week (retest flow), Neha passed (verified), Karthik has only applied.
LL_ISSUED_DAYS_AGO = {"Aisha Rahman": 12, "Arjun Das": 20, "Priya Varghese": 45, "Vikram Iyer": 165,
                      "Neha Thomas": 100, "Kiran Joseph": 60}


def _as(db, branch_id, user_id, role: Role, clock) -> Context:
    return Context(db, Principal(user_id=user_id, role=role, branch_id=branch_id), clock)


def _seed_learner_licences(db, branch_id, today: date, enrollment_of: dict[str, Enrollment]) -> None:
    """Before any lesson: on-road lessons need a valid learner's licence."""
    ctx = Context.system(db, branch_id)
    for i, (name, days_ago) in enumerate(LL_ISSUED_DAYS_AGO.items()):
        if name not in enrollment_of:
            continue
        enrollment = enrollment_of[name]
        if db.scalar(select(LicenceCase.id).where(LicenceCase.enrollment_id == enrollment.id)):
            continue
        issued = today - timedelta(days=days_ago)

        def _do(enrollment=enrollment, issued=issued, i=i):
            case = licence.create_case(ctx, CaseCreate(enrollment_id=enrollment.id, applied_on=issued - timedelta(days=7),
                                                       application_number=f"KL07-LL-{issued:%Y}-{4100 + i}"))
            licence.issue_ll(ctx, case.id, IssueLLIn(ll_number=f"KL07/{issued:%Y}/00{4100 + i}", ll_issue_date=issued))

        _savepoint_step(db, f"licence:{name}", _do)


def _rating_for(name: str, k: int, n: int, vehicle_type: str) -> dict:
    """Instructor scores that improve over the course; each learner has their own strengths."""
    offsets = {
        "Vikram Iyer": {"clutch": 0.3, "brake": 0.5, "steering": 0.4, "hill_start": -0.2, "parking": -0.4,
                        "road_awareness": 0.1},
        "Kiran Joseph": {"brake": 0.6, "steering": 0.4, "hill_start": -1.2, "parking": -1.4, "road_awareness": 0.0},
        "Neha Thomas": {s: 1.2 for s in SKILLS},
    }[name]
    progress_made = 3 * k / max(1, n - 1) if name == "Vikram Iyer" else 0.6 * k
    scores = {s: None for s in SKILLS}
    for skill in applicable_skills(vehicle_type):
        scores[skill] = max(1, min(5, int(2 + progress_made + offsets.get(skill, 0) + 0.5)))
    return scores


def _seed_progress(db, branch_id, now, enrollment_of: dict[str, Enrollment]) -> None:
    # Skill ratings: entered as the instructor who taught each completed lesson.
    for name in ("Vikram Iyer", "Kiran Joseph", "Neha Thomas"):
        if name not in enrollment_of:
            continue
        learner_id = enrollment_of[name].learner_id
        done = db.scalars(select(Lesson).where(Lesson.learner_id == learner_id, Lesson.status == "completed",
                                               Lesson.lesson_type == "on_road").order_by(Lesson.starts_at)).all()
        for k, lesson in enumerate(done):
            if db.scalar(select(SkillRating.id).where(SkillRating.lesson_id == lesson.id)):
                continue
            instructor = db.get(Instructor, lesson.instructor_id)
            ctx = _as(db, branch_id, instructor.user_id, Role.instructor, SystemClock())

            def _rate(ctx=ctx, lesson=lesson, name=name, k=k, total=len(done)):
                progress.rate_lesson(ctx, SkillRatingIn(lesson_id=lesson.id, **_rating_for(name, k, total,
                                                                                            lesson.vehicle_type)))

            _savepoint_step(db, f"rating:{name}:{lesson.id}", _rate)
    # Practice tests: (days ago, share answered correctly), taken by the learner themselves.
    plan = {"Vikram Iyer": [(5, 0.6), (2, 0.87)], "Kiran Joseph": [(4, 0.47)], "Priya Varghese": [(1, 0.73)]}
    for name, attempts in plan.items():
        if name not in enrollment_of:
            continue
        learner = db.get(Learner, enrollment_of[name].learner_id)
        if db.scalar(select(PracticeAttempt.id).where(PracticeAttempt.learner_id == learner.id)):
            continue

        def _practice(learner=learner, attempts=attempts):
            for days_ago, share in attempts:
                started = now - timedelta(days=days_ago)
                attempt = progress.start_attempt(_as(db, branch_id, learner.user_id, Role.learner, FixedClock(started)))
                later = _as(db, branch_id, learner.user_id, Role.learner, FixedClock(started + timedelta(minutes=7)))
                qs = progress.attempt_questions(later, attempt)
                right = round(share * len(qs))
                answers = [q.correct_index if i < right else (q.correct_index + 1) % len(q.options)
                           for i, q in enumerate(qs)]
                progress.submit_attempt(later, attempt.id, answers)

        _savepoint_step(db, f"practice:{name}", _practice)


def _seed_tests(db, branch_id, today: date, enrollment_of: dict[str, Enrollment], staff: dict[str, User]) -> None:
    def case_of(name: str) -> LicenceCase | None:
        if name not in enrollment_of:
            return None
        return db.scalar(select(LicenceCase).where(LicenceCase.enrollment_id == enrollment_of[name].id))

    office, owner = staff["office"], staff["owner"]

    def as_office(clock):
        return _as(db, branch_id, office.id, Role.office, clock)

    # Neha: tested 50 days ago, pass recorded by the office, verified by the owner the next day.
    neha = case_of("Neha Thomas")
    if neha is not None and neha.status == "ll_issued":
        def _neha():
            test_day = today - timedelta(days=50)
            _, attempt = licence.book_test(as_office(FixedClock(ist_datetime(test_day - timedelta(days=5), time(9)))),
                                           neha.id, BookTestIn(starts_at=ist_datetime(test_day, time(9))))
            licence.record_result(as_office(FixedClock(ist_datetime(test_day, time(12)))), attempt.id,
                                  RecordResultIn(result="pass", document_reference="RTO-EKM/DT/2026/88412"))
            licence.verify_pass(_as(db, branch_id, owner.id, Role.owner, FixedClock(ist_datetime(test_day, time(17)))),
                                attempt.id, "KL07 20260012345")

        _savepoint_step(db, "test:Neha Thomas", _neha)

    # Kiran: failed three days ago -> extra-lesson suggestion, retest allowed after 7 days.
    kiran = case_of("Kiran Joseph")
    if kiran is not None and kiran.status == "ll_issued":
        def _kiran():
            test_day = today - timedelta(days=3)
            _, attempt = licence.book_test(as_office(FixedClock(ist_datetime(test_day - timedelta(days=1), time(8)))),
                                           kiran.id, BookTestIn(starts_at=ist_datetime(test_day, time(9))))
            licence.record_result(as_office(FixedClock(ist_datetime(test_day, time(12)))), attempt.id,
                                  RecordResultIn(result="fail", document_reference="RTO-EKM/DT/2026/90127",
                                                 notes="Failed the 'H' track: stalled on the incline, touched a pole."))

        _savepoint_step(db, "test:Kiran Joseph", _kiran)

    # Vikram: test booked in five days on his practised car; his LL expires in about 18 days.
    vikram = case_of("Vikram Iyer")
    if vikram is not None and vikram.status == "ll_issued":
        def _vikram():
            licence.book_test(as_office(SystemClock()), vikram.id,
                              BookTestIn(starts_at=ist_datetime(today + timedelta(days=5), time(11))))

        _savepoint_step(db, "test:Vikram Iyer", _vikram)


# Fleet records per vehicle: (fitness, PUC, service date) in days from today, service odometer reading.
# Chosen so the fleet screen shows every badge: an expired fitness certificate (blocked), a PUC due in
# five days, a service due by odometer soon, a service date inside the 30-day window.
FLEET = {
    "MH 12 CA 1101": (400, 100, 60, 20_000),
    "MH 12 CB 2202": (380, 140, 90, 25_000),
    "MH 12 CC 3303": (-1, 120, 75, 40_000),
    "MH 12 CD 4404": (420, 5, 120, 30_000),
    "MH 12 CE 5505": (450, 180, 90, 28_000),
    "MH 12 CF 6606": (440, 175, 85, 22_000),
    "MH 12 CG 7707": (460, 190, 100, 18_000),
    "MH 12 CH 8808": (410, 160, 95, 24_000),
    "MH 12 CJ 9909": (430, 150, 110, 26_000),
    "MH 12 CK 1010": (390, 145, 70, 32_000),
    "MH 12 CL 1212": (470, 200, 120, 15_000),
    "MH 12 CM 1313": (480, 210, 130, 12_000),
    "MH 12 SA 5505": (500, 160, 45, 12_000),
    "MH 12 SB 6606": (510, 170, 20, 15_000),
    "MH 12 SC 7707": (520, 180, 90, 10_000),
    "MH 12 SD 8808": (530, 190, 95, 9_000),
    "MH 12 SE 9909": (540, 200, 100, 11_000),
    "MH 12 SF 1010": (550, 210, 105, 8_000),
}
# (registration, days ago, odometer km, litres). The third CA 1101 fill is a mileage anomaly.
FUEL = [
    ("MH 12 CA 1101", 20, 18_200, "30"), ("MH 12 CA 1101", 11, 18_620, "28"), ("MH 12 CA 1101", 3, 18_760, "30"),
    ("MH 12 CB 2202", 6, 24_700, "32"),
    ("MH 12 SA 5505", 9, 8_100, "4.5"), ("MH 12 SA 5505", 2, 8_330, "4.6"),
]


def _vehicle_by_reg(db, reg: str) -> Vehicle:
    return db.scalar(select(Vehicle).where(Vehicle.registration_number == reg))


def _seed_fleet_records(db, branch_id, now, today: date) -> None:
    ctx = Context.system(db, branch_id, FixedClock(now))
    for reg, (fit, puc, service_on, service_km) in FLEET.items():
        v = _vehicle_by_reg(db, reg)
        if v is None or db.scalar(select(VehicleFleetProfile.id).where(VehicleFleetProfile.vehicle_id == v.id)):
            continue
        papers = PapersIn(fitness_expires_on=today + timedelta(days=fit), puc_expires_on=today + timedelta(days=puc),
                          service_due_on=today + timedelta(days=service_on), service_due_km=service_km)
        _savepoint_step(db, f"fleet:{reg}", lambda v=v, papers=papers: fleet.save_papers(ctx, v.id, papers))
    for reg, days_ago, odo, litres in FUEL:
        v = _vehicle_by_reg(db, reg)
        if v is None or db.scalar(select(FuelLog.id).where(FuelLog.vehicle_id == v.id, FuelLog.odometer_km == odo)):
            continue
        filled = now - timedelta(days=days_ago)
        _savepoint_step(db, f"fuel:{reg}:{odo}", lambda v=v, odo=odo, litres=litres, filled=filled: fleet.log_fuel(
            Context.system(db, branch_id, FixedClock(filled)), v.id,
            FuelIn(litres=litres, odometer_km=odo, amount_paise=int(float(litres) * 10_500))))


def _seed_fleet_demo(db, branch_id, now, today: date, enrollment_of: dict[str, Enrollment]) -> None:
    """Disruptions for the office queue: fines (one traceable, one not), an instructor absence that
    hits a booked lesson, and two learners waitlisted for tomorrow's full 07:00 block."""
    ctx = Context.system(db, branch_id, FixedClock(now))
    vikram_past = (
        db.scalar(select(Lesson).where(
            Lesson.learner_id == enrollment_of["Vikram Iyer"].learner_id, Lesson.status == "completed",
            Lesson.starts_at < now - timedelta(days=9)).order_by(Lesson.starts_at.desc()))
        if "Vikram Iyer" in enrollment_of
        else None
    )
    fines = []
    if vikram_past is not None:
        fines.append(("MH-PUN-2026-0912", vikram_past.vehicle_id, vikram_past.starts_at + timedelta(minutes=20),
                      "Driving without seat belt (learner)", 50_000))
    car1 = _vehicle_by_reg(db, "MH 12 CA 1101")
    if car1 is not None:
        night = ist_datetime(today - timedelta(days=3), time(21, 30))
        fines.append(("MH-PUN-2026-1044", car1.id, night, "Parking in a no-parking zone, FC Road", 100_000))
    for challan, vehicle_id, at, offence, amount in fines:
        if db.scalar(select(Fine.id).where(Fine.challan_number == challan)) is None:
            fine = FineIn(vehicle_id=vehicle_id, occurred_at=at, amount_paise=amount, offence=offence,
                          challan_number=challan)
            _savepoint_step(db, f"fine:{challan}", lambda fine=fine: fleet.record_fine(ctx, fine))

    joseph = db.scalar(select(Instructor).where(Instructor.full_name == "Joseph Mathew"))
    if joseph is not None and db.scalar(select(InstructorAbsence.id).where(
            InstructorAbsence.instructor_id == joseph.id)) is None:
        day = today + timedelta(days=2)
        _savepoint_step(db, "absence:Joseph", lambda: fleet.report_absence(
            ctx, joseph.id, starts_at=ist_datetime(day, time(12)), ends_at=ist_datetime(day, time(20)),
            reason="Family function"))

    seven = ist_datetime(today + timedelta(days=1), time(7))
    for name in ("Kiran Joseph", "Arjun Das"):          # two-wheeler learners; every 07:00 instructor is taken
        if name not in enrollment_of:
            continue
        enrollment = enrollment_of[name]
        if db.scalar(select(WaitlistEntry.id).where(WaitlistEntry.enrollment_id == enrollment.id)) is None:
            _savepoint_step(db, f"waitlist:{name}", lambda e=enrollment: fleet.join_waitlist(
                ctx, enrollment_id=e.id, starts_at=seven, lesson_type="on_road"))
    fleet.run_due_alerts(ctx)


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    registry.load_modules()
    now = SystemClock().now()
    today = ist_date(now)
    with SessionLocal() as db:
        branch = db.scalar(select(Branch).where(Branch.code == "PUNE")) or db.scalar(
            select(Branch).where(Branch.code == "KOCHI")
        )
        if branch is None:
            branch = Branch(code="PUNE", name="FirstGear Driving School, Pune")
            db.add(branch)
            db.flush()
        elif branch.name != "FirstGear Driving School, Pune":
            branch.name = "FirstGear Driving School, Pune"
            db.flush()
        ctx = Context.system(db, branch.id)

        staff = {"owner": _user(ctx, "owner@firstgear.in", "Lakshmi Pillai", Role.owner),
                 "office": _user(ctx, "office@firstgear.in", "Sanjay Kumar", Role.office)}
        progress.ensure_question_bank(ctx)

        course_by_code = {}
        for c in COURSES:
            course = db.scalar(select(Course).where(Course.code == c["code"], Course.branch_id == branch.id))
            course_by_code[c["code"]] = course or courses.create_course(ctx, CourseCreate(**c))

        for i, (name, email, gender, teaches, (s, e), off) in enumerate(INSTRUCTORS):
            ins_licence = f"KL-INS-2019-{1001 + i}"
            if db.scalar(select(Instructor).where(Instructor.licence_number == ins_licence)) is None:
                user = _user(ctx, email, name, Role.instructor)
                lessons.create_instructor(ctx, InstructorCreate(
                    full_name=name, phone=f"+91 94470 0000{i + 1}", gender=gender, licence_number=ins_licence,
                    licence_expires_on=today + timedelta(days=400 + 90 * i), teaches=teaches,
                    shift_start=s, shift_end=e, weekly_off=off, user_id=user.id))

        for i, (reg, model, vtype, dual, transmission) in enumerate(VEHICLES):
            if db.scalar(select(Vehicle).where(Vehicle.registration_number == reg)) is None:
                lessons.create_vehicle(ctx, VehicleCreate(
                    registration_number=reg, make_model=model, vehicle_type=vtype, dual_control=dual,
                    transmission=transmission, insurance_expires_on=today + timedelta(days=180 + 30 * i)))

        _seed_fleet_records(db, branch.id, now, today)

        enrollment_of: dict[str, Enrollment] = {}
        for name, phone, email, gender, code, requires, prefers in LEARNERS:
            learner = db.scalar(select(Learner).where(Learner.phone == phone).execution_options(include_deleted=True))
            if learner is not None and learner.deleted_at is not None:
                continue
            if learner is None:
                if db.scalar(select(User.id).where(User.email == email).execution_options(include_deleted=True)) is not None:
                    continue
                _savepoint_step(
                    db,
                    f"learner:{email}",
                    lambda name=name, phone=phone, email=email, gender=gender, requires=requires, prefers=prefers: learners.create_learner(
                        ctx,
                        LearnerCreate(
                            full_name=name, phone=phone, email=email, gender=gender,
                            address=f"{name.split()[0]}'s home, Pune",
                            requires_woman_instructor=requires, prefers_woman_instructor=prefers,
                            login={"email": email, "password": DEMO_PASSWORD},
                        ),
                    ),
                )
                learner = db.scalar(select(Learner).where(Learner.phone == phone))
                if learner is None:
                    continue
            course = course_by_code[code]
            enrollment = db.scalar(select(Enrollment).where(Enrollment.learner_id == learner.id,
                                                            Enrollment.course_id == course.id))
            if enrollment is None:
                enrollment = courses.enroll(Context.system(db, branch.id, FixedClock(now - timedelta(days=30))),
                                            EnrollmentCreate(learner_id=learner.id, course_id=course.id))
            enrollment_of[name] = enrollment

        def has_lessons(name: str) -> bool:
            if name not in enrollment_of:
                return True
            return bool(db.scalar(select(func.count()).select_from(Lesson)
                                  .where(Lesson.learner_id == enrollment_of[name].learner_id)))

        _seed_learner_licences(db, branch.id, today, enrollment_of)

        # --- history (back-dated through the same service) --------------------------------
        if not has_lessons("Vikram Iyer"):
            # 18 completed + 1 no-show = 19 of 20 consumed; tomorrow's lesson is his last covered one,
            # so any further booking is auto-flagged EXTRA_LESSON at ₹450.
            def _vikram_history():
                for k in range(19):
                    _history(db, branch.id, enrollment_of["Vikram Iyer"], today - timedelta(days=26 - k), time(10, 0),
                             "no_show" if k == 7 else "completed")

            _savepoint_step(db, "history:Vikram Iyer", _vikram_history)
        if not has_lessons("Neha Thomas"):
            def _neha_history():
                for days_ago in (60, 58):          # refresher lessons before her RTO test
                    _history(db, branch.id, enrollment_of["Neha Thomas"], today - timedelta(days=days_ago), time(10, 0),
                             "completed")

            _savepoint_step(db, "history:Neha Thomas", _neha_history)
        if not has_lessons("Kiran Joseph"):
            def _kiran_history():
                for days_ago, outcome in ((6, "completed"), (4, "late_cancel"), (2, "completed")):
                    _history(db, branch.id, enrollment_of["Kiran Joseph"], today - timedelta(days=days_ago), time(13, 0),
                             outcome)

            _savepoint_step(db, "history:Kiran Joseph", _kiran_history)

        # --- today + tomorrow: full active days so timetable is populated immediately --------
        tomorrow = today + timedelta(days=1)
        clock = SystemClock()
        morning_clock = FixedClock(ist_datetime(today, time(5, 30)))

        def has_day_lesson(name: str, day: date) -> bool:
            if name not in enrollment_of:
                return True
            day_start = ist_datetime(day, time(0, 0))
            day_end = ist_datetime(day + timedelta(days=1), time(0, 0))
            return bool(db.scalar(select(func.count()).select_from(Lesson).where(
                Lesson.learner_id == enrollment_of[name].learner_id,
                Lesson.status == "scheduled",
                Lesson.starts_at >= day_start,
                Lesson.starts_at < day_end,
            )))

        today_plan = [
            ("Aisha Rahman", time(8, 0), {"pickup": True, "pickup_address": "Kothrud, Pune"}),
            ("Priya Varghese", time(9, 0), {}),
            ("Arjun Das", time(10, 0), {}),
            ("Kiran Joseph", time(11, 0), {}),
            ("Neha Thomas", time(14, 0), {}),
            ("Riya Deshpande", time(7, 0), {"pickup": True, "pickup_address": "Baner, Pune"}),
            ("Siddharth Kulkarni", time(7, 0), {}),
            ("Tanvi Joshi", time(8, 0), {}),
            ("Omkar Patil", time(10, 0), {"pickup": True, "pickup_address": "Aundh, Pune"}),
            ("Aditi Patwardhan", time(12, 0), {}),
            ("Harshvardhan Kale", time(15, 0), {}),
            ("Meenal Shinde", time(16, 0), {}),
            ("Pranav Chavan", time(17, 0), {}),
        ]
        for name, at, kw in today_plan:
            if not has_day_lesson(name, today):
                _savepoint_step(
                    db,
                    f"today:{name}:{at}",
                    lambda name=name, at=at, kw=kw: _book(db, branch.id, morning_clock, enrollment_of[name], today, at, **kw),
                )

        plan = [  # learner, time, extra kwargs. Order matters: it is how the office would book them.
            ("Aisha Rahman", time(7, 0), {}),                   # requires a woman -> Anita/Deepa only
            ("Priya Varghese", time(7, 0), {}),                 # prefers a woman  -> the other woman
            ("Vikram Iyer", time(7, 0), {}),                    # last covered lesson; 07:00 now fully booked
            ("Arjun Das", time(9, 0), {"pickup": True, "pickup_address": "Viman Nagar, Pune"}),
            ("Neha Thomas", time(10, 0), {}),                   # refresher, ₹700 per lesson
            ("Kiran Joseph", time(16, 0), {}),
            ("Priya Varghese", time(17, 0), {}),                # women off shift -> soft preference falls back
            ("Riya Deshpande", time(8, 0), {}),
            ("Siddharth Kulkarni", time(11, 0), {}),
            ("Omkar Patil", time(14, 0), {}),
            ("Aditi Patwardhan", time(16, 0), {}),
        ]
        for name, at, kw in plan:
            day = tomorrow + timedelta(days=1) if (name, at) == ("Priya Varghese", time(17, 0)) else tomorrow
            if not has_day_lesson(name, day):
                _savepoint_step(
                    db,
                    f"tomorrow:{name}:{at}",
                    lambda name=name, day=day, at=at, kw=kw: _book(db, branch.id, clock, enrollment_of[name], day, at, **kw),
                )

        # --- skill ratings, practice tests, RTO tests --------------------------------------
        _seed_progress(db, branch.id, now, enrollment_of)
        _seed_tests(db, branch.id, today, enrollment_of, staff)

        # --- fleet: fines, an instructor absence, waitlist for the full 07:00 block ---------
        _seed_fleet_demo(db, branch.id, now, today, enrollment_of)

        # --- WhatsApp-style enquiries across the pipeline -------------------------------
        seed_enquiries = [
            dict(
                name="Meera Krishnan",
                phone="+91 98471 10001",
                source="whatsapp",
                course_code="CAR_LEARNER",
                preferred_time="Morning 07:00-09:00",
                pickup_needed=True,
                pickup_address="Hinjewadi Phase 1, Pune",
                woman_instructor_preference="required",
                consent_to_message=True,
                gender="female",
                date_of_birth=date(1999, 5, 14),
                notes="WhatsApp DM: Looking for dual-control car with woman instructor.",
                target_status="new",
            ),
            dict(
                name="Rohan Menon",
                phone="+91 98471 10002",
                source="whatsapp",
                course_code="CAR_LICENCE",
                preferred_time="Evening 17:00-19:00",
                pickup_needed=False,
                woman_instructor_preference="none",
                consent_to_message=True,
                gender="male",
                date_of_birth=date(2002, 8, 22),
                notes="WhatsApp DM: Wants automatic or manual car + licence test.",
                target_status="contacted",
            ),
            dict(
                name="Sneha Varma",
                phone="+91 98471 10003",
                source="whatsapp",
                course_code="TWO_WHEELER",
                preferred_time="Morning 08:00-10:00",
                pickup_needed=False,
                woman_instructor_preference="preferred",
                consent_to_message=True,
                gender="female",
                date_of_birth=date(2004, 1, 10),
                notes="WhatsApp DM: First-time scooter rider, prefers morning slot.",
                target_status="contacted",
            ),
            dict(
                name="Karthik Pillai",
                phone="+91 98471 10004",
                source="whatsapp",
                course_code="CAR_LEARNER",
                preferred_time="Afternoon 14:00-16:00",
                pickup_needed=False,
                woman_instructor_preference="none",
                consent_to_message=True,
                gender="male",
                date_of_birth=date(1997, 11, 3),
                notes="WhatsApp DM: Ready to join immediately.",
                target_status="enrolled",
            ),
            dict(
                name="Divya Nair",
                phone="+91 98471 10005",
                source="whatsapp",
                course_code="REFRESHER",
                preferred_time="Weekends",
                pickup_needed=True,
                pickup_address="Shivajinagar, Pune",
                woman_instructor_preference="preferred",
                consent_to_message=False,
                gender="female",
                notes="WhatsApp DM: Asked for Sunday-only refresher.",
                target_status="lost",
                lost_reason="Relocated out of Pune before starting",
            ),
        ]
        for spec in seed_enquiries:
            norm_phone = enquiries.normalize_phone(spec["phone"])
            if db.scalar(select(Enquiry).where(Enquiry.phone == norm_phone)) is not None:
                continue

            def _enq(spec=dict(spec)):
                target_status = spec.pop("target_status")
                lost_reason = spec.pop("lost_reason", None)
                course_code = spec.pop("course_code")
                enq = enquiries.create_enquiry(
                    ctx, EnquiryCreate(course_id=course_by_code[course_code].id, **spec)
                )
                if target_status in ("contacted", "enrolled"):
                    enquiries.transition_status(ctx, enq.id, TransitionStatusIn(status="contacted"))
                if target_status == "enrolled":
                    enquiries.convert_to_learner(ctx, enq.id, ConvertEnquiryIn())
                elif target_status == "lost":
                    enquiries.transition_status(
                        ctx, enq.id, TransitionStatusIn(status="lost", lost_reason=lost_reason)
                    )

            _savepoint_step(db, f"enquiry:{spec['name']}", _enq)

        # Karthik joined from an enquiry and has just applied for his learner's licence.
        karthik = db.scalar(select(Learner).where(Learner.full_name == "Karthik Pillai"))
        if karthik is not None:
            for enrollment in db.scalars(select(Enrollment).where(Enrollment.learner_id == karthik.id)).all():
                if (not enrollment.course.code.startswith("TRIAL_") and not db.scalar(
                        select(LicenceCase.id).where(LicenceCase.enrollment_id == enrollment.id))):
                    _savepoint_step(
                        db,
                        f"licence:Karthik:{enrollment.id}",
                        lambda enrollment=enrollment: licence.create_case(
                            ctx,
                            CaseCreate(
                                enrollment_id=enrollment.id,
                                applied_on=today - timedelta(days=2),
                                application_number="KL07-LL-2026-4188",
                            ),
                        ),
                    )

        db.commit()
    log.info("seed complete (demo password for every account: %s)", DEMO_PASSWORD)


if __name__ == "__main__":
    run()
