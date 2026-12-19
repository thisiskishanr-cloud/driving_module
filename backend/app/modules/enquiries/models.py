from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import BaseModel
from app.modules.courses.models import Course, Enrollment
from app.modules.learners.models import Learner

SOURCES = ("call", "walk_in", "whatsapp")
WOMAN_PREFERENCES = ("required", "preferred", "none")
ENQUIRY_STATUSES = ("new", "contacted", "trial_booked", "enrolled", "lost")
OPEN_STATUSES = ("new", "contacted", "trial_booked")
DOC_TYPES = ("id_proof", "address_proof", "photos")
DOC_STATUSES = ("pending", "collected")


class Enquiry(BaseModel):
    __tablename__ = "enquiries"

    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(String(20))
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("courses.id"), index=True)
    preferred_time: Mapped[str | None] = mapped_column(String(200))
    pickup_needed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    pickup_address: Mapped[str | None] = mapped_column(Text)
    woman_instructor_preference: Mapped[str] = mapped_column(String(20), default="none", server_default="none")
    consent_to_message: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new")
    lost_reason: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    # Optional prospect details captured up-front or at conversion (avoids re-typing).
    gender: Mapped[str | None] = mapped_column(String(10))
    email: Mapped[str | None] = mapped_column(String(254))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(Text)

    # Linked records created during trial booking or conversion.
    learner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    enrollment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enrollments.id"), index=True)
    trial_lesson_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"))
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    course: Mapped[Course] = relationship(lazy="joined", innerjoin=True)
    learner: Mapped[Learner | None] = relationship(lazy="joined")
    enrollment: Mapped[Enrollment | None] = relationship(lazy="select")

    __table_args__ = (
        CheckConstraint("source IN ('call','walk_in','whatsapp')", name="source_valid"),
        CheckConstraint("woman_instructor_preference IN ('required','preferred','none')", name="woman_pref_valid"),
        CheckConstraint("status IN ('new','contacted','trial_booked','enrolled','lost')", name="status_valid"),
        CheckConstraint(
            "status <> 'lost' OR (lost_reason IS NOT NULL AND length(trim(lost_reason)) > 0)",
            name="lost_reason_required",
        ),
        CheckConstraint("gender IS NULL OR gender IN ('female','male','other')", name="gender_valid"),
        Index(
            "uq_enquiries_open_phone",
            "branch_id",
            "phone",
            unique=True,
            postgresql_where=text("status IN ('new','contacted','trial_booked') AND deleted_at IS NULL"),
        ),
    )


class LearnerDocument(BaseModel):
    __tablename__ = "learner_documents"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("learner_id", "doc_type", name="uq_learner_documents_learner_id_doc_type"),
        CheckConstraint("doc_type IN ('id_proof','address_proof','photos')", name="doc_type_valid"),
        CheckConstraint("status IN ('pending','collected')", name="status_valid"),
        CheckConstraint("(status = 'collected') = (collected_at IS NOT NULL)", name="collected_at_matches_status"),
    )
