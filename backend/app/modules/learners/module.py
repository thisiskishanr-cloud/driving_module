"""Module manifest: everything the registry needs to install this module."""
from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.learners import models  # noqa: F401  (register tables in metadata)
from app.modules.learners.api import router
from app.modules.learners.handlers import HANDLERS

module = Module(
    name="learners",
    label="Learners",
    depends_on=(),
    router=router,
    permissions={
        "learners.read": {Role.owner, Role.office, Role.instructor},
        "learners.read_self": {Role.learner, Role.parent},
        "learners.write": {Role.owner, Role.office},
        "learners.notifications.read": {Role.owner, Role.office, Role.learner},
    },
    handlers=HANDLERS,
    constraint_errors={
        "uq_learners_user_id": ConstraintMessage(
            "LEARNER_ACCOUNT_IN_USE", "That login is already linked to a learner."),
        "ck_learners_gender_valid": ConstraintMessage("VALIDATION_ERROR", "Invalid gender.", 422),
    },
)
