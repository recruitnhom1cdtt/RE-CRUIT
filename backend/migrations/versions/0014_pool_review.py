"""Pool review: HR feedback reason category; profile versions carry an edit note (HR corrections, audit)
and conflicts with the previous profile (information the new CV no longer mentions, for HR review).

Revision ID: 0014
Revises: 0013
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("hr_feedback", sa.Column("reason_category", sa.String(30)))
    op.add_column("candidate_profile_versions", sa.Column("note", sa.Text()))
    op.add_column("candidate_profile_versions", sa.Column("conflicts", JSONB()))


def downgrade() -> None:
    op.drop_column("candidate_profile_versions", "conflicts")
    op.drop_column("candidate_profile_versions", "note")
    op.drop_column("hr_feedback", "reason_category")
