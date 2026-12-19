"""Helpers for hand-written module migrations. Keep these stable: old migrations import them."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg


def base_columns(table: str) -> list:
    """The columns + PK every BaseModel table has (mirror of app.core.models.BaseModel)."""
    return [
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", pg.UUID(as_uuid=True),
                  sa.ForeignKey("branches.id", name=f"fk_{table}_branch_id_branches"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", pg.UUID(as_uuid=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", pg.UUID(as_uuid=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
    ]


def create_branch_index(op, table: str) -> None:
    op.create_index(f"ix_{table}_branch_id", table, ["branch_id"])
