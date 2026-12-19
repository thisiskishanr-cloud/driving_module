from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context
from app.core.errors import Conflict, NotFound, RuleViolation
from app.core.principal import Role
from app.core.timeutil import ist_date, ist_day_bounds
from app.modules.courses.models import Course, Enrollment
from app.modules.enquiries.models import Enquiry
from app.modules.learners import service as learners
from app.modules.lessons.models import Instructor, Lesson
from app.modules.licence.models import TestAttempt
from app.modules.money import rules
from app.modules.money.models import GovtFeeCharge, InstructorPayConfig, LedgerEntry, TestReleaseOverride
from app.modules.money.schemas import (
    BillLineOut,
    DashboardCourseIncomeOut,
    EnrollmentBillOut,
    GovtFeeCreate,
    InstructorPayPolicyUpdate,
    InstructorPayRowOut,
    OwnerDashboardOut,
    PaymentCreate,
    RefundCreate,
    TestOverrideCreate,
    TestReleaseOut,
)


def _visible_enrollments(ctx: Context):
    q = select(Enrollment)
    if ctx.role == Role.learner:
        ctx.require("money.read_own")
        return q.where(Enrollment.learner_id == learners.require_own_learner(ctx).id)
    ctx.require("money.read")
    return q


def _get_enrollment(ctx: Context, enrollment_id: uuid.UUID, *, for_update: bool = False) -> Enrollment:
    q = _visible_enrollments(ctx).where(Enrollment.id == enrollment_id)
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    enr = ctx.db.scalar(q)
    if enr is None:
        raise NotFound("NOT_FOUND", "Enrollment not found.")
    return enr


def _billable_lessons(ctx: Context, enrollment_id: uuid.UUID) -> list[Lesson]:
    return list(
        ctx.db.scalars(
            select(Lesson)
            .where(
                Lesson.enrollment_id == enrollment_id,
                Lesson.price_paise > 0,
                (Lesson.status != "cancelled") | Lesson.consumed,
            )
            .order_by(Lesson.starts_at)
        )
    )


def _build_bill(ctx: Context, enr: Enrollment) -> EnrollmentBillOut:
    lines: list[BillLineOut] = []

    if enr.package_price_paise is not None and enr.package_price_paise > 0:
        base, gst, cgst, sgst = rules.split_gst_inclusive(enr.package_price_paise)
        lines.append(
            BillLineOut(
                kind="school_fee",
                description=f"{enr.course.name} — school fee",
                is_govt_fee=False,
                total_paise=enr.package_price_paise,
                base_paise=base,
                gst_paise=gst,
                cgst_paise=cgst,
                sgst_paise=sgst,
            )
        )

    for ls in _billable_lessons(ctx, enr.id):
        kind: Literal["extra_lesson", "refresher_lesson"] = "extra_lesson" if ls.is_extra else "refresher_lesson"
        label = "Extra lesson" if ls.is_extra else "Refresher lesson"
        base, gst, cgst, sgst = rules.split_gst_inclusive(ls.price_paise)
        lines.append(
            BillLineOut(
                kind=kind,
                description=f"{label} ({ist_date(ls.starts_at).isoformat()})",
                lesson_id=ls.id,
                is_govt_fee=False,
                total_paise=ls.price_paise,
                base_paise=base,
                gst_paise=gst,
                cgst_paise=cgst,
                sgst_paise=sgst,
            )
        )

    govt_fees = list(
        ctx.db.scalars(select(GovtFeeCharge).where(GovtFeeCharge.enrollment_id == enr.id).order_by(GovtFeeCharge.created_at))
    )
    for gf in govt_fees:
        lines.append(
            BillLineOut(
                kind="govt_fee",
                description=gf.description,
                is_govt_fee=True,
                total_paise=gf.amount_paise,
                base_paise=gf.amount_paise,
                gst_paise=0,
                cgst_paise=0,
                sgst_paise=0,
            )
        )

    school_fee_total = sum(l.total_paise for l in lines if not l.is_govt_fee)
    govt_fee_total = sum(l.total_paise for l in lines if l.is_govt_fee)
    gst_total = sum(l.gst_paise for l in lines)
    bill_total = school_fee_total + govt_fee_total

    ledger = list(
        ctx.db.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.enrollment_id == enr.id)
            .order_by(LedgerEntry.recorded_at, LedgerEntry.created_at)
        )
    )
    paid_total = sum(e.amount_paise for e in ledger if e.entry_type == "payment")
    refunded_total = sum(e.amount_paise for e in ledger if e.entry_type == "refund")
    net_paid = paid_total - refunded_total
    balance_due = max(0, bill_total - net_paid)

    prorated_cap = rules.prorate_refund_cap(enr.package_price_paise or 0, enr.lessons_included, enr.lessons_consumed)
    max_prorated_refund = min(net_paid, prorated_cap) if enr.lessons_included else net_paid

    override = ctx.db.scalar(
        select(TestReleaseOverride)
        .where(TestReleaseOverride.enrollment_id == enr.id)
        .order_by(TestReleaseOverride.created_at.desc())
        .limit(1)
    )

    return EnrollmentBillOut(
        enrollment_id=enr.id,
        learner_id=enr.learner_id,
        learner_name=enr.learner.full_name,
        course_name=enr.course.name,
        course_code=enr.course.code,
        lines=lines,
        school_fee_total_paise=school_fee_total,
        govt_fee_total_paise=govt_fee_total,
        gst_total_paise=gst_total,
        bill_total_paise=bill_total,
        paid_total_paise=paid_total,
        refunded_total_paise=refunded_total,
        net_paid_paise=net_paid,
        balance_due_paise=balance_due,
        max_prorated_refund_paise=max_prorated_refund,
        ledger=ledger,
        test_override=override,
    )


def get_enrollment_bill(ctx: Context, enrollment_id: uuid.UUID) -> EnrollmentBillOut:
    enr = _get_enrollment(ctx, enrollment_id)
    return _build_bill(ctx, enr)


def list_bills(ctx: Context, learner_id: uuid.UUID | None = None) -> list[EnrollmentBillOut]:
    q = _visible_enrollments(ctx).order_by(Enrollment.enrolled_at.desc())
    if learner_id is not None:
        q = q.where(Enrollment.learner_id == learner_id)
    enrs = list(ctx.db.scalars(q))
    return [_build_bill(ctx, e) for e in enrs]


def add_govt_fee(ctx: Context, enrollment_id: uuid.UUID, data: GovtFeeCreate) -> GovtFeeCharge:
    ctx.require("money.write")
    enr = _get_enrollment(ctx, enrollment_id, for_update=True)
    charge = GovtFeeCharge(
        enrollment_id=enr.id,
        learner_id=enr.learner_id,
        description=data.description.strip(),
        amount_paise=data.amount_paise,
    )
    ctx.db.add(charge)
    ctx.db.flush()
    return charge


def record_payment(ctx: Context, data: PaymentCreate) -> tuple[LedgerEntry, bool]:
    ctx.require("money.write")
    existing = ctx.db.scalar(select(LedgerEntry).where(LedgerEntry.idempotency_key == data.idempotency_key))
    if existing is not None:
        if existing.entry_type != "payment" or existing.enrollment_id != data.enrollment_id:
            raise Conflict("IDEMPOTENCY_KEY_CONFLICT", "Idempotency key already used for a different operation.")
        return existing, True

    enr = _get_enrollment(ctx, data.enrollment_id, for_update=True)
    bill = _build_bill(ctx, enr)
    if bill.balance_due_paise <= 0:
        raise RuleViolation("NO_BALANCE_DUE", "This enrollment has no balance due.")
    if data.amount_paise > bill.balance_due_paise:
        raise RuleViolation(
            "OVERPAYMENT",
            "Payment exceeds the remaining balance due.",
            details={"balance_due_paise": bill.balance_due_paise, "amount_paise": data.amount_paise},
        )

    entry = LedgerEntry(
        enrollment_id=enr.id,
        learner_id=enr.learner_id,
        entry_type="payment",
        amount_paise=data.amount_paise,
        method=data.method,
        idempotency_key=data.idempotency_key,
        reference=data.reference,
        recorded_at=ctx.now,
    )
    try:
        with ctx.db.begin_nested():
            ctx.db.add(entry)
            ctx.db.flush()
    except IntegrityError:
        winner = ctx.db.scalar(select(LedgerEntry).where(LedgerEntry.idempotency_key == data.idempotency_key))
        if winner is not None:
            return winner, True
        raise
    return entry, False


def record_refund(ctx: Context, payment_id: uuid.UUID, data: RefundCreate) -> tuple[LedgerEntry, bool]:
    ctx.require("money.refund")
    existing = ctx.db.scalar(select(LedgerEntry).where(LedgerEntry.idempotency_key == data.idempotency_key))
    if existing is not None:
        if existing.entry_type != "refund" or existing.parent_entry_id != payment_id:
            raise Conflict("IDEMPOTENCY_KEY_CONFLICT", "Idempotency key already used for a different operation.")
        return existing, True

    payment = ctx.db.scalar(
        select(LedgerEntry)
        .where(LedgerEntry.id == payment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if payment is None:
        raise NotFound("NOT_FOUND", "Payment entry not found.")
    if payment.entry_type != "payment":
        raise RuleViolation("INVALID_REFUND_TARGET", "Refunds can only reference a payment entry.")

    enr = _get_enrollment(ctx, payment.enrollment_id, for_update=True)
    already_against_payment = sum(
        ctx.db.scalars(
            select(LedgerEntry.amount_paise).where(
                LedgerEntry.parent_entry_id == payment.id,
                LedgerEntry.entry_type == "refund",
            )
        )
    )
    remaining_on_payment = payment.amount_paise - already_against_payment
    if data.amount_paise > remaining_on_payment:
        raise RuleViolation(
            "REFUND_EXCEEDS_PAYMENT",
            "Refund exceeds the remaining unrefunded amount on this payment.",
            details={"remaining_on_payment_paise": remaining_on_payment, "requested_paise": data.amount_paise},
        )

    bill = _build_bill(ctx, enr)
    if data.amount_paise > bill.max_prorated_refund_paise:
        raise RuleViolation(
            "REFUND_EXCEEDS_PRORATED_CAP",
            "Refund exceeds the pro-rated allowance for unconsumed lessons.",
            details={
                "max_prorated_refund_paise": bill.max_prorated_refund_paise,
                "lessons_consumed": enr.lessons_consumed,
                "lessons_included": enr.lessons_included,
            },
        )

    refund = LedgerEntry(
        enrollment_id=enr.id,
        learner_id=enr.learner_id,
        entry_type="refund",
        amount_paise=data.amount_paise,
        method=payment.method,
        idempotency_key=data.idempotency_key,
        reference=payment.reference,
        parent_entry_id=payment.id,
        approved_by_id=ctx.principal.user_id,
        refund_reason=data.reason.strip(),
        recorded_at=ctx.now,
    )
    ctx.db.add(refund)
    ctx.db.flush()
    return refund, False


def create_test_override(ctx: Context, enrollment_id: uuid.UUID, data: TestOverrideCreate) -> TestReleaseOverride:
    ctx.require("money.override")
    enr = _get_enrollment(ctx, enrollment_id, for_update=True)
    override = TestReleaseOverride(
        enrollment_id=enr.id,
        approved_by_id=ctx.principal.user_id,
        reason=data.reason.strip(),
    )
    ctx.db.add(override)
    ctx.db.flush()
    return override


def release_test_vehicle(ctx: Context, enrollment_id: uuid.UUID) -> TestReleaseOut:
    ctx.require("money.write")
    enr = _get_enrollment(ctx, enrollment_id)
    bill = _build_bill(ctx, enr)
    if bill.balance_due_paise > 0 and bill.test_override is None:
        raise RuleViolation(
            "BALANCE_DUE",
            "Clear the remaining balance or record an owner override before releasing the test vehicle.",
            details={"balance_due_paise": bill.balance_due_paise},
        )
    return TestReleaseOut(
        enrollment_id=enr.id,
        released=True,
        balance_due_paise=bill.balance_due_paise,
        override=bill.test_override,
    )


def update_instructor_pay_policy(
    ctx: Context, instructor_id: uuid.UUID, data: InstructorPayPolicyUpdate
) -> InstructorPayConfig:
    ctx.require("money.dashboard")
    ins = ctx.db.scalar(select(Instructor).where(Instructor.id == instructor_id))
    if ins is None:
        raise NotFound("NOT_FOUND", "Instructor not found.")
    cfg = ctx.db.scalar(select(InstructorPayConfig).where(InstructorPayConfig.instructor_id == instructor_id))
    if cfg is None:
        cfg = InstructorPayConfig(
            instructor_id=instructor_id,
            rate_per_lesson_paise=data.rate_per_lesson_paise,
            include_late_cancel=data.include_late_cancel,
            include_no_show=data.include_no_show,
        )
        ctx.db.add(cfg)
    else:
        cfg.rate_per_lesson_paise = data.rate_per_lesson_paise
        cfg.include_late_cancel = data.include_late_cancel
        cfg.include_no_show = data.include_no_show
    ctx.db.flush()
    return cfg


def _compute_instructor_pay(
    ctx: Context, start: datetime | None = None, end: datetime | None = None
) -> list[InstructorPayRowOut]:
    instructors = list(ctx.db.scalars(select(Instructor).order_by(Instructor.full_name)))
    configs = {
        c.instructor_id: c
        for c in ctx.db.scalars(select(InstructorPayConfig))
    }
    q = select(Lesson).order_by(Lesson.starts_at)
    if start is not None and end is not None:
        q = q.where(Lesson.starts_at >= start, Lesson.starts_at < end)
    all_lessons = list(ctx.db.scalars(q))

    by_ins: dict[uuid.UUID, list[Lesson]] = {i.id: [] for i in instructors}
    for ls in all_lessons:
        if ls.instructor_id in by_ins:
            by_ins[ls.instructor_id].append(ls)

    rows: list[InstructorPayRowOut] = []
    for ins in instructors:
        cfg = configs.get(ins.id)
        rate = cfg.rate_per_lesson_paise if cfg else rules.DEFAULT_INSTRUCTOR_RATE_PAISE
        inc_late = cfg.include_late_cancel if cfg else False
        inc_noshow = cfg.include_no_show if cfg else False

        payable_ids: list[uuid.UUID] = []
        for ls in by_ins[ins.id]:
            if ls.status == "completed":
                payable_ids.append(ls.id)
            elif inc_noshow and ls.status == "no_show":
                payable_ids.append(ls.id)
            elif inc_late and ls.status == "cancelled" and ls.consumed:
                payable_ids.append(ls.id)

        rows.append(
            InstructorPayRowOut(
                instructor_id=ins.id,
                instructor_name=ins.full_name,
                rate_per_lesson_paise=rate,
                include_late_cancel=inc_late,
                include_no_show=inc_noshow,
                payable_lesson_count=len(payable_ids),
                total_pay_paise=len(payable_ids) * rate,
                lesson_ids=payable_ids,
            )
        )
    return rows


def get_instructor_pay(ctx: Context, from_date: date | None = None, to_date: date | None = None) -> list[InstructorPayRowOut]:
    ctx.require("money.dashboard")
    start = ist_day_bounds(from_date)[0] if from_date else None
    end = ist_day_bounds(to_date)[1] if to_date else None
    return _compute_instructor_pay(ctx, start, end)


def _period_bounds_ist(now: datetime, period: Literal["today", "week", "month"]) -> tuple[date, date, datetime, datetime]:
    today = ist_date(now)
    if period == "today":
        start_d = today
        end_d = today + timedelta(days=1)
    elif period == "week":
        start_d = today - timedelta(days=today.weekday())
        end_d = start_d + timedelta(days=7)
    else:
        start_d = today.replace(day=1)
        if start_d.month == 12:
            end_d = date(start_d.year + 1, 1, 1)
        else:
            end_d = date(start_d.year, start_d.month + 1, 1)
    start_utc, _ = ist_day_bounds(start_d)
    end_utc, _ = ist_day_bounds(end_d)
    return start_d, end_d - timedelta(days=1), start_utc, end_utc


def get_owner_dashboard(ctx: Context, period: Literal["today", "week", "month"] = "month") -> OwnerDashboardOut:
    ctx.require("money.dashboard")
    start_d, end_d, start_utc, end_utc = _period_bounds_ist(ctx.now, period)

    courses_by_id = {c.id: c for c in ctx.db.scalars(select(Course))}
    course_rev: dict[uuid.UUID, int] = {}

    # Package school-fee revenue for enrollments in period (govt fee excluded).
    enrs_in_period = list(
        ctx.db.scalars(
            select(Enrollment).where(Enrollment.enrolled_at >= start_utc, Enrollment.enrolled_at < end_utc)
        )
    )
    for enr in enrs_in_period:
        if enr.package_price_paise and enr.package_price_paise > 0:
            course_rev[enr.course_id] = course_rev.get(enr.course_id, 0) + enr.package_price_paise

    # Extra & per-lesson revenue in period (govt fee excluded).
    lessons_in_period = list(
        ctx.db.scalars(
            select(Lesson).where(
                Lesson.starts_at >= start_utc,
                Lesson.starts_at < end_utc,
                Lesson.price_paise > 0,
                (Lesson.status != "cancelled") | Lesson.consumed,
            )
        )
    )
    extra_lesson_income = 0
    for ls in lessons_in_period:
        course_rev[ls.course_id] = course_rev.get(ls.course_id, 0) + ls.price_paise
        if ls.is_extra:
            extra_lesson_income += ls.price_paise

    income_by_course: list[DashboardCourseIncomeOut] = []
    for cid, rev in sorted(course_rev.items(), key=lambda kv: kv[1], reverse=True):
        c = courses_by_id.get(cid)
        base, gst, _, _ = rules.split_gst_inclusive(rev)
        income_by_course.append(
            DashboardCourseIncomeOut(
                course_id=cid,
                course_name=c.name if c else "Course",
                revenue_paise=rev,
                gst_paise=gst,
                net_revenue_paise=base,
            )
        )
    total_revenue = sum(r.revenue_paise for r in income_by_course)

    govt_fee_excluded = sum(
        ctx.db.scalars(
            select(GovtFeeCharge.amount_paise).where(
                GovtFeeCharge.created_at >= start_utc,
                GovtFeeCharge.created_at < end_utc,
            )
        )
    )

    # Balance due total across all active enrollments.
    active_enrs = list(ctx.db.scalars(select(Enrollment).where(Enrollment.status == "active")))
    balance_due_total = sum(_build_bill(ctx, e).balance_due_paise for e in active_enrs)

    # Instructor pay due for completed lessons in period.
    ins_rows = _compute_instructor_pay(ctx, start_utc, end_utc)
    instructor_pay_due = sum(r.total_pay_paise for r in ins_rows)

    # First-attempt pass rate.
    first_attempts = list(
        ctx.db.scalars(
            select(TestAttempt).where(
                TestAttempt.attempt_no == 1,
                TestAttempt.cancelled_at.is_(None),
                TestAttempt.result != "pending",
            )
        )
    )
    first_passed = sum(1 for a in first_attempts if a.result == "pass")
    first_total = len(first_attempts)
    first_rate = round((100.0 * first_passed) / first_total, 1) if first_total else 0.0

    # Enquiry conversion rate.
    enquiries = list(ctx.db.scalars(select(Enquiry)))
    enq_converted = sum(1 for e in enquiries if e.status == "enrolled")
    enq_total = len(enquiries)
    enq_rate = round((100.0 * enq_converted) / enq_total, 1) if enq_total else 0.0

    return OwnerDashboardOut(
        period=period,
        period_start_ist=start_d.isoformat(),
        period_end_ist=end_d.isoformat(),
        income_by_course=income_by_course,
        total_revenue_paise=total_revenue,
        govt_fee_excluded_paise=govt_fee_excluded,
        balance_due_total_paise=balance_due_total,
        extra_lesson_income_paise=extra_lesson_income,
        instructor_pay_due_paise=instructor_pay_due,
        first_attempt_passed=first_passed,
        first_attempt_total=first_total,
        first_attempt_pass_rate_percent=first_rate,
        enquiries_converted=enq_converted,
        enquiries_total=enq_total,
        enquiry_conversion_rate_percent=enq_rate,
    )
