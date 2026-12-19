"""lessons: lesson types (on_road / theory / simulator / driving_test)

Theory and simulator lessons use no vehicle, so vehicle_id becomes nullable and a check ties
its presence to the lesson type. Existing rows are on-road lessons (the server default).
The composite FK (vehicle_id, vehicle_type) is MATCH SIMPLE, so a NULL vehicle skips it, and the
vehicle exclusion constraint never matches NULL = NULL.

Revision ID: lessons_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "lessons_0002"
down_revision = "lessons_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("lesson_type", sa.String(20), server_default="on_road", nullable=False))
    op.alter_column("lessons", "vehicle_id", nullable=True)
    op.create_check_constraint(
        "ck_lessons_lesson_type_valid", "lessons",
        "lesson_type IN ('on_road','theory','simulator','driving_test')")
    op.create_check_constraint(
        "ck_lessons_vehicle_matches_lesson_type", "lessons",
        "(vehicle_id IS NULL) = (lesson_type IN ('theory','simulator'))")
    op.create_check_constraint("ck_lessons_pickup_on_road_only", "lessons", "NOT pickup OR lesson_type = 'on_road'")


def downgrade() -> None:
    op.drop_constraint("ck_lessons_pickup_on_road_only", "lessons", type_="check")
    op.drop_constraint("ck_lessons_vehicle_matches_lesson_type", "lessons", type_="check")
    op.drop_constraint("ck_lessons_lesson_type_valid", "lessons", type_="check")
    op.alter_column("lessons", "vehicle_id", nullable=False)
    op.drop_column("lessons", "lesson_type")
