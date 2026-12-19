from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES
from app.modules.money import service
from app.modules.money.schemas import (
    EnrollmentBillOut,
    GovtFeeCreate,
    GovtFeeOut,
    InstructorPayPolicyUpdate,
    InstructorPayRowOut,
    OwnerDashboardOut,
    PaymentCreate,
    PaymentResultOut,
    RefundCreate,
    TestOverrideCreate,
    TestOverrideOut,
    TestReleaseOut,
)

router = APIRouter(prefix="/money", tags=["money"], responses=ERROR_RESPONSES)


@router.get("/bills", response_model=list[EnrollmentBillOut])
def list_bills(learner_id: uuid.UUID | None = None, ctx: Context = Depends(get_ctx)):
    return service.list_bills(ctx, learner_id=learner_id)


@router.get("/enrollments/{enrollment_id}/bill", response_model=EnrollmentBillOut)
def get_bill(enrollment_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.get_enrollment_bill(ctx, enrollment_id)


@router.post("/enrollments/{enrollment_id}/govt-fees", response_model=GovtFeeOut, status_code=status.HTTP_201_CREATED)
def add_govt_fee(enrollment_id: uuid.UUID, body: GovtFeeCreate, ctx: Context = Depends(get_ctx)):
    return service.add_govt_fee(ctx, enrollment_id, body)


@router.post("/payments", response_model=PaymentResultOut, status_code=status.HTTP_201_CREATED)
def record_payment(body: PaymentCreate, ctx: Context = Depends(get_ctx)):
    entry, duplicate = service.record_payment(ctx, body)
    return PaymentResultOut(entry=entry, duplicate=duplicate)


@router.post("/payments/{payment_id}/refund", response_model=PaymentResultOut, status_code=status.HTTP_201_CREATED)
def record_refund(payment_id: uuid.UUID, body: RefundCreate, ctx: Context = Depends(get_ctx)):
    entry, duplicate = service.record_refund(ctx, payment_id, body)
    return PaymentResultOut(entry=entry, duplicate=duplicate)


@router.post("/enrollments/{enrollment_id}/test-override", response_model=TestOverrideOut, status_code=status.HTTP_201_CREATED)
def create_test_override(enrollment_id: uuid.UUID, body: TestOverrideCreate, ctx: Context = Depends(get_ctx)):
    return service.create_test_override(ctx, enrollment_id, body)


@router.post("/enrollments/{enrollment_id}/test-release", response_model=TestReleaseOut)
def release_test_vehicle(enrollment_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.release_test_vehicle(ctx, enrollment_id)


@router.get("/instructor-pay", response_model=list[InstructorPayRowOut])
def get_instructor_pay(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    ctx: Context = Depends(get_ctx),
):
    return service.get_instructor_pay(ctx, from_date=from_date, to_date=to_date)


@router.put("/instructors/{instructor_id}/pay-policy", response_model=dict)
def update_instructor_pay_policy(
    instructor_id: uuid.UUID, body: InstructorPayPolicyUpdate, ctx: Context = Depends(get_ctx)
):
    cfg = service.update_instructor_pay_policy(ctx, instructor_id, body)
    return {
        "instructor_id": str(cfg.instructor_id),
        "rate_per_lesson_paise": cfg.rate_per_lesson_paise,
        "include_late_cancel": cfg.include_late_cancel,
        "include_no_show": cfg.include_no_show,
    }


@router.get("/dashboard", response_model=OwnerDashboardOut)
def get_owner_dashboard(
    period: Literal["today", "week", "month"] = "month",
    ctx: Context = Depends(get_ctx),
):
    return service.get_owner_dashboard(ctx, period=period)
