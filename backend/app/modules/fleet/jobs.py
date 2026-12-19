"""Scheduled job: paper/service alerts before due dates, and waitlist offer expiry.

    python -m app.modules.fleet.jobs                # one run, every branch
    python -m app.modules.fleet.jobs --every 300    # long-running loop (the compose `fleet-jobs` service)

Each branch commits separately. Re-running is harmless: alerts are deduplicated by key and expired
offers are processed once (row locks + status change).
"""
from __future__ import annotations

import argparse
import logging
import time

from app.core import registry
from app.core.context import Context
from app.core.db import SessionLocal
from app.core.timeutil import Clock, SystemClock
from app.modules.fleet import service

log = logging.getLogger("firstgear.fleet.jobs")


def run_once(clock: Clock | None = None) -> list[dict]:
    registry.load_modules()
    clock = clock or SystemClock()
    with SessionLocal() as s:
        branch_ids = service.branches(s)
    results = []
    for branch_id in branch_ids:
        with SessionLocal() as s:
            result = service.run_jobs(Context.system(s, branch_id, clock))
            s.commit()
        log.info("fleet jobs for branch %s: %s", branch_id, result)
        results.append(result)
    return results


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--every", type=int, default=0, help="repeat every N seconds (0 = run once)")
    args = parser.parse_args()
    while True:
        run_once()
        if not args.every:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
