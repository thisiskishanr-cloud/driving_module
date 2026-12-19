"""courses: courses + enrollments

Revision ID: courses_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "courses_0001"
down_revision = None
branch_labels = ("courses",)
depends_on = ("learners_0001",)  # minimal: learners_0001 already implies core_0001


def upgrade() -> None:
    op.create_table(
        "courses",
        *base_columns("courses"),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("billing_mode", sa.String(20), nullable=False),
        sa.Column("lesson_count", sa.Integer),
        sa.Column("lesson_minutes", sa.Integer, nullable=False),
        sa.Column("package_price_paise", sa.Integer),
        sa.Column("per_lesson_price_paise", sa.Integer),
        sa.Column("extra_lesson_price_paise", sa.Integer, nullable=False),
        sa.Column("includes_licence_test", sa.Boolean, server_default="false", nullable=False),
        sa.Column("max_upcoming_bookings", sa.Integer, server_default="4", nullable=False),
        sa.Column("max_lessons_per_day", sa.Integer, server_default="1", nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.UniqueConstraint("branch_id", "code", name="uq_courses_branch_id_code"),
        sa.UniqueConstraint("id", "vehicle_type", name="uq_courses_id_vehicle_type"),
        sa.CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="ck_courses_vehicle_type_valid"),
        sa.CheckConstraint(
            "(billing_mode = 'package' AND lesson_count > 0 AND package_price_paise >= 0 "
            "AND per_lesson_price_paise IS NULL) OR "
            "(billing_mode = 'per_lesson' AND lesson_count IS NULL AND package_price_paise IS NULL "
            "AND per_lesson_price_paise >= 0)", name="ck_courses_billing_shape"),
        sa.CheckConstraint("lesson_minutes BETWEEN 15 AND 180 AND lesson_minutes % 15 = 0",
                           name="ck_courses_lesson_minutes_valid"),
        sa.CheckConstraint("extra_lesson_price_paise >= 0", name="ck_courses_extra_price_non_negative"),
        sa.CheckConstraint("max_upcoming_bookings > 0 AND max_lessons_per_day > 0", name="ck_courses_caps_positive"),
    )
    create_branch_index(op, "courses")

    op.create_table(
        "enrollments",
        *base_columns("enrollments"),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_enrollments_learner_id_learners"), nullable=False),
        sa.Column("course_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("courses.id", name="fk_enrollments_course_id_courses"), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("package_price_paise", sa.Integer),
        sa.Column("lessons_included", sa.Integer),
        sa.Column("lessons_reserved", sa.Integer, server_default="0", nullable=False),
        sa.Column("lessons_consumed", sa.Integer, server_default="0", nullable=False),
        sa.Column("course_completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("id", "learner_id", "course_id", name="uq_enrollments_id_learner_id_course_id"),
        sa.CheckConstraint("status IN ('active','completed','cancelled')", name="ck_enrollments_status_valid"),
        sa.CheckConstraint("lessons_reserved >= 0 AND lessons_consumed >= 0",
                           name="ck_enrollments_counters_non_negative"),
        sa.CheckConstraint("lessons_included IS NULL OR lessons_reserved + lessons_consumed <= lessons_included",
                           name="ck_enrollments_package_not_overdrawn"),
    )
    create_branch_index(op, "enrollments")
    op.create_index("ix_enrollments_learner_id", "enrollments", ["learner_id"])
    op.create_index("ix_enrollments_course_id", "enrollments", ["course_id"])
    op.create_index("uq_enrollments_one_active_per_course", "enrollments", ["learner_id", "course_id"], unique=True,
                    postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"))


def downgrade() -> None:
    op.drop_table("enrollments")
    op.drop_table("courses")
