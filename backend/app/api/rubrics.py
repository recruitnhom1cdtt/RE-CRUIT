from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.roles import Role, current_role, require_role
from app.db.session import get_db
from app.services import rubrics, workflow
from app.services.rubrics import RubricEdit

router = APIRouter(prefix="/api/rubrics", tags=["rubrics"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/{rubric_id}")
def get_rubric(rubric_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return rubrics.serialize(rubrics.get_rubric(db, rubric_id))


@router.put("/{rubric_id}")
def edit_rubric(rubric_id: int, edit: RubricEdit, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    rubric = rubrics.update(db, rubric_id, edit, role)
    db.commit()
    return rubrics.serialize(rubric)


@router.post("/{rubric_id}/hr-review")
def hr_review(rubric_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR finished reviewing: JD + rubric go to the Hiring Manager (same as the position's submit)."""
    from app.services import positions

    rubric = rubrics.get_rubric(db, rubric_id)
    positions.submit_for_approval(db, rubric.job_id, role)
    return rubrics.serialize(rubrics.get_rubric(db, rubric_id))


@router.post("/{rubric_id}/approve")
def approve(rubric_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hiring_manager))]):
    from app.core.errors import AppError
    from app.services import positions

    rubric = rubrics.get_rubric(db, rubric_id)
    latest = positions.latest_rubric(db, rubric.job_id)
    if latest is None or latest.id != rubric_id:
        raise AppError("not_latest", "Chỉ phê duyệt được phiên bản rubric mới nhất.", 409)
    out = positions.approve(db, rubric.job_id, role)
    return {**rubrics.serialize(rubrics.get_rubric(db, rubric_id)), "workflow": out["workflow"]}


@router.post("/{rubric_id}/new-version")
def new_version(rubric_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    from app.services import positions

    rubric = rubrics.get_rubric(db, rubric_id)
    copy = positions.new_rubric_version(db, rubric.job_id, role, reason="HR muốn thay đổi tiêu chí")
    db.commit()
    return rubrics.serialize(copy)


@router.get("/{rubric_id}/workflow")
def get_workflow_state(rubric_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return workflow.workflow_state(db, rubric_id)
