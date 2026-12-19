"""Framework guarantees: migrations == models, registry wiring, money, time, error mapping, seed."""
from datetime import UTC, date, datetime, time

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select

from app.core import permissions, registry
from app.core.db import Base, SessionLocal, engine
from app.core.models import AuditLog
from app.core.money import format_inr, rupees
from app.core.principal import Role
from app.core.timeutil import ist_datetime, to_utc
from app.modules.lessons.models import Lesson


def test_migrations_match_models_exactly():
    with engine.connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diffs == []


def test_modules_discovered_in_dependency_order():
    mods = registry.modules()
    names = [m.name for m in mods]
    assert {"learners", "courses", "lessons"} <= set(names)
    for m in mods:  # every dependency is loaded before its dependents
        assert all(names.index(dep) < names.index(m.name) for dep in m.depends_on)
    assert all(m.migrations_path is not None for m in mods)


def test_undeclared_permission_is_a_programming_error():
    with pytest.raises(RuntimeError, match="Undeclared permission"):
        permissions.is_allowed(Role.owner, "lessons.typo")


def test_money_is_integer_paise_with_indian_grouping():
    assert rupees(3500) == 350000
    assert format_inr(350000) == "₹3,500.00"
    assert format_inr(rupees(1050000)) == "₹10,50,000.00"
    assert format_inr(45) == "₹0.45"
    with pytest.raises(TypeError):
        format_inr(4.5)


def test_utc_storage_ist_input():
    naive = datetime(2027, 3, 2, 7, 0)  # naive input = IST wall clock
    assert to_utc(naive) == datetime(2027, 3, 2, 1, 30, tzinfo=UTC)
    assert ist_datetime(date(2027, 3, 2), time(7)) == datetime(2027, 3, 2, 1, 30, tzinfo=UTC)


def test_openapi_documents_error_codes(client):
    spec = client.get("/api/v1/openapi.json").json()
    post = spec["paths"]["/api/v1/lessons"]["post"]
    assert {"401", "403", "404", "409", "422"} <= set(post["responses"])
    assert spec["components"]["schemas"]["ErrorBody"]["required"] == ["code", "message"]


def test_validation_errors_are_machine_readable(client, world):
    from tests.conftest import login
    h = login(client, world.emails["office"])
    r = client.post("/api/v1/lessons", headers=h, json={"enrollment_id": "not-a-uuid"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert r.json()["error"]["details"]["errors"]


def test_seed_is_idempotent():
    from app.seed import run

    def snapshot():
        with SessionLocal() as s:
            return (s.scalar(select(func.count()).select_from(Lesson)),
                    s.scalar(select(func.count()).select_from(AuditLog)))
    run()
    first = snapshot()
    # 19 Vikram + 3 Kiran + 2 Neha historical, 7 upcoming, 3 driving-test slots (Neha, Kiran, Vikram)
    assert first[0] == 34
    run()
    assert snapshot() == first
