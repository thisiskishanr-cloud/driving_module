from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.money import models  # noqa: F401
from app.modules.money.api import router

module = Module(
    name="money",
    label="Money & Dashboard",
    depends_on=("learners", "courses", "lessons", "enquiries", "licence"),
    router=router,
    permissions={
        "money.read": {Role.owner, Role.office},
        "money.read_own": {Role.learner},
        "money.write": {Role.owner, Role.office},
        "money.refund": {Role.owner, Role.office},
        "money.override": {Role.owner},
        "money.dashboard": {Role.owner},
    },
    constraint_errors={
        "uq_ledger_entries_branch_id_idempotency_key": ConstraintMessage(
            "DUPLICATE_IDEMPOTENCY_KEY", "A ledger entry with this idempotency key already exists."
        ),
        "ck_ledger_entries_amount_positive": ConstraintMessage(
            "VALIDATION_ERROR", "Amount must be positive.", 422
        ),
        "ck_ledger_entries_method_valid": ConstraintMessage(
            "VALIDATION_ERROR", "Method must be cash, card, or upi.", 422
        ),
        "ck_ledger_entries_refund_fields_required": ConstraintMessage(
            "VALIDATION_ERROR", "Refunds require parent payment, approver, and reason.", 422
        ),
        "ck_govt_fee_charges_amount_positive": ConstraintMessage(
            "VALIDATION_ERROR", "Government fee amount must be positive.", 422
        ),
        "ck_test_release_overrides_reason_non_empty": ConstraintMessage(
            "VALIDATION_ERROR", "Override reason must be at least 3 characters.", 422
        ),
        "ck_instructor_pay_configs_rate_positive": ConstraintMessage(
            "VALIDATION_ERROR", "Instructor rate must be positive.", 422
        ),
    },
)
