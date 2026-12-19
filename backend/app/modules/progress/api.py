from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, ist_iso
from app.modules.progress import service
from app.modules.progress.schemas import (
    AttemptOut,
    AttemptQuestionOut,
    AttemptSummaryOut,
    LearnerReportCreate,
    LearnerReportOut,
    LearnerReportUpdate,
    ProgressSummaryOut,
    QuestionKeyOut,
    RateableLessonOut,
    SkillRatingIn,
    SkillRatingOut,
    SubmitAttemptIn,
)

router = APIRouter(prefix="/progress", tags=["progress"], responses=ERROR_RESPONSES)


def _ratings_out(ctx: Context, rows) -> list[SkillRatingOut]:
    names = service.instructor_names(ctx, {r.instructor_id for r in rows}) if rows else {}
    return [SkillRatingOut.build(r, names.get(r.instructor_id, "")) for r in rows]


def _attempt_out(ctx: Context, a) -> AttemptOut:
    finished = a.status != "in_progress"
    qs = []
    for i, q in enumerate(service.attempt_questions(ctx, a)):
        chosen = a.answers[i] if finished and a.answers else None
        qs.append(AttemptQuestionOut(
            id=q.id, code=q.code, category=q.category, prompt=q.prompt, options=list(q.options),
            chosen_index=chosen,
            correct_index=q.correct_index if finished else None,
            explanation=q.explanation if finished else None,
            is_correct=(chosen == q.correct_index and a.status == "submitted") if finished else None))
    left = max(0, int((a.deadline_at - ctx.now).total_seconds())) if not finished else 0
    return AttemptOut(id=a.id, learner_id=a.learner_id, status=a.status, started_at=a.started_at,
                      deadline_at=a.deadline_at, finished_at=a.finished_at, server_now=ctx.now, seconds_left=left,
                      total_questions=len(a.question_ids), correct_count=a.correct_count,
                      score_percent=a.score_percent, questions=qs)


def _summary_row(a) -> AttemptSummaryOut:
    return AttemptSummaryOut(id=a.id, status=a.status, started_at=a.started_at, finished_at=a.finished_at,
                             total_questions=len(a.question_ids), correct_count=a.correct_count,
                             score_percent=a.score_percent)


# ---- skill ratings ---------------------------------------------------------------------
@router.post("/ratings", response_model=SkillRatingOut, status_code=status.HTTP_201_CREATED,
             summary="Rate a completed lesson (only its instructor)")
def rate_lesson(body: SkillRatingIn, ctx: Context = Depends(get_ctx)):
    return _ratings_out(ctx, [service.rate_lesson(ctx, body)])[0]


@router.get("/ratings", response_model=list[SkillRatingOut])
def list_ratings(learner_id: uuid.UUID | None = None, ctx: Context = Depends(get_ctx)):
    return _ratings_out(ctx, service.list_ratings(ctx, learner_id=learner_id))


@router.get("/rateable-lessons", response_model=list[RateableLessonOut],
            summary="The calling instructor's completed lessons and whether each is rated")
def rateable_lessons(ctx: Context = Depends(get_ctx)):
    return [RateableLessonOut(lesson_id=ls.id, learner_id=ls.learner_id, learner_name=ls.learner.full_name,
                              lesson_type=ls.lesson_type, vehicle_type=ls.vehicle_type, starts_at=ls.starts_at,
                              starts_at_local=ist_iso(ls.starts_at), rated=rated)
            for ls, rated in service.rateable_lessons(ctx)]


# ---- summary / readiness ---------------------------------------------------------------
@router.get("/me", response_model=ProgressSummaryOut, summary="The calling learner's progress")
def my_progress(ctx: Context = Depends(get_ctx)):
    return learner_progress(service.my_learner_id(ctx), ctx)


@router.get("/learners/{learner_id}", response_model=ProgressSummaryOut)
def learner_progress(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    learner, vt, ratings, attempts, ready = service.summary(ctx, learner_id)
    return ProgressSummaryOut(learner_id=learner.id, learner_name=learner.full_name, vehicle_type=vt,
                              ratings=_ratings_out(ctx, ratings), attempts=[_summary_row(a) for a in attempts],
                              readiness=ready)


@router.get("/learners/{learner_id}/readiness", summary="Readiness score with every input and gate")
def readiness(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)) -> dict:
    return service.readiness(ctx, learner_id)


@router.get("/instructor/learners/{learner_id}/readiness", summary="Readiness score for instructor's learner view")
def instructor_readiness(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)) -> dict:
    return service.instructor_learner_readiness(ctx, learner_id)


# ---- practice tests --------------------------------------------------------------------
@router.get("/practice/questions", response_model=list[QuestionKeyOut], summary="Question bank with answers")
def list_questions(ctx: Context = Depends(get_ctx)):
    return service.list_questions(ctx)


@router.post("/practice/attempts", response_model=AttemptOut, status_code=status.HTTP_201_CREATED,
             summary="Start (or resume) a timed practice test")
def start_attempt(ctx: Context = Depends(get_ctx)):
    return _attempt_out(ctx, service.start_attempt(ctx))


@router.get("/practice/attempts/{attempt_id}", response_model=AttemptOut)
def get_attempt(attempt_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _attempt_out(ctx, service.get_attempt(ctx, attempt_id))


@router.post("/practice/attempts/{attempt_id}/submit", response_model=AttemptOut)
def submit_attempt(attempt_id: uuid.UUID, body: SubmitAttemptIn, ctx: Context = Depends(get_ctx)):
    return _attempt_out(ctx, service.submit_attempt(ctx, attempt_id, body.answers))


# ---- learner reports -------------------------------------------------------------------
def _reports_out(ctx: Context, rows) -> list[LearnerReportOut]:
    if not rows:
        return []
    inames = service.instructor_names(ctx, {r.instructor_id for r in rows})
    lnames = service.learner_names(ctx, {r.learner_id for r in rows})
    return [
        LearnerReportOut(
            id=r.id,
            learner_id=r.learner_id,
            learner_name=lnames.get(r.learner_id, ""),
            instructor_id=r.instructor_id,
            instructor_name=inames.get(r.instructor_id, ""),
            lesson_id=r.lesson_id,
            lesson_date=r.lesson_date,
            lesson_type=r.lesson_type,
            skill_assessments=r.skill_assessments or {},
            strengths=r.strengths,
            improvement_areas=r.improvement_areas,
            observed_difficulties=r.observed_difficulties,
            additional_practice_skills=r.additional_practice_skills,
            next_lesson_recommendations=r.next_lesson_recommendations,
            overall_rating=r.overall_rating,
            learning_progress=r.learning_progress,
            instructor_remarks=r.instructor_remarks,
            report_status=r.report_status,
            submitted_at=r.submitted_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.get("/reports", response_model=list[LearnerReportOut])
def list_reports(
    learner_id: uuid.UUID | None = None,
    report_status: str | None = None,
    ctx: Context = Depends(get_ctx),
):
    return _reports_out(ctx, service.list_reports(ctx, learner_id=learner_id, status=report_status))


@router.get("/learners/{learner_id}/reports", response_model=list[LearnerReportOut])
def list_learner_reports(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _reports_out(ctx, service.list_reports(ctx, learner_id=learner_id))


@router.get("/reports/{report_id}", response_model=LearnerReportOut)
def get_report(report_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _reports_out(ctx, [service.get_report(ctx, report_id)])[0]


@router.post("/reports", response_model=LearnerReportOut, status_code=status.HTTP_201_CREATED)
def create_report(body: LearnerReportCreate, ctx: Context = Depends(get_ctx)):
    return _reports_out(ctx, [service.create_report(ctx, body)])[0]


@router.patch("/reports/{report_id}", response_model=LearnerReportOut)
def update_report(report_id: uuid.UUID, body: LearnerReportUpdate, ctx: Context = Depends(get_ctx)):
    return _reports_out(ctx, [service.update_report(ctx, report_id, body)])[0]


@router.post("/reports/{report_id}/submit", response_model=LearnerReportOut)
def submit_report(report_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _reports_out(ctx, [service.submit_report(ctx, report_id)])[0]
