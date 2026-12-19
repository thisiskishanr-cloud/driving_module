"""Progress: instructor skill ratings, timed practice tests, and the readiness score.

Who sees what (record rules in `_visible_*`):
  * owner / office     everything in their branch
  * learner            their own ratings, attempts and readiness (the learner/parent portal)
  * instructor         only ratings they entered themselves, and their own completed lessons to rate.
                       Instructors do not see practice attempts or readiness.
Ratings: only the instructor who taught a completed lesson may rate it, once. Lessons are read
through the lessons service, whose record rule already hides other instructors' lessons (404).
"""
from __future__ import annotations

import random
import uuid
from datetime import timedelta
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.errors import Conflict, NotFound, PermissionDenied, RuleViolation, translate_integrity_error
from app.core.principal import Role
from app.core.timeutil import ist_date
from app.modules.courses import service as courses
from app.modules.learners import service as learners
from app.modules.learners.models import Learner
from app.modules.lessons import service as lessons
from app.modules.progress import rules
from app.modules.progress.models import (
    RATEABLE_LESSON_TYPES,
    SKILLS,
    LearnerReport,
    PracticeAttempt,
    PracticeQuestion,
    SkillRating,
)
from app.modules.progress.question_bank import QUESTIONS
from app.modules.progress.schemas import LearnerReportCreate, LearnerReportUpdate, SkillRatingIn

QUESTIONS_PER_ATTEMPT = 15
TIME_LIMIT = timedelta(minutes=10)
SUBMIT_GRACE = timedelta(seconds=15)      # network latency allowance after the deadline
_rng = random.SystemRandom()


# =========================================================================================
# Record rules
# =========================================================================================
def _require_instructor(ctx: Context):
    me = lessons.instructor_for_user(ctx)
    if me is None:
        raise NotFound("INSTRUCTOR_PROFILE_MISSING", "No instructor profile is linked to this account.")
    return me


def _visible_ratings(ctx: Context):
    q = select(SkillRating)
    if ctx.can("progress.read_all"):
        return q
    if ctx.role == Role.learner:
        ctx.require("progress.read_own")
        return q.where(SkillRating.learner_id == learners.require_own_learner(ctx).id)
    ctx.require("progress.read_rated")
    return q.where(SkillRating.instructor_id == _require_instructor(ctx).id)


def _visible_attempts(ctx: Context):
    q = select(PracticeAttempt)
    if ctx.can("progress.read_all"):
        return q
    ctx.require("progress.read_own")
    return q.where(PracticeAttempt.learner_id == learners.require_own_learner(ctx).id)


def _readable_learner(ctx: Context, learner_id: uuid.UUID) -> Learner:
    """Owner/office: any learner of the branch. Learner: only themselves (else 404)."""
    if ctx.can("progress.read_all"):
        return learners.get_learner(ctx, learner_id)
    ctx.require("progress.read_own")
    own = learners.require_own_learner(ctx)
    if own.id != learner_id:
        raise NotFound("NOT_FOUND", "Learner not found.")
    return own


# =========================================================================================
# Skill ratings
# =========================================================================================
def rate_lesson(ctx: Context, data: SkillRatingIn) -> SkillRating:
    ctx.require("progress.rate")
    me = _require_instructor(ctx)
    lesson = lessons.get_lesson(ctx, data.lesson_id)       # record rule: other instructors' lessons -> 404
    if lesson.instructor_id != me.id:                      # defence in depth if read rules ever widen
        raise PermissionDenied("NOT_LESSON_INSTRUCTOR", "Only the instructor who taught this lesson may rate it.")
    if lesson.lesson_type not in RATEABLE_LESSON_TYPES:
        raise RuleViolation("SKILL_RATING_NOT_APPLICABLE",
                            f"{lesson.lesson_type.replace('_', ' ').title()} lessons are not skill-rated.",
                            details={"lesson_type": lesson.lesson_type})
    if lesson.status != "completed":
        raise RuleViolation("LESSON_NOT_COMPLETED", "Only completed lessons can be rated.",
                            details={"status": lesson.status})
    if lesson.vehicle_type == "two_wheeler" and data.clutch is not None:
        raise RuleViolation("SKILL_NOT_APPLICABLE", "Training two-wheelers are gearless: clutch is not rated.",
                            details={"skill": "clutch"})
    if ctx.db.scalar(select(SkillRating.id).where(SkillRating.lesson_id == lesson.id)):
        raise Conflict("LESSON_ALREADY_RATED", "This lesson already has a skill rating.")
    rating = SkillRating(
        branch_id=lesson.branch_id, lesson_id=lesson.id, learner_id=lesson.learner_id, instructor_id=me.id,
        vehicle_type=lesson.vehicle_type, lesson_starts_at=lesson.starts_at, comment=data.comment,
        **{s: getattr(data, s) for s in SKILLS})
    try:
        with ctx.db.begin_nested():
            ctx.db.add(rating)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return rating


def list_ratings(ctx: Context, *, learner_id: uuid.UUID | None = None) -> list[SkillRating]:
    q = _visible_ratings(ctx)
    if learner_id:
        q = q.where(SkillRating.learner_id == learner_id)
    return list(ctx.db.scalars(q.order_by(SkillRating.lesson_starts_at.desc(), SkillRating.id)).all())


def rateable_lessons(ctx: Context) -> list[tuple]:
    """The calling instructor's completed lessons, flagged rated / not yet rated."""
    ctx.require("progress.rate")
    _require_instructor(ctx)
    done = [ls for ls in lessons.list_lessons(ctx, status="completed") if ls.lesson_type in RATEABLE_LESSON_TYPES]
    rated = set(ctx.db.scalars(select(SkillRating.lesson_id).where(
        SkillRating.lesson_id.in_([ls.id for ls in done]))).all()) if done else set()
    return [(ls, ls.id in rated) for ls in sorted(done, key=lambda x: x.starts_at, reverse=True)]


def instructor_names(ctx: Context, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    # Resource reads are open to every staff/learner role; we only need display names.
    return {i.id: i.full_name for i in lessons.list_instructors(ctx, include_inactive=True) if i.id in ids}


# =========================================================================================
# Question bank
# =========================================================================================
def ensure_question_bank(ctx: Context) -> int:
    """Idempotent: inserts any bank question missing for the branch (keyed on code). Returns # added."""
    ctx.require("progress.questions.write")
    have = set(ctx.db.scalars(select(PracticeQuestion.code)).all())
    added = 0
    for code, category, prompt, options, correct, explanation in QUESTIONS:
        if code in have:
            continue
        ctx.db.add(PracticeQuestion(code=code, category=category, prompt=prompt, options=options,
                                    correct_index=correct, explanation=explanation))
        added += 1
    ctx.db.flush()
    return added


def list_questions(ctx: Context) -> list[PracticeQuestion]:
    ctx.require("progress.questions.read")
    return list(ctx.db.scalars(select(PracticeQuestion).order_by(PracticeQuestion.code)).all())


# =========================================================================================
# Practice attempts
# =========================================================================================
def _finish(ctx: Context, attempt: PracticeAttempt, answers: list[int | None], *, expired: bool) -> None:
    questions = _questions_for(ctx, attempt)
    correct = 0 if expired else sum(1 for q, a in zip(questions, answers, strict=True) if a == q.correct_index)
    total = len(attempt.question_ids)
    attempt.answers = answers
    attempt.correct_count = correct
    attempt.score_percent = int((Fraction(100 * correct, total) * 2 + 1) // 2)    # round half up
    attempt.status = "expired" if expired else "submitted"
    attempt.finished_at = ctx.now


def _questions_for(ctx: Context, attempt: PracticeAttempt) -> list[PracticeQuestion]:
    by_id = {q.id: q for q in ctx.db.scalars(select(PracticeQuestion).where(
        PracticeQuestion.id.in_(attempt.question_ids)).execution_options(include_deleted=True)).all()}
    return [by_id[qid] for qid in attempt.question_ids]


def start_attempt(ctx: Context) -> PracticeAttempt:
    """Start a timed attempt: QUESTIONS_PER_ATTEMPT questions in a fresh random order. A running,
    still-timed attempt is resumed rather than duplicated; an abandoned one is closed as expired."""
    ctx.require("progress.practice")
    me = learners.require_own_learner(ctx)
    ctx.db.execute(select(Learner.id).where(Learner.id == me.id).with_for_update())     # serialise starts
    running = ctx.db.scalar(select(PracticeAttempt).where(
        PracticeAttempt.learner_id == me.id, PracticeAttempt.status == "in_progress")
        .with_for_update().execution_options(populate_existing=True))
    if running is not None:
        if ctx.now <= running.deadline_at:
            return running
        _finish(ctx, running, [None] * len(running.question_ids), expired=True)
        ctx.db.flush()
    pool = list(ctx.db.scalars(select(PracticeQuestion.id).where(PracticeQuestion.is_active.is_(True))).all())
    if not pool:
        raise RuleViolation("QUESTION_BANK_EMPTY", "The practice question bank has not been loaded.")
    picked = _rng.sample(pool, k=min(QUESTIONS_PER_ATTEMPT, len(pool)))    # random subset, random order
    attempt = PracticeAttempt(learner_id=me.id, question_ids=picked, started_at=ctx.now,
                              deadline_at=ctx.now + TIME_LIMIT, status="in_progress")
    try:
        with ctx.db.begin_nested():
            ctx.db.add(attempt)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return attempt


def get_attempt(ctx: Context, attempt_id: uuid.UUID, *, for_update: bool = False) -> PracticeAttempt:
    q = _visible_attempts(ctx).where(PracticeAttempt.id == attempt_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    attempt = ctx.db.scalar(q)
    if attempt is None:
        raise NotFound("NOT_FOUND", "Practice attempt not found.")
    return attempt


def attempt_questions(ctx: Context, attempt: PracticeAttempt) -> list[PracticeQuestion]:
    get_attempt(ctx, attempt.id)          # same visibility as the attempt itself
    return _questions_for(ctx, attempt)


def submit_attempt(ctx: Context, attempt_id: uuid.UUID, answers: list[int | None]) -> PracticeAttempt:
    ctx.require("progress.practice")
    attempt = get_attempt(ctx, attempt_id, for_update=True)
    if attempt.status != "in_progress":
        raise Conflict("ATTEMPT_ALREADY_FINISHED", f"This attempt is already {attempt.status}.",
                       details={"status": attempt.status})
    questions = _questions_for(ctx, attempt)
    if len(answers) != len(questions):
        raise RuleViolation("ANSWER_COUNT_MISMATCH", "Send one answer (or null) per question, in order.",
                            details={"expected": len(questions), "received": len(answers)})
    for i, (q, a) in enumerate(zip(questions, answers, strict=True)):
        if a is not None and not 0 <= a < len(q.options):
            raise RuleViolation("INVALID_ANSWER", "An answer points at an option that does not exist.",
                                details={"question_index": i, "answer": a, "options": len(q.options)})
    late = ctx.now > attempt.deadline_at + SUBMIT_GRACE           # server clock decides, never the client
    _finish(ctx, attempt, answers, expired=late)
    ctx.db.flush()
    return attempt


def list_attempts(ctx: Context, learner_id: uuid.UUID) -> list[PracticeAttempt]:
    _readable_learner(ctx, learner_id)
    return list(ctx.db.scalars(_visible_attempts(ctx).where(PracticeAttempt.learner_id == learner_id)
                               .order_by(PracticeAttempt.started_at.desc())).all())


# =========================================================================================
# Readiness
# =========================================================================================
def learner_vehicle_type(ctx: Context, learner_id: uuid.UUID) -> str:
    """The vehicle class the learner is training for: their most recent active enrollment's course."""
    active = [e for e in courses.list_enrollments(ctx, learner_id=learner_id, status="active")
              if not e.course.code.startswith("TRIAL_")]
    return active[0].course.vehicle_type if active else "car"


_REPORT_LEVEL_SCORE = {
    "needs_improvement": 2,
    "average": 3,
    "good": 4,
    "excellent": 5,
}
_AWARENESS_REPORT_KEYS = (
    "road_positioning",
    "turning_and_junctions",
    "reversing",
    "mirror_usage",
    "traffic_awareness",
    "road_safety",
)


def _report_to_rating_input(report: LearnerReport, vehicle_type: str) -> rules.RatingInput | None:
    sa = report.skill_assessments or {}
    mapped: dict[str, int | None] = {
        "clutch": None if vehicle_type == "two_wheeler" else _REPORT_LEVEL_SCORE.get(sa.get("gear_and_clutch_control", "")),
        "brake": _REPORT_LEVEL_SCORE.get(sa.get("starting_and_stopping", "")),
        "steering": _REPORT_LEVEL_SCORE.get(sa.get("steering_control", "")),
        "hill_start": _REPORT_LEVEL_SCORE.get(sa.get("hill_starts", "")),
        "parking": _REPORT_LEVEL_SCORE.get(sa.get("parking", "")),
    }
    awareness_vals = [_REPORT_LEVEL_SCORE[sa[k]] for k in _AWARENESS_REPORT_KEYS if sa.get(k) in _REPORT_LEVEL_SCORE]
    if awareness_vals:
        mapped["road_awareness"] = int((Fraction(sum(awareness_vals), len(awareness_vals)) * 2 + 1) // 2)
    else:
        mapped["road_awareness"] = None

    if report.overall_rating is not None:
        for k in rules.applicable_skills(vehicle_type):
            if mapped[k] is None:
                mapped[k] = report.overall_rating

    if all(v is None for v in mapped.values()):
        return None
    return rules.RatingInput(
        lesson_id=report.lesson_id or report.id,
        lesson_starts_at=report.submitted_at or report.created_at,
        scores=mapped,
    )


def readiness_inputs(ctx: Context, learner_id: uuid.UUID, vehicle_type: str
                     ) -> tuple[list[rules.RatingInput], list[rules.AttemptInput]]:
    ratings = ctx.db.scalars(select(SkillRating).where(
        SkillRating.learner_id == learner_id, SkillRating.vehicle_type == vehicle_type)).all()
    rated_lesson_ids = {r.lesson_id for r in ratings}
    rating_inputs = [rules.RatingInput(r.lesson_id, r.lesson_starts_at, r.scores()) for r in ratings]

    reports = ctx.db.scalars(select(LearnerReport).where(
        LearnerReport.learner_id == learner_id, LearnerReport.report_status == "submitted")).all()
    for rep in reports:
        if rep.lesson_id is not None and rep.lesson_id in rated_lesson_ids:
            continue
        converted = _report_to_rating_input(rep, vehicle_type)
        if converted is not None:
            rating_inputs.append(converted)

    attempts = ctx.db.scalars(select(PracticeAttempt).where(
        PracticeAttempt.learner_id == learner_id, PracticeAttempt.status.in_(("submitted", "expired")))).all()
    return (rating_inputs,
            [rules.AttemptInput(a.id, a.finished_at, a.score_percent) for a in attempts])


def readiness(ctx: Context, learner_id: uuid.UUID, vehicle_type: str | None = None) -> dict:
    learner = _readable_learner(ctx, learner_id)
    vt = vehicle_type or learner_vehicle_type(ctx, learner.id)
    r_in, a_in = readiness_inputs(ctx, learner.id, vt)
    return rules.compute_readiness(vt, r_in, a_in)


def instructor_learner_readiness(ctx: Context, learner_id: uuid.UUID) -> dict:
    ctx.require("progress.read_rated")
    _require_instructor(ctx)
    learner = learners.get_learner(ctx, learner_id)
    vt = learner_vehicle_type(ctx, learner.id)
    r_in, a_in = readiness_inputs(ctx, learner.id, vt)
    return rules.compute_readiness(vt, r_in, a_in)


def summary(ctx: Context, learner_id: uuid.UUID) -> tuple[Learner, str, list[SkillRating],
                                                          list[PracticeAttempt], dict]:
    learner = _readable_learner(ctx, learner_id)
    vt = learner_vehicle_type(ctx, learner.id)
    ratings = list_ratings(ctx, learner_id=learner.id)
    attempts = list_attempts(ctx, learner.id)
    return learner, vt, ratings, attempts, readiness(ctx, learner.id, vt)


def my_learner_id(ctx: Context) -> uuid.UUID:
    ctx.require("progress.read_own")
    return learners.require_own_learner(ctx).id


# =========================================================================================
# Learner reports (instructor-authored progress reports)
# =========================================================================================
def _visible_reports(ctx: Context):
    q = select(LearnerReport)
    if ctx.can("progress.read_all"):
        return q
    if ctx.role == Role.learner:
        ctx.require("progress.read_own")
        return q.where(
            LearnerReport.learner_id == learners.require_own_learner(ctx).id,
            LearnerReport.report_status == "submitted",
        )
    ctx.require("progress.read_rated")
    return q.where(LearnerReport.instructor_id == _require_instructor(ctx).id)


def list_reports(
    ctx: Context,
    *,
    learner_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[LearnerReport]:
    q = _visible_reports(ctx)
    if learner_id is not None:
        q = q.where(LearnerReport.learner_id == learner_id)
    if status is not None:
        q = q.where(LearnerReport.report_status == status)
    return list(ctx.db.scalars(q.order_by(LearnerReport.created_at.desc(), LearnerReport.id)).all())


def get_report(ctx: Context, report_id: uuid.UUID, *, for_update: bool = False) -> LearnerReport:
    q = _visible_reports(ctx).where(LearnerReport.id == report_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    report = ctx.db.scalar(q)
    if report is None:
        raise NotFound("NOT_FOUND", "Learner report not found.")
    return report


def _resolve_lesson_details(
    ctx: Context,
    *,
    instructor_id: uuid.UUID,
    learner_id: uuid.UUID,
    lesson_id: uuid.UUID | None,
    lesson_date,
    lesson_type: str | None,
):
    if lesson_id is None:
        return lesson_date, lesson_type
    lesson = lessons.get_lesson(ctx, lesson_id)
    if lesson.instructor_id != instructor_id:
        raise PermissionDenied("NOT_LESSON_INSTRUCTOR", "Only the instructor who taught this lesson may attach it.")
    if lesson.learner_id != learner_id:
        raise RuleViolation("LESSON_LEARNER_MISMATCH", "Selected lesson does not belong to this learner.")
    return lesson_date or ist_date(lesson.starts_at), lesson_type or lesson.lesson_type


def _validate_submit(report: LearnerReport) -> None:
    if report.overall_rating is None:
        raise RuleViolation("OVERALL_RATING_REQUIRED", "Overall rating (1-5) is required to submit a report.")
    if not report.skill_assessments:
        raise RuleViolation("SKILL_ASSESSMENT_REQUIRED", "Rate at least one driving skill before submitting.")


def create_report(ctx: Context, data: LearnerReportCreate) -> LearnerReport:
    ctx.require("progress.rate")
    me = _require_instructor(ctx)
    learner = learners.get_learner(ctx, data.learner_id)
    l_date, l_type = _resolve_lesson_details(
        ctx,
        instructor_id=me.id,
        learner_id=learner.id,
        lesson_id=data.lesson_id,
        lesson_date=data.lesson_date,
        lesson_type=data.lesson_type,
    )
    is_submit = data.report_status == "submitted"
    report = LearnerReport(
        branch_id=learner.branch_id,
        learner_id=learner.id,
        instructor_id=me.id,
        lesson_id=data.lesson_id,
        lesson_date=l_date,
        lesson_type=l_type,
        skill_assessments=dict(data.skill_assessments),
        strengths=data.strengths,
        improvement_areas=data.improvement_areas,
        observed_difficulties=data.observed_difficulties,
        additional_practice_skills=data.additional_practice_skills,
        next_lesson_recommendations=data.next_lesson_recommendations,
        overall_rating=data.overall_rating,
        learning_progress=data.learning_progress,
        instructor_remarks=data.instructor_remarks,
        report_status=data.report_status,
        submitted_at=ctx.now if is_submit else None,
    )
    if is_submit:
        _validate_submit(report)
    try:
        with ctx.db.begin_nested():
            ctx.db.add(report)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return report


def update_report(ctx: Context, report_id: uuid.UUID, data: LearnerReportUpdate) -> LearnerReport:
    ctx.require("progress.rate")
    me = _require_instructor(ctx)
    report = get_report(ctx, report_id, for_update=True)
    if report.instructor_id != me.id:
        raise PermissionDenied("NOT_REPORT_AUTHOR", "Only the author instructor may edit this report.")
    if report.report_status != "draft":
        raise RuleViolation("REPORT_ALREADY_SUBMITTED", "Submitted reports cannot be modified.")

    updates = data.model_dump(exclude_unset=True)
    if "lesson_id" in updates:
        l_date, l_type = _resolve_lesson_details(
            ctx,
            instructor_id=me.id,
            learner_id=report.learner_id,
            lesson_id=updates["lesson_id"],
            lesson_date=updates.get("lesson_date", report.lesson_date),
            lesson_type=updates.get("lesson_type", report.lesson_type),
        )
        report.lesson_id = updates.pop("lesson_id")
        report.lesson_date = l_date
        report.lesson_type = l_type
        updates.pop("lesson_date", None)
        updates.pop("lesson_type", None)

    for k, v in updates.items():
        setattr(report, k, dict(v) if k == "skill_assessments" and v is not None else v)

    try:
        with ctx.db.begin_nested():
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return report


def submit_report(ctx: Context, report_id: uuid.UUID) -> LearnerReport:
    ctx.require("progress.rate")
    me = _require_instructor(ctx)
    report = get_report(ctx, report_id, for_update=True)
    if report.instructor_id != me.id:
        raise PermissionDenied("NOT_REPORT_AUTHOR", "Only the author instructor may submit this report.")
    if report.report_status == "submitted":
        raise RuleViolation("REPORT_ALREADY_SUBMITTED", "This report is already submitted.")
    _validate_submit(report)
    report.report_status = "submitted"
    report.submitted_at = ctx.now
    try:
        with ctx.db.begin_nested():
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None
    return report


def learner_names(ctx: Context, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = ctx.db.scalars(select(Learner).where(Learner.id.in_(ids))).all()
    return {lr.id: lr.full_name for lr in rows}
