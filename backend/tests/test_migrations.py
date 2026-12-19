"""Tests for Alembic migration graph and upgrading from pre-money heads to head."""
from __future__ import annotations

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.db import engine
from app.manage import alembic_config


def test_alembic_upgrade_from_pre_money_heads_to_head():
    cfg = alembic_config()
    script = ScriptDirectory.from_config(cfg)
    heads = set(script.get_heads())
    assert "money_0001" in heads
    assert "enquiries_0001" in heads
    assert "licence_0001" in heads

    # Simulate an existing DB at the pre-money state (enquiries + licence applied, money not yet applied)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    pre_money_heads = ["enquiries_0001", "licence_0001"]
    command.upgrade(cfg, pre_money_heads)

    # Upgrading to heads must succeed cleanly without KeyError / RevisionError overlap.
    command.upgrade(cfg, "heads")

    with engine.connect() as conn:
        applied = set(conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all())
    assert "money_0001" in applied
    assert heads <= applied
