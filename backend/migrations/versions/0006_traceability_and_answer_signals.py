"""rubric_criteria.jd_source(+verified): trace each criterion to its JD requirement;
interview_questions.look_for: what a good answer should contain (structured-interview guidance)

Only adds nullable columns; existing (also locked) rubrics and questions are untouched.

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rubric_criteria", sa.Column("jd_source", sa.Text(), nullable=True))
    op.add_column("rubric_criteria", sa.Column("jd_source_verified", sa.Boolean(), nullable=True))
    op.add_column("interview_questions", sa.Column("look_for", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("interview_questions", "look_for")
    op.drop_column("rubric_criteria", "jd_source_verified")
    op.drop_column("rubric_criteria", "jd_source")
