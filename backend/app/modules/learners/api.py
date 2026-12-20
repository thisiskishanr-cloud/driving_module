"""HTTP layer: parse -> call service -> serialize. No business rules here."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, Page
from app.modules.learners import service
from app.modules.learners.schemas import CourseReviewIn, LearnerCreate, LearnerOut, LearnerUpdate, NotificationOut

router = APIRouter(prefix="/learners", tags=["learners"], responses=ERROR_RESPONSES)


@router.get("", response_model=Page[LearnerOut])
def list_learners(q: str | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                  ctx: Context = Depends(get_ctx)):
    rows, total = service.list_learners(ctx, q=q, limit=limit, offset=offset)
    return Page(items=[LearnerOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=LearnerOut, status_code=status.HTTP_201_CREATED)
def create_learner(body: LearnerCreate, ctx: Context = Depends(get_ctx)):
    return service.create_learner(ctx, body)


@router.get("/me", response_model=LearnerOut)
def my_profile(ctx: Context = Depends(get_ctx)):
    ctx.require("learners.read_self")
    return service.require_own_learner(ctx)


@router.get("/me/notifications", response_model=list[NotificationOut])
def my_notifications(ctx: Context = Depends(get_ctx)):
    return service.my_notifications(ctx)


@router.get("/{learner_id}", response_model=LearnerOut)
def get_learner(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.get_learner(ctx, learner_id)


@router.get("/{learner_id}/notifications", response_model=list[NotificationOut])
def learner_notifications(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.learner_notifications(ctx, learner_id)


@router.patch("/{learner_id}", response_model=LearnerOut)
def update_learner(learner_id: uuid.UUID, body: LearnerUpdate, ctx: Context = Depends(get_ctx)):
    return service.update_learner(ctx, learner_id, body)


@router.post("/{learner_id}/review", response_model=LearnerOut)
def submit_course_review(learner_id: uuid.UUID, body: CourseReviewIn, ctx: Context = Depends(get_ctx)):
    return service.submit_course_review(ctx, learner_id, body)


@router.delete("/{learner_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_learner(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    service.delete_learner(ctx, learner_id)
