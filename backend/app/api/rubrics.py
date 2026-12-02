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
    rubric = rubrics.hr_review(db, rubric_id, role)
    db.commit()
    return rubrics.serialize(rubric)


@router.post("/{rubric_id}/approve")
def approve(rubric_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hiring_manager))]):
    from app.api.agent import rediscover_after_lock

    rubric = rubrics.approve(db, rubric_id, role)
    db.commit()
    resumed = workflow.resume_after_approval(db, rubric_id)
    found = rediscover_after_lock(db, rubric.job_id)  # new open position: look for matching pool CVs
    return {**rubrics.serialize(rubric), "workflow": resumed, "pool_matches": found}


@router.post("/{rubric_id}/new-version")
def new_version(rubric_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    rubric = rubrics.new_version(db, rubric_id, role)
    db.commit()
    return rubrics.serialize(rubric)


@router.get("/{rubric_id}/workflow")
def get_workflow_state(rubric_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return workflow.workflow_state(db, rubric_id)
