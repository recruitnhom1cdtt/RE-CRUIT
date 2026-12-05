"""CV text is no longer redacted: `redacted_segments` becomes `segments`.

Rows stored before this change keep their (redacted) text; a CV processed again gets the original text.

Revision ID: 0020
Revises: 0019
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0020"
down_revision: Union[str, None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("cv_documents", "candidate_document_versions")


def upgrade() -> None:
    for t in TABLES:
        op.alter_column(t, "redacted_segments", new_column_name="segments")


def downgrade() -> None:
    for t in TABLES:
        op.alter_column(t, "segments", new_column_name="redacted_segments")
