"""progress: learner_reports

Revision ID: progress_0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "progress_0002"
down_revision = "progress_0001"
branch_labels = ()
depends_on = ()


def upgrade() -> None:
    op.create_table(
        "learner_reports",
        *base_columns("learner_reports"),
        sa.Column(
            "learner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("learners.id", name="fk_learner_reports_learner_id_learners"),
            nullable=False,
        ),
        sa.Column(
            "instructor_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("instructors.id", name="fk_learner_reports_instructor_id_instructors"),
            nullable=False,
        ),
        sa.Column(
            "lesson_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("lessons.id", name="fk_learner_reports_lesson_id_lessons"),
        ),
        sa.Column("lesson_date", sa.Date),
        sa.Column("lesson_type", sa.String(30)),
        sa.Column("skill_assessments", pg.JSONB, server_default="{}", nullable=False),
        sa.Column("strengths", sa.Text),
        sa.Column("improvement_areas", sa.Text),
        sa.Column("observed_difficulties", sa.Text),
        sa.Column("additional_practice_skills", sa.Text),
        sa.Column("next_lesson_recommendations", sa.Text),
        sa.Column("overall_rating", sa.SmallInteger),
        sa.Column("learning_progress", sa.String(100)),
        sa.Column("instructor_remarks", sa.Text),
        sa.Column("report_status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("report_status IN ('draft','submitted')", name="ck_learner_reports_report_status_valid"),
        sa.CheckConstraint(
            "overall_rating IS NULL OR overall_rating BETWEEN 1 AND 5",
            name="ck_learner_reports_overall_rating_range",
        ),
        sa.CheckConstraint(
            "(report_status = 'submitted') = (submitted_at IS NOT NULL)",
            name="ck_learner_reports_submitted_at_matches_status",
        ),
        sa.CheckConstraint(
            "report_status <> 'submitted' OR overall_rating IS NOT NULL",
            name="ck_learner_reports_submitted_requires_overall_rating",
        ),
    )
    create_branch_index(op, "learner_reports")
    op.create_index("ix_learner_reports_learner_id", "learner_reports", ["learner_id"])
    op.create_index("ix_learner_reports_instructor_id", "learner_reports", ["instructor_id"])
    op.create_index("ix_learner_reports_lesson_id", "learner_reports", ["lesson_id"])


def downgrade() -> None:
    op.drop_table("learner_reports")
