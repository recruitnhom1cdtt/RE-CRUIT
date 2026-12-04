"""Simplified data governance: the per-CV permission workflow is removed from the MVP (internal recruiting
use under company policy). Adds minimal governance metadata: who uploaded a CV version, and why/when a
candidate was restricted. CV versions waiting for a permission become queued (HR starts processing).
The candidate_permissions table is kept (history), but no longer used.

Revision ID: 0015
Revises: 0014
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: Union[str, None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("candidate_document_versions", sa.Column("uploaded_by", sa.String(50)))
    op.add_column("pool_candidates", sa.Column("restricted_at", sa.DateTime(timezone=True)))
    op.add_column("pool_candidates", sa.Column("restricted_reason", sa.Text()))
    op.create_index("ix_pool_candidates_status", "pool_candidates", ["status"])
    op.execute("UPDATE candidate_document_versions SET status = 'queued' WHERE status = 'pending_permission'")
    op.execute("UPDATE pool_candidates SET restricted_at = now(), "
               "restricted_reason = 'Hạn chế từ quy trình quyền dữ liệu cũ' WHERE status = 'restricted'")


def downgrade() -> None:
    op.drop_index("ix_pool_candidates_status", table_name="pool_candidates")
    op.drop_column("pool_candidates", "restricted_reason")
    op.drop_column("pool_candidates", "restricted_at")
    op.drop_column("candidate_document_versions", "uploaded_by")
