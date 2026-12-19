from __future__ import annotations

import uuid
from typing import Literal

from pydantic import Field, computed_field

from app.core.money import format_inr
from app.core.schemas import OutSchema, Schema, UTCDateTime


class BillLineOut(OutSchema):
    kind: Literal["school_fee", "govt_fee", "extra_lesson", "refresher_lesson"]
    description: str
    lesson_id: uuid.UUID | None = None
    is_govt_fee: bool
    total_paise: int
    base_paise: int
    gst_paise: int
    cgst_paise: int
    sgst_paise: int

    @computed_field
    @property
    def total_display(self) -> str:
        return format_inr(self.total_paise) or "₹0.00"


class LedgerEntryOut(OutSchema):
    id: uuid.UUID
    enrollment_id: uuid.UUID
    learner_id: uuid.UUID
    entry_type: Literal["payment", "refund"]
    amount_paise: int
    method: Literal["cash", "card", "upi"]
    idempotency_key: str
    reference: str | None
    parent_entry_id: uuid.UUID | None
    approved_by_id: uuid.UUID | None
    refund_reason: str | None
    recorded_at: UTCDateTime

    @computed_field
    @property
    def amount_display(self) -> str:
        return format_inr(self.amount_paise) or "₹0.00"


class PaymentResultOut(OutSchema):
    entry: LedgerEntryOut
    duplicate: bool = False


class TestOverrideOut(OutSchema):
    id: uuid.UUID
    enrollment_id: uuid.UUID
    approved_by_id: uuid.UUID
    reason: str
    created_at: UTCDateTime


class EnrollmentBillOut(OutSchema):
    enrollment_id: uuid.UUID
    learner_id: uuid.UUID
    learner_name: str
    course_name: str
    course_code: str
    lines: list[BillLineOut]
    school_fee_total_paise: int
    govt_fee_total_paise: int
    gst_total_paise: int
    bill_total_paise: int
    paid_total_paise: int
    refunded_total_paise: int
    net_paid_paise: int
    balance_due_paise: int
    max_prorated_refund_paise: int
    ledger: list[LedgerEntryOut]
    test_override: TestOverrideOut | None = None

    @computed_field
    @property
    def bill_total_display(self) -> str:
        return format_inr(self.bill_total_paise) or "₹0.00"

    @computed_field
    @property
    def net_paid_display(self) -> str:
        return format_inr(self.net_paid_paise) or "₹0.00"

    @computed_field
    @property
    def balance_due_display(self) -> str:
        return format_inr(self.balance_due_paise) or "₹0.00"


class GovtFeeCreate(Schema):
    description: str = Field(min_length=2, max_length=200)
    amount_paise: int = Field(gt=0)


class GovtFeeOut(OutSchema):
    id: uuid.UUID
    enrollment_id: uuid.UUID
    learner_id: uuid.UUID
    description: str
    amount_paise: int


class PaymentCreate(Schema):
    enrollment_id: uuid.UUID
    amount_paise: int = Field(gt=0)
    method: Literal["cash", "card", "upi"]
    idempotency_key: str = Field(min_length=3, max_length=120)
    reference: str | None = Field(default=None, max_length=120)


class RefundCreate(Schema):
    amount_paise: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str = Field(min_length=3, max_length=120)


class TestOverrideCreate(Schema):
    reason: str = Field(min_length=3, max_length=500)


class TestReleaseOut(OutSchema):
    enrollment_id: uuid.UUID
    released: bool
    balance_due_paise: int
    override: TestOverrideOut | None = None


class InstructorPayPolicyUpdate(Schema):
    rate_per_lesson_paise: int = Field(gt=0)
    include_late_cancel: bool = False
    include_no_show: bool = False


class InstructorPayRowOut(OutSchema):
    instructor_id: uuid.UUID
    instructor_name: str
    rate_per_lesson_paise: int
    include_late_cancel: bool
    include_no_show: bool
    payable_lesson_count: int
    total_pay_paise: int
    lesson_ids: list[uuid.UUID]

    @computed_field
    @property
    def total_pay_display(self) -> str:
        return format_inr(self.total_pay_paise) or "₹0.00"


class DashboardCourseIncomeOut(OutSchema):
    course_id: uuid.UUID
    course_name: str
    revenue_paise: int
    gst_paise: int
    net_revenue_paise: int

    @computed_field
    @property
    def revenue_display(self) -> str:
        return format_inr(self.revenue_paise) or "₹0.00"


class OwnerDashboardOut(OutSchema):
    period: Literal["today", "week", "month"]
    period_start_ist: str
    period_end_ist: str
    income_by_course: list[DashboardCourseIncomeOut]
    total_revenue_paise: int
    govt_fee_excluded_paise: int
    balance_due_total_paise: int
    extra_lesson_income_paise: int
    instructor_pay_due_paise: int
    first_attempt_passed: int
    first_attempt_total: int
    first_attempt_pass_rate_percent: float
    enquiries_converted: int
    enquiries_total: int
    enquiry_conversion_rate_percent: float
