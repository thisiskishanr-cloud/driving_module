"""Tests for idempotent demo seeding."""
from __future__ import annotations

from sqlalchemy import func, select

from app import seed
from app.core.db import SessionLocal
from app.modules.courses.models import Course, Enrollment
from app.modules.enquiries.models import Enquiry
from app.modules.learners.models import Learner
from app.modules.lessons.models import Lesson
from app.modules.licence.models import LicenceCase


def test_seed_is_idempotent_when_run_twice():
    seed.run()
    with SessionLocal() as db:
        counts_first = (
            db.scalar(select(func.count()).select_from(Course)),
            db.scalar(select(func.count()).select_from(Learner)),
            db.scalar(select(func.count()).select_from(Enrollment)),
            db.scalar(select(func.count()).select_from(Lesson)),
            db.scalar(select(func.count()).select_from(LicenceCase)),
            db.scalar(select(func.count()).select_from(Enquiry)),
        )

    # Second run on an already-seeded DB must succeed without crashing or duplicating rows.
    seed.run()
    with SessionLocal() as db:
        counts_second = (
            db.scalar(select(func.count()).select_from(Course)),
            db.scalar(select(func.count()).select_from(Learner)),
            db.scalar(select(func.count()).select_from(Enrollment)),
            db.scalar(select(func.count()).select_from(Lesson)),
            db.scalar(select(func.count()).select_from(LicenceCase)),
            db.scalar(select(func.count()).select_from(Enquiry)),
        )

    assert counts_second == counts_first
    assert all(c > 0 for c in counts_second)
