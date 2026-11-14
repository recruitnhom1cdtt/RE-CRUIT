"""candidates.screening_error: surface per-CV screening failures instead of hiding them

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("candidates", sa.Column("screening_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("candidates", "screening_error")
