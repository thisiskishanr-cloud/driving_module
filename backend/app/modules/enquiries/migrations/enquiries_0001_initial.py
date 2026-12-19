"""enquiries: enquiries, learner_documents

Revision ID: enquiries_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "enquiries_0001"
down_revision = None
branch_labels = ("enquiries",)
depends_on = ("core_0001", "learners_0001", "courses_0001", "lessons_0001")


def upgrade() -> None:
    op.create_table(
        "enquiries",
        *base_columns("enquiries"),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column(
            "course_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("courses.id", name="fk_enquiries_course_id_courses"),
            nullable=False,
        ),
        sa.Column("preferred_time", sa.String(200)),
        sa.Column("pickup_needed", sa.Boolean, server_default="false", nullable=False),
        sa.Column("pickup_address", sa.Text),
        sa.Column("woman_instructor_preference", sa.String(20), server_default="none", nullable=False),
        sa.Column("consent_to_message", sa.Boolean, server_default="false", nullable=False),
        sa.Column("status", sa.String(20), server_default="new", nullable=False),
        sa.Column("lost_reason", sa.Text),
        sa.Column("notes", sa.Text),
        sa.Column("gender", sa.String(10)),
        sa.Column("email", sa.String(254)),
        sa.Column("date_of_birth", sa.Date),
        sa.Column("address", sa.Text),
        sa.Column(
            "learner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("learners.id", name="fk_enquiries_learner_id_learners"),
        ),
        sa.Column(
            "enrollment_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("enrollments.id", name="fk_enquiries_enrollment_id_enrollments"),
        ),
        sa.Column(
            "trial_lesson_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("lessons.id", name="fk_enquiries_trial_lesson_id_lessons"),
        ),
        sa.Column("converted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("source IN ('call','walk_in','whatsapp')", name="ck_enquiries_source_valid"),
        sa.CheckConstraint(
            "woman_instructor_preference IN ('required','preferred','none')",
            name="ck_enquiries_woman_pref_valid",
        ),
        sa.CheckConstraint(
            "status IN ('new','contacted','trial_booked','enrolled','lost')",
            name="ck_enquiries_status_valid",
        ),
        sa.CheckConstraint(
            "status <> 'lost' OR (lost_reason IS NOT NULL AND length(trim(lost_reason)) > 0)",
            name="ck_enquiries_lost_reason_required",
        ),
        sa.CheckConstraint(
            "gender IS NULL OR gender IN ('female','male','other')",
            name="ck_enquiries_gender_valid",
        ),
    )
    create_branch_index(op, "enquiries")
    op.create_index("ix_enquiries_phone", "enquiries", ["phone"])
    op.create_index("ix_enquiries_course_id", "enquiries", ["course_id"])
    op.create_index("ix_enquiries_learner_id", "enquiries", ["learner_id"])
    op.create_index("ix_enquiries_enrollment_id", "enquiries", ["enrollment_id"])
    op.create_index(
        "uq_enquiries_open_phone",
        "enquiries",
        ["branch_id", "phone"],
        unique=True,
        postgresql_where=sa.text("status IN ('new','contacted','trial_booked') AND deleted_at IS NULL"),
    )

    op.create_table(
        "learner_documents",
        *base_columns("learner_documents"),
        sa.Column(
            "learner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("learners.id", name="fk_learner_documents_learner_id_learners"),
            nullable=False,
        ),
        sa.Column("doc_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text),
        sa.UniqueConstraint("learner_id", "doc_type", name="uq_learner_documents_learner_id_doc_type"),
        sa.CheckConstraint("doc_type IN ('id_proof','address_proof','photos')",
                           name="ck_learner_documents_doc_type_valid"),
        sa.CheckConstraint("status IN ('pending','collected')", name="ck_learner_documents_status_valid"),
        sa.CheckConstraint(
            "(status = 'collected') = (collected_at IS NOT NULL)",
            name="ck_learner_documents_collected_at_matches_status",
        ),
    )
    create_branch_index(op, "learner_documents")
    op.create_index("ix_learner_documents_learner_id", "learner_documents", ["learner_id"])


def downgrade() -> None:
    op.drop_table("learner_documents")
    op.drop_table("enquiries")
