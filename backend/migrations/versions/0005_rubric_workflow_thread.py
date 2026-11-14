"""rubrics.workflow_thread_id: LangGraph thread paused at the HITL approval interrupt (F28)

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rubrics", sa.Column("workflow_thread_id", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("rubrics", "workflow_thread_id")
