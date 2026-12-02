"""Human decisions on candidates (HR / Hiring Manager).

The system never sets these: no status is derived from scores, flags or AI output. "none" removes the
decision (back to "Chưa quyết định"). Every change is audited.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import AuditEvent, Candidate, CandidateDecision

DECISION_STATUSES = ("considering", "interview", "not_suitable")


def decision_view(d: CandidateDecision | None) -> dict | None:
    if d is None:
        return None
    return {"status": d.status, "note": d.note, "decided_by_role": d.decided_by_role, "decided_at": d.decided_at}


def run_decisions(db: Session, run_id: int) -> dict[str, dict]:
    rows = db.execute(
        select(CandidateDecision).join(Candidate, Candidate.id == CandidateDecision.candidate_id).where(Candidate.run_id == run_id)
    ).scalars().all()
    return {d.candidate_id: decision_view(d) for d in rows}


def set_decision(db: Session, run_id: int, candidate_id: str, status: str, note: str | None, role: Role) -> dict | None:
    cand = db.get(Candidate, candidate_id)
    if cand is None or cand.run_id != run_id:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên trong lượt này.", 404)
    if status != "none" and status not in DECISION_STATUSES:
        raise AppError("invalid_decision", "Trạng thái quyết định không hợp lệ.", 422)
    current = db.get(CandidateDecision, candidate_id)
    if status == "none":
        if current is not None:
            db.delete(current)
    else:
        if current is None:
            current = CandidateDecision(candidate_id=candidate_id, status=status, decided_by_role=role.value)
            db.add(current)
        current.status, current.note, current.decided_by_role = status, (note or "").strip()[:2000] or None, role.value
        from datetime import datetime, timezone
        current.decided_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_role=role.value, action=f"candidate_decision:{status}", entity_type="candidate", entity_id=candidate_id))
    from app.db.models import ScreeningRun
    from app.services.agent_log import log_action
    label = {"considering": "Cần cân nhắc", "interview": "Mời phỏng vấn", "not_suitable": "Không phù hợp", "none": "Bỏ quyết định"}
    log_action(db, role.value, "candidate_decision", db.get(ScreeningRun, run_id).job_id, "candidate", candidate_id,
               f"{candidate_id}: {label.get(status, status)}")
    db.commit()
    return decision_view(db.get(CandidateDecision, candidate_id))
