"""Human actions after an evaluation (process E): HR feedback and contact history.

Feedback is stored for audit and later analysis only; it never changes the locked rubric, the scores or the
model (BR17, BR18). Contact happens outside the system; HR records what happened (BR19). Neither is a
hiring decision made by AI.
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import Candidate, CandidateContact, CandidateJobMatch, HRFeedback, Job
from app.services import orchestrator, pool
from app.services.agent_log import log_action

CONTACT_STATUSES = ("not_contacted", "approved_to_contact", "contacted", "interested", "not_interested", "no_response")
CONTACT_VI = {"not_contacted": "Chưa liên hệ", "approved_to_contact": "Được duyệt để liên hệ", "contacted": "Đã liên hệ",
              "interested": "Quan tâm", "not_interested": "Không quan tâm", "no_response": "Không phản hồi"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def add_feedback(db: Session, evaluation_id: str, agree: bool, reason: str | None, role: Role,
                 criterion_id: str | None = None) -> dict:
    ev = db.get(Candidate, evaluation_id)
    if ev is None:
        raise AppError("evaluation_not_found", "Không tìm thấy kết quả đánh giá.", 404)
    if not agree and not (reason or "").strip():
        raise AppError("reason_required", "Khi không đồng ý, hãy ghi lý do để nhóm xem lại.", 400)
    fb = HRFeedback(evaluation_id=evaluation_id, agree=agree, reason=(reason or "").strip() or None,
                    criterion_id=criterion_id, role=role.value)
    db.add(fb)
    log_action(db, role.value, "hr_feedback", None, "evaluation", evaluation_id,
               f"{'Đồng ý' if agree else 'Không đồng ý'} với đánh giá {evaluation_id}"
               + (f": {fb.reason[:200]}" if fb.reason else "") + " (không thay đổi rubric hay điểm)")
    db.commit()
    return serialize_feedback(fb)


def serialize_feedback(f: HRFeedback) -> dict:
    return {"id": f.id, "evaluation_id": f.evaluation_id, "agree": f.agree, "reason": f.reason,
            "criterion_id": f.criterion_id, "role": f.role, "created_at": f.created_at}


def feedback_for(db: Session, evaluation_id: str) -> list[dict]:
    return [serialize_feedback(f) for f in db.execute(select(HRFeedback).where(HRFeedback.evaluation_id == evaluation_id)
                                                      .order_by(HRFeedback.id.desc())).scalars()]


def add_contact(db: Session, pc_id: int, job_id: int | None, status: str, role: Role, channel: str | None = None,
                summary: str | None = None) -> dict:
    pool.get_candidate(db, pc_id)
    if status not in CONTACT_STATUSES:
        raise AppError("invalid_contact_status", "Trạng thái liên hệ không hợp lệ.", 400)
    if job_id is not None and db.get(Job, job_id) is None:
        raise AppError("job_not_found", "Không tìm thấy vị trí.", 404)
    perm = pool.permission_state(pool.current_permission(db, pc_id))
    if perm in ("declined", "revoked") and status != "not_contacted":
        raise AppError("contact_restricted", "Ứng viên đã từ chối hoặc rút lại quyền xử lý dữ liệu; không liên hệ "
                       "cho mục đích tuyển dụng.", 409)
    c = CandidateContact(pool_candidate_id=pc_id, job_id=job_id, status=status, channel=(channel or "").strip()[:50] or None,
                         summary=(summary or "").strip() or None, role=role.value,
                         contacted_at=_now() if status in ("contacted", "interested", "not_interested", "no_response") else None)
    db.add(c)
    db.flush()
    log_action(db, role.value, "contact_updated", job_id, "pool_candidate", str(pc_id),
               f"{pool.code(pc_id)}: liên hệ → {CONTACT_VI[status]}" + (f" (vị trí #{job_id})" if job_id else ""))
    orchestrator.emit(db, "candidate_contact_updated", "pool_candidate", pc_id, {"status": status, "job_id": job_id})
    return serialize_contact(db, c)


def serialize_contact(db: Session, c: CandidateContact) -> dict:
    job = db.get(Job, c.job_id) if c.job_id else None
    title = None
    if job is not None:
        from app.services.positions import display_title
        title = display_title(db, job)
    return {"id": c.id, "pool_candidate_id": c.pool_candidate_id, "candidate_code": pool.code(c.pool_candidate_id),
            "job_id": c.job_id, "job_title": title, "status": c.status, "status_label": CONTACT_VI.get(c.status, c.status),
            "channel": c.channel, "summary": c.summary, "role": c.role, "contacted_at": c.contacted_at,
            "created_at": c.created_at}


def list_contacts(db: Session, status: str | None = None, job_id: int | None = None) -> list[dict]:
    """Latest contact state per candidate × position, plus evaluated candidates nobody has contacted yet."""
    latest: dict[tuple, CandidateContact] = {}
    for c in db.execute(select(CandidateContact).order_by(CandidateContact.id)).scalars():
        latest[(c.pool_candidate_id, c.job_id)] = c
    rows = [serialize_contact(db, c) for c in latest.values()]
    seen = set(latest)
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.status == "evaluated")).scalars():
        if (m.pool_candidate_id, m.job_id) in seen:
            continue
        from app.services.positions import display_title
        job = db.get(Job, m.job_id)
        rows.append({"id": None, "pool_candidate_id": m.pool_candidate_id, "candidate_code": pool.code(m.pool_candidate_id),
                     "job_id": m.job_id, "job_title": display_title(db, job) if job else None, "status": "not_contacted",
                     "status_label": CONTACT_VI["not_contacted"], "channel": None, "summary": None, "role": None,
                     "contacted_at": None, "created_at": m.updated_at})
    if status:
        rows = [r for r in rows if r["status"] == status]
    if job_id is not None:
        rows = [r for r in rows if r["job_id"] == job_id]
    from app.db.models import PoolIdentity
    for r in rows:
        ident = db.get(PoolIdentity, r["pool_candidate_id"])
        r["candidate_name"] = ident.full_name if ident else None
    rows.sort(key=lambda r: r["created_at"] or _now(), reverse=True)
    return rows
