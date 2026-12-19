"""Shared Pydantic types for the API layer."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, PlainSerializer

from app.core.timeutil import to_ist, to_utc

# Input: aware datetimes are converted to UTC; naive ones are read as IST wall-clock time.
InDateTime = Annotated[datetime, AfterValidator(to_utc)]
# Output: always UTC ISO-8601 with 'Z'.
UTCDateTime = Annotated[datetime, PlainSerializer(
    lambda d: to_utc(d).isoformat().replace("+00:00", "Z"), return_type=str)]


def ist_iso(dt: datetime | None) -> str | None:
    return to_ist(dt).isoformat() if dt else None


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class OutSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}


class ErrorOut(BaseModel):
    error: ErrorBody


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


# Error responses advertised in OpenAPI for every module route.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "Not authenticated"},
    403: {"model": ErrorOut, "description": "Permission denied (code PERMISSION_DENIED)"},
    404: {"model": ErrorOut, "description": "Not found (code NOT_FOUND)"},
    409: {"model": ErrorOut, "description": "Conflict, e.g. SLOT_CONFLICT_INSTRUCTOR"},
    422: {"model": ErrorOut, "description": "Validation or business-rule violation"},
}


class IdOut(OutSchema):
    id: uuid.UUID
