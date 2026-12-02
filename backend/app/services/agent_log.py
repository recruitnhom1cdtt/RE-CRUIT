"""One log for what the agents did (and why) and what humans did at the review gates.

Shown on the position page and the work queue; also the data source for counting human interventions per
position. Never store PII here: ids and short summaries only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentAction

AGENTS = {"jd_agent", "intake_agent", "rediscovery_agent", "screening_agent"}


def log_action(db: Session, actor: str, action: str, job_id: int | None, entity_type: str | None,
               entity_id: str | None, summary: str, detail: dict | None = None) -> AgentAction:
    a = AgentAction(actor=actor, action=action, job_id=job_id, entity_type=entity_type, entity_id=entity_id,
                    summary=summary[:2000], detail=detail or {})
    db.add(a)
    return a


def serialize(a: AgentAction) -> dict:
    return {"id": a.id, "actor": a.actor, "is_agent": a.actor in AGENTS, "action": a.action, "job_id": a.job_id,
            "entity_type": a.entity_type, "entity_id": a.entity_id, "summary": a.summary, "detail": a.detail,
            "created_at": a.created_at}


def recent(db: Session, job_id: int | None = None, limit: int = 50) -> list[dict]:
    q = select(AgentAction).order_by(AgentAction.id.desc()).limit(limit)
    if job_id is not None:
        q = q.where(AgentAction.job_id == job_id)
    return [serialize(a) for a in db.execute(q).scalars()]
