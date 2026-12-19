"""Alembic migration graph: per-module branches linked by depends_on, upgradable from any real state."""
from __future__ import annotations

import os

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.db import engine
from app.manage import alembic_config, migrate, redundant_version_rows


def _reset_schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))


def _config_without(*modules: str):
    """The migration graph as it was before `modules` existed (their folders not on the path)."""
    cfg = alembic_config()
    keep = [p for p in cfg.get_main_option("version_locations").split(os.pathsep)
            if not any(f"{os.sep}{m}{os.sep}" in p for m in modules)]
    cfg.set_main_option("version_locations", os.pathsep.join(keep))
    return cfg


def _rows() -> set[str]:
    with engine.connect() as conn:
        return set(conn.execute(text("SELECT version_num FROM alembic_version")).scalars())


def _assert_at_head():
    cfg = alembic_config()
    script = ScriptDirectory.from_config(cfg)
    with engine.connect() as conn:
        current = set(MigrationContext.configure(conn).get_current_heads())
    # Nothing left to apply: every head is the current state or one of its ancestors.
    applied = {r.revision for r in script.revision_map._get_ancestor_nodes(
        script.revision_map.get_revisions(tuple(current)), include_dependencies=True)}
    assert set(script.get_heads()) <= applied
    # And the table holds no redundant ancestor rows.
    assert redundant_version_rows(cfg, current) == set()


@pytest.fixture
def _restore_schema():
    yield
    _reset_schema()
    migrate()


def test_graph_orders_money_after_everything_it_depends_on():
    script = ScriptDirectory.from_config(alembic_config())
    money = script.revision_map.get_revision("money_0001")
    ancestors = {r.revision for r in script.revision_map._get_ancestor_nodes([money], include_dependencies=True)}
    assert {"enquiries_0001", "licence_0001", "lessons_0002", "courses_0001", "learners_0001", "core_0001"} <= ancestors
    # Each module's branch is labelled with the module name.
    assert {"core", "learners", "courses", "lessons", "enquiries", "progress", "licence", "money", "fleet"} <= set(
        label for r in script.walk_revisions() for label in (r.branch_labels or ()))


def test_upgrade_pre_money_stamped_db_to_head(_restore_schema):
    _reset_schema()
    command.upgrade(_config_without("money", "fleet"), "heads")  # an existing DB: enquiries + licence applied
    assert _rows() == {"enquiries_0001", "licence_0001"}
    migrate()
    # money depends on both, so it subsumes them; fleet hangs off lessons as its own head.
    assert _rows() == {"money_0001", "fleet_0001"}
    _assert_at_head()


def test_upgrade_pre_fleet_db_to_head(_restore_schema):
    _reset_schema()
    command.upgrade(_config_without("fleet"), "heads")           # the previous release: money is the head
    assert _rows() == {"money_0001"}
    migrate()
    assert _rows() == {"money_0001", "fleet_0001"}
    _assert_at_head()


@pytest.mark.parametrize("extra", [["lessons_0002"], ["progress_0001"], ["core_0001", "learners_0001"]])
def test_upgrade_db_with_redundant_version_rows(_restore_schema, extra):
    """A version table holding a revision and its ancestor made Alembic raise 'overlaps' on every upgrade."""
    _reset_schema()
    command.upgrade(_config_without("money", "fleet"), "heads")
    with engine.begin() as conn:
        for rev in extra:
            conn.execute(text("INSERT INTO alembic_version VALUES (:r)"), {"r": rev})
    with pytest.raises(Exception, match="overlaps"):
        command.upgrade(alembic_config(), "heads")              # raw Alembic: the reported failure
    migrate()                                                    # our entry point repairs, then upgrades
    _assert_at_head()


def test_db_migrated_with_the_old_money_dependency_still_upgrades(_restore_schema):
    """Databases that applied money_0001 before its depends_on was corrected hold all three heads."""
    _reset_schema()
    command.upgrade(_config_without("fleet"), "heads")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM alembic_version"))
        for rev in ("enquiries_0001", "licence_0001", "money_0001"):
            conn.execute(text("INSERT INTO alembic_version VALUES (:r)"), {"r": rev})
    migrate()
    assert _rows() == {"money_0001", "fleet_0001"}
    _assert_at_head()


def test_every_depends_on_is_minimal():
    """A dependency that is already an ancestor of another listed dependency makes Alembic drop the same
    head twice (KeyError in update_to_step) when upgrading existing databases. Keep depends_on minimal."""
    rm = ScriptDirectory.from_config(alembic_config()).revision_map
    offenders = {}
    for rev in rm.iterate_revisions("heads", "base"):
        deps = set(rev._resolved_dependencies) | set(rev._versioned_down_revisions)
        for dep in deps:
            implied = {a.revision for a in rm._get_ancestor_nodes(rm.get_revisions(dep), include_dependencies=True)}
            if extra := (implied - {dep}) & deps:
                offenders[rev.revision] = sorted(extra)
    assert offenders == {}
