from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.lessons import models  # noqa: F401
from app.modules.lessons.api import router

module = Module(
    name="lessons",
    label="Lessons & Scheduling",
    depends_on=("learners", "courses"),
    router=router,
    permissions={
        "lessons.read_all": {Role.owner, Role.office},
        "lessons.read_own": {Role.instructor, Role.learner},
        "lessons.book": {Role.owner, Role.office, Role.learner},
        "lessons.cancel": {Role.owner, Role.office, Role.learner},
        "lessons.complete": {Role.owner, Role.office, Role.instructor},
        "lessons.resources.read": {Role.owner, Role.office, Role.instructor, Role.learner},
        "lessons.resources.write": {Role.owner},
    },
    # Constraint name -> the same error code the service layer raises, so a lost race
    # looks identical to a pre-checked refusal.
    constraint_errors={
        "ex_lessons_instructor_overlap": ConstraintMessage(
            "SLOT_CONFLICT_INSTRUCTOR", "The instructor is already booked at that time."),
        "ex_lessons_vehicle_overlap": ConstraintMessage(
            "SLOT_CONFLICT_VEHICLE", "The vehicle is already booked at that time."),
        "ex_lessons_learner_overlap": ConstraintMessage(
            "SLOT_CONFLICT_LEARNER", "The learner already has a lesson at that time."),
        "ck_lessons_operating_hours": ConstraintMessage(
            "OUTSIDE_OPERATING_HOURS", "Lessons run between 06:00 and 20:00 IST only.", 422),
        "fk_lessons_course_vehicle_type": ConstraintMessage(
            "VEHICLE_TYPE_MISMATCH", "The vehicle type does not match the course.", 422),
        "fk_lessons_vehicle_vehicle_type": ConstraintMessage(
            "VEHICLE_TYPE_MISMATCH", "The vehicle type does not match the course.", 422),
        "ck_lessons_woman_instructor_required": ConstraintMessage(
            "WOMAN_INSTRUCTOR_REQUIRED", "This learner may only be taught by a woman instructor.", 422),
        "fk_lessons_instructor_gender": ConstraintMessage(
            "INSTRUCTOR_GENDER_LOCKED", "Instructor gender cannot change while lessons reference it.", 409),
        "uq_vehicles_registration_number": ConstraintMessage(
            "VEHICLE_ALREADY_REGISTERED", "A vehicle with this registration already exists."),
        "ck_vehicles_car_dual_control": ConstraintMessage(
            "CAR_NOT_DUAL_CONTROL", "Training cars must be dual-control.", 422),
        "uq_instructors_user_id": ConstraintMessage(
            "INSTRUCTOR_ACCOUNT_IN_USE", "That login is already linked to an instructor."),
    },
)
