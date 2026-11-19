"""candidate_decisions: human decision per candidate; jobs.custom_title / jobs.department

Revision ID: 0009
Revises: 0008
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "candidate_decisions",
        sa.Column("candidate_id", sa.String(20), sa.ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("decided_by_role", sa.String(50), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("jobs", sa.Column("custom_title", sa.String(300), nullable=True))
    op.add_column("jobs", sa.Column("department", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "department")
    op.drop_column("jobs", "custom_title")
    op.drop_table("candidate_decisions")
