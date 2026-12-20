from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel

GENDERS = ("female", "male", "other")


class Learner(BaseModel):
    __tablename__ = "learners"

    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    gender: Mapped[str] = mapped_column(String(10))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(Text)
    learner_licence_number: Mapped[str | None] = mapped_column(String(40))
    # Hard constraint: only a woman instructor may ever be assigned.
    requires_woman_instructor: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Soft preference: auto-assignment tries women first, falls back to anyone.
    prefers_woman_instructor: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    notes: Mapped[str | None] = mapped_column(Text)
    course_review_rating: Mapped[int | None] = mapped_column(Integer)
    course_review_text: Mapped[str | None] = mapped_column(Text)
    course_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("gender IN ('female','male','other')", name="gender_valid"),
    )


class LearnerNotification(BaseModel):
    """In-app inbox, filled by event handlers (lessons.* events)."""
    __tablename__ = "learner_notifications"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    # The source event: a second line of idempotency defence at the DB level.
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    related_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
