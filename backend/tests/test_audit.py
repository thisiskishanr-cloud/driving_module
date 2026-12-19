"""Audit trail: written automatically for every BaseModel change; append-only in the database."""
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.context import Context
from app.core.db import SessionLocal, engine
from app.core.errors import DomainError
from app.core.models import AuditLog, User
from app.modules.learners.models import Learner
from tests.conftest import TOMORROW, at, book, login


def _trail(entity_id):
    with SessionLocal() as s:
        return s.scalars(select(AuditLog).where(AuditLog.entity_id == entity_id)
                         .order_by(AuditLog.seq)).all()


def test_create_update_soft_delete_are_audited_with_actor(client, world):
    h = login(client, world.emails["office"])
    office_id = client.get("/api/v1/auth/me", headers=h).json()["id"]
    r = client.post("/api/v1/learners", headers=h, json={
        "full_name": "Meera Nair", "phone": "+91 9876543210", "gender": "female", "prefers_woman_instructor": True})
    assert r.status_code == 201
    lid = r.json()["id"]
    client.patch(f"/api/v1/learners/{lid}", headers=h, json={"phone": "+91 9000000001"})
    assert client.delete(f"/api/v1/learners/{lid}", headers=h).status_code == 204

    trail = _trail(lid)
    assert [a.action for a in trail] == ["create", "update", "delete"]
    assert all(str(a.actor_id) == office_id and a.actor_role == "office" for a in trail)
    assert trail[0].changes["full_name"] == "Meera Nair"
    assert trail[1].changes == {"phone": ["+91 9876543210", "+91 9000000001"]}
    assert trail[2].changes["deleted_at"][0] is None

    # Audit stamps on the row itself.
    with SessionLocal() as s:
        row = s.scalar(select(Learner).where(Learner.id == lid).execution_options(include_deleted=True))
        assert str(row.created_by) == office_id and str(row.updated_by) == office_id and row.deleted_at
    # Soft-deleted records disappear from normal reads.
    assert client.get(f"/api/v1/learners/{lid}", headers=h).status_code == 404
    assert lid not in {x["id"] for x in client.get("/api/v1/learners", headers=h).json()["items"]}


def test_lesson_booking_and_cancellation_are_audited(client, world):
    h = login(client, world.emails["office"])
    lesson = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9)).json()
    client.post(f"/api/v1/lessons/{lesson['id']}/cancel", headers=h, json={"reason": "rain"})
    trail = _trail(lesson["id"])
    assert [a.action for a in trail] == ["create", "update"]
    assert trail[1].changes["status"] == ["scheduled", "cancelled"]
    assert trail[1].changes["cancellation_reason"] == [None, "rain"]
    # The enrollment counters' changes are audited too.
    counters = [a.changes for a in _trail(world.enrollments["vikram"]) if a.action == "update"]
    assert {"lessons_reserved": [0, 1]} in counters and {"lessons_reserved": [1, 0]} in counters


def test_secrets_are_redacted(world):
    with SessionLocal() as s:
        user = s.scalar(select(User).where(User.email == world.emails["office"]))
    created = [a for a in _trail(user.id) if a.action == "create"][0]
    assert created.changes["password_hash"] == "***"


def test_audit_log_is_append_only_in_the_database(client, world):
    h = login(client, world.emails["office"])
    client.post("/api/v1/learners", headers=h, json={"full_name": "Temp", "phone": "+91 9876500000",
                                                     "gender": "male"})
    for stmt in ("UPDATE audit_log SET action = 'tampered'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as conn:
                conn.execute(text(stmt))


def test_hard_delete_is_refused(world):
    with SessionLocal() as s:
        Context.system(s, world.branch_id)
        learner = s.get(Learner, world.learners["kiran"])
        s.delete(learner)
        with pytest.raises(DomainError) as exc:
            s.flush()
        assert exc.value.code == "HARD_DELETE_FORBIDDEN"


def test_audit_api_for_owner(client, world):
    owner = login(client, world.emails["owner"])
    r = client.get("/api/v1/audit", headers=owner,
                   params={"entity_type": "learners", "entity_id": str(world.learners["vikram"])})
    assert r.status_code == 200 and r.json()["items"][0]["action"] == "create"
