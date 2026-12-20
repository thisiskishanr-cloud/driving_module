"""Enquiry pipeline, deduplication, trial booking, and learner conversion."""
from __future__ import annotations

import re
import secrets
import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core import users
from app.core.context import Context
from app.core.errors import Conflict, NotFound, RuleViolation, translate_integrity_error
from app.core.models import User
from app.core.principal import Role
from app.core.timeutil import ist_date
from app.modules.courses import service as courses
from app.modules.courses.models import Course, Enrollment
from app.modules.courses.schemas import CourseCreate, EnrollmentCreate
from app.modules.enquiries.events import EnquiryConverted, EnquiryCreated
from app.modules.enquiries.models import DOC_TYPES, OPEN_STATUSES, Enquiry, LearnerDocument
from app.modules.enquiries.schemas import (
    BookTrialIn,
    ConvertEnquiryIn,
    DocumentUpdateIn,
    EnquiryCreate,
    EnquiryMergeIn,
    EnquiryUpdate,
    TransitionStatusIn,
)
from app.modules.learners import service as learners
from app.modules.learners.models import Learner
from app.modules.learners.schemas import LearnerCreate, LearnerUpdate
from app.modules.lessons import service as lessons
from app.modules.lessons.models import Lesson
from app.modules.lessons.schemas import BookLessonIn

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"contacted", "lost"},
    "contacted": {"trial_booked", "enrolled", "lost"},
    "trial_booked": {"enrolled", "lost"},
    "enrolled": set(),
    "lost": set(),
}

def normalize_phone(raw: str) -> str:
    return re.sub(r"[\s-]+", "", raw.strip())


def _visible(ctx: Context):
    ctx.require("enquiries.read")
    return select(Enquiry)


def list_enquiries(
    ctx: Context,
    *,
    status: str | None = None,
    source: str | None = None,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    stmt = _visible(ctx)
    if status:
        stmt = stmt.where(Enquiry.status == status)
    if source:
        stmt = stmt.where(Enquiry.source == source)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Enquiry.name.ilike(like) | Enquiry.phone.ilike(like))
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = ctx.db.scalars(stmt.order_by(Enquiry.created_at.desc()).limit(limit).offset(offset)).all()
    return rows, total


def get_enquiry(ctx: Context, enquiry_id: uuid.UUID, *, for_update: bool = False) -> Enquiry:
    q = _visible(ctx).where(Enquiry.id == enquiry_id)
    if for_update:
        q = q.with_for_update(of=Enquiry).execution_options(populate_existing=True)
    enquiry = ctx.db.scalar(q)
    if enquiry is None:
        raise NotFound("NOT_FOUND", "Enquiry not found.")
    return enquiry


def create_enquiry(ctx: Context, data: EnquiryCreate) -> Enquiry:
    ctx.require("enquiries.write")
    course = courses.get_course(ctx, data.course_id)
    if not course.is_active:
        raise RuleViolation("COURSE_INACTIVE", "This course is not open for enquiries.")
    learners.validate_age_eligibility(data.date_of_birth, ist_date(ctx.now), vehicle_type=course.vehicle_type)

    phone = normalize_phone(data.phone)
    existing = ctx.db.scalar(
        select(Enquiry).where(Enquiry.phone == phone, Enquiry.status.in_(OPEN_STATUSES))
    )
    if existing is not None:
        raise Conflict(
            "DUPLICATE_OPEN_ENQUIRY",
            "An open enquiry already exists for this phone number. Merge into the existing enquiry instead.",
            details={
                "existing_enquiry_id": str(existing.id),
                "existing_status": existing.status,
                "existing_name": existing.name,
                "phone": phone,
            },
        )

    payload = data.model_dump()
    payload["phone"] = phone
    enquiry = Enquiry(status="new", **payload)
    try:
        with ctx.db.begin_nested():
            ctx.db.add(enquiry)
            ctx.db.flush()
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from None

    ctx.db.refresh(enquiry)
    ctx.emit(
        EnquiryCreated(
            aggregate_id=enquiry.id,
            name=enquiry.name,
            phone=enquiry.phone,
            source=enquiry.source,
            course_id=enquiry.course_id,
            consent_to_message=enquiry.consent_to_message,
        )
    )
    return enquiry


def update_enquiry(ctx: Context, enquiry_id: uuid.UUID, data: EnquiryUpdate) -> Enquiry:
    ctx.require("enquiries.write")
    enquiry = get_enquiry(ctx, enquiry_id, for_update=True)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(enquiry, k, v)
    ctx.db.flush()
    learners.validate_age_eligibility(
        enquiry.date_of_birth, ist_date(ctx.now), vehicle_type=enquiry.course.vehicle_type
    )
    return enquiry


def merge_enquiry(ctx: Context, enquiry_id: uuid.UUID, data: EnquiryMergeIn) -> Enquiry:
    ctx.require("enquiries.write")
    enquiry = get_enquiry(ctx, enquiry_id, for_update=True)
    if enquiry.status not in OPEN_STATUSES:
        raise RuleViolation(
            "ENQUIRY_NOT_OPEN",
            f"Only open enquiries can be merged (current status: {enquiry.status}).",
            details={"status": enquiry.status},
        )

    updates = data.model_dump(exclude_unset=True)
    if "course_id" in updates and updates["course_id"] is not None:
        course = courses.get_course(ctx, updates["course_id"])
        if not course.is_active:
            raise RuleViolation("COURSE_INACTIVE", "This course is not open for enquiries.")
        enquiry.course_id = course.id

    incoming_notes = updates.pop("notes", None)
    incoming_source = updates.pop("source", None)
    incoming_consent = updates.pop("consent_to_message", None)
    updates.pop("course_id", None)

    for k, v in updates.items():
        if v is not None:
            setattr(enquiry, k, v)

    if incoming_consent:
        enquiry.consent_to_message = True

    src_label = incoming_source or "duplicate"
    merge_entry = f"[Merged {src_label} enquiry]" + (f" {incoming_notes.strip()}" if incoming_notes else "")
    enquiry.notes = f"{enquiry.notes}\n{merge_entry}".strip() if enquiry.notes else merge_entry
    ctx.db.flush()
    ctx.db.refresh(enquiry)
    return enquiry


def transition_status(ctx: Context, enquiry_id: uuid.UUID, data: TransitionStatusIn) -> Enquiry:
    ctx.require("enquiries.write")
    enquiry = get_enquiry(ctx, enquiry_id, for_update=True)
    allowed = ALLOWED_TRANSITIONS[enquiry.status]
    if data.status not in allowed:
        raise RuleViolation(
            "INVALID_STATE_TRANSITION",
            f"Cannot transition enquiry from {enquiry.status} to {data.status}.",
            details={"current_status": enquiry.status, "target_status": data.status, "allowed": sorted(allowed)},
        )
    if data.status == "trial_booked":
        if data.date_of_birth is not None:
            enquiry.date_of_birth = data.date_of_birth
        dob = enquiry.date_of_birth
        if dob is None and enquiry.learner_id is not None:
            linked = ctx.db.get(Learner, enquiry.learner_id)
            dob = linked.date_of_birth if linked else None
        if dob is None:
            raise RuleViolation(
                "DOB_REQUIRED",
                "Date of birth is required to verify age (>= 18) for trial booking.",
            )
        learners.validate_age_eligibility(dob, ist_date(ctx.now), min_age=18)
    if data.status == "enrolled":
        raise RuleViolation(
            "CONVERSION_REQUIRED",
            "Use the convert action to enroll an enquiry.",
        )
    if data.status == "lost":
        reason = (data.lost_reason or "").strip()
        if not reason:
            raise RuleViolation("LOST_REASON_REQUIRED", "A reason is required when marking an enquiry as lost.")
        enquiry.lost_reason = reason

    enquiry.status = data.status
    ctx.db.flush()
    return enquiry


def _find_or_create_learner(ctx: Context, enquiry: Enquiry) -> tuple[Learner, bool]:
    if enquiry.learner_id is not None:
        learner = learners.get_learner(ctx, enquiry.learner_id, for_update=True)
        return learner, False

    existing = ctx.db.scalar(select(Learner).where(Learner.phone == enquiry.phone).with_for_update())
    if existing is not None:
        patch: dict[str, object] = {}
        if existing.email is None and enquiry.email is not None:
            patch["email"] = enquiry.email
        if existing.address is None and enquiry.address is not None:
            patch["address"] = enquiry.address
        if patch:
            learners.update_learner(ctx, existing.id, LearnerUpdate(**patch))
        if existing.date_of_birth is None and enquiry.date_of_birth is not None:
            existing.date_of_birth = enquiry.date_of_birth
            ctx.db.flush()
        return existing, False

    learner = learners.create_learner(
        ctx,
        LearnerCreate(
            full_name=enquiry.name,
            phone=enquiry.phone,
            email=enquiry.email,
            gender=enquiry.gender or "other",
            date_of_birth=enquiry.date_of_birth,
            address=enquiry.address,
            requires_woman_instructor=(enquiry.woman_instructor_preference == "required"),
            prefers_woman_instructor=(enquiry.woman_instructor_preference == "preferred"),
            notes=enquiry.notes,
        ),
    )
    return learner, True


def _get_or_create_trial_course(ctx: Context, target_course: Course) -> Course:
    code = f"TRIAL_{target_course.vehicle_type.upper()}_{target_course.lesson_minutes}"
    existing = ctx.db.scalar(select(Course).where(Course.branch_id == ctx.principal.branch_id, Course.code == code))
    if existing is not None:
        return existing
    sys_ctx = Context.system(ctx.db, ctx.principal.branch_id, ctx.clock)
    return courses.create_course(
        sys_ctx,
        CourseCreate(
            code=code,
            name=f"Trial ({target_course.name})",
            vehicle_type=target_course.vehicle_type,
            billing_mode="per_lesson",
            lesson_minutes=target_course.lesson_minutes,
            per_lesson_price_paise=0,
            extra_lesson_price_paise=0,
            max_upcoming_bookings=2,
            max_lessons_per_day=1,
        ),
    )


def book_trial(ctx: Context, enquiry_id: uuid.UUID, data: BookTrialIn) -> tuple[Enquiry, Lesson, str | None]:
    ctx.require("enquiries.write")
    enquiry = get_enquiry(ctx, enquiry_id, for_update=True)
    if enquiry.status != "contacted":
        raise RuleViolation(
            "INVALID_STATE_TRANSITION",
            f"A trial lesson can only be booked from contacted status (current: {enquiry.status}).",
            details={"current_status": enquiry.status},
        )

    learner, _ = _find_or_create_learner(ctx, enquiry)
    learners.validate_age_eligibility(
        enquiry.date_of_birth or learner.date_of_birth,
        ist_date(ctx.now),
        vehicle_type=enquiry.course.vehicle_type,
    )
    trial_course = _get_or_create_trial_course(ctx, enquiry.course)
    trial_enrollment = ctx.db.scalar(
        select(Enrollment).where(
            Enrollment.learner_id == learner.id,
            Enrollment.course_id == trial_course.id,
            Enrollment.status == "active",
        )
    )
    if trial_enrollment is None:
        trial_enrollment = courses.enroll(
            ctx, EnrollmentCreate(learner_id=learner.id, course_id=trial_course.id)
        )

    pickup = enquiry.pickup_needed if data.pickup is None else data.pickup
    pickup_address = data.pickup_address if data.pickup_address is not None else enquiry.pickup_address

    lesson, note = lessons.book_lesson(
        ctx,
        BookLessonIn(
            enrollment_id=trial_enrollment.id,
            starts_at=data.starts_at,
            instructor_id=data.instructor_id,
            vehicle_id=data.vehicle_id,
            pickup=pickup,
            pickup_address=pickup_address,
        ),
        trial=True,
    )

    enquiry.learner_id = learner.id
    enquiry.trial_lesson_id = lesson.id
    enquiry.status = "trial_booked"
    ctx.db.flush()
    return enquiry, lesson, note


def _ensure_learner_documents(ctx: Context, learner_id: uuid.UUID) -> list[LearnerDocument]:
    existing = ctx.db.scalars(
        select(LearnerDocument).where(LearnerDocument.learner_id == learner_id)
    ).all()
    by_type = {d.doc_type: d for d in existing}
    for doc_type in DOC_TYPES:
        if doc_type not in by_type:
            doc = LearnerDocument(learner_id=learner_id, doc_type=doc_type, status="pending")
            ctx.db.add(doc)
            by_type[doc_type] = doc
    ctx.db.flush()
    return [by_type[dt] for dt in DOC_TYPES]


def _ensure_learner_login(ctx: Context, learner: Learner) -> tuple[str | None, str | None]:
    """Create a learner User account if missing and return (login_email, temp_password)."""
    if learner.user_id is not None:
        user = ctx.db.get(User, learner.user_id)
        return (user.email if user else learner.email), None

    def _email_taken(addr: str) -> bool:
        return bool(
            ctx.db.scalar(
                select(func.count())
                .select_from(User)
                .where(User.email == addr)
                .execution_options(include_deleted=True, all_branches=True)
            )
        )

    candidate = learner.email.strip().lower() if learner.email else ""
    if not candidate or _email_taken(candidate):
        slug = re.sub(r"[^a-z0-9]+", "", learner.full_name.lower())[:12] or "learner"
        last4 = re.sub(r"\D", "", learner.phone)[-4:] or "0000"
        candidate = f"{slug}.{last4}@learner.in"
        if _email_taken(candidate):
            candidate = f"{slug}.{last4}.{secrets.token_hex(2)}@learner.in"

    temp_password = f"FG-{secrets.token_hex(3).upper()}"
    user = users.create_user(
        ctx,
        email=candidate,
        full_name=learner.full_name,
        password=temp_password,
        role=Role.learner,
    )
    learner.user_id = user.id
    if not learner.email:
        learner.email = candidate
    ctx.db.flush()
    return candidate, temp_password


def convert_to_learner(
    ctx: Context, enquiry_id: uuid.UUID, data: ConvertEnquiryIn | None = None
) -> tuple[Enquiry, Learner, Enrollment, bool, bool, list[LearnerDocument], str | None, str | None]:
    ctx.require("enquiries.write")
    data = data or ConvertEnquiryIn()
    enquiry = get_enquiry(ctx, enquiry_id, for_update=True)

    # Idempotent second click: return existing learner & enrollment without duplicating.
    if enquiry.status == "enrolled" and enquiry.learner_id is not None and enquiry.enrollment_id is not None:
        learner = learners.get_learner(ctx, enquiry.learner_id)
        enrollment = courses.get_enrollment(ctx, enquiry.enrollment_id)
        docs = _ensure_learner_documents(ctx, learner.id)
        login_email, temp_password = _ensure_learner_login(ctx, learner)
        return enquiry, learner, enrollment, False, False, docs, login_email, temp_password

    if enquiry.status not in ("contacted", "trial_booked"):
        raise RuleViolation(
            "INVALID_STATE_TRANSITION",
            f"Cannot convert enquiry in {enquiry.status} status.",
            details={"current_status": enquiry.status},
        )

    if data.date_of_birth is not None:
        enquiry.date_of_birth = data.date_of_birth
    if data.gender is not None:
        enquiry.gender = data.gender
    if data.email is not None:
        enquiry.email = str(data.email)
    if data.address is not None:
        enquiry.address = data.address

    existing_learner = (
        ctx.db.get(Learner, enquiry.learner_id)
        if enquiry.learner_id is not None
        else ctx.db.scalar(select(Learner).where(Learner.phone == enquiry.phone))
    )
    dob = enquiry.date_of_birth or (existing_learner.date_of_birth if existing_learner else None)
    if dob is None:
        raise RuleViolation(
            "DOB_REQUIRED",
            "Date of birth is required to validate age eligibility for enrollment.",
        )

    learners.validate_age_eligibility(dob, ist_date(ctx.now), vehicle_type=enquiry.course.vehicle_type)

    learner, created_learner = _find_or_create_learner(ctx, enquiry)
    if learner.date_of_birth is None:
        learner.date_of_birth = dob
        ctx.db.flush()

    login_email, temp_password = _ensure_learner_login(ctx, learner)

    enrollment = ctx.db.scalar(
        select(Enrollment).where(
            Enrollment.learner_id == learner.id,
            Enrollment.course_id == enquiry.course_id,
            Enrollment.status == "active",
        )
    )
    created_enrollment = False
    if enrollment is None:
        enrollment = courses.enroll(
            ctx, EnrollmentCreate(learner_id=learner.id, course_id=enquiry.course_id)
        )
        created_enrollment = True

    docs = _ensure_learner_documents(ctx, learner.id)

    enquiry.learner_id = learner.id
    enquiry.enrollment_id = enrollment.id
    enquiry.status = "enrolled"
    enquiry.converted_at = ctx.now
    ctx.db.flush()

    ctx.emit(
        EnquiryConverted(
            aggregate_id=enquiry.id,
            learner_id=learner.id,
            enrollment_id=enrollment.id,
            course_id=enquiry.course_id,
        )
    )
    return enquiry, learner, enrollment, created_learner, created_enrollment, docs, login_email, temp_password


def list_learner_documents(ctx: Context, learner_id: uuid.UUID) -> list[LearnerDocument]:
    ctx.require("enquiries.read")
    learners.get_learner(ctx, learner_id)
    docs = ctx.db.scalars(
        select(LearnerDocument).where(LearnerDocument.learner_id == learner_id)
    ).all()
    if not docs:
        return []
    order = {dt: i for i, dt in enumerate(DOC_TYPES)}
    return sorted(docs, key=lambda d: order.get(d.doc_type, 99))


def update_learner_document(
    ctx: Context, learner_id: uuid.UUID, doc_type: str, data: DocumentUpdateIn
) -> LearnerDocument:
    ctx.require("enquiries.write")
    if doc_type not in DOC_TYPES:
        raise RuleViolation("INVALID_DOCUMENT_TYPE", f"Unknown document type: {doc_type}.")
    learners.get_learner(ctx, learner_id)
    doc = ctx.db.scalar(
        select(LearnerDocument)
        .where(LearnerDocument.learner_id == learner_id, LearnerDocument.doc_type == doc_type)
        .with_for_update()
    )
    if doc is None:
        doc = LearnerDocument(learner_id=learner_id, doc_type=doc_type, status="pending")
        ctx.db.add(doc)
        ctx.db.flush()

    doc.status = data.status
    doc.collected_at = ctx.now if data.status == "collected" else None
    if data.notes is not None:
        doc.notes = data.notes
    ctx.db.flush()
    return doc
