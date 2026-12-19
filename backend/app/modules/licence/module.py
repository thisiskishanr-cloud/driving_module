from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.lessons.policies import register_booking_guard
from app.modules.licence import models  # noqa: F401
from app.modules.licence.api import router
from app.modules.licence.handlers import HANDLERS
from app.modules.licence.service import learner_licence_guard

# Synchronous rule inside the scheduling engine's booking transaction (see lessons/policies.py).
register_booking_guard("licence.learner_licence_required", learner_licence_guard)

module = Module(
    name="licence",
    label="Licence Pipeline",
    depends_on=("learners", "courses", "lessons", "progress"),
    router=router,
    permissions={
        "licence.read_all": {Role.owner, Role.office},
        "licence.read_own": {Role.learner},
        "licence.manage": {Role.owner, Role.office},            # cases, LL issue, test booking
        "licence.record_result": {Role.owner, Role.office},
        "licence.verify": {Role.owner, Role.office},             # and never the person who recorded it
        "licence.self_report": {Role.learner},
        "licence.run_jobs": {Role.owner, Role.office},
    },
    handlers=HANDLERS,
    constraint_errors={
        "uq_licence_cases_enrollment_id": ConstraintMessage(
            "LICENCE_CASE_EXISTS", "This enrollment already has a licence case."),
        "ck_licence_cases_ll_fields_together": ConstraintMessage(
            "VALIDATION_ERROR", "LL number and issue date go together.", 422),
        "ck_licence_cases_issued_before_test": ConstraintMessage(
            "LL_NOT_ISSUED", "Record the issued learner's licence first.", 422),
        "ck_licence_cases_issued_after_applied": ConstraintMessage(
            "LL_ISSUED_BEFORE_APPLICATION", "The LL cannot be issued before it was applied for.", 422),
        "ck_licence_cases_passed_has_dl": ConstraintMessage(
            "VALIDATION_ERROR", "A passed case needs the driving-licence number.", 422),
        "ck_licence_test_attempts_within_ll_window": ConstraintMessage(
            "TEST_DATE_OUTSIDE_LL_WINDOW",
            "The test date must lie between LL issue + 30 days and the LL expiry date.", 422),
        "ck_licence_test_attempts_result_recorded": ConstraintMessage(
            "DOCUMENT_REFERENCE_REQUIRED", "A recorded result needs its document reference.", 422),
        "ck_licence_test_attempts_verify_pass_only": ConstraintMessage(
            "INVALID_STATE_TRANSITION", "Only a pass is verified.", 422),
        "ck_licence_test_attempts_four_eyes": ConstraintMessage(
            "FOUR_EYES_REQUIRED", "A pass must be verified by a different staff member.", 422),
        "uq_licence_test_attempts_one_open": ConstraintMessage(
            "TEST_ALREADY_BOOKED", "A test is already booked; cancel it to rebook."),
        "uq_licence_test_attempts_lesson_id": ConstraintMessage(
            "TEST_SLOT_IN_USE", "That test slot already belongs to an attempt."),
        "uq_licence_expiry_alerts_case_id_threshold_days_ll_expiry_date": ConstraintMessage(
            "ALERT_ALREADY_SENT", "This expiry alert was already sent."),
    },
)
