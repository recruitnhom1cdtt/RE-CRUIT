"""Special requirements filter CVs directly (no approval step): store the result per match and the values
read from the CV per CV version (only for positions that declared special requirements).

Revision ID: 0017
Revises: 0016
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: Union[str, None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("candidate_job_matches", sa.Column("special_check", postgresql.JSONB(), nullable=True))
    op.add_column("candidate_document_versions", sa.Column("protected_attributes", postgresql.JSONB(), nullable=True))
    # Old declarations (confirmation + approval format) cannot be used as filters: HR declares them again.
    op.execute("UPDATE jobs SET special_requirements = '[]'::jsonb WHERE special_requirements::text LIKE '%hr_confirmed%'")


def downgrade() -> None:
    op.drop_column("candidate_document_versions", "protected_attributes")
    op.drop_column("candidate_job_matches", "special_check")
