"""Scheduled job: learner's licence expiry alerts (30 / 7 / 1 days before expiry).

    python -m app.modules.licence.jobs                # one run, every branch (cron: daily at 07:05 IST)
    python -m app.modules.licence.jobs --every 3600   # long-running loop (the compose `licence-alerts` service)

Each run commits per branch. Alerts go out through the outbox (`licence.ExpiryAlertDue`), so the
regular worker delivers them; re-running is harmless (see service.run_expiry_alerts).
"""
from __future__ import annotations

import argparse
import logging
import time

from app.core import registry
from app.core.context import Context
from app.core.db import SessionLocal
from app.core.timeutil import Clock, SystemClock
from app.modules.licence import service

log = logging.getLogger("firstgear.licence.jobs")


def run_once(clock: Clock | None = None) -> list[dict]:
    registry.load_modules()
    clock = clock or SystemClock()
    results = []
    with SessionLocal() as s:
        branch_ids = service.branches(s)
    for branch_id in branch_ids:
        with SessionLocal() as s:
            result = service.run_expiry_alerts(Context.system(s, branch_id, clock))
            s.commit()
        log.info("LL expiry alerts for branch %s: %s sent, %s already sent", branch_id,
                 result["alerts_sent"], result["already_sent"])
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
