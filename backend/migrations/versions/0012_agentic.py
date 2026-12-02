"""Agentic flow: hiring request + JD agent draft on jobs, CV inbox (intake agent), agent action log

Revision ID: 0012
Revises: 0011
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("origin", sa.String(20), nullable=False, server_default="upload"))
    op.add_column("jobs", sa.Column("requisition", JSONB(), nullable=True))
    op.add_column("jobs", sa.Column("jd_draft", JSONB(), nullable=True))
    op.create_table(
        "inbox_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.String(40), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("original_filename", sa.String(300), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("redacted_segments", JSONB(), nullable=False, server_default="[]"),
        sa.Column("injection_suspected", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("embedding", JSONB(), nullable=True),
        sa.Column("routing", JSONB(), nullable=True),
        sa.Column("suggested_job_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("run_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("autonomy", sa.String(10), nullable=False, server_default="auto"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_inbox_items_status", "inbox_items", ["status"])
    op.create_index("ix_inbox_items_sha", "inbox_items", ["file_sha256"])
    op.create_table(
        "agent_actions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor", sa.String(30), nullable=False),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True),
        sa.Column("entity_type", sa.String(30), nullable=True),
        sa.Column("entity_id", sa.String(50), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("detail", JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_agent_actions_job", "agent_actions", ["job_id"])


def downgrade() -> None:
    op.drop_table("agent_actions")
    op.drop_table("inbox_items")
    op.drop_column("jobs", "jd_draft")
    op.drop_column("jobs", "requisition")
    op.drop_column("jobs", "origin")
