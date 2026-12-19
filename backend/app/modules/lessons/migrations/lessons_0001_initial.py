"""lessons: instructors, vehicles, lessons + exclusion constraints

Revision ID: lessons_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "lessons_0001"
down_revision = None
branch_labels = ("lessons",)
depends_on = ("courses_0001",)  # minimal: implies learners_0001 and core_0001

ACTIVE = "status IN ('scheduled','completed','no_show') AND deleted_at IS NULL"
IST = "Asia/Kolkata"


def upgrade() -> None:
    op.create_table(
        "instructors",
        *base_columns("instructors"),
        sa.Column("user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", name="fk_instructors_user_id_users")),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("gender", sa.String(10), nullable=False),
        sa.Column("licence_number", sa.String(40), nullable=False),
        sa.Column("licence_expires_on", sa.Date, nullable=False),
        sa.Column("teaches", pg.ARRAY(sa.String(20)), nullable=False),
        sa.Column("shift_start", sa.Time, nullable=False),
        sa.Column("shift_end", sa.Time, nullable=False),
        sa.Column("weekly_off", sa.SmallInteger),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.UniqueConstraint("user_id", name="uq_instructors_user_id"),
        sa.UniqueConstraint("id", "gender", name="uq_instructors_id_gender"),
        sa.CheckConstraint("gender IN ('female','male','other')", name="ck_instructors_gender_valid"),
        sa.CheckConstraint("shift_end > shift_start", name="ck_instructors_shift_order"),
        sa.CheckConstraint("weekly_off IS NULL OR weekly_off BETWEEN 0 AND 6", name="ck_instructors_weekly_off_valid"),
        sa.CheckConstraint("teaches <@ ARRAY['car','two_wheeler']::varchar[] AND cardinality(teaches) > 0",
                           name="ck_instructors_teaches_valid"),
    )
    create_branch_index(op, "instructors")

    op.create_table(
        "vehicles",
        *base_columns("vehicles"),
        sa.Column("registration_number", sa.String(20), nullable=False),
        sa.Column("make_model", sa.String(100), nullable=False),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("dual_control", sa.Boolean, server_default="false", nullable=False),
        sa.Column("transmission", sa.String(10), server_default="manual", nullable=False),
        sa.Column("insurance_expires_on", sa.Date, nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true", nullable=False),
        sa.UniqueConstraint("registration_number", name="uq_vehicles_registration_number"),
        sa.UniqueConstraint("id", "vehicle_type", name="uq_vehicles_id_vehicle_type"),
        sa.CheckConstraint("vehicle_type IN ('car','two_wheeler')", name="ck_vehicles_vehicle_type_valid"),
        sa.CheckConstraint("vehicle_type <> 'car' OR dual_control", name="ck_vehicles_car_dual_control"),
        sa.CheckConstraint("transmission IN ('manual','automatic')", name="ck_vehicles_transmission_valid"),
    )
    create_branch_index(op, "vehicles")

    op.create_table(
        "lessons",
        *base_columns("lessons"),
        sa.Column("enrollment_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_lessons_learner_id_learners"), nullable=False),
        sa.Column("course_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("instructor_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("instructor_gender", sa.String(10), nullable=False),
        sa.Column("requires_woman_instructor", sa.Boolean, nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer, nullable=False),
        sa.Column("block_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("block_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("slot", pg.TSTZRANGE, sa.Computed("tstzrange(block_start, block_end, '[)')", persisted=True)),
        sa.Column("pickup", sa.Boolean, server_default="false", nullable=False),
        sa.Column("pickup_address", sa.Text),
        sa.Column("status", sa.String(20), server_default="scheduled", nullable=False),
        sa.Column("covered_by_package", sa.Boolean, nullable=False),
        sa.Column("is_extra", sa.Boolean, server_default="false", nullable=False),
        sa.Column("price_paise", sa.Integer, nullable=False),
        sa.Column("consumed", sa.Boolean, server_default="false", nullable=False),
        sa.Column("refunded", sa.Boolean, server_default="false", nullable=False),
        sa.Column("flags", pg.ARRAY(sa.String(30)), server_default="{}", nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("cancellation_reason", sa.Text),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("instructor_notes", sa.Text),
        sa.ForeignKeyConstraint(["enrollment_id", "learner_id", "course_id"],
                                ["enrollments.id", "enrollments.learner_id", "enrollments.course_id"],
                                name="fk_lessons_enrollment_learner_course"),
        sa.ForeignKeyConstraint(["course_id", "vehicle_type"], ["courses.id", "courses.vehicle_type"],
                                name="fk_lessons_course_vehicle_type"),
        sa.ForeignKeyConstraint(["vehicle_id", "vehicle_type"], ["vehicles.id", "vehicles.vehicle_type"],
                                name="fk_lessons_vehicle_vehicle_type"),
        sa.ForeignKeyConstraint(["instructor_id", "instructor_gender"], ["instructors.id", "instructors.gender"],
                                name="fk_lessons_instructor_gender"),
        sa.CheckConstraint("NOT requires_woman_instructor OR instructor_gender = 'female'",
                           name="ck_lessons_woman_instructor_required"),
        sa.CheckConstraint(
            f"(starts_at AT TIME ZONE '{IST}')::date = (ends_at AT TIME ZONE '{IST}')::date "
            f"AND (starts_at AT TIME ZONE '{IST}')::time >= '06:00' "
            f"AND (ends_at AT TIME ZONE '{IST}')::time <= '20:00'", name="ck_lessons_operating_hours"),
        sa.CheckConstraint("ends_at = starts_at + make_interval(mins => duration_minutes)",
                           name="ck_lessons_duration_matches"),
        sa.CheckConstraint("block_start <= starts_at AND block_end >= ends_at", name="ck_lessons_block_covers_lesson"),
        sa.CheckConstraint("status IN ('scheduled','completed','cancelled','no_show')", name="ck_lessons_status_valid"),
        sa.CheckConstraint("price_paise >= 0", name="ck_lessons_price_non_negative"),
        sa.CheckConstraint("NOT (covered_by_package AND is_extra)", name="ck_lessons_extra_not_covered"),
        sa.CheckConstraint("pickup = (pickup_address IS NOT NULL)", name="ck_lessons_pickup_address_present"),
    )
    create_branch_index(op, "lessons")
    for col in ("enrollment_id", "learner_id", "instructor_id", "vehicle_id"):
        op.create_index(f"ix_lessons_{col}", "lessons", [col])
    op.create_index("ix_lessons_starts_at", "lessons", ["starts_at"])

    # The heart of double-booking prevention: no two active lessons may overlap for the
    # same instructor, vehicle or learner — enforced by PostgreSQL under any concurrency.
    for col, name in (("instructor_id", "ex_lessons_instructor_overlap"),
                      ("vehicle_id", "ex_lessons_vehicle_overlap"),
                      ("learner_id", "ex_lessons_learner_overlap")):
        op.execute(f"ALTER TABLE lessons ADD CONSTRAINT {name} EXCLUDE USING gist "
                   f"({col} WITH =, slot WITH &&) WHERE ({ACTIVE})")


def downgrade() -> None:
    op.drop_table("lessons")
    op.drop_table("vehicles")
    op.drop_table("instructors")
