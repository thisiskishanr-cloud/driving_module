"""learners: learners + learner_notifications

Revision ID: learners_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "learners_0001"
down_revision = None
branch_labels = ("learners",)
depends_on = ("core_0001",)


def upgrade() -> None:
    op.create_table(
        "learners",
        *base_columns("learners"),
        sa.Column("user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", name="fk_learners_user_id_users")),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("email", sa.String(254)),
        sa.Column("gender", sa.String(10), nullable=False),
        sa.Column("date_of_birth", sa.Date),
        sa.Column("address", sa.Text),
        sa.Column("learner_licence_number", sa.String(40)),
        sa.Column("requires_woman_instructor", sa.Boolean, server_default="false", nullable=False),
        sa.Column("prefers_woman_instructor", sa.Boolean, server_default="false", nullable=False),
        sa.Column("notes", sa.Text),
        sa.Column("course_review_rating", sa.Integer),
        sa.Column("course_review_text", sa.Text),
        sa.Column("course_review_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", name="uq_learners_user_id"),
        sa.CheckConstraint("gender IN ('female','male','other')", name="ck_learners_gender_valid"),
    )
    create_branch_index(op, "learners")

    op.create_table(
        "learner_notifications",
        *base_columns("learner_notifications"),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_learner_notifications_learner_id_learners"), nullable=False),
        sa.Column("event_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("related_id", pg.UUID(as_uuid=True)),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("event_id", name="uq_learner_notifications_event_id"),
    )
    create_branch_index(op, "learner_notifications")
    op.create_index("ix_learner_notifications_learner_id", "learner_notifications", ["learner_id"])


def downgrade() -> None:
    op.drop_table("learner_notifications")
    op.drop_table("learners")
