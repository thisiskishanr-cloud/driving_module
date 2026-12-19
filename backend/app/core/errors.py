"""Domain errors with machine-readable codes, and DB-constraint -> error-code mapping.

Every rule is checked in the service layer first (good message, details). Where the
rule is also a DB constraint, the constraint is the final arbiter under concurrency;
modules register constraint names here so a constraint violation still surfaces as
the same error code (e.g. SLOT_CONFLICT_INSTRUCTOR), never as a 500.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import IntegrityError


class DomainError(Exception):
    status_code = 400
    default_code = "DOMAIN_ERROR"

    def __init__(self, code: str | None = None, message: str = "", *, status_code: int | None = None,
                 details: dict[str, Any] | None = None):
        self.code = code or self.default_code
        self.message = message or self.code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}
        super().__init__(f"{self.code}: {self.message}")

    def to_dict(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


class NotFound(DomainError):
    status_code = 404
    default_code = "NOT_FOUND"


class PermissionDenied(DomainError):
    status_code = 403
    default_code = "PERMISSION_DENIED"


class AuthError(DomainError):
    status_code = 401
    default_code = "AUTH_REQUIRED"


class Conflict(DomainError):
    status_code = 409
    default_code = "CONFLICT"


class RuleViolation(DomainError):
    """A business rule refused the operation (422: request understood, but not allowed)."""
    status_code = 422
    default_code = "RULE_VIOLATION"


@dataclass(frozen=True)
class ConstraintError:
    code: str
    message: str
    status_code: int = 409


_CONSTRAINT_ERRORS: dict[str, ConstraintError] = {}


def register_constraint(name: str, code: str, message: str, status_code: int = 409) -> None:
    _CONSTRAINT_ERRORS[name] = ConstraintError(code, message, status_code)


def translate_integrity_error(exc: IntegrityError) -> DomainError:
    diag = getattr(exc.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    mapped = _CONSTRAINT_ERRORS.get(name or "")
    if mapped:
        return DomainError(mapped.code, mapped.message, status_code=mapped.status_code,
                           details={"constraint": name})
    sqlstate = getattr(exc.orig, "sqlstate", None)
    return Conflict("INTEGRITY_ERROR", "The change violates a data integrity rule.",
                    details={"constraint": name, "sqlstate": sqlstate})
