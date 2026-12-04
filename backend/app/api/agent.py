"""Hiring request -> Job Creation Agent, dashboard, workflow monitoring and the agent log."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.roles import Role, current_role, require_role
from app.db.models import AgentRun, WorkflowEvent
from app.db.session import get_db
from app.services import agent_log, dashboard, jd_agent, orchestrator
from app.services.jd_agent import Requisition

router = APIRouter(tags=["agent"])
DB = Annotated[Session, Depends(get_db)]


def _llm():
    from app.api.jobs import _llm as llm

    return llm()


# ---------------------------------------------------------------- hiring request -> Job Creation Agent
@router.post("/api/requisitions")
def submit_requisition(req: Requisition, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR files the hiring request; the agent drafts JD v1 + a rubric draft. The position stays a draft until
    HR submits it and the Hiring Manager approves."""
    return jd_agent.create_position(db, _llm(), req, role)


# ---------------------------------------------------------------- dashboard
@router.get("/api/dashboard")
def get_dashboard(db: DB, role: Annotated[Role, Depends(current_role)]):
    return dashboard.overview(db, role)


@router.get("/api/agent/tasks")
def get_tasks(db: DB, role: Annotated[Role, Depends(current_role)]):
    return dashboard.tasks(db, role)


@router.get("/api/agent/actions")
def get_actions(db: DB, _: Annotated[Role, Depends(current_role)], job_id: int | None = None, limit: int = 50):
    return agent_log.recent(db, job_id, min(limit, 200))


# ---------------------------------------------------------------- workflow monitoring
@router.get("/api/workflows/events")
def list_events(db: DB, _: Annotated[Role, Depends(current_role)], status: str | None = None,
                type: str | None = None, limit: int = 100):
    stmt = select(WorkflowEvent).order_by(WorkflowEvent.id.desc()).limit(min(limit, 500))
    if status:
        stmt = stmt.where(WorkflowEvent.status == status)
    if type:
        stmt = stmt.where(WorkflowEvent.type == type)
    return [orchestrator.serialize_event(e) for e in db.execute(stmt).scalars()]


@router.get("/api/workflows/events/{event_id}")
def get_event(event_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    from app.core.errors import AppError

    ev = db.get(WorkflowEvent, event_id)
    if ev is None:
        raise AppError("event_not_found", "Không tìm thấy sự kiện.", 404)
    runs = db.execute(select(AgentRun).where(AgentRun.event_id == event_id).order_by(AgentRun.id)).scalars()
    return {**orchestrator.serialize_event(ev), "payload": ev.payload, "agent_runs": [orchestrator.serialize_run(r) for r in runs]}


@router.post("/api/workflows/events/{event_id}/retry")
def retry_event(event_id: int, db: DB, _: Annotated[Role, Depends(require_role(Role.hr))]):
    return orchestrator.serialize_event(orchestrator.retry(db, event_id))


@router.get("/api/workflows/agent-runs")
def list_agent_runs(db: DB, _: Annotated[Role, Depends(current_role)], agent: str | None = None, limit: int = 100):
    stmt = select(AgentRun).order_by(AgentRun.id.desc()).limit(min(limit, 500))
    if agent:
        stmt = stmt.where(AgentRun.agent == agent)
    return [orchestrator.serialize_run(r) for r in db.execute(stmt).scalars()]


@router.get("/api/workflows/labels")
def labels(_: Annotated[Role, Depends(current_role)]):
    return {"events": orchestrator.EVENT_LABEL, "agents": orchestrator.AGENT_LABEL}
