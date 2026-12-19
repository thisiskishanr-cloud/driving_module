"""Time handling: UTC is stored, IST is displayed.

All business code obtains "now" from a Clock carried on the request Context. The
API never accepts a client-supplied "now" — the server clock is the only clock.
Tests inject a FixedClock through the same seam.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from app.core.config import settings

IST = ZoneInfo(settings.display_timezone)


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """Deterministic clock for tests and for back-dated seeding."""

    def __init__(self, at: datetime):
        self._at = to_utc(at)

    def now(self) -> datetime:
        return self._at

    def set(self, at: datetime) -> None:
        self._at = to_utc(at)

    def advance(self, **kwargs) -> None:
        self._at = self._at + timedelta(**kwargs)


def to_utc(dt: datetime) -> datetime:
    """Normalise to aware UTC. Naive datetimes are interpreted as IST (business local time)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(UTC)


def to_ist(dt: datetime) -> datetime:
    return to_utc(dt).astimezone(IST)


def ist_date(dt: datetime) -> date:
    return to_ist(dt).date()


def ist_datetime(d: date, t: time) -> datetime:
    """IST wall-clock (date, time) -> aware UTC datetime."""
    return datetime.combine(d, t, tzinfo=IST).astimezone(UTC)


def ist_day_bounds(d: date) -> tuple[datetime, datetime]:
    start = ist_datetime(d, time(0, 0))
    return start, start + timedelta(days=1)


def fmt_ist(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return to_ist(dt).strftime("%d %b %Y, %I:%M %p IST")
