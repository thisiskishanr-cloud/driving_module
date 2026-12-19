"""Lesson lifecycle: cancellation boundary, countdown, extra-lesson flag, no-show. Server clock only."""
from datetime import timedelta

from tests.conftest import TOMORROW, at, book, code, login


def _enrollment(client, h, eid):
    return client.get(f"/api/v1/enrollments/{eid}", headers=h).json()


def _book_9am(client, h, world, who="vikram"):
    r = book(client, h, world.enrollments[who], at(TOMORROW, 9))
    assert r.status_code == 201, r.text
    return r.json()


def test_cancel_just_before_3h_boundary_refunds(client, world, clock):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    clock.set(lesson_start(lesson) - timedelta(hours=3, seconds=1))
    r = client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h, json={"reason": "exam"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "cancelled" and body["refunded"] is True and body["consumed"] is False
    e = _enrollment(client, h, world.enrollments["vikram"])
    assert (e["lessons_reserved"], e["lessons_consumed"], e["lessons_remaining"]) == (0, 0, 3)


def test_cancel_at_exactly_3h_is_consumed(client, world, clock):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    clock.set(lesson_start(lesson) - timedelta(hours=3))  # "before start-3h" is strict
    body = client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h, json={}).json()
    assert body["refunded"] is False and body["consumed"] is True
    assert "LATE_CANCELLATION" in body["flags"]
    e = _enrollment(client, h, world.enrollments["vikram"])
    assert (e["lessons_reserved"], e["lessons_consumed"], e["lessons_left_to_take"]) == (0, 1, 2)


def test_cannot_cancel_after_start(client, world, clock):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    clock.set(lesson_start(lesson))
    r = client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h, json={})
    assert r.status_code == 422 and code(r) == "LESSON_ALREADY_STARTED"


def test_client_cannot_supply_the_clock(client, world, clock):
    """Extra fields (e.g. a client 'now') are rejected outright; outcome depends on server time only."""
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    clock.set(lesson_start(lesson) - timedelta(hours=1))
    r = client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h,
                    json={"now": "2020-01-01T00:00:00Z"})
    assert r.status_code == 422 and code(r) == "VALIDATION_ERROR"


def test_countdown_fields_follow_server_clock(client, world, clock):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    assert lesson["countdown"]["cancellation_outcome_now"] == "refund"
    assert lesson["countdown"]["seconds_until_start"] == 25 * 3600  # 08:00 today -> 09:00 tomorrow
    assert lesson["countdown"]["free_cancellation_until"] == "2027-03-02T00:30:00Z"  # 06:00 IST
    clock.set(lesson_start(lesson) - timedelta(hours=2))
    again = client.get(f"/api/v1/lessons/{lesson['id']}", headers=h).json()
    assert again["countdown"]["cancellation_outcome_now"] == "consumed"
    assert again["countdown"]["seconds_until_start"] == 7200


def test_package_countdown_and_extra_lesson_flag(client, world, clock):
    h = login(client, world.emails["office"])
    e = world.enrollments["vikram"]  # test course: 3 lessons, ₹450 extra
    first = book(client, h, e, at(TOMORROW, 9)).json()
    book(client, h, e, at(TOMORROW, 14))
    book(client, h, e, at(TOMORROW + timedelta(days=1), 9))
    state = _enrollment(client, h, e)
    assert (state["lessons_reserved"], state["lessons_remaining"]) == (3, 0)
    assert state["countdown_display"] == "3 of 3 lessons left (3 booked, 0 to book)"

    extra = book(client, h, e, at(TOMORROW + timedelta(days=1), 14))
    assert extra.status_code == 201
    x = extra.json()
    assert x["is_extra"] is True and x["covered_by_package"] is False
    assert x["flags"] == ["EXTRA_LESSON"] and x["price_paise"] == 45000 and x["price_display"] == "₹450.00"
    assert _enrollment(client, h, e)["lessons_reserved"] == 3  # extras never touch package counters

    # Completing a lesson moves it reserved -> consumed; countdown follows.
    clock.set(lesson_start(first) + timedelta(minutes=50))
    done = client.post(f"/api/v1/lessons/{first['id']}/complete", headers=h, json={"notes": "Good"}).json()
    assert done["status"] == "completed" and done["consumed"] is True
    state = _enrollment(client, h, e)
    assert (state["lessons_reserved"], state["lessons_consumed"], state["lessons_left_to_take"]) == (2, 1, 2)


def test_refund_returns_package_credit_so_next_booking_is_not_extra(client, world, clock):
    h = login(client, world.emails["office"])
    e = world.enrollments["vikram"]
    ids = [book(client, h, e, at(TOMORROW + timedelta(days=d), 9)).json()["id"] for d in range(3)]
    client.post(f"/api/v1/lessons/{ids[2]}/cancel", headers=h, json={})  # >3h ahead: refunded
    nxt = book(client, h, e, at(TOMORROW + timedelta(days=3), 9)).json()
    assert nxt["is_extra"] is False and nxt["covered_by_package"] is True


def test_per_lesson_course_pricing(client, world):
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments["neha"], at(TOMORROW, 9)).json()
    assert r["price_paise"] == 70000 and r["is_extra"] is False and r["covered_by_package"] is False
    e = _enrollment(client, h, world.enrollments["neha"])
    assert e["lessons_included"] is None and e["countdown_display"].startswith("Pay per lesson")


def test_no_show_is_consumed_and_flagged(client, world, clock):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    clock.set(lesson_start(lesson) + timedelta(minutes=15))
    r = client.post(f"/api/v1/lessons/{lesson['id']}/no-show", headers=h, json={}).json()
    assert r["status"] == "no_show" and r["consumed"] is True and "NO_SHOW" in r["flags"]
    e = _enrollment(client, h, world.enrollments["vikram"])
    assert (e["lessons_reserved"], e["lessons_consumed"]) == (0, 1)
    # No further transition from a closed lesson.
    again = client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h, json={})
    assert code(again) == "INVALID_STATE_TRANSITION"


def test_cannot_complete_before_start(client, world):
    h = login(client, world.emails["office"])
    lesson = _book_9am(client, h, world)
    r = client.post(f"/api/v1/lessons/{lesson['id']}/complete", headers=h, json={})
    assert code(r) == "LESSON_NOT_STARTED"


def test_course_completed_when_package_used_up(client, world, clock):
    h = login(client, world.emails["office"])
    e = world.enrollments["vikram"]
    ids = [book(client, h, e, at(TOMORROW + timedelta(days=d), 9)).json() for d in range(3)]
    clock.set(lesson_start(ids[-1]) + timedelta(hours=1))
    for lesson in ids:
        client.post(f"/api/v1/lessons/{lesson['id']}/complete", headers=h, json={})
    state = _enrollment(client, h, e)
    assert state["lessons_left_to_take"] == 0 and state["course_completed_at"] is not None


def lesson_start(lesson):
    from datetime import datetime
    return datetime.fromisoformat(lesson["starts_at"].replace("Z", "+00:00"))
