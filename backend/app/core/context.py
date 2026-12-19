"""The request Context: everything a service needs, passed explicitly.

    ctx.db         SQLAlchemy session (one transaction per request / job)
    ctx.principal  who is acting
    ctx.now        server time (UTC) — the only source of "now" business code may use
    ctx.require()  permission check (raises PermissionDenied)
    ctx.emit()     publish a domain event via the transactional outbox
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import permissions
from app.core.errors import PermissionDenied
from app.core.principal import Principal, Role
from app.core.timeutil import Clock, SystemClock


class Context:
    def __init__(self, db: Session, principal: Principal, clock: Clock | None = None):
        self.db = db
        self.principal = principal
        self.clock = clock or SystemClock()
        db.info["actor"] = principal
        db.info["clock"] = self.clock
        db.info["default_branch_id"] = principal.branch_id
        db.info["branch_scope"] = None if principal.sees_all_branches else principal.branch_id

    @classmethod
    def system(cls, db: Session, branch_id: uuid.UUID | None = None, clock: Clock | None = None) -> Context:
        return cls(db, Principal.system(branch_id), clock)

    @property
    def now(self) -> datetime:
        return self.clock.now()

    @property
    def role(self) -> Role:
        return self.principal.role

    def can(self, permission: str) -> bool:
        return permissions.is_allowed(self.principal.role, permission)

    def require(self, permission: str) -> None:
        if not self.can(permission):
            raise PermissionDenied("PERMISSION_DENIED",
                                   f"Role '{self.principal.role.value}' may not perform '{permission}'.",
                                   details={"permission": permission})

    def emit(self, event) -> None:
        from app.core.events import enqueue
        enqueue(self, event)
