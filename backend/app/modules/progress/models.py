"""Learner progress: instructor skill ratings, the practice-test bank and practice attempts.

Hard rules enforced by PostgreSQL:
  * uq_skill_ratings_lesson_id            one rating per lesson.
  * ck_skill_ratings_<skill>_range        every skill score is 1..5 (or not rated).
  * ck_skill_ratings_at_least_one_skill   a rating rates something.
  * ck_skill_ratings_no_clutch_on_two_wheeler  gearless scooters have no clutch.
  * trigger trg_skill_ratings_lesson_guard (ck_skill_ratings_lesson_consistent)
        the lesson exists, is completed, is an on-road or simulator lesson, and its instructor and
        learner are the rating's instructor and learner. So even a raw INSERT cannot rate another
        instructor's lesson.
  * ck_practice_questions_correct_index_valid  the answer key points at an existing option.
  * uq_practice_attempts_one_in_progress  at most one running attempt per learner.
  * ck_practice_attempts_finished_matches_status / score_matches_status  timestamps and score agree
        with the attempt's status.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import BaseModel

SKILLS = ("clutch", "brake", "steering", "hill_start", "parking", "road_awareness")
SKILL_LABELS = {
    "clutch": "Clutch control", "brake": "Braking", "steering": "Steering", "hill_start": "Hill start",
    "parking": "Parking", "road_awareness": "Road awareness",
}
RATEABLE_LESSON_TYPES = ("on_road", "simulator")


def _range_checks() -> list[CheckConstraint]:
    return [CheckConstraint(f"{s} IS NULL OR {s} BETWEEN 1 AND 5", name=f"{s}_range") for s in SKILLS]


class SkillRating(BaseModel):
    __tablename__ = "skill_ratings"

    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("lessons.id"), unique=True)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instructors.id"), index=True)
    vehicle_type: Mapped[str] = mapped_column(String(20))
    lesson_starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))   # ordering key for "latest"
    clutch: Mapped[int | None] = mapped_column(SmallInteger)
    brake: Mapped[int | None] = mapped_column(SmallInteger)
    steering: Mapped[int | None] = mapped_column(SmallInteger)
    hill_start: Mapped[int | None] = mapped_column(SmallInteger)
    parking: Mapped[int | None] = mapped_column(SmallInteger)
    road_awareness: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        *_range_checks(),
        CheckConstraint(" OR ".join(f"{s} IS NOT NULL" for s in SKILLS), name="at_least_one_skill"),
        CheckConstraint("vehicle_type <> 'two_wheeler' OR clutch IS NULL", name="no_clutch_on_two_wheeler"),
        CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="vehicle_type_valid"),
    )

    def scores(self) -> dict[str, int | None]:
        return {s: getattr(self, s) for s in SKILLS}


class PracticeQuestion(BaseModel):
    __tablename__ = "practice_questions"

    code: Mapped[str] = mapped_column(String(20))
    category: Mapped[str] = mapped_column(String(20))
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(ARRAY(Text))
    correct_index: Mapped[int] = mapped_column(SmallInteger)
    explanation: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (
        UniqueConstraint("branch_id", "code", name="uq_practice_questions_branch_id_code"),
        CheckConstraint("category IN ('road_signs','rules')", name="category_valid"),
        CheckConstraint("cardinality(options) BETWEEN 2 AND 6", name="options_count"),
        CheckConstraint("correct_index >= 0 AND correct_index < cardinality(options)", name="correct_index_valid"),
    )


class PracticeAttempt(BaseModel):
    __tablename__ = "practice_attempts"

    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("learners.id"), index=True)
    # The randomised order is drawn once at start and stored, so the attempt is reproducible.
    question_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="in_progress", server_default="in_progress")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answers: Mapped[list | None] = mapped_column(JSONB)       # chosen option index (or null) per question
    correct_count: Mapped[int | None] = mapped_column(SmallInteger)
    score_percent: Mapped[int | None] = mapped_column(SmallInteger)

    __table_args__ = (
        CheckConstraint("status IN ('in_progress','submitted','expired')", name="status_valid"),
        CheckConstraint("deadline_at > started_at", name="deadline_after_start"),
        CheckConstraint("cardinality(question_ids) > 0", name="has_questions"),
        CheckConstraint("(status = 'in_progress') = (finished_at IS NULL)", name="finished_matches_status"),
        CheckConstraint("(status = 'in_progress') = (score_percent IS NULL) "
                        "AND (score_percent IS NULL) = (correct_count IS NULL)", name="score_matches_status"),
        CheckConstraint("score_percent IS NULL OR score_percent BETWEEN 0 AND 100", name="score_range"),
        CheckConstraint("correct_count IS NULL OR correct_count BETWEEN 0 AND cardinality(question_ids)",
                        name="correct_count_range"),
        Index("uq_practice_attempts_one_in_progress", "learner_id", unique=True,
              postgresql_where=text("status = 'in_progress' AND deleted_at IS NULL")),
    )
