"""Role-based access and record isolation, enforced in the service layer."""
from datetime import timedelta

from sqlalchemy import update

from app.core.db import SessionLocal
from app.core.models import User
from tests.conftest import TOMORROW, at, book, build_world, code, login


def test_unauthenticated_and_bad_token(client, world):
    assert client.get("/api/v1/lessons").status_code == 401
    r = client.get("/api/v1/lessons", headers={"Authorization": "Bearer nonsense"})
    assert r.status_code == 401 and code(r) == "AUTH_TOKEN_INVALID"


def test_wrong_password(client, world):
    r = client.post("/api/v1/auth/login", json={"email": world.emails["office"], "password": "wrong-password"})
    assert r.status_code == 401 and code(r) == "AUTH_INVALID_CREDENTIALS"


def test_deactivated_user_token_stops_working(client, world):
    h = login(client, world.emails["office"])
    with SessionLocal() as s:
        s.execute(update(User).where(User.email == world.emails["office"]).values(is_active=False))
        s.commit()
    assert code(client.get("/api/v1/learners", headers=h)) == "AUTH_TOKEN_INVALID"


def test_learner_sees_only_own_data(client, world):
    office = login(client, world.emails["office"])
    vik = book(client, office, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    kir = book(client, office, world.enrollments["kiran"], at(TOMORROW, 11)).json()

    h = login(client, world.emails["vikram"])
    mine = client.get("/api/v1/lessons", headers=h).json()
    assert [x["id"] for x in mine] == [vik["id"]]
    assert client.get(f"/api/v1/lessons/{kir['id']}", headers=h).status_code == 404  # not 403: no existence leak
    assert [x["full_name"] for x in client.get("/api/v1/learners", headers=h).json()["items"]] == ["Vikram"]
    assert client.get(f"/api/v1/learners/{world.learners['kiran']}", headers=h).status_code == 404
    assert [x["learner_name"] for x in client.get("/api/v1/enrollments", headers=h).json()] == ["Vikram"]


def test_learner_books_and_cancels_only_own(client, world):
    h = login(client, world.emails["vikram"])
    assert book(client, h, world.enrollments["vikram"], at(TOMORROW, 9)).status_code == 201
    r = book(client, h, world.enrollments["kiran"], at(TOMORROW, 11))
    assert r.status_code == 404
    office = login(client, world.emails["office"])
    kir = book(client, office, world.enrollments["kiran"], at(TOMORROW, 11)).json()
    assert client.post(f"/api/v1/lessons/{kir['id']}/cancel", headers=h, json={}).status_code == 404


def test_learner_cannot_complete_or_manage(client, world):
    office = login(client, world.emails["office"])
    lesson = book(client, office, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    h = login(client, world.emails["vikram"])
    assert code(client.post(f"/api/v1/lessons/{lesson['id']}/complete", headers=h, json={})) == "PERMISSION_DENIED"
    r = client.post("/api/v1/learners", headers=h, json={"full_name": "X Y", "phone": "+91 9999999999",
                                                          "gender": "male"})
    assert r.status_code == 403


def test_instructor_sees_and_closes_only_own_lessons(client, world, clock):
    office = login(client, world.emails["office"])
    mine = book(client, office, world.enrollments["vikram"], at(TOMORROW, 9),
                instructor_id=world.instructors["rahul"]).json()
    other = book(client, office, world.enrollments["kiran"], at(TOMORROW, 9),
                 instructor_id=world.instructors["anita"]).json()
    h = login(client, world.emails["rahul"])
    assert [x["id"] for x in client.get("/api/v1/lessons", headers=h).json()] == [mine["id"]]
    clock.advance(days=1, hours=2)
    assert client.post(f"/api/v1/lessons/{other['id']}/complete", headers=h, json={}).status_code == 404
    assert client.post(f"/api/v1/lessons/{mine['id']}/complete", headers=h, json={}).status_code == 200
    assert code(book(client, h, world.enrollments["vikram"], at(TOMORROW + timedelta(days=2), 9))) \
        == "PERMISSION_DENIED"


def test_office_cannot_do_owner_things(client, world):
    h = login(client, world.emails["office"])
    r = client.post("/api/v1/courses", headers=h, json={
        "code": "NEW", "name": "New", "vehicle_type": "car", "billing_mode": "package", "lesson_count": 5,
        "lesson_minutes": 45, "package_price_paise": 100000, "extra_lesson_price_paise": 45000})
    assert r.status_code == 403 and r.json()["error"]["details"]["permission"] == "courses.write"
    assert client.get("/api/v1/audit", headers=h).status_code == 403
    assert client.get("/api/v1/admin/outbox", headers=h).status_code == 403
    owner = login(client, world.emails["owner"])
    assert client.get("/api/v1/audit", headers=owner).status_code == 200


def test_branch_isolation(client, world, clock):
    other = build_world(clock, branch_code="TCR")
    h_other = login(client, other.emails["office"])
    # Office staff in branch TCR cannot see or touch branch MAIN's records.
    names = {x["full_name"] for x in client.get("/api/v1/learners", headers=h_other).json()["items"]}
    assert client.get("/api/v1/learners", headers=h_other).json()["total"] == 6
    assert client.get(f"/api/v1/learners/{world.learners['vikram']}", headers=h_other).status_code == 404
    assert book(client, h_other, world.enrollments["vikram"], at(TOMORROW, 9)).status_code == 404
    main_ids = {str(v) for v in world.instructors.values()}
    assert not main_ids & {i["id"] for i in client.get("/api/v1/instructors", headers=h_other).json()}
    assert names  # sanity: they do see their own branch
    # The owner sees across branches.
    owner = login(client, world.emails["owner"])
    assert client.get("/api/v1/learners", headers=owner).json()["total"] == 12


def test_permission_matrix_is_published(client, world):
    matrix = client.get("/api/v1/meta/permissions").json()
    assert matrix["lessons.book"] == ["learner", "office", "owner"]
    assert matrix["courses.write"] == ["owner"]
