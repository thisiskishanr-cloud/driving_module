"""Pure licence rules: plain data in, Violation / value out. No I/O.

The DB computes earliest_test_date and ll_expiry_date as generated columns; `ll_dates` mirrors that
arithmetic exactly (PostgreSQL clamps month ends: 31 Aug + 6 months = 28/29 Feb) so the service can
explain a refusal before it writes anything, and so the tests can check both agree.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.core.errors import DomainError
from app.modules.licence.models import ALERT_THRESHOLDS, EARLIEST_TEST_AFTER_DAYS, LL_VALIDITY_MONTHS

RETEST_GAP_DAYS = 7          # an RTO retest is allowed 7 days after a failed test


@dataclass(frozen=True)
class Violation:
    code: str
    message: str
    details: dict[str, Any]

    def error(self) -> DomainError:
        return DomainError(self.code, self.message, status_code=422, details=self.details)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def ll_dates(issue: date) -> tuple[date, date]:
    """(earliest_test_date, ll_expiry_date) for an LL issued on `issue`."""
    return issue + timedelta(days=EARLIEST_TEST_AFTER_DAYS), add_months(issue, LL_VALIDITY_MONTHS)


def check_test_date(test_date: date, *, earliest: date, expiry: date, retest_not_before: date | None
                    ) -> Violation | None:
    """A test may be booked only inside [issue + 30 days, expiry], and not before a retest gap."""
    window = {"test_date": test_date.isoformat(), "earliest_test_date": earliest.isoformat(),
              "ll_expiry_date": expiry.isoformat()}
    if test_date < earliest:
        return Violation("TEST_DATE_TOO_EARLY",
                         f"The driving test can be taken from {earliest:%d %b %Y} (30 days after the LL was issued).",
                         window)
    if test_date > expiry:
        return Violation("TEST_DATE_AFTER_EXPIRY",
                         f"The learner's licence expires on {expiry:%d %b %Y}; the test must be on or before it.",
                         window)
    if retest_not_before and test_date < retest_not_before:
        return Violation("RETEST_TOO_EARLY",
                         f"A retest is allowed from {retest_not_before:%d %b %Y} (7 days after the failed test).",
                         {**window, "retest_not_before": retest_not_before.isoformat()})
    return None


def alert_threshold_due(expiry: date, today: date) -> int | None:
    """The tightest threshold (30/7/1 days) already reached, or None. Expired LLs get no alert."""
    days_left = (expiry - today).days
    if days_left < 0:
        return None
    crossed = [t for t in ALERT_THRESHOLDS if days_left <= t]
    return min(crossed) if crossed else None


def expiry_badge(expiry: date | None, today: date) -> dict | None:
    if expiry is None:
        return None
    days_left = (expiry - today).days
    level = ("expired" if days_left < 0 else "critical" if days_left <= 7 else "warning" if days_left <= 30
             else "ok")
    return {"ll_expiry_date": expiry.isoformat(), "days_left": days_left, "level": level}


def suggested_extra_lessons(weak_skill_count: int) -> int:
    """Two lessons, plus one per skill below the readiness minimum, capped at six."""
    return min(6, 2 + weak_skill_count)
