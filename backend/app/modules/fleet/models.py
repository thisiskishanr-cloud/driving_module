"""Fleet records, disruption handling (breakdowns, instructor absences), waitlist and the office queue.

Hard rules enforced by PostgreSQL (see migrations/fleet_0001_initial.py), independent of this code:
  * trg_fleet_lessons_resource_guard on `lessons` (INSERT, or UPDATE of vehicle/instructor/window) for
    every scheduled lesson: the vehicle's insurance, fitness and PUC are valid on the lesson date, its
    service is not due (by date or odometer), it is not broken down, and the instructor has no
    recorded absence overlapping the lesson's blocking window.
  * trg_fleet_fuel_odometer: a fuel entry's odometer never goes below an earlier entry's.
  * trg_fleet_fine_attribution: a fine can only point at a lesson that had this vehicle at that time.
  * ex_instructor_absences_overlap: one absence per instructor at a time.
  * uq_waitlist_entries_live: one live waitlist entry per enrollment and start time.
  * uq_waitlist_offers_one_live_per_slot: at most one open-or-claimed offer per freed lesson slot;
    the claim itself is a normal booking, so the lesson exclusion constraints pick a single winner.
  * uq_office_queue_items_dedupe_key: handler retries can never queue the same item twice.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSTZRANGE, UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel

VEHICLE_STATUSES = ("available", "broken_down")
QUEUE_KINDS = ("vehicle_breakdown", "instructor_unavailable", "fine_unattributed", "fuel_anomaly",
               "paper_due", "service_due")


class VehicleFleetProfile(BaseModel):
    """Papers (besides insurance, which lives on `vehicles`), service plan, odometer, availability."""
    __tablename__ = "vehicle_fleet_profiles"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"), unique=True)
    fitness_expires_on: Mapped[date] = mapped_column(Date)
    puc_expires_on: Mapped[date] = mapped_column(Date)
    service_due_on: Mapped[date] = mapped_column(Date)
    service_due_km: Mapped[int] = mapped_column(Integer)
    odometer_km: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_serviced_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="available", server_default="available")
    unavailable_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unavailable_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("odometer_km >= 0", name="odometer_non_negative"),
        CheckConstraint("service_due_km > 0", name="service_due_km_positive"),
        CheckConstraint("status IN ('available','broken_down')", name="status_valid"),
        CheckConstraint("(status = 'available') = (unavailable_since IS NULL)", name="unavailable_since_matches"),
    )


class FuelLog(BaseModel):
    __tablename__ = "fuel_logs"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"), index=True)
    filled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    litres: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    odometer_km: Mapped[int] = mapped_column(Integer)
    amount_paise: Mapped[int] = mapped_column(Integer)
    km_since_last: Mapped[int | None] = mapped_column(Integer)
    km_per_litre: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    anomaly: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    anomaly_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("litres > 0", name="litres_positive"),
        CheckConstraint("odometer_km > 0", name="odometer_positive"),
        CheckConstraint("amount_paise >= 0", name="amount_non_negative"),
        CheckConstraint("km_since_last IS NULL OR km_since_last >= 0", name="distance_non_negative"),
        CheckConstraint("anomaly = (anomaly_reason IS NOT NULL)", name="anomaly_reason_present"),
    )


class Fine(BaseModel):
    """A traffic fine (challan). Attributed to the lesson that had the vehicle at that moment, or
    flagged to the office as unattributed: the system never guesses a driver."""
    __tablename__ = "fines"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount_paise: Mapped[int] = mapped_column(Integer)
    offence: Mapped[str] = mapped_column(String(200))
    challan_number: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"))
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"))
    learner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"))

    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("status IN ('attributed','unattributed')", name="status_valid"),
        CheckConstraint("(status = 'attributed') = (lesson_id IS NOT NULL)", name="attributed_has_lesson"),
        CheckConstraint("(lesson_id IS NULL) = (instructor_id IS NULL)", name="lesson_and_instructor_together"),
        CheckConstraint("lesson_id IS NOT NULL OR learner_id IS NULL", name="learner_needs_lesson"),
    )


class InstructorAbsence(BaseModel):
    __tablename__ = "instructor_absences"

    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved")
    period = mapped_column(TSTZRANGE, Computed("tstzrange(starts_at, ends_at, '[)')", persisted=True))

    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="period_order"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="absence_status_valid"),
        ExcludeConstraint(("instructor_id", "="), ("period", "&&"), name="ex_instructor_absences_overlap",
                          using="gist", where=text("deleted_at IS NULL AND status <> 'rejected'")),
    )


class LessonInterruption(BaseModel):
    """A lesson cut short by a breakdown: not consumed; the undriven minutes are re-credited."""
    __tablename__ = "lesson_interruptions"

    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"), unique=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"))
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"))
    interrupted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    minutes_driven: Mapped[int] = mapped_column(Integer)
    minutes_credited: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("minutes_driven >= 0 AND minutes_credited > 0", name="minutes_valid"),
    )


class OfficeQueueItem(BaseModel):
    """Work the office must look at. Nothing that needs a human is ever dropped silently."""
    __tablename__ = "office_queue_items"

    kind: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"))
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"))
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"), index=True)
    fine_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("fines.id"))
    due_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    resolution: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("kind IN ('vehicle_breakdown','instructor_unavailable','fine_unattributed',"
                        "'fuel_anomaly','paper_due','service_due')", name="kind_valid"),
        CheckConstraint("severity IN ('info','warning','critical')", name="severity_valid"),
        CheckConstraint("status IN ('open','resolved')", name="status_valid"),
        CheckConstraint("(status = 'resolved') = (resolved_at IS NOT NULL AND resolution IS NOT NULL)",
                        name="resolution_recorded"),
        Index("ix_office_queue_items_status", "status"),
    )


class WaitlistEntry(BaseModel):
    __tablename__ = "waitlist_entries"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lesson_type: Mapped[str] = mapped_column(String(20), default="on_road", server_default="on_road")
    status: Mapped[str] = mapped_column(String(20), default="waiting", server_default="waiting")
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"))
    # Queue order. Timestamps can tie (one transaction, or a fixed clock); a sequence cannot.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)

    __table_args__ = (
        CheckConstraint("status IN ('waiting','offered','booked','withdrawn','expired')", name="status_valid"),
        CheckConstraint("lesson_type IN ('on_road','theory','simulator')", name="lesson_type_valid"),
        CheckConstraint("(status = 'booked') = (lesson_id IS NOT NULL)", name="booked_has_lesson"),
        Index("uq_waitlist_entries_live", "enrollment_id", "starts_at", unique=True,
              postgresql_where=text("status IN ('waiting','offered') AND deleted_at IS NULL")),
        Index("ix_waitlist_entries_starts_at", "starts_at"),
    )


class WaitlistOffer(BaseModel):
    """A freed slot (instructor + vehicle at a time) offered to one waitlisted learner."""
    __tablename__ = "waitlist_offers"

    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("waitlist_entries.id"), index=True)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    source_lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"), unique=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("source_lesson_id", "entry_id", name="uq_waitlist_offers_source_lesson_id_entry_id"),
        CheckConstraint("status IN ('open','claimed','declined','expired')", name="status_valid"),
        CheckConstraint("(status = 'claimed') = (lesson_id IS NOT NULL)", name="claimed_has_lesson"),
        CheckConstraint("(status = 'open') = (closed_at IS NULL)", name="closed_at_matches"),
        Index("uq_waitlist_offers_one_live_per_slot", "source_lesson_id", unique=True,
              postgresql_where=text("status IN ('open','claimed') AND deleted_at IS NULL")),
    )
