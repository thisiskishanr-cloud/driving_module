from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.enquiries import models  # noqa: F401
from app.modules.enquiries.api import router

module = Module(
    name="enquiries",
    label="Enquiries & Lead Pipeline",
    depends_on=("learners", "courses", "lessons"),
    router=router,
    permissions={
        "enquiries.read": {Role.owner, Role.office},
        "enquiries.write": {Role.owner, Role.office},
    },
    constraint_errors={
        "uq_enquiries_open_phone": ConstraintMessage(
            "DUPLICATE_OPEN_ENQUIRY",
            "An open enquiry already exists for this phone number. Merge into the existing enquiry instead.",
            409,
        ),
        "ck_enquiries_source_valid": ConstraintMessage("VALIDATION_ERROR", "Invalid enquiry source.", 422),
        "ck_enquiries_woman_pref_valid": ConstraintMessage(
            "VALIDATION_ERROR", "Invalid woman instructor preference.", 422
        ),
        "ck_enquiries_status_valid": ConstraintMessage("VALIDATION_ERROR", "Invalid enquiry status.", 422),
        "ck_enquiries_lost_reason_required": ConstraintMessage(
            "LOST_REASON_REQUIRED", "A reason is required when marking an enquiry as lost.", 422
        ),
        "ck_enquiries_gender_valid": ConstraintMessage("VALIDATION_ERROR", "Invalid gender.", 422),
        "uq_learner_documents_learner_id_doc_type": ConstraintMessage(
            "DOCUMENT_ALREADY_EXISTS", "This document checklist item already exists for the learner.", 409
        ),
        "ck_learner_documents_doc_type_valid": ConstraintMessage(
            "INVALID_DOCUMENT_TYPE", "Invalid document type.", 422
        ),
        "ck_learner_documents_status_valid": ConstraintMessage(
            "VALIDATION_ERROR", "Invalid document status.", 422
        ),
        "ck_learner_documents_collected_at_matches_status": ConstraintMessage(
            "VALIDATION_ERROR", "collected_at must match document status.", 422
        ),
    },
)
