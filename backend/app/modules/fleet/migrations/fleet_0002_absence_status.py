"""fleet: add status (pending/approved/rejected) to instructor_absences for leave approval"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "fleet_0002"
down_revision = "fleet_0001"
branch_labels = None
depends_on = None

IST = "Asia/Kolkata"

LESSON_GUARD_UPDATED = f"""
CREATE OR REPLACE FUNCTION fleet_lesson_resource_guard() RETURNS trigger LANGUAGE plpgsql AS $$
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
               WHERE a.instructor_id = NEW.instructor_id AND a.deleted_at IS NULL AND a.status = 'approved'
                 AND a.period && tstzrange(NEW.block_start, NEW.block_end, '[)')) THEN
        RAISE EXCEPTION 'instructor % is absent during this lesson', NEW.instructor_id
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ck_lessons_instructor_present';
    END IF;
    RETURN NEW;
END $$;
"""


def upgrade() -> None:
    op.add_column(
        "instructor_absences",
        sa.Column("status", sa.String(20), nullable=False, server_default="approved"),
    )
    op.create_check_constraint(
        "ck_instructor_absences_absence_status_valid",
        "instructor_absences",
        "status IN ('pending', 'approved', 'rejected')",
    )
    op.drop_constraint("ex_instructor_absences_overlap", "instructor_absences", type_="exclude")
    op.create_exclude_constraint(
        "ex_instructor_absences_overlap",
        "instructor_absences",
        ("instructor_id", "="),
        (sa.column("period", postgresql.TSTZRANGE), "&&"),
        using="gist",
        where=sa.text("deleted_at IS NULL AND status <> 'rejected'"),
    )
    op.execute(LESSON_GUARD_UPDATED)


def downgrade() -> None:
    op.drop_constraint("ex_instructor_absences_overlap", "instructor_absences", type_="exclude")
    op.create_exclude_constraint(
        "ex_instructor_absences_overlap",
        "instructor_absences",
        ("instructor_id", "="),
        (sa.column("period", postgresql.TSTZRANGE), "&&"),
        using="gist",
        where=sa.text("deleted_at IS NULL"),
    )
    op.drop_constraint("ck_instructor_absences_absence_status_valid", "instructor_absences", type_="check")
    op.drop_column("instructor_absences", "status")
