"""Pure fleet rules: plain data in, answers out. No I/O."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.modules.lessons.rules import Violation

PAPERS = ("insurance", "fitness", "puc")
PAPER_LABEL = {"insurance": "Insurance", "fitness": "Fitness certificate", "puc": "PUC certificate",
               "service": "Service"}
PAPER_NOUN = {"insurance": "insurance", "fitness": "fitness certificate", "puc": "PUC certificate",
              "service": "service"}


def due_badge(due_on: date, today: date, soon_days: int) -> str:
    """'expired' once the date has passed, 'due_soon' within `soon_days`, else 'ok'.
    Papers are valid ON their expiry date; service is due ON its date (see vehicle_block)."""
    if due_on < today:
        return "expired"
    if (due_on - today).days <= soon_days:
        return "due_soon"
    return "ok"


def service_badge(service_due_on: date, service_due_km: int, odometer_km: int, today: date,
                  soon_days: int, warn_km: int) -> str:
    if service_due_on <= today or odometer_km >= service_due_km:
        return "due"
    if (service_due_on - today).days <= soon_days or service_due_km - odometer_km <= warn_km:
        return "due_soon"
    return "ok"


@dataclass(frozen=True)
class VehicleState:
    vehicle_id: str
    registration: str
    status: str                 # available | broken_down
    fitness_expires_on: date
    puc_expires_on: date
    service_due_on: date
    service_due_km: int
    odometer_km: int


def vehicle_block(s: VehicleState, day: date) -> Violation | None:
    """Why the vehicle cannot be scheduled on `day` (insurance is checked by the scheduling rules).
    Mirrors trg_fleet_lessons_resource_guard exactly."""
    reg = s.registration
    if s.status != "available":
        return Violation("VEHICLE_UNAVAILABLE", f"{reg} is reported broken down.",
                         {"vehicle_id": s.vehicle_id, "status": s.status})
    if s.fitness_expires_on < day:
        return Violation("VEHICLE_FITNESS_EXPIRED",
                         f"{reg}'s fitness certificate expired on {s.fitness_expires_on.isoformat()}.",
                         {"vehicle_id": s.vehicle_id, "fitness_expires_on": s.fitness_expires_on.isoformat()})
    if s.puc_expires_on < day:
        return Violation("VEHICLE_PUC_EXPIRED", f"{reg}'s PUC certificate expired on {s.puc_expires_on.isoformat()}.",
                         {"vehicle_id": s.vehicle_id, "puc_expires_on": s.puc_expires_on.isoformat()})
    if s.service_due_on <= day or s.odometer_km >= s.service_due_km:
        return Violation("VEHICLE_SERVICE_DUE",
                         f"{reg} is due for service ({s.service_due_on.isoformat()} or {s.service_due_km} km; "
                         f"odometer {s.odometer_km} km).",
                         {"vehicle_id": s.vehicle_id, "service_due_on": s.service_due_on.isoformat(),
                          "service_due_km": s.service_due_km, "odometer_km": s.odometer_km})
    return None


@dataclass(frozen=True)
class Mileage:
    km_since_last: int | None
    km_per_litre: Decimal | None
    anomaly_reason: str | None


def mileage(previous_odometer: int | None, odometer: int, litres: Decimal, band: tuple[float, float]) -> Mileage:
    """Full-tank method: distance since the previous fill divided by the litres needed to refill.
    The first fill of a vehicle has no previous reading, so no mileage and no anomaly."""
    if previous_odometer is None:
        return Mileage(None, None, None)
    km = odometer - previous_odometer
    kmpl = (Decimal(km) / litres).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    lo, hi = band
    reason = None
    if kmpl < Decimal(str(lo)):
        reason = f"{kmpl} km/l is below the expected {lo:g}–{hi:g} km/l (fuel leak, theft or wrong reading?)"
    elif kmpl > Decimal(str(hi)):
        reason = f"{kmpl} km/l is above the expected {lo:g}–{hi:g} km/l (missed fill or wrong reading?)"
    return Mileage(km, kmpl, reason)


def alert_threshold(days_left: int, thresholds: list[int]) -> int | None:
    """The tightest configured threshold already reached (e.g. 7 when 5 days are left), or None."""
    reached = [t for t in thresholds if days_left <= t]
    return min(reached) if reached else None
