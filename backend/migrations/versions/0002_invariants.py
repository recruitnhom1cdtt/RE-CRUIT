"""DB-level invariants: locked rubric immutability, Candidate ID sequence.

PROJECT_CONTEXT §7.9: an approved_locked rubric is immutable; changes require a new version.
Enforced here as a second line of defence behind the service layer.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Global Candidate ID sequence -> CAND-001, CAND-002, ... (PROJECT_CONTEXT §8)
    op.execute("CREATE SEQUENCE IF NOT EXISTS candidate_seq START 1")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION next_candidate_id() RETURNS text AS $$
            SELECT 'CAND-' || lpad(nextval('candidate_seq')::text, 3, '0');
        $$ LANGUAGE sql;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_locked_rubric_change() RETURNS trigger AS $$
        BEGIN
            IF OLD.status = 'approved_locked' THEN
                RAISE EXCEPTION 'rubric % is approved_locked and immutable; create a new version', OLD.id
                    USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_rubric_locked
        BEFORE UPDATE OR DELETE ON rubrics
        FOR EACH ROW EXECUTE FUNCTION forbid_locked_rubric_change();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_locked_criteria_change() RETURNS trigger AS $$
        DECLARE
            rid integer := COALESCE(NEW.rubric_id, OLD.rubric_id);
            st text;
        BEGIN
            SELECT status::text INTO st FROM rubrics WHERE id = rid;
            IF st = 'approved_locked' THEN
                RAISE EXCEPTION 'criteria of rubric % are locked', rid USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_rubric_criteria_locked
        BEFORE INSERT OR UPDATE OR DELETE ON rubric_criteria
        FOR EACH ROW EXECUTE FUNCTION forbid_locked_criteria_change();
        """
    )

    # A screening run may only reference an approved_locked rubric.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION require_locked_rubric_for_run() RETURNS trigger AS $$
        BEGIN
            IF (SELECT status::text FROM rubrics WHERE id = NEW.rubric_id) <> 'approved_locked' THEN
                RAISE EXCEPTION 'screening requires an approved_locked rubric' USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_run_requires_locked_rubric
        BEFORE INSERT OR UPDATE OF rubric_id ON screening_runs
        FOR EACH ROW EXECUTE FUNCTION require_locked_rubric_for_run();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_run_requires_locked_rubric ON screening_runs")
    op.execute("DROP FUNCTION IF EXISTS require_locked_rubric_for_run()")
    op.execute("DROP TRIGGER IF EXISTS trg_rubric_criteria_locked ON rubric_criteria")
    op.execute("DROP FUNCTION IF EXISTS forbid_locked_criteria_change()")
    op.execute("DROP TRIGGER IF EXISTS trg_rubric_locked ON rubrics")
    op.execute("DROP FUNCTION IF EXISTS forbid_locked_rubric_change()")
    op.execute("DROP FUNCTION IF EXISTS next_candidate_id()")
    op.execute("DROP SEQUENCE IF EXISTS candidate_seq")
