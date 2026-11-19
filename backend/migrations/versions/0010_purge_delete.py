"""Allow deleting a whole position (and its locked rubrics) through an explicit purge.

Locked rubrics stay immutable: UPDATE is always refused. DELETE of a locked rubric/criterion is only
accepted inside a transaction that ran `SET LOCAL recruit.purge = 'on'`, which only the "delete
position" service does (HR only, audited). This supports removing a position and all CVs/results
of it (data minimisation, Luật BVDLCN 91/2025/QH15) without opening a path to edit a locked rubric.

Revision ID: 0010
Revises: 0009
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PURGE = "IF TG_OP = 'DELETE' AND current_setting('recruit.purge', true) = 'on' THEN RETURN OLD; END IF;"


def _functions(purge: str) -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION forbid_locked_rubric_change() RETURNS trigger AS $$
        BEGIN
            {purge}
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
        f"""
        CREATE OR REPLACE FUNCTION forbid_locked_criteria_change() RETURNS trigger AS $$
        DECLARE
            rid integer := COALESCE(NEW.rubric_id, OLD.rubric_id);
            st text;
        BEGIN
            {purge}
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


def upgrade() -> None:
    _functions(_PURGE)


def downgrade() -> None:
    _functions("")
