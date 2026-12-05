"""HR-controlled selection: who put a candidate on a position, and when.

Revision ID: 0019
Revises: 0018
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: Union[str, None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("candidate_job_matches", sa.Column("selection_source", sa.String(20), nullable=True))
    op.add_column("candidate_job_matches", sa.Column("selected_by", sa.String(30), nullable=True))
    op.add_column("candidate_job_matches", sa.Column("selected_at", sa.DateTime(timezone=True), nullable=True))
    # Rows made by the older automatic matching (on upload / when a position opened).
    op.execute("UPDATE candidate_job_matches SET selection_source = 'system', selected_by = 'system', "
               "selected_at = created_at WHERE selection_source IS NULL")


def downgrade() -> None:
    op.drop_column("candidate_job_matches", "selected_at")
    op.drop_column("candidate_job_matches", "selected_by")
    op.drop_column("candidate_job_matches", "selection_source")
