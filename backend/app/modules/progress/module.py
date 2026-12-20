from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.progress import models  # noqa: F401
from app.modules.progress.api import router

module = Module(
    name="progress",
    label="Learner Progress",
    depends_on=("learners", "courses", "lessons"),
    router=router,
    permissions={
        # Ratings, practice attempts and readiness: office, owner and the learner's own portal.
        "progress.read_all": {Role.owner, Role.office},
        "progress.read_own": {Role.learner, Role.parent},
        # Instructors enter ratings for their own completed lessons and see only what they entered.
        "progress.rate": {Role.instructor},
        "progress.read_rated": {Role.instructor},
        "progress.practice": {Role.learner},
        "progress.questions.read": {Role.owner, Role.office},
        "progress.questions.write": {Role.owner},
    },
    constraint_errors={
        "uq_skill_ratings_lesson_id": ConstraintMessage(
            "LESSON_ALREADY_RATED", "This lesson already has a skill rating."),
        "ck_skill_ratings_lesson_consistent": ConstraintMessage(
            "NOT_LESSON_INSTRUCTOR",
            "A rating must belong to a completed lesson taught by the rating instructor.", 403),
        "ck_skill_ratings_no_clutch_on_two_wheeler": ConstraintMessage(
            "SKILL_NOT_APPLICABLE", "Training two-wheelers are gearless: clutch is not rated.", 422),
        "ck_skill_ratings_at_least_one_skill": ConstraintMessage(
            "VALIDATION_ERROR", "Rate at least one skill.", 422),
        "uq_practice_attempts_one_in_progress": ConstraintMessage(
            "ATTEMPT_IN_PROGRESS", "A practice test is already running for this learner."),
        "uq_practice_questions_branch_id_code": ConstraintMessage(
            "QUESTION_CODE_TAKEN", "A question with this code already exists."),
        **{f"ck_skill_ratings_{s}_range": ConstraintMessage("VALIDATION_ERROR", "Skill scores are 1 to 5.", 422)
           for s in models.SKILLS},
    },
)
