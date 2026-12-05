"""Dashboard: what is waiting for a human, per role, and the state of the whole process.

Computed from the database on every call. The agents run the routine steps; people are asked only at the
business gates: HR submits JD + rubric, the Hiring Manager approves, HR verifies possible
duplicates, looks at uncertain matches, gives feedback and records contact.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.roles import Role
from app.db.models import (
    AgentRun,
    CandidateIdentityMatch,
    CandidateJobMatch,
    Job,
    PoolCandidate,
    RubricStatus,
    WorkflowEvent,
)
from app.services import hr_actions, orchestrator, pool, positions


def tasks(db: Session, role: Role) -> list[dict]:
    items: list[dict] = []

    def add(kind, who, title, text, href, count=1):
        items.append({"kind": kind, "who": who, "title": title, "text": text, "href": href, "count": count})

    for job in db.execute(select(Job).where(Job.archived.is_(False), Job.status.in_(("draft", "pending_approval", "open", "paused")))
                          .order_by(Job.id)).scalars():
        title = positions.display_title(db, job)
        r = positions.latest_rubric(db, job.id)
        href = f"/jobs/{job.id}"
        if r is not None and r.status == RubricStatus.hr_reviewed:
            add("approve", "hiring_manager", f"Phê duyệt: {title}",
                f"HR đã gửi JD và rubric v{r.version}. Phê duyệt để mở vị trí, hoặc yêu cầu chỉnh sửa.", href)
        elif job.status == "draft" or (r is not None and r.status == RubricStatus.draft):
            if job.review_comment:
                add("changes", "hr", f"Sửa theo góp ý: {title}", f"Hiring Manager yêu cầu: {job.review_comment[:160]}", href)
            elif r is None:
                add("rubric", "hr", f"Đề xuất rubric: {title}", "JD đã có. Nhờ agent đề xuất rubric rồi rà soát.", href)
            else:
                add("submit", "hr", f"Rà soát và gửi phê duyệt: {title}",
                    f"Rubric v{r.version} đang là nháp. Chỉnh nếu cần rồi gửi Hiring Manager.", href)
    if role == Role.hr:
        cv = pool.pool_stats(db)["cv_by_status"]
        if cv.get("failed"):
            add("cv_failed", "hr", "CV không đọc được",
                f"{cv['failed']} file CV không đọc được nội dung. Xem lý do và tải lại bản khác nếu cần.",
                "/candidates?cv_status=failed", cv["failed"])
        if cv.get("queued"):
            add("cv_queued", "hr", "CV chờ xử lý",
                f"{cv['queued']} CV đang chờ xử lý (chuyển từ quy trình cũ). Mở hồ sơ và bấm “Xử lý CV”.",
                "/candidates?cv_status=queued", cv["queued"])
        n_ident = db.execute(select(func.count()).select_from(CandidateIdentityMatch)
                             .where(CandidateIdentityMatch.status == "pending")).scalar() or 0
        if n_ident:
            add("identity", "hr", "Xác minh hồ sơ có thể trùng", f"{n_ident} CV có thể của người đã có trong kho. "
                "Hệ thống không tự gộp khi chỉ trùng một phần.", "/candidates?status=needs_review", n_ident)
    n_review = db.execute(select(func.count()).select_from(CandidateJobMatch)
                          .where(CandidateJobMatch.status == "needs_hr_review")).scalar() or 0
    if n_review:
        add("match_review", "hr", "Xem các cặp cần HR xem xét",
            f"{n_review} cặp ứng viên – vị trí cần HR xem xét (AI chưa chắc chắn, phù hợp một phần, CV có dấu hiệu bất thường "
            "hoặc khác yêu cầu đặc thù). HR quyết định có đánh giá chi tiết hay không.",
            "/matches?status=needs_hr_review", n_review)
    contacts = [c for c in _uncontacted(db)]
    if contacts:
        add("contact", "hr", "Liên hệ ứng viên đã đánh giá",
            f"{len(contacts)} ứng viên đã có kết quả đánh giá nhưng chưa ghi nhận liên hệ.", "/contacts?status=not_contacted",
            len(contacts))
    n_stale = db.execute(select(func.count()).select_from(CandidateJobMatch)
                         .where(CandidateJobMatch.status == "stale")).scalar() or 0
    if n_stale:
        add("stale", "hr", "Kết quả cần đánh giá lại", f"{n_stale} kết quả dựa trên CV hoặc rubric cũ. Kết quả cũ vẫn được giữ.",
            "/matches?status=stale", n_stale)
    n_failed = db.execute(select(func.count()).select_from(WorkflowEvent).where(WorkflowEvent.status == "failed")).scalar() or 0
    if n_failed:
        add("failed", "hr", "Bước tự động bị lỗi", f"{n_failed} sự kiện chưa xử lý xong. Xem và chạy lại.",
            "/workflows?status=failed", n_failed)
    return [t for t in items if t["who"] == role.value] + [t for t in items if t["who"] != role.value]


def _uncontacted(db: Session) -> list[tuple[int, int]]:
    from app.db.models import CandidateContact
    contacted = {(c.pool_candidate_id, c.job_id) for c in db.execute(select(CandidateContact)).scalars()}
    return [(m.pool_candidate_id, m.job_id) for m in db.execute(
        select(CandidateJobMatch).where(CandidateJobMatch.status == "evaluated")).scalars()
        if (m.pool_candidate_id, m.job_id) not in contacted]


def overview(db: Session, role: Role) -> dict:
    jobs = dict(db.execute(select(Job.status, func.count()).where(Job.archived.is_(False)).group_by(Job.status)).all())
    matches = dict(db.execute(select(CandidateJobMatch.status, func.count()).group_by(CandidateJobMatch.status)).all())
    events = dict(db.execute(select(WorkflowEvent.status, func.count()).group_by(WorkflowEvent.status)).all())
    recent = db.execute(select(AgentRun).order_by(AgentRun.id.desc()).limit(8)).scalars().all()
    stats = pool.pool_stats(db)
    return {
        "jobs": {"by_status": jobs, "labels": positions.JOB_STATUS_VI},
        "pool": {**stats, "total": db.execute(select(func.count()).select_from(PoolCandidate)).scalar() or 0},
        "matches": {"by_status": matches},
        "events": {"by_status": events},
        "feedback": hr_actions.feedback_stats(db),
        "recent_agent_runs": [orchestrator.serialize_run(r) for r in recent],
        "tasks": tasks(db, role),
    }
