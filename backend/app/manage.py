"""FirstGear management CLI.

    python -m app.manage migrate                 # upgrade every module branch to head
    python -m app.manage seed                    # idempotent demo data
    python -m app.manage worker                  # outbox dispatcher (event handlers)
    python -m app.manage makemigration <module> "message"   # autogenerate into that module
    python -m app.manage modules                 # list installed modules in load order
"""
from __future__ import annotations

import argparse
import logging
import os
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.core import registry

CORE_DIR = Path(__file__).parent / "core"


def alembic_config() -> Config:
    mods = registry.load_modules()
    cfg = Config()
    cfg.set_main_option("script_location", str(CORE_DIR / "migrations"))
    locations = [str(CORE_DIR / "migrations" / "versions")]
    locations += [str(m.migrations_path) for m in mods if m.migrations_path]
    cfg.set_main_option("path_separator", "os")
    cfg.set_main_option("version_locations", os.pathsep.join(locations))
    return cfg


def redundant_version_rows(cfg: Config, rows: set[str]) -> set[str]:
    """Version rows that are (dependency) ancestors of another row.

    Every module owns an Alembic branch, linked by `depends_on`. If alembic_version holds a revision
    together with one of its ancestors (after a manual stamp, a `<module>@head` upgrade, or a module
    whose `depends_on` was later corrected), Alembic refuses every upgrade with "Requested revision X
    overlaps with other requested revisions Y". An ancestor of an applied revision is applied by
    definition, so such rows carry no information and can be dropped.
    """
    revmap = ScriptDirectory.from_config(cfg).revision_map
    redundant = set()
    for row in rows:
        try:
            revs = revmap.get_revisions(row)
        except Exception:
            redundant.add(row)
            continue
        ancestors = {r.revision for r in revmap._get_ancestor_nodes(
            revs, include_dependencies=True)} - {row}
        redundant |= ancestors & rows
    return redundant


def normalise_version_table(cfg: Config) -> set[str]:
    from sqlalchemy import inspect, text

    from app.core.db import engine
    with engine.begin() as conn:
        if not inspect(conn).has_table("alembic_version"):
            return set()
        rows = set(conn.execute(text("SELECT version_num FROM alembic_version")).scalars())
        drop = redundant_version_rows(cfg, rows)
        for rev in sorted(drop):
            conn.execute(text("DELETE FROM alembic_version WHERE version_num = :r"), {"r": rev})
    if drop:
        logging.getLogger("firstgear.migrate").warning("dropped redundant alembic_version rows: %s", sorted(drop))
    return drop


def migrate() -> None:
    cfg = alembic_config()
    normalise_version_table(cfg)
    command.upgrade(cfg, "heads")
    from sqlalchemy import text
    from app.core.db import engine
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE learners ADD COLUMN IF NOT EXISTS course_review_rating INTEGER"))
        conn.execute(text("ALTER TABLE learners ADD COLUMN IF NOT EXISTS course_review_text TEXT"))
        conn.execute(text("ALTER TABLE learners ADD COLUMN IF NOT EXISTS course_review_at TIMESTAMPTZ"))


def makemigration(module_name: str, message: str) -> None:
    mods = {m.name: m for m in registry.load_modules()}
    if module_name not in mods:
        raise SystemExit(f"Unknown module {module_name!r}")
    m = mods[module_name]
    path = m.path / "migrations"
    path.mkdir(exist_ok=True)
    cfg = alembic_config()
    has_branch = any(path.glob("*.py"))
    if has_branch:
        command.revision(cfg, message=message, autogenerate=True, head=f"{module_name}@head")
    else:
        cfg.set_main_option("version_locations", cfg.get_main_option("version_locations") + os.pathsep + str(path))
        command.revision(cfg, message=message, autogenerate=True, head="base", branch_label=module_name,
                         version_path=str(path), depends_on=[f"{d}@head" for d in m.depends_on] or None)


def worker(once: bool = False) -> None:
    from app.core.config import settings
    from app.core.db import SessionLocal
    from app.core.events import OUTBOX_CHANNEL, _redis, dispatch_pending

    log = logging.getLogger("firstgear.worker")
    registry.load_modules()
    pubsub = None
    while True:
        stats = dispatch_pending(SessionLocal)
        if stats.done or stats.retried or stats.dead:
            log.info("dispatched: done=%s retried=%s dead=%s", stats.done, stats.retried, stats.dead)
        if once:
            return
        try:
            if pubsub is None:
                pubsub = _redis().pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(OUTBOX_CHANNEL)
            pubsub.get_message(timeout=settings.outbox_poll_seconds)
        except Exception:
            pubsub = None
            time.sleep(settings.outbox_poll_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="app.manage")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("seed")
    w = sub.add_parser("worker")
    w.add_argument("--once", action="store_true")
    mm = sub.add_parser("makemigration")
    mm.add_argument("module")
    mm.add_argument("message")
    sub.add_parser("modules")
    args = parser.parse_args()

    if args.cmd == "migrate":
        migrate()
    elif args.cmd == "seed":
        from app.seed import run
        run()
    elif args.cmd == "worker":
        worker(once=args.once)
    elif args.cmd == "makemigration":
        makemigration(args.module, args.message)
    elif args.cmd == "modules":
        for m in registry.load_modules():
            print(f"{m.name:12} {m.label:30} depends_on={list(m.depends_on)}")


if __name__ == "__main__":
    main()
