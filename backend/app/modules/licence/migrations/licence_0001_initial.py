"""licence: licence cases, test attempts, extra-lesson suggestions, expiry alerts

Revision ID: licence_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "licence_0001"
down_revision = None
branch_labels = ("licence",)
depends_on = ("core_0001", "learners_0001", "courses_0001", "lessons_0002", "progress_0001")

# A test attempt's date must lie inside its case's LL window, whatever wrote the row.
WINDOW_GUARD = """
CREATE FUNCTION licence_test_attempt_window_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c RECORD;
BEGIN
    SELECT earliest_test_date, ll_expiry_date INTO c FROM licence_cases WHERE id = NEW.case_id;
    IF c.earliest_test_date IS NULL OR NEW.test_date < c.earliest_test_date
       OR NEW.test_date > c.ll_expiry_date THEN
        RAISE EXCEPTION 'test date % is outside the learner licence window [%, %]',
            NEW.test_date, c.earliest_test_date, c.ll_expiry_date
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_licence_test_attempts_within_ll_window';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_licence_test_attempts_window
    BEFORE INSERT OR UPDATE OF test_date, case_id ON licence_test_attempts
    FOR EACH ROW EXECUTE FUNCTION licence_test_attempt_window_guard();
"""


def upgrade() -> None:
    op.create_table(
        "licence_cases",
        *base_columns("licence_cases"),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_licence_cases_learner_id_learners"), nullable=False),
        sa.Column("enrollment_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("enrollments.id", name="fk_licence_cases_enrollment_id_enrollments"), nullable=False),
        sa.Column("vehicle_class", sa.String(20), nullable=False),
        sa.Column("status", sa.String(30), server_default="ll_applied", nullable=False),
        sa.Column("applied_on", sa.Date, nullable=False),
        sa.Column("application_number", sa.String(40)),
        sa.Column("ll_number", sa.String(40)),
        sa.Column("ll_issue_date", sa.Date),
        sa.Column("earliest_test_date", sa.Date, sa.Computed("ll_issue_date + 30", persisted=True)),
        sa.Column("ll_expiry_date", sa.Date,
                  sa.Computed("(ll_issue_date + interval '6 months')::date", persisted=True)),
        sa.Column("retest_not_before", sa.Date),
        sa.Column("dl_number", sa.String(40)),
        sa.Column("passed_on", sa.Date),
        sa.UniqueConstraint("enrollment_id", name="uq_licence_cases_enrollment_id"),
        sa.CheckConstraint(
            "status IN ('ll_applied','ll_issued','test_booked','awaiting_verification','failed','passed')",
            name="ck_licence_cases_status_valid"),
        sa.CheckConstraint("vehicle_class IN ('car','two_wheeler')", name="ck_licence_cases_vehicle_class_valid"),
        sa.CheckConstraint("(ll_number IS NULL) = (ll_issue_date IS NULL)", name="ck_licence_cases_ll_fields_together"),
        sa.CheckConstraint("status = 'll_applied' OR ll_issue_date IS NOT NULL",
                           name="ck_licence_cases_issued_before_test"),
        sa.CheckConstraint("ll_issue_date IS NULL OR ll_issue_date >= applied_on",
                           name="ck_licence_cases_issued_after_applied"),
        sa.CheckConstraint("status <> 'passed' OR (dl_number IS NOT NULL AND passed_on IS NOT NULL)",
                           name="ck_licence_cases_passed_has_dl"),
    )
    create_branch_index(op, "licence_cases")
    op.create_index("ix_licence_cases_learner_id", "licence_cases", ["learner_id"])

    op.create_table(
        "licence_test_attempts",
        *base_columns("licence_test_attempts"),
        sa.Column("case_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("licence_cases.id", name="fk_licence_test_attempts_case_id_licence_cases"),
                  nullable=False),
        sa.Column("attempt_no", sa.SmallInteger, nullable=False),
        sa.Column("lesson_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("lessons.id", name="fk_licence_test_attempts_lesson_id_lessons"), nullable=False),
        sa.Column("vehicle_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("vehicles.id", name="fk_licence_test_attempts_vehicle_id_vehicles"), nullable=False),
        sa.Column("test_date", sa.Date, nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.String(10), server_default="pending", nullable=False),
        sa.Column("document_reference", sa.String(100)),
        sa.Column("result_notes", sa.Text),
        sa.Column("recorded_by", pg.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", name="fk_licence_test_attempts_recorded_by_users")),
        sa.Column("recorded_at", sa.DateTime(timezone=True)),
        sa.Column("verified_by", pg.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", name="fk_licence_test_attempts_verified_by_users")),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("learner_reported_result", sa.String(10)),
        sa.Column("learner_reported_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("cancellation_reason", sa.Text),
        sa.UniqueConstraint("case_id", "attempt_no", name="uq_licence_test_attempts_case_id_attempt_no"),
        sa.UniqueConstraint("lesson_id", name="uq_licence_test_attempts_lesson_id"),
        sa.CheckConstraint("result IN ('pending','pass','fail','absent')",
                           name="ck_licence_test_attempts_result_valid"),
        sa.CheckConstraint(
            "(result = 'pending') = (recorded_at IS NULL) AND (recorded_at IS NULL) = (recorded_by IS NULL) "
            "AND (result = 'pending' OR document_reference IS NOT NULL)",
            name="ck_licence_test_attempts_result_recorded"),
        sa.CheckConstraint("(verified_at IS NULL) = (verified_by IS NULL)",
                           name="ck_licence_test_attempts_verified_fields_together"),
        sa.CheckConstraint("verified_at IS NULL OR result = 'pass'", name="ck_licence_test_attempts_verify_pass_only"),
        sa.CheckConstraint("verified_by IS NULL OR verified_by <> recorded_by",
                           name="ck_licence_test_attempts_four_eyes"),
        sa.CheckConstraint("cancelled_at IS NULL OR result = 'pending'",
                           name="ck_licence_test_attempts_cancel_only_pending"),
        sa.CheckConstraint("learner_reported_result IS NULL OR learner_reported_result IN ('pass','fail')",
                           name="ck_licence_test_attempts_learner_report_valid"),
    )
    create_branch_index(op, "licence_test_attempts")
    op.create_index("ix_licence_test_attempts_case_id", "licence_test_attempts", ["case_id"])
    op.create_index("uq_licence_test_attempts_one_open", "licence_test_attempts", ["case_id"], unique=True,
                    postgresql_where=sa.text("result = 'pending' AND cancelled_at IS NULL AND deleted_at IS NULL"))
    op.execute(WINDOW_GUARD)

    op.create_table(
        "licence_expiry_alerts",
        *base_columns("licence_expiry_alerts"),
        sa.Column("case_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("licence_cases.id", name="fk_licence_expiry_alerts_case_id_licence_cases"),
                  nullable=False),
        sa.Column("threshold_days", sa.SmallInteger, nullable=False),
        sa.Column("ll_expiry_date", sa.Date, nullable=False),
        sa.Column("days_left", sa.SmallInteger, nullable=False),
        sa.Column("sent_on", sa.Date, nullable=False),
        sa.UniqueConstraint("case_id", "threshold_days", "ll_expiry_date",
                            name="uq_licence_expiry_alerts_case_id_threshold_days_ll_expiry_date"),
        sa.CheckConstraint("threshold_days IN (30, 7, 1)", name="ck_licence_expiry_alerts_threshold_valid"),
        sa.CheckConstraint("days_left BETWEEN 0 AND threshold_days",
                           name="ck_licence_expiry_alerts_days_left_within_threshold"),
    )
    create_branch_index(op, "licence_expiry_alerts")
    op.create_index("ix_licence_expiry_alerts_case_id", "licence_expiry_alerts", ["case_id"])

    op.create_table(
        "licence_suggestions",
        *base_columns("licence_suggestions"),
        sa.Column("case_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("licence_cases.id", name="fk_licence_suggestions_case_id_licence_cases"),
                  nullable=False),
        sa.Column("attempt_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("licence_test_attempts.id",
                                name="fk_licence_suggestions_attempt_id_licence_test_attempts"),
                  nullable=False),
        sa.Column("suggested_lessons", sa.SmallInteger, nullable=False),
        sa.Column("focus_skills", pg.ARRAY(sa.String(20)), server_default="{}", nullable=False),
        sa.Column("retest_not_before", sa.Date, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.UniqueConstraint("attempt_id", name="uq_licence_suggestions_attempt_id"),
        sa.CheckConstraint("suggested_lessons BETWEEN 1 AND 10",
                           name="ck_licence_suggestions_suggested_lessons_range"),
    )
    create_branch_index(op, "licence_suggestions")
    op.create_index("ix_licence_suggestions_case_id", "licence_suggestions", ["case_id"])


def downgrade() -> None:
    op.drop_table("licence_suggestions")
    op.drop_table("licence_expiry_alerts")
    op.execute("DROP TRIGGER IF EXISTS trg_licence_test_attempts_window ON licence_test_attempts")
    op.execute("DROP FUNCTION IF EXISTS licence_test_attempt_window_guard()")
    op.drop_table("licence_test_attempts")
    op.drop_table("licence_cases")
