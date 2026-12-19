"""Scheduling engine: every hard rule, via the public API."""
from datetime import timedelta

from sqlalchemy import update

from app.core.db import SessionLocal
from app.modules.lessons.models import Instructor, Vehicle
from tests.conftest import DAY0, TOMORROW, at, book, code, login


def test_double_booking_instructor_rejected(client, world):
    h = login(client, world.emails["office"])
    r1 = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["rahul"])
    assert r1.status_code == 201, r1.text
    # Partial overlap (09:30 inside 09:00–09:45) with the same instructor, different learner/vehicle.
    r2 = book(client, h, world.enrollments["kiran"], at(TOMORROW, 9, 30), instructor_id=world.instructors["rahul"])
    assert r2.status_code == 409
    assert code(r2) == "SLOT_CONFLICT_INSTRUCTOR"
    assert r2.json()["error"]["details"]["conflicting_lesson_id"] == r1.json()["id"]


def test_double_booking_vehicle_rejected(client, world):
    h = login(client, world.emails["office"])
    assert book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["rahul"],
                vehicle_id=world.vehicles["car1"]).status_code == 201
    r = book(client, h, world.enrollments["kiran"], at(TOMORROW, 9), instructor_id=world.instructors["anita"],
             vehicle_id=world.vehicles["car1"])
    assert r.status_code == 409 and code(r) == "SLOT_CONFLICT_VEHICLE"


def test_learner_cannot_be_in_two_lessons(client, world):
    h = login(client, world.emails["office"])
    assert book(client, h, world.enrollments["arjun"], at(TOMORROW, 9)).status_code == 201
    r = book(client, h, world.enrollments["arjun"], at(TOMORROW, 9, 15))
    assert r.status_code == 409 and code(r) == "SLOT_CONFLICT_LEARNER"


def test_back_to_back_lessons_allowed(client, world):
    h = login(client, world.emails["office"])
    rahul = world.instructors["rahul"]
    assert book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=rahul).status_code == 201
    r = book(client, h, world.enrollments["kiran"], at(TOMORROW, 9, 45), instructor_id=rahul)
    assert r.status_code == 201, r.text  # [09:00, 09:45) and [09:45, 10:30) do not overlap


def test_operating_hours(client, world):
    h = login(client, world.emails["office"])
    e = world.enrollments["vikram"]
    assert code(book(client, h, e, at(TOMORROW, 5, 45))) == "OUTSIDE_OPERATING_HOURS"
    assert code(book(client, h, e, at(TOMORROW, 19, 30))) == "OUTSIDE_OPERATING_HOURS"  # ends 20:15
    assert book(client, h, e, at(TOMORROW, 6, 0)).status_code == 201                    # 06:00 exactly
    assert book(client, h, world.enrollments["kiran"], at(TOMORROW, 19, 15)).status_code == 201  # ends 20:00


def test_hours_are_ist_not_utc(client, world):
    h = login(client, world.emails["office"])
    # 01:00Z == 06:30 IST: valid. 15:00Z == 20:30 IST: invalid.
    assert book(client, h, world.enrollments["vikram"], f"{TOMORROW}T01:00:00Z").status_code == 201
    assert code(book(client, h, world.enrollments["kiran"], f"{TOMORROW}T15:00:00Z")) == "OUTSIDE_OPERATING_HOURS"


def test_duration_comes_from_course(client, world):
    h = login(client, world.emails["office"])
    car = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    bike = book(client, h, world.enrollments["arjun"], at(TOMORROW, 9)).json()
    ref = book(client, h, world.enrollments["neha"], at(TOMORROW, 9)).json()
    assert (car["duration_minutes"], bike["duration_minutes"], ref["duration_minutes"]) == (45, 30, 60)
    assert car["ends_at_local"].startswith(f"{TOMORROW}T09:45")


def test_vehicle_type_mismatch(client, world):
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=world.vehicles["bike1"])
    assert r.status_code == 422 and code(r) == "VEHICLE_TYPE_MISMATCH"
    r = book(client, h, world.enrollments["arjun"], at(TOMORROW, 9), vehicle_id=world.vehicles["car1"])
    assert code(r) == "VEHICLE_TYPE_MISMATCH"


def test_instructor_must_teach_vehicle_type(client, world):
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["arjun"], at(TOMORROW, 9), instructor_id=world.instructors["deepa"])
    assert code(r) == "INSTRUCTOR_NOT_QUALIFIED"


def test_instructor_shift_respected(client, world):
    h = login(client, world.emails["office"])
    joseph = world.instructors["joseph"]  # 12:00–20:00
    assert code(book(client, h, world.enrollments["vikram"], at(TOMORROW, 11, 30), instructor_id=joseph)) \
        == "OUTSIDE_INSTRUCTOR_SHIFT"
    assert book(client, h, world.enrollments["vikram"], at(TOMORROW, 12), instructor_id=joseph).status_code == 201


def test_pickup_buffer_blocks_travel_time(client, world):
    h = login(client, world.emails["office"])
    rahul = world.instructors["rahul"]
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=rahul, pickup=True,
             pickup_address="MG Road")
    assert r.status_code == 201
    lesson = r.json()
    assert lesson["block_start"].endswith("03:00:00Z") and lesson["block_end"].endswith("04:45:00Z")  # 08:30–10:15 IST
    # 08:00–08:45 overlaps the 08:30 travel buffer.
    assert code(book(client, h, world.enrollments["kiran"], at(TOMORROW, 8), instructor_id=rahul)) \
        == "SLOT_CONFLICT_INSTRUCTOR"
    # 10:15 is free once the return buffer ends.
    assert book(client, h, world.enrollments["kiran"], at(TOMORROW, 10, 15), instructor_id=rahul).status_code == 201


def test_pickup_buffer_must_fit_shift(client, world):
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 12), instructor_id=world.instructors["joseph"],
             pickup=True, pickup_address="Kakkanad")
    assert code(r) == "OUTSIDE_INSTRUCTOR_SHIFT"  # buffer starts 11:30, shift starts 12:00


def test_expired_insurance_blocks_and_auto_assign_skips(client, world):
    with SessionLocal() as s:
        s.execute(update(Vehicle).where(Vehicle.id == world.vehicles["car1"])
                  .values(insurance_expires_on=TOMORROW - timedelta(days=1)))
        s.commit()
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), vehicle_id=world.vehicles["car1"])
    assert code(r) == "VEHICLE_INSURANCE_EXPIRED"
    auto = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9))
    assert auto.status_code == 201 and auto.json()["vehicle"]["id"] != str(world.vehicles["car1"])


def test_insurance_valid_through_expiry_date(client, world):
    with SessionLocal() as s:
        s.execute(update(Vehicle).where(Vehicle.id == world.vehicles["car1"]).values(insurance_expires_on=TOMORROW))
        s.commit()
    h = login(client, world.emails["office"])
    assert book(client, h, world.enrollments["vikram"], at(TOMORROW, 9),
                vehicle_id=world.vehicles["car1"]).status_code == 201


def test_expired_instructor_licence_blocks(client, world):
    with SessionLocal() as s:
        s.execute(update(Instructor).where(Instructor.id == world.instructors["rahul"])
                  .values(licence_expires_on=DAY0))
        s.commit()
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["rahul"])
    assert code(r) == "INSTRUCTOR_LICENCE_EXPIRED"


def test_woman_instructor_hard_constraint(client, world):
    h = login(client, world.emails["office"])
    aisha = world.enrollments["aisha"]
    r = book(client, h, aisha, at(TOMORROW, 9), instructor_id=world.instructors["rahul"])
    assert code(r) == "WOMAN_INSTRUCTOR_REQUIRED"
    # Occupy both women at 10:00, then auto-assign must refuse rather than assign a man.
    book(client, h, world.enrollments["vikram"], at(TOMORROW, 10), instructor_id=world.instructors["anita"])
    book(client, h, world.enrollments["kiran"], at(TOMORROW, 10), instructor_id=world.instructors["deepa"])
    r = book(client, h, aisha, at(TOMORROW, 10))
    assert r.status_code == 409 and code(r) == "NO_INSTRUCTOR_AVAILABLE"
    assert r.json()["error"]["details"]["reasons"]["Rahul"] == "WOMAN_INSTRUCTOR_REQUIRED"
    ok = book(client, h, aisha, at(TOMORROW, 11))
    assert ok.status_code == 201 and ok.json()["instructor"]["gender"] == "female"


def test_woman_instructor_soft_preference(client, world):
    h = login(client, world.emails["office"])
    priya = world.enrollments["priya"]
    first = book(client, h, priya, at(TOMORROW, 9))
    assert first.json()["instructor"]["gender"] == "female" and first.json()["assignment_note"] is None
    # Both women busy at 14:00: preference is soft, so a man is assigned and the response says so.
    book(client, h, world.enrollments["vikram"], at(TOMORROW, 14), instructor_id=world.instructors["anita"])
    book(client, h, world.enrollments["kiran"], at(TOMORROW, 14), instructor_id=world.instructors["deepa"])
    fallback = book(client, h, priya, at(TOMORROW, 14))
    assert fallback.status_code == 201
    assert fallback.json()["instructor"]["gender"] == "male"
    assert "Preferred a woman instructor" in fallback.json()["assignment_note"]


def test_booking_caps(client, world):
    h = login(client, world.emails["office"])
    neha = world.enrollments["neha"]  # refresher: max 1/day, max 2 upcoming
    assert book(client, h, neha, at(TOMORROW, 9)).status_code == 201
    r = book(client, h, neha, at(TOMORROW, 14))
    assert code(r) == "BOOKING_CAP_REACHED" and r.json()["error"]["details"]["cap"] == "max_lessons_per_day"
    assert book(client, h, neha, at(TOMORROW + timedelta(days=1), 9)).status_code == 201
    r = book(client, h, neha, at(TOMORROW + timedelta(days=2), 9))
    assert code(r) == "BOOKING_CAP_REACHED" and r.json()["error"]["details"]["cap"] == "max_upcoming_bookings"


def test_past_and_off_grid_times_rejected(client, world):
    h = login(client, world.emails["office"])
    assert code(book(client, h, world.enrollments["vikram"], at(DAY0, 7))) == "LESSON_IN_PAST"
    assert code(book(client, h, world.enrollments["vikram"], at(TOMORROW, 9, 10))) == "INVALID_START_TIME"


def test_availability_matches_booking_rules(client, world):
    h = login(client, world.emails["office"])
    r = client.get("/api/v1/lessons/availability", headers=h,
                   params={"enrollment_id": str(world.enrollments["aisha"]), "date": str(TOMORROW)})
    assert r.status_code == 200
    slots = r.json()["slots"]
    assert slots and all(s["instructor"]["gender"] == "female" for s in slots)
    assert slots[0]["starts_at_local"].startswith(f"{TOMORROW}T06:00")
    assert slots[-1]["starts_at_local"].startswith(f"{TOMORROW}T19:15")  # last 45-min start before 20:00
    # Every offered slot is actually bookable.
    assert book(client, h, world.enrollments["aisha"], slots[5]["starts_at"]).status_code == 201
