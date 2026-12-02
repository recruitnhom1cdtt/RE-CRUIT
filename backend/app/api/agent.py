"""Agentic layer: hiring request -> JD agent, CV inbox (intake agent), work queue and agent log."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from pydantic import BaseModel

from app.core.roles import Role, current_role, require_role
from app.db.session import SessionLocal, get_db
from app.services import agent_log, intake, jd_agent, runs, work_queue
from app.services.jd_agent import Requisition
from sqlalchemy.orm import Session

router = APIRouter(tags=["agent"])
DB = Annotated[Session, Depends(get_db)]

# Test hook: fake LLM / embedder / test-database session factory for background work.
overrides: dict = {}


def _llm():
    from app.services.llm import LLMError, get_llm
    from app.core.errors import AppError
    if "llm" in overrides:
        return overrides["llm"]
    try:
        return get_llm()
    except LLMError as exc:
        raise AppError(exc.code, str(exc), 502) from exc


def _bg_kwargs() -> dict:
    return {k: overrides[k] for k in ("llm", "embedder", "session_factory") if k in overrides}


# ---------------------------------------------------------------- hiring request -> JD agent
@router.post("/api/requisitions")
def submit_requisition(req: Requisition, db: DB, role: Annotated[Role, Depends(current_role)]):
    """Hiring Manager (or HR on their behalf) files a hiring request; the JD agent drafts the JD and the
    rubric and stops at the review gate (HR reviews, the Hiring Manager approves and locks)."""
    return jd_agent.create_position(db, _llm(), req, role)


# ---------------------------------------------------------------- CV inbox (intake agent)
@router.post("/api/inbox")
async def upload_inbox(db: DB, background: BackgroundTasks, files: Annotated[list[UploadFile], File()],
                       role: Annotated[Role, Depends(require_role(Role.hr))],
                       autonomy: Annotated[str, Form()] = "auto"):
    payload = [(f.filename or "cv", await f.read()) for f in files]
    batch, ids = intake.create_batch(db, payload, autonomy, role)
    background.add_task(intake.process_batch, ids, **_bg_kwargs())
    return {"batch_id": batch, "item_ids": ids}


@router.get("/api/inbox")
def list_inbox(db: DB, _: Annotated[Role, Depends(require_role(Role.hr))], status: str | None = None):
    return intake.list_items(db, status)


class ScreenIn(BaseModel):
    job_ids: list[int]


@router.post("/api/inbox/{item_id}/screen")
def screen_inbox_item(item_id: int, body: ScreenIn, db: DB, background: BackgroundTasks,
                      role: Annotated[Role, Depends(require_role(Role.hr))]):
    created, item = intake.screen_item(db, item_id, body.job_ids, role)
    kw = {k: overrides[k] for k in ("llm", "session_factory") if k in overrides}
    for run_id, cv_inputs in created:
        background.add_task(runs.execute_run, run_id, cv_inputs, **kw)
    return intake.serialize(item)


class StatusIn(BaseModel):
    status: str


@router.post("/api/inbox/{item_id}/status")
def set_inbox_status(item_id: int, body: StatusIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    return intake.serialize(intake.set_status(db, item_id, body.status, role))


# ---------------------------------------------------------------- work queue, pipeline, agent log
@router.get("/api/agent/tasks")
def get_tasks(db: DB, role: Annotated[Role, Depends(current_role)]):
    return work_queue.tasks(db, role)


@router.get("/api/agent/pipeline")
def get_pipeline(db: DB, _: Annotated[Role, Depends(current_role)]):
    return work_queue.pipeline(db)


@router.get("/api/agent/actions")
def get_actions(db: DB, _: Annotated[Role, Depends(current_role)], job_id: int | None = None, limit: int = 50):
    return agent_log.recent(db, job_id, min(limit, 200))


def rediscover_after_lock(db: Session, job_id: int) -> int:
    """Best effort: a failure here never undoes the approval."""
    try:
        kw = {"embedder": overrides["embedder"]} if "embedder" in overrides else {}
        return intake.rediscover(db, job_id, **kw)
    except Exception:
        db.rollback()
        return 0
