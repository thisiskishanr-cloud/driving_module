from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.courses import models  # noqa: F401
from app.modules.courses.api import router

module = Module(
    name="courses",
    label="Courses & Enrollments",
    depends_on=("learners",),
    router=router,
    permissions={
        "courses.read": {Role.owner, Role.office, Role.instructor, Role.learner, Role.parent},
        "courses.write": {Role.owner},
        "courses.enrollments.read": {Role.owner, Role.office, Role.instructor},
        "courses.enrollments.read_own": {Role.learner, Role.parent},
        "courses.enrollments.write": {Role.owner, Role.office},
    },
    constraint_errors={
        "uq_courses_branch_id_code": ConstraintMessage("COURSE_CODE_TAKEN", "A course with this code already exists."),
        "uq_enrollments_one_active_per_course": ConstraintMessage(
            "ALREADY_ENROLLED", "The learner already has an active enrollment in this course."),
        "ck_enrollments_package_not_overdrawn": ConstraintMessage(
            "PACKAGE_OVERDRAWN", "All lessons in this package are already booked or taken."),
        "ck_courses_billing_shape": ConstraintMessage("VALIDATION_ERROR", "Invalid course billing configuration.", 422),
    },
)
