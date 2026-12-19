"""Learner business logic. Permission checks and record rules live here, not in the API."""
from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select

from app.core import users
from app.core.context import Context
from app.core.errors import NotFound
from app.core.principal import Role
from app.modules.learners.models import Learner, LearnerNotification
from app.modules.learners.schemas import LearnerCreate, LearnerUpdate


def learner_for_user(ctx: Context) -> Learner | None:
    if ctx.principal.user_id is None:
        return None
    return ctx.db.scalar(select(Learner).where(Learner.user_id == ctx.principal.user_id))


def require_own_learner(ctx: Context) -> Learner:
    learner = learner_for_user(ctx)
    if learner is None:
        raise NotFound("LEARNER_PROFILE_MISSING", "No learner profile is linked to this account.")
    return learner


def _visible(ctx: Context):
    """Record rule: learners see only themselves; staff and instructors see their branch."""
    q = select(Learner)
    if ctx.role == Role.learner:
        ctx.require("learners.read_self")
        q = q.where(Learner.user_id == ctx.principal.user_id)
    else:
        ctx.require("learners.read")
    return q


def get_learner(ctx: Context, learner_id: uuid.UUID, *, for_update: bool = False) -> Learner:
    q = _visible(ctx).where(Learner.id == learner_id)
    if for_update:
        q = q.with_for_update()
    learner = ctx.db.scalar(q)
    if learner is None:
        raise NotFound("NOT_FOUND", "Learner not found.")
    return learner


def list_learners(ctx: Context, *, q: str | None = None, limit: int = 50, offset: int = 0):
    stmt = _visible(ctx)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Learner.full_name.ilike(like), Learner.phone.ilike(like), Learner.email.ilike(like)))
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = ctx.db.scalars(stmt.order_by(Learner.full_name).limit(limit).offset(offset)).all()
    return rows, total


def create_learner(ctx: Context, data: LearnerCreate) -> Learner:
    ctx.require("learners.write")
    user_id = None
    if data.login is not None:
        user = users.create_user(ctx, email=data.login.email, full_name=data.full_name,
                                 password=data.login.password, role=Role.learner)
        user_id = user.id
    learner = Learner(user_id=user_id, **data.model_dump(exclude={"login"}))
    if learner.email is None and data.login is not None:
        learner.email = data.login.email
    ctx.db.add(learner)
    ctx.db.flush()
    return learner


def update_learner(ctx: Context, learner_id: uuid.UUID, data: LearnerUpdate) -> Learner:
    ctx.require("learners.write")
    learner = get_learner(ctx, learner_id, for_update=True)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(learner, k, v)
    ctx.db.flush()
    return learner


def delete_learner(ctx: Context, learner_id: uuid.UUID) -> None:
    ctx.require("learners.write")
    learner = get_learner(ctx, learner_id, for_update=True)
    learner.deleted_at = ctx.now
    ctx.db.flush()


def my_notifications(ctx: Context, limit: int = 50):
    ctx.require("learners.notifications.read")
    learner = require_own_learner(ctx)
    return ctx.db.scalars(select(LearnerNotification).where(LearnerNotification.learner_id == learner.id)
                          .order_by(LearnerNotification.created_at.desc()).limit(limit)).all()


def learner_notifications(ctx: Context, learner_id: uuid.UUID, limit: int = 50):
    ctx.require("learners.notifications.read")
    learner = get_learner(ctx, learner_id)
    return ctx.db.scalars(select(LearnerNotification).where(LearnerNotification.learner_id == learner.id)
                          .order_by(LearnerNotification.created_at.desc()).limit(limit)).all()
