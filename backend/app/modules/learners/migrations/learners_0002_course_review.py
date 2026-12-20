"""learners: add course_review_rating, course_review_text, course_review_at

Revision ID: learners_0002
Revises: learners_0001
Create Date: 2026-12-20
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "learners_0002"
down_revision = "learners_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("learners", sa.Column("course_review_rating", sa.Integer(), nullable=True))
    op.add_column("learners", sa.Column("course_review_text", sa.Text(), nullable=True))
    op.add_column("learners", sa.Column("course_review_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("learners", "course_review_at")
    op.drop_column("learners", "course_review_text")
    op.drop_column("learners", "course_review_rating")
