"""progress: skill ratings, practice question bank, practice attempts

Revision ID: progress_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "progress_0001"
down_revision = None
branch_labels = ("progress",)
depends_on = ("lessons_0002",)  # minimal: implies lessons_0001, courses, learners, core

SKILLS = ("clutch", "brake", "steering", "hill_start", "parking", "road_awareness")

# A raw INSERT/UPDATE cannot attach a rating to a lesson that is not completed, is not rateable,
# or was taught by someone else / to someone else.
LESSON_GUARD = """
CREATE FUNCTION progress_skill_rating_lesson_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE l RECORD;
BEGIN
    SELECT instructor_id, learner_id, status, lesson_type, vehicle_type INTO l
      FROM lessons WHERE id = NEW.lesson_id;
    IF NOT FOUND OR l.instructor_id <> NEW.instructor_id OR l.learner_id <> NEW.learner_id
       OR l.status <> 'completed' OR l.lesson_type NOT IN ('on_road','simulator')
       OR l.vehicle_type <> NEW.vehicle_type THEN
        RAISE EXCEPTION 'skill rating does not match a completed lesson of this instructor and learner'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_skill_ratings_lesson_consistent';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_skill_ratings_lesson_guard
    BEFORE INSERT OR UPDATE OF lesson_id, instructor_id, learner_id, vehicle_type ON skill_ratings
    FOR EACH ROW EXECUTE FUNCTION progress_skill_rating_lesson_guard();
"""


def upgrade() -> None:
    op.create_table(
        "skill_ratings",
        *base_columns("skill_ratings"),
        sa.Column("lesson_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("lessons.id", name="fk_skill_ratings_lesson_id_lessons"), nullable=False),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_skill_ratings_learner_id_learners"), nullable=False),
        sa.Column("instructor_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("instructors.id", name="fk_skill_ratings_instructor_id_instructors"), nullable=False),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("lesson_starts_at", sa.DateTime(timezone=True), nullable=False),
        *[sa.Column(s, sa.SmallInteger) for s in SKILLS],
        sa.Column("comment", sa.Text),
        *[sa.CheckConstraint(f"{s} IS NULL OR {s} BETWEEN 1 AND 5", name=f"ck_skill_ratings_{s}_range")
          for s in SKILLS],
        sa.CheckConstraint(" OR ".join(f"{s} IS NOT NULL" for s in SKILLS),
                           name="ck_skill_ratings_at_least_one_skill"),
        sa.CheckConstraint("vehicle_type <> 'two_wheeler' OR clutch IS NULL",
                           name="ck_skill_ratings_no_clutch_on_two_wheeler"),
        sa.CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="ck_skill_ratings_vehicle_type_valid"),
        sa.UniqueConstraint("lesson_id", name="uq_skill_ratings_lesson_id"),
    )
    create_branch_index(op, "skill_ratings")
    op.create_index("ix_skill_ratings_learner_id", "skill_ratings", ["learner_id"])
    op.create_index("ix_skill_ratings_instructor_id", "skill_ratings", ["instructor_id"])
    op.execute(LESSON_GUARD)

    op.create_table(
        "practice_questions",
        *base_columns("practice_questions"),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("options", pg.ARRAY(sa.Text), nullable=False),
        sa.Column("correct_index", sa.SmallInteger, nullable=False),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.UniqueConstraint("branch_id", "code", name="uq_practice_questions_branch_id_code"),
        sa.CheckConstraint("category IN ('road_signs','rules')", name="ck_practice_questions_category_valid"),
        sa.CheckConstraint("cardinality(options) BETWEEN 2 AND 6", name="ck_practice_questions_options_count"),
        sa.CheckConstraint("correct_index >= 0 AND correct_index < cardinality(options)",
                           name="ck_practice_questions_correct_index_valid"),
    )
    create_branch_index(op, "practice_questions")

    op.create_table(
        "practice_attempts",
        *base_columns("practice_attempts"),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_practice_attempts_learner_id_learners"), nullable=False),
        sa.Column("question_ids", pg.ARRAY(pg.UUID(as_uuid=True)), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), server_default="in_progress", nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("answers", pg.JSONB),
        sa.Column("correct_count", sa.SmallInteger),
        sa.Column("score_percent", sa.SmallInteger),
        sa.CheckConstraint("status IN ('in_progress','submitted','expired')", name="ck_practice_attempts_status_valid"),
        sa.CheckConstraint("deadline_at > started_at", name="ck_practice_attempts_deadline_after_start"),
        sa.CheckConstraint("cardinality(question_ids) > 0", name="ck_practice_attempts_has_questions"),
        sa.CheckConstraint("(status = 'in_progress') = (finished_at IS NULL)",
                           name="ck_practice_attempts_finished_matches_status"),
        sa.CheckConstraint("(status = 'in_progress') = (score_percent IS NULL) "
                           "AND (score_percent IS NULL) = (correct_count IS NULL)",
                           name="ck_practice_attempts_score_matches_status"),
        sa.CheckConstraint("score_percent IS NULL OR score_percent BETWEEN 0 AND 100",
                           name="ck_practice_attempts_score_range"),
        sa.CheckConstraint("correct_count IS NULL OR correct_count BETWEEN 0 AND cardinality(question_ids)",
                           name="ck_practice_attempts_correct_count_range"),
    )
    create_branch_index(op, "practice_attempts")
    op.create_index("ix_practice_attempts_learner_id", "practice_attempts", ["learner_id"])
    op.create_index("uq_practice_attempts_one_in_progress", "practice_attempts", ["learner_id"], unique=True,
                    postgresql_where=sa.text("status = 'in_progress' AND deleted_at IS NULL"))


def downgrade() -> None:
    op.drop_table("practice_attempts")
    op.drop_table("practice_questions")
    op.execute("DROP TRIGGER IF EXISTS trg_skill_ratings_lesson_guard ON skill_ratings")
    op.execute("DROP FUNCTION IF EXISTS progress_skill_rating_lesson_guard()")
    op.drop_table("skill_ratings")
