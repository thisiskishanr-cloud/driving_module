from __future__ import annotations

import uuid
from typing import Any

from pydantic import Field, model_validator

from app.core.schemas import OutSchema, Schema, UTCDateTime, ist_iso
from app.modules.progress.models import SKILLS

Score = int | None


class SkillRatingIn(Schema):
    lesson_id: uuid.UUID
    clutch: Score = Field(None, ge=1, le=5)
    brake: Score = Field(None, ge=1, le=5)
    steering: Score = Field(None, ge=1, le=5)
    hill_start: Score = Field(None, ge=1, le=5)
    parking: Score = Field(None, ge=1, le=5)
    road_awareness: Score = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def _one(self):
        if all(getattr(self, s) is None for s in SKILLS):
            raise ValueError("rate at least one skill")
        return self


class SkillRatingOut(OutSchema):
    id: uuid.UUID
    lesson_id: uuid.UUID
    learner_id: uuid.UUID
    instructor_id: uuid.UUID
    instructor_name: str
    vehicle_type: str
    lesson_starts_at: UTCDateTime
    lesson_starts_at_local: str
    clutch: Score
    brake: Score
    steering: Score
    hill_start: Score
    parking: Score
    road_awareness: Score
    comment: str | None
    created_at: UTCDateTime

    @classmethod
    def build(cls, r, instructor_name: str) -> SkillRatingOut:
        return cls(id=r.id, lesson_id=r.lesson_id, learner_id=r.learner_id, instructor_id=r.instructor_id,
                   instructor_name=instructor_name, vehicle_type=r.vehicle_type, lesson_starts_at=r.lesson_starts_at,
                   lesson_starts_at_local=ist_iso(r.lesson_starts_at), comment=r.comment, created_at=r.created_at,
                   **r.scores())


class RateableLessonOut(OutSchema):
    lesson_id: uuid.UUID
    learner_id: uuid.UUID
    learner_name: str
    lesson_type: str
    vehicle_type: str
    starts_at: UTCDateTime
    starts_at_local: str
    rated: bool


class QuestionOut(OutSchema):
    """What a learner sees during an attempt: no answer key."""
    id: uuid.UUID
    code: str
    category: str
    prompt: str
    options: list[str]


class QuestionKeyOut(QuestionOut):
    correct_index: int
    explanation: str


class AttemptQuestionOut(QuestionOut):
    chosen_index: int | None = None
    correct_index: int | None = None       # revealed only once the attempt is finished
    explanation: str | None = None
    is_correct: bool | None = None


class AttemptOut(OutSchema):
    id: uuid.UUID
    learner_id: uuid.UUID
    status: str
    started_at: UTCDateTime
    deadline_at: UTCDateTime
    finished_at: UTCDateTime | None
    server_now: UTCDateTime
    seconds_left: int
    total_questions: int
    correct_count: int | None
    score_percent: int | None
    questions: list[AttemptQuestionOut]


class AttemptSummaryOut(OutSchema):
    id: uuid.UUID
    status: str
    started_at: UTCDateTime
    finished_at: UTCDateTime | None
    total_questions: int
    correct_count: int | None
    score_percent: int | None


class SubmitAttemptIn(Schema):
    answers: list[int | None] = Field(description="Chosen option index per question, in the attempt's order")


class ProgressSummaryOut(OutSchema):
    learner_id: uuid.UUID
    learner_name: str
    vehicle_type: str
    ratings: list[SkillRatingOut]
    attempts: list[AttemptSummaryOut]
    readiness: dict[str, Any]
