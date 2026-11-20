"""cv_clarifications (AI points to clarify, quote-validated) and interview_answers (AI answer evaluation)

Revision ID: 0011
Revises: 0010
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cv_clarifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("screening_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_id", sa.String(20), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("issue_type", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quotes", JSONB(), nullable=False, server_default="[]"),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("look_for", sa.Text(), nullable=True),
        sa.Column("guardrail_passed", sa.Boolean(), nullable=False),
        sa.Column("guardrail_reason", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cv_clarifications_candidate", "cv_clarifications", ["candidate_id"])
    op.create_table(
        "interview_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("screening_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_id", sa.String(20), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("signals", JSONB(), nullable=False, server_default="[]"),
        sa.Column("follow_up", sa.Text(), nullable=True),
        sa.Column("suggested_rating", sa.Integer(), nullable=True),
        sa.Column("human_rating", sa.Integer(), nullable=True),
        sa.Column("rated_by_role", sa.String(50), nullable=True),
        sa.Column("prompt_version", sa.String(50), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("candidate_id", "target_type", "target_id", name="uq_interview_answer_target"),
        sa.CheckConstraint("human_rating IS NULL OR human_rating BETWEEN 1 AND 5", name="ck_interview_human_rating"),
        sa.CheckConstraint("suggested_rating IS NULL OR suggested_rating BETWEEN 1 AND 5", name="ck_interview_suggested_rating"),
        sa.CheckConstraint("target_type IN ('question', 'clarification')", name="ck_interview_target_type"),
    )


def downgrade() -> None:
    op.drop_table("interview_answers")
    op.drop_index("ix_cv_clarifications_candidate", table_name="cv_clarifications")
    op.drop_table("cv_clarifications")
