"""FastAPI dependencies: one DB transaction per request, the server clock, the principal
and the bound Context that services receive."""
from __future__ import annotations

import uuid
from collections.abc import Iterator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.context import Context
from app.core.db import SessionLocal
from app.core.errors import AuthError
from app.core.models import User
from app.core.principal import Principal, Role
from app.core.security import decode_token
from app.core.timeutil import Clock, SystemClock

_bearer = HTTPBearer(auto_error=False)
_system_clock = SystemClock()


def get_db() -> Iterator[Session]:
    """Unit of work: commit if the endpoint succeeded, roll back on any error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def get_clock() -> Clock:
    """The server clock. Overridden only in tests."""
    return _system_clock


def get_principal(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                  db: Session = Depends(get_db)) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise AuthError("AUTH_REQUIRED", "Missing bearer token.")
    claims = decode_token(creds.credentials)
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise AuthError("AUTH_TOKEN_INVALID", "User no longer active.")
    role = Role.parent if claims.get("role") == Role.parent.value and user.role == Role.learner.value else Role(user.role)
    email = f"parent.{user.email}" if role == Role.parent else user.email
    full_name = f"Parent of {user.full_name}" if role == Role.parent else user.full_name
    return Principal(user_id=user.id, role=role, branch_id=user.branch_id, email=email, full_name=full_name)


def get_ctx(principal: Principal = Depends(get_principal), db: Session = Depends(get_db),
            clock: Clock = Depends(get_clock)) -> Context:
    return Context(db, principal, clock)
