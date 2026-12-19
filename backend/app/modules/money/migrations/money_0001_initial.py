"""money: ledger, govt fees, test release overrides, instructor pay configs

Revision ID: money_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "money_0001"
down_revision = None
branch_labels = ("money",)
# depends_on must be MINIMAL: list a revision only if no other listed revision already depends on it.
# Listing an ancestor too (e.g. lessons_0002 next to licence_0001) makes Alembic remove the same head
# twice (KeyError in update_to_step) or refuse upgrades with "overlaps".
depends_on = ("enquiries_0001", "licence_0001")  # minimal: together they imply every table money references


def upgrade() -> None:
    op.create_table(
        "govt_fee_charges",
        *base_columns("govt_fee_charges"),
        sa.Column("enrollment_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("enrollments.id", name="fk_govt_fee_charges_enrollment_id_enrollments"), nullable=False),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_govt_fee_charges_learner_id_learners"), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("amount_paise", sa.Integer, nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_govt_fee_charges_amount_positive"),
    )
    create_branch_index(op, "govt_fee_charges")
    op.create_index("ix_govt_fee_charges_enrollment_id", "govt_fee_charges", ["enrollment_id"])
    op.create_index("ix_govt_fee_charges_learner_id", "govt_fee_charges", ["learner_id"])

    op.create_table(
        "ledger_entries",
        *base_columns("ledger_entries"),
        sa.Column("enrollment_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("enrollments.id", name="fk_ledger_entries_enrollment_id_enrollments"), nullable=False),
        sa.Column("learner_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("learners.id", name="fk_ledger_entries_learner_id_learners"), nullable=False),
        sa.Column("entry_type", sa.String(20), nullable=False),
        sa.Column("amount_paise", sa.Integer, nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("reference", sa.String(120)),
        sa.Column("parent_entry_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("ledger_entries.id", name="fk_ledger_entries_parent_entry_id_ledger_entries")),
        sa.Column("approved_by_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", name="fk_ledger_entries_approved_by_id_users")),
        sa.Column("refund_reason", sa.Text),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("branch_id", "idempotency_key", name="uq_ledger_entries_branch_id_idempotency_key"),
        sa.CheckConstraint("entry_type IN ('payment','refund')", name="ck_ledger_entries_entry_type_valid"),
        sa.CheckConstraint("method IN ('cash','card','upi')", name="ck_ledger_entries_method_valid"),
        sa.CheckConstraint("amount_paise > 0", name="ck_ledger_entries_amount_positive"),
        sa.CheckConstraint(
            "(entry_type = 'payment' AND parent_entry_id IS NULL AND approved_by_id IS NULL AND refund_reason IS NULL) OR "
            "(entry_type = 'refund' AND parent_entry_id IS NOT NULL AND approved_by_id IS NOT NULL "
            "AND refund_reason IS NOT NULL AND length(trim(refund_reason)) >= 3)",
            name="ck_ledger_entries_refund_fields_required",
        ),
    )
    create_branch_index(op, "ledger_entries")
    op.create_index("ix_ledger_entries_enrollment_id", "ledger_entries", ["enrollment_id"])
    op.create_index("ix_ledger_entries_learner_id", "ledger_entries", ["learner_id"])
    op.create_index("ix_ledger_entries_parent_entry_id", "ledger_entries", ["parent_entry_id"])

    # Append-only enforcement on ledger_entries at the database level
    op.execute(
        """
        CREATE FUNCTION money_ledger_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'ledger_entries is append-only; updates and deletes are forbidden';
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER tr_ledger_entries_no_update
            BEFORE UPDATE ON ledger_entries
            FOR EACH ROW EXECUTE FUNCTION money_ledger_append_only();

        CREATE TRIGGER tr_ledger_entries_no_delete
            BEFORE DELETE ON ledger_entries
            FOR EACH ROW EXECUTE FUNCTION money_ledger_append_only();
        """
    )

    op.create_table(
        "test_release_overrides",
        *base_columns("test_release_overrides"),
        sa.Column("enrollment_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("enrollments.id", name="fk_test_release_overrides_enrollment_id_enrollments"), nullable=False),
        sa.Column("approved_by_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", name="fk_test_release_overrides_approved_by_id_users"), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.CheckConstraint("length(trim(reason)) >= 3", name="ck_test_release_overrides_reason_non_empty"),
    )
    create_branch_index(op, "test_release_overrides")
    op.create_index("ix_test_release_overrides_enrollment_id", "test_release_overrides", ["enrollment_id"])

    op.create_table(
        "instructor_pay_configs",
        *base_columns("instructor_pay_configs"),
        sa.Column("instructor_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("instructors.id", name="fk_instructor_pay_configs_instructor_id_instructors"), nullable=False),
        sa.Column("rate_per_lesson_paise", sa.Integer, server_default="25000", nullable=False),
        sa.Column("include_late_cancel", sa.Boolean, server_default="false", nullable=False),
        sa.Column("include_no_show", sa.Boolean, server_default="false", nullable=False),
        sa.UniqueConstraint("instructor_id", name="uq_instructor_pay_configs_instructor_id"),
        sa.CheckConstraint("rate_per_lesson_paise > 0", name="ck_instructor_pay_configs_rate_positive"),
    )
    create_branch_index(op, "instructor_pay_configs")


def downgrade() -> None:
    op.drop_table("instructor_pay_configs")
    op.drop_table("test_release_overrides")
    op.execute("DROP TRIGGER IF EXISTS tr_ledger_entries_no_delete ON ledger_entries;")
    op.execute("DROP TRIGGER IF EXISTS tr_ledger_entries_no_update ON ledger_entries;")
    op.execute("DROP FUNCTION IF EXISTS money_ledger_append_only();")
    op.drop_table("ledger_entries")
    op.drop_table("govt_fee_charges")
