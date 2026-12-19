"""fleet: vehicle papers/service/fuel/fines, instructor absences, waitlist, office queue

Revision ID: fleet_0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from app.core.migration_helpers import base_columns, create_branch_index

revision = "fleet_0001"
down_revision = None
branch_labels = ("fleet",)
depends_on = ("lessons_0002",)  # minimal: implies courses, learners and core

IST = "Asia/Kolkata"

# The database refuses a scheduled lesson on an unusable vehicle or an absent instructor, whatever
# wrote the row: the scheduling service checks the same rules first (better messages), and the
# lesson exclusion constraints stay the guarantee against double booking.
LESSON_GUARD = f"""
CREATE FUNCTION fleet_lesson_resource_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    d date := (NEW.starts_at AT TIME ZONE '{IST}')::date;
    v RECORD;
    p RECORD;
BEGIN
    IF NEW.status <> 'scheduled' OR NEW.deleted_at IS NOT NULL THEN
        RETURN NEW;
    END IF;
    IF NEW.vehicle_id IS NOT NULL THEN
        SELECT insurance_expires_on INTO v FROM vehicles WHERE id = NEW.vehicle_id;
        IF v.insurance_expires_on < d THEN
            RAISE EXCEPTION 'vehicle % insurance expired on %', NEW.vehicle_id, v.insurance_expires_on
                USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_vehicle_insurance_valid';
        END IF;
        SELECT * INTO p FROM vehicle_fleet_profiles WHERE vehicle_id = NEW.vehicle_id AND deleted_at IS NULL;
        IF FOUND THEN
            IF p.status <> 'available' THEN
                RAISE EXCEPTION 'vehicle % is %', NEW.vehicle_id, p.status
                    USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_vehicle_available';
            END IF;
            IF p.fitness_expires_on < d THEN
                RAISE EXCEPTION 'vehicle % fitness certificate expired on %', NEW.vehicle_id, p.fitness_expires_on
                    USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_vehicle_fitness_valid';
            END IF;
            IF p.puc_expires_on < d THEN
                RAISE EXCEPTION 'vehicle % PUC certificate expired on %', NEW.vehicle_id, p.puc_expires_on
                    USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_vehicle_puc_valid';
            END IF;
            IF p.service_due_on <= d OR p.odometer_km >= p.service_due_km THEN
                RAISE EXCEPTION 'vehicle % service due (% / % km, odometer % km)', NEW.vehicle_id,
                    p.service_due_on, p.service_due_km, p.odometer_km
                    USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_vehicle_service_not_due';
            END IF;
        END IF;
    END IF;
    IF EXISTS (SELECT 1 FROM instructor_absences a
               WHERE a.instructor_id = NEW.instructor_id AND a.deleted_at IS NULL
                 AND a.period && tstzrange(NEW.block_start, NEW.block_end, '[)')) THEN
        RAISE EXCEPTION 'instructor % is absent during this lesson', NEW.instructor_id
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_instructor_present';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_fleet_lessons_resource_guard
    BEFORE INSERT OR UPDATE OF vehicle_id, instructor_id, block_start, block_end ON lessons
    FOR EACH ROW EXECUTE FUNCTION fleet_lesson_resource_guard();
"""

FUEL_GUARD = """
CREATE FUNCTION fleet_fuel_odometer_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM fuel_logs f WHERE f.vehicle_id = NEW.vehicle_id AND f.id <> NEW.id
               AND f.deleted_at IS NULL AND f.odometer_km > NEW.odometer_km) THEN
        RAISE EXCEPTION 'odometer % km is below an earlier fuel entry', NEW.odometer_km
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_fuel_logs_odometer_monotonic';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_fleet_fuel_odometer
    BEFORE INSERT OR UPDATE OF odometer_km, vehicle_id ON fuel_logs
    FOR EACH ROW EXECUTE FUNCTION fleet_fuel_odometer_guard();
"""

# A fine may only name a lesson that held this vehicle at that instant (its blocking window, or
# the driven part of a lesson interrupted by a breakdown). Nothing is attributed by guesswork.
FINE_GUARD = """
CREATE FUNCTION fleet_fine_attribution_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.lesson_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM lessons l
        WHERE l.id = NEW.lesson_id AND l.vehicle_id = NEW.vehicle_id AND l.instructor_id = NEW.instructor_id
          AND l.deleted_at IS NULL
          AND ((l.status IN ('scheduled','completed','no_show')
                AND NEW.occurred_at >= l.block_start AND NEW.occurred_at < l.block_end)
            OR (l.status = 'cancelled' AND 'INTERRUPTED' = ANY(l.flags)
                AND NEW.occurred_at >= l.starts_at AND NEW.occurred_at < l.cancelled_at))) THEN
        RAISE EXCEPTION 'lesson % did not have vehicle % at %', NEW.lesson_id, NEW.vehicle_id, NEW.occurred_at
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_fines_lesson_matches_vehicle_time';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_fleet_fine_attribution
    BEFORE INSERT OR UPDATE OF lesson_id, vehicle_id, occurred_at, instructor_id ON fines
    FOR EACH ROW EXECUTE FUNCTION fleet_fine_attribution_guard();
"""


def _uuid_fk(name: str, table: str, ref: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, pg.UUID(as_uuid=True),
                     sa.ForeignKey(f"{ref}.id", name=f"fk_{table}_{name}_{ref}"), nullable=nullable)


def upgrade() -> None:

    t = "vehicle_fleet_profiles"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("vehicle_id", t, "vehicles", nullable=False),
        sa.Column("fitness_expires_on", sa.Date, nullable=False),
        sa.Column("puc_expires_on", sa.Date, nullable=False),
        sa.Column("service_due_on", sa.Date, nullable=False),
        sa.Column("service_due_km", sa.Integer, nullable=False),
        sa.Column("odometer_km", sa.Integer, server_default="0", nullable=False),
        sa.Column("last_serviced_on", sa.Date),
        sa.Column("status", sa.String(20), server_default="available", nullable=False),
        sa.Column("unavailable_since", sa.DateTime(timezone=True)),
        sa.Column("unavailable_reason", sa.Text),
        sa.UniqueConstraint("vehicle_id", name=f"uq_{t}_vehicle_id"),
        sa.CheckConstraint("odometer_km >= 0", name=f"ck_{t}_odometer_non_negative"),
        sa.CheckConstraint("service_due_km > 0", name=f"ck_{t}_service_due_km_positive"),
        sa.CheckConstraint("status IN ('available','broken_down')", name=f"ck_{t}_status_valid"),
        sa.CheckConstraint("(status = 'available') = (unavailable_since IS NULL)",
                           name=f"ck_{t}_unavailable_since_matches"),
    )
    create_branch_index(op, t)

    t = "fuel_logs"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("vehicle_id", t, "vehicles", nullable=False),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("litres", sa.Numeric(7, 2), nullable=False),
        sa.Column("odometer_km", sa.Integer, nullable=False),
        sa.Column("amount_paise", sa.Integer, nullable=False),
        sa.Column("km_since_last", sa.Integer),
        sa.Column("km_per_litre", sa.Numeric(6, 2)),
        sa.Column("anomaly", sa.Boolean, server_default="false", nullable=False),
        sa.Column("anomaly_reason", sa.Text),
        sa.CheckConstraint("litres > 0", name=f"ck_{t}_litres_positive"),
        sa.CheckConstraint("odometer_km > 0", name=f"ck_{t}_odometer_positive"),
        sa.CheckConstraint("amount_paise >= 0", name=f"ck_{t}_amount_non_negative"),
        sa.CheckConstraint("km_since_last IS NULL OR km_since_last >= 0", name=f"ck_{t}_distance_non_negative"),
        sa.CheckConstraint("anomaly = (anomaly_reason IS NOT NULL)", name=f"ck_{t}_anomaly_reason_present"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_vehicle_id", t, ["vehicle_id"])

    t = "fines"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("vehicle_id", t, "vehicles", nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_paise", sa.Integer, nullable=False),
        sa.Column("offence", sa.String(200), nullable=False),
        sa.Column("challan_number", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        _uuid_fk("lesson_id", t, "lessons"),
        _uuid_fk("instructor_id", t, "instructors"),
        _uuid_fk("learner_id", t, "learners"),
        sa.UniqueConstraint("challan_number", name=f"uq_{t}_challan_number"),
        sa.CheckConstraint("amount_paise > 0", name=f"ck_{t}_amount_positive"),
        sa.CheckConstraint("status IN ('attributed','unattributed')", name=f"ck_{t}_status_valid"),
        sa.CheckConstraint("(status = 'attributed') = (lesson_id IS NOT NULL)", name=f"ck_{t}_attributed_has_lesson"),
        sa.CheckConstraint("(lesson_id IS NULL) = (instructor_id IS NULL)",
                           name=f"ck_{t}_lesson_and_instructor_together"),
        sa.CheckConstraint("lesson_id IS NOT NULL OR learner_id IS NULL", name=f"ck_{t}_learner_needs_lesson"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_vehicle_id", t, ["vehicle_id"])

    t = "instructor_absences"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("instructor_id", t, "instructors", nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("period", pg.TSTZRANGE, sa.Computed("tstzrange(starts_at, ends_at, '[)')", persisted=True)),
        sa.CheckConstraint("ends_at > starts_at", name=f"ck_{t}_period_order"),
        pg.ExcludeConstraint(("instructor_id", "="), ("period", "&&"), name=f"ex_{t}_overlap",
                             using="gist", where=sa.text("deleted_at IS NULL")),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_instructor_id", t, ["instructor_id"])

    t = "lesson_interruptions"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("lesson_id", t, "lessons", nullable=False),
        _uuid_fk("vehicle_id", t, "vehicles", nullable=False),
        _uuid_fk("learner_id", t, "learners", nullable=False),
        _uuid_fk("enrollment_id", t, "enrollments", nullable=False),
        sa.Column("interrupted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minutes_driven", sa.Integer, nullable=False),
        sa.Column("minutes_credited", sa.Integer, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.UniqueConstraint("lesson_id", name=f"uq_{t}_lesson_id"),
        sa.CheckConstraint("minutes_driven >= 0 AND minutes_credited > 0", name=f"ck_{t}_minutes_valid"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_learner_id", t, ["learner_id"])

    t = "office_queue_items"
    op.create_table(
        t, *base_columns(t),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("detail", sa.Text, nullable=False),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        _uuid_fk("vehicle_id", t, "vehicles"),
        _uuid_fk("instructor_id", t, "instructors"),
        _uuid_fk("lesson_id", t, "lessons"),
        _uuid_fk("fine_id", t, "fines"),
        sa.Column("due_on", sa.Date),
        sa.Column("status", sa.String(10), server_default="open", nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_by", pg.UUID(as_uuid=True)),
        sa.Column("resolution", sa.Text),
        sa.UniqueConstraint("dedupe_key", name=f"uq_{t}_dedupe_key"),
        sa.CheckConstraint("kind IN ('vehicle_breakdown','instructor_unavailable','fine_unattributed',"
                           "'fuel_anomaly','paper_due','service_due')", name=f"ck_{t}_kind_valid"),
        sa.CheckConstraint("severity IN ('info','warning','critical')", name=f"ck_{t}_severity_valid"),
        sa.CheckConstraint("status IN ('open','resolved')", name=f"ck_{t}_status_valid"),
        sa.CheckConstraint("(status = 'resolved') = (resolved_at IS NOT NULL AND resolution IS NOT NULL)",
                           name=f"ck_{t}_resolution_recorded"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_status", t, ["status"])
    op.create_index(f"ix_{t}_lesson_id", t, ["lesson_id"])

    t = "waitlist_entries"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("learner_id", t, "learners", nullable=False),
        _uuid_fk("enrollment_id", t, "enrollments", nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lesson_type", sa.String(20), server_default="on_road", nullable=False),
        sa.Column("status", sa.String(20), server_default="waiting", nullable=False),
        _uuid_fk("lesson_id", t, "lessons"),
        sa.Column("seq", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.UniqueConstraint("seq", name=f"uq_{t}_seq"),
        sa.CheckConstraint("status IN ('waiting','offered','booked','withdrawn','expired')",
                           name=f"ck_{t}_status_valid"),
        sa.CheckConstraint("lesson_type IN ('on_road','theory','simulator')", name=f"ck_{t}_lesson_type_valid"),
        sa.CheckConstraint("(status = 'booked') = (lesson_id IS NOT NULL)", name=f"ck_{t}_booked_has_lesson"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_learner_id", t, ["learner_id"])
    op.create_index(f"ix_{t}_starts_at", t, ["starts_at"])
    op.create_index("uq_waitlist_entries_live", t, ["enrollment_id", "starts_at"], unique=True,
                    postgresql_where=sa.text("status IN ('waiting','offered') AND deleted_at IS NULL"))

    t = "waitlist_offers"
    op.create_table(
        t, *base_columns(t),
        _uuid_fk("entry_id", t, "waitlist_entries", nullable=False),
        _uuid_fk("learner_id", t, "learners", nullable=False),
        _uuid_fk("source_lesson_id", t, "lessons", nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        _uuid_fk("instructor_id", t, "instructors", nullable=False),
        _uuid_fk("vehicle_id", t, "vehicles"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), server_default="open", nullable=False),
        _uuid_fk("lesson_id", t, "lessons"),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("lesson_id", name=f"uq_{t}_lesson_id"),
        sa.UniqueConstraint("source_lesson_id", "entry_id", name=f"uq_{t}_source_lesson_id_entry_id"),
        sa.CheckConstraint("status IN ('open','claimed','declined','expired')", name=f"ck_{t}_status_valid"),
        sa.CheckConstraint("(status = 'claimed') = (lesson_id IS NOT NULL)", name=f"ck_{t}_claimed_has_lesson"),
        sa.CheckConstraint("(status = 'open') = (closed_at IS NULL)", name=f"ck_{t}_closed_at_matches"),
    )
    create_branch_index(op, t)
    op.create_index(f"ix_{t}_entry_id", t, ["entry_id"])
    op.create_index(f"ix_{t}_learner_id", t, ["learner_id"])
    op.create_index("uq_waitlist_offers_one_live_per_slot", t, ["source_lesson_id"], unique=True,
                    postgresql_where=sa.text("status IN ('open','claimed') AND deleted_at IS NULL"))

    op.execute(LESSON_GUARD)
    op.execute(FUEL_GUARD)
    op.execute(FINE_GUARD)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_fleet_fine_attribution ON fines")
    op.execute("DROP FUNCTION IF EXISTS fleet_fine_attribution_guard()")
    op.execute("DROP TRIGGER IF EXISTS trg_fleet_fuel_odometer ON fuel_logs")
    op.execute("DROP FUNCTION IF EXISTS fleet_fuel_odometer_guard()")
    op.execute("DROP TRIGGER IF EXISTS trg_fleet_lessons_resource_guard ON lessons")
    op.execute("DROP FUNCTION IF EXISTS fleet_lesson_resource_guard()")
    for t in ("waitlist_offers", "waitlist_entries", "office_queue_items", "lesson_interruptions",
              "instructor_absences", "fines", "fuel_logs", "vehicle_fleet_profiles"):
        op.drop_table(t)
