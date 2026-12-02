"""What is waiting for a human, per role (approval by exception).

The agents run the routine steps; people are asked only at the decision gates of the hiring process:
- HR: review the JD + rubric drafted by the agent; CVs the intake agent could not place with confidence;
  pool CVs that match a newly opened position; screening runs with errors; screened candidates without a
  decision (shortlist for interview).
- Hiring Manager: approve and lock reviewed rubrics; screened candidates without a decision.
Computed from the database on every call (no extra state to keep in sync)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.db.models import (
    Candidate,
    CandidateDecision,
    CandidateScoreRecord,
    InboxItem,
    Job,
    Rubric,
    ScreeningRun,
)
from app.schemas.common import RubricStatus, RunStatus
from app.services.routing import _title


def _scored_cvs(db: Session) -> dict[int, dict[str, str | None]]:
    """Per position: each scored CV (one file = one applicant, however many times it was screened) -> the latest
    human decision on any of its screenings, or None. Counting screenings instead would double-count re-runs."""
    rows = db.execute(
        select(ScreeningRun.job_id, Candidate.file_sha256, CandidateDecision.status, CandidateDecision.decided_at)
        .select_from(CandidateScoreRecord)
        .join(Candidate, Candidate.id == CandidateScoreRecord.candidate_id)
        .join(ScreeningRun, ScreeningRun.id == CandidateScoreRecord.run_id)
        .outerjoin(CandidateDecision, CandidateDecision.candidate_id == Candidate.id)
    ).all()
    out: dict[int, dict[str, str | None]] = {}
    latest: dict[tuple[int, str], object] = {}
    for job_id, sha, status, at in rows:
        cvs = out.setdefault(job_id, {})
        cvs.setdefault(sha, None)
        if status is not None and (latest.get((job_id, sha)) is None or at > latest[(job_id, sha)]):
            cvs[sha], latest[(job_id, sha)] = status, at
    return out


def _latest_rubrics(db: Session) -> list[tuple[Job, Rubric]]:
    out = []
    for job in db.execute(select(Job).where(Job.archived.is_(False)).order_by(Job.id)).scalars():
        r = db.execute(select(Rubric).where(Rubric.job_id == job.id).order_by(Rubric.version.desc()).limit(1)).scalar_one_or_none()
        if r is not None:
            out.append((job, r))
    return out


def tasks(db: Session, role: Role) -> list[dict]:
    items: list[dict] = []
    latest = _latest_rubrics(db)
    for job, r in latest:
        title = _title(db, job)
        if role == Role.hr and r.status == RubricStatus.draft:
            questions = len((job.jd_draft or {}).get("open_questions", []))
            extra = f" Agent có {questions} câu hỏi cần làm rõ với Hiring Manager." if questions else ""
            items.append({"kind": "review_rubric", "priority": 1, "job_id": job.id, "href": f"/rubrics/{r.id}",
                          "title": f"Rà soát JD và rubric: {title}",
                          "detail": f"Rubric v{r.version} do agent đề xuất đang chờ HR rà soát.{extra}"})
        if role == Role.hiring_manager and r.status == RubricStatus.hr_reviewed:
            items.append({"kind": "approve_rubric", "priority": 1, "job_id": job.id, "href": f"/rubrics/{r.id}",
                          "title": f"Phê duyệt và khóa rubric: {title}",
                          "detail": "HR đã rà soát. Sau khi khóa, vị trí mở nhận CV và agent bắt đầu xếp CV vào vị trí."})

    if role == Role.hr:
        n = db.execute(select(func.count()).select_from(InboxItem).where(InboxItem.status == "needs_review")).scalar() or 0
        if n:
            items.append({"kind": "inbox_review", "priority": 2, "job_id": None, "href": "/inbox?tab=needs_review",
                          "title": f"{n} CV trong hộp CV chung cần bạn quyết định",
                          "detail": "Agent chưa đủ chắc chắn để tự sàng lọc (phù hợp một phần, nghi chèn lệnh hoặc AI tạm lỗi)."})
        pool = db.execute(select(InboxItem).where(InboxItem.status.in_(("talent_pool", "needs_review")))).scalars().all()
        n = sum(1 for i in pool if i.suggested_job_ids)
        if n:
            items.append({"kind": "pool_matches", "priority": 3, "job_id": None, "href": "/inbox?tab=talent_pool",
                          "title": f"{n} CV trong kho ứng viên hợp với vị trí mới mở",
                          "detail": "Liên hệ ứng viên xác nhận còn quan tâm, rồi chọn sàng lọc."})
        failed = db.execute(select(ScreeningRun).where(ScreeningRun.status == RunStatus.failed)
                            .order_by(ScreeningRun.id.desc()).limit(5)).scalars().all()
        for run in failed:
            items.append({"kind": "run_failed", "priority": 2, "job_id": run.job_id, "href": f"/runs/{run.id}",
                          "title": f"Lượt sàng lọc #{run.id} bị lỗi", "detail": (run.error_message or "")[:200]})

    # Screened applicants without a human decision, per position (both roles may decide).
    open_jobs = {job.id: _title(db, job) for job, _ in latest}
    for job_id, cvs in _scored_cvs(db).items():
        n = sum(1 for d in cvs.values() if d is None)
        if job_id in open_jobs and n:
            items.append({"kind": "decide_candidates", "priority": 4, "job_id": job_id, "href": f"/jobs/{job_id}",
                          "title": f"{n} ứng viên đã chấm chờ quyết định: {open_jobs[job_id]}",
                          "detail": "Xem bằng chứng, chọn Mời phỏng vấn / Cần cân nhắc / Không phù hợp."})
    items.sort(key=lambda t: t["priority"])
    return items


def pipeline(db: Session) -> list[dict]:
    """Hiring pipeline per open position: where it stands and how many candidates are at each step."""
    out = []
    scored_cvs = _scored_cvs(db)
    for job, r in _latest_rubrics(db):
        cands = db.execute(
            select(func.count(func.distinct(Candidate.file_sha256))).join(ScreeningRun, ScreeningRun.id == Candidate.run_id)
            .where(ScreeningRun.job_id == job.id)).scalar() or 0
        cvs = scored_cvs.get(job.id, {})
        scored = len(cvs)
        decisions: dict[str, int] = {}
        for d in cvs.values():
            if d is not None:
                decisions[d] = decisions.get(d, 0) + 1
        stage = {RubricStatus.draft: "Chờ HR rà soát JD và rubric", RubricStatus.hr_reviewed: "Chờ Hiring Manager phê duyệt",
                 RubricStatus.approved_locked: "Đang nhận và sàng lọc CV"}[r.status]
        req = job.requisition or {}
        out.append({"job_id": job.id, "title": _title(db, job), "origin": job.origin, "stage": stage,
                    "rubric_status": r.status.value, "headcount": req.get("headcount"), "cv_count": cands,
                    "scored": scored, "interview": decisions.get("interview", 0),
                    "considering": decisions.get("considering", 0), "not_suitable": decisions.get("not_suitable", 0)})
    return out
