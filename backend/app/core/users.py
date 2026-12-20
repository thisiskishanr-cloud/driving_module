"""User accounts and authentication service."""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import func, select

from app.core.config import settings
from app.core.context import Context
from app.core.errors import AuthError, Conflict, DomainError, PermissionDenied
from app.core.models import User
from app.core.principal import Role
from app.core.security import create_token, hash_password, verify_password

log = logging.getLogger("firstgear.auth")

# Which roles each role may create accounts for.
_CAN_CREATE = {
    Role.owner: {Role.owner, Role.office, Role.instructor, Role.learner},
    Role.office: {Role.instructor, Role.learner},
    Role.system: {Role.owner, Role.office, Role.instructor, Role.learner},
}


def create_user(ctx: Context, *, email: str, full_name: str, password: str, role: Role,
                branch_id: uuid.UUID | None = None) -> User:
    ctx.require("core.users.manage")
    if role not in _CAN_CREATE.get(ctx.role, set()):
        raise PermissionDenied("PERMISSION_DENIED", f"'{ctx.role.value}' cannot create '{role.value}' accounts.")
    email = email.strip().lower()
    if len(password) < 8:
        raise DomainError("PASSWORD_TOO_SHORT", "Password must be at least 8 characters.", status_code=422)
    exists = ctx.db.scalar(select(func.count()).select_from(User).where(User.email == email)
                           .execution_options(include_deleted=True, all_branches=True))
    if exists:
        raise Conflict("EMAIL_TAKEN", f"An account with email {email} already exists.")
    user = User(email=email, full_name=full_name, password_hash=hash_password(password), role=role.value,
                branch_id=branch_id or ctx.principal.branch_id, is_active=True)
    ctx.db.add(user)
    ctx.db.flush()
    return user


def _rate_key(email: str) -> str:
    return f"firstgear:login:{email}"


def _check_rate_limit(email: str) -> None:
    from app.core.events import _redis
    try:
        r = _redis()
        attempts = r.incr(_rate_key(email))
        if attempts == 1:
            r.expire(_rate_key(email), settings.login_window_seconds)
    except Exception:
        log.debug("login rate limit skipped (redis unavailable)")
        return
    if attempts > settings.login_max_attempts:
        raise DomainError("AUTH_RATE_LIMITED", "Too many login attempts; try again in a few minutes.",
                          status_code=429)


def _clear_rate_limit(email: str) -> None:
    from app.core.events import _redis
    try:
        _redis().delete(_rate_key(email))
    except Exception:
        pass


def login(db, *, email: str, password: str, now) -> tuple[str, User, Role]:
    email = email.strip().lower()
    _check_rate_limit(email)
    is_parent = email.startswith("parent.")
    lookup_email = email[len("parent."):] if is_parent else email
    q = select(User).where(User.email == lookup_email)
    if is_parent:
        q = q.where(User.role == Role.learner.value)
    user = db.scalar(q)
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise AuthError("AUTH_INVALID_CREDENTIALS", "Email or password is incorrect.")
    _clear_rate_limit(email)
    effective_role = Role.parent if is_parent else Role(user.role)
    return create_token(user_id=user.id, role=effective_role, branch_id=user.branch_id, now=now), user, effective_role
