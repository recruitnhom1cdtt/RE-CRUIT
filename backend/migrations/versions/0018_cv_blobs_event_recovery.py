"""CV files kept in the database (survive restarts on hosts without a persistent disk) and
workflow_events.started_at (recover events left `running` by a restart).

Revision ID: 0018
Revises: 0017
"""
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: Union[str, None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cv_file_blobs",
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("candidate_document_versions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("data", sa.LargeBinary(), nullable=False),
    )
    op.add_column("workflow_events", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    # Keep the CV files that are still on this machine's disk.
    conn = op.get_bind()
    for vid, path in conn.execute(sa.text("SELECT id, file_path FROM candidate_document_versions WHERE file_path IS NOT NULL")):
        try:
            data = Path(path).read_bytes()
        except OSError:
            continue
        conn.execute(sa.text("INSERT INTO cv_file_blobs (version_id, data) VALUES (:v, :d)"), {"v": vid, "d": data})


def downgrade() -> None:
    op.drop_column("workflow_events", "started_at")
    op.drop_table("cv_file_blobs")
