"""Money module models: append-only ledger, pass-through govt fees, test-release overrides, instructor pay config."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel

PAYMENT_METHODS = ("cash", "card", "upi")
ENTRY_TYPES = ("payment", "refund")


class GovtFeeCharge(BaseModel):
    """Pass-through government licence fee on an enrollment (no GST, excluded from revenue)."""
    __tablename__ = "govt_fee_charges"

    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"), index=True)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    description: Mapped[str] = mapped_column(String(200))
    amount_paise: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
    )


class LedgerEntry(BaseModel):
    """Append-only money movement ledger. Updates and deletes are forbidden by DB trigger."""
    __tablename__ = "ledger_entries"

    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"), index=True)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    entry_type: Mapped[str] = mapped_column(String(20))
    amount_paise: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(20))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    reference: Mapped[str | None] = mapped_column(String(120))
    parent_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ledger_entries.id"), index=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    refund_reason: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("branch_id", "idempotency_key", name="uq_ledger_entries_branch_id_idempotency_key"),
        CheckConstraint("entry_type IN ('payment','refund')", name="entry_type_valid"),
        CheckConstraint("method IN ('cash','card','upi')", name="method_valid"),
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint(
            "(entry_type = 'payment' AND parent_entry_id IS NULL AND approved_by_id IS NULL AND refund_reason IS NULL) OR "
            "(entry_type = 'refund' AND parent_entry_id IS NOT NULL AND approved_by_id IS NOT NULL "
            "AND refund_reason IS NOT NULL AND length(trim(refund_reason)) >= 3)",
            name="refund_fields_required",
        ),
    )


class TestReleaseOverride(BaseModel):
    """Owner override allowing test-day vehicle release despite an unpaid balance."""
    __tablename__ = "test_release_overrides"

    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("enrollments.id"), index=True)
    approved_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("length(trim(reason)) >= 3", name="reason_non_empty"),
    )


class InstructorPayConfig(BaseModel):
    """Per-instructor payout rate and policy flags."""
    __tablename__ = "instructor_pay_configs"

    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"), unique=True)
    rate_per_lesson_paise: Mapped[int] = mapped_column(Integer, default=25000, server_default="25000")
    include_late_cancel: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    include_no_show: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    __table_args__ = (
        CheckConstraint("rate_per_lesson_paise > 0", name="rate_positive"),
    )
