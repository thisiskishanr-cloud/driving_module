"""Public events of the enquiries module."""
from __future__ import annotations

import uuid
from typing import ClassVar

from app.core.events import DomainEvent


class EnquiryCreated(DomainEvent):
    event_type: ClassVar[str] = "enquiries.EnquiryCreated"
    aggregate_type: ClassVar[str] = "enquiry"

    name: str
    phone: str
    source: str
    course_id: uuid.UUID
    consent_to_message: bool


class EnquiryConverted(DomainEvent):
    event_type: ClassVar[str] = "enquiries.EnquiryConverted"
    aggregate_type: ClassVar[str] = "enquiry"

    learner_id: uuid.UUID
    enrollment_id: uuid.UUID
    course_id: uuid.UUID
