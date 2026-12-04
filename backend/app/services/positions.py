"""Job Positions (process A): lifecycle, JD versions and the conversation with the Job Creation Agent.

Lifecycle: draft -> pending_approval -> open -> paused / closed / cancelled (BR01: only `open` is matched).
The rubric status follows the position: draft rubric while the position is a draft, `hr_reviewed` when HR
submits it for approval, `approved_locked` when the Hiring Manager approves (BR03). A locked rubric is never
edited: a change after approval is a new rubric version that goes through approval again.
"""

from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.prompts import load_prompt
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    CandidateContact,
    CandidateJobMatch,
    JDAnalysisRecord,
    Job,
    JobDescription,
    Rubric,
    RubricStatus,
)
from app.services import orchestrator, rubrics
from app.services.agent_log import log_action
from app.services.llm import DocumentBlock, LLMError, StructuredLLM

JOB_STATUS_VI = {"draft": "Nháp", "pending_approval": "Chờ phê duyệt", "open": "Đang mở", "paused": "Tạm dừng",
                 "closed": "Đã đóng", "cancelled": "Đã hủy"}
JD_SOURCE_VI = {"upload": "HR tải lên", "jd_agent": "Agent soạn từ yêu cầu tuyển dụng",
                "agent_revision": "Agent sửa theo trao đổi với HR", "hr_edit": "HR tự sửa", "legacy": "Hệ thống cũ"}
REVISE_PROMPT = ("revise_jd", "v2")  # v2: 7-section JD structure
MAX_CONVERSATION = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy vị trí tuyển dụng.", 404)
    return job


def latest_jd(db: Session, job_id: int) -> JobDescription | None:
    return db.execute(select(JobDescription).where(JobDescription.job_id == job_id)
                      .order_by(JobDescription.version.desc()).limit(1)).scalar_one_or_none()


def latest_rubric(db: Session, job_id: int) -> Rubric | None:
    return db.execute(select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())
                      .limit(1)).scalar_one_or_none()


def locked_rubric(db: Session, job_id: int) -> Rubric | None:
    return db.execute(select(Rubric).where(Rubric.job_id == job_id, Rubric.status == RubricStatus.approved_locked)
                      .order_by(Rubric.version.desc()).limit(1)).scalar_one_or_none()


def add_jd_version(db: Session, job: Job, text: str, source: str, actor: str, note: str | None = None) -> JobDescription:
    n = (db.execute(select(func.max(JobDescription.version)).where(JobDescription.job_id == job.id)).scalar() or 0) + 1
    jd = JobDescription(job_id=job.id, version=n, text=text, source=source, note=note, created_by=actor)
    db.add(jd)
    job.raw_text = text
    db.flush()
    return jd


def say(job: Job, who: str, text: str, jd_version: int | None = None, questions: list[str] | None = None) -> None:
    conv = list(job.conversation or [])
    conv.append({"role": who, "text": text, "at": _now().isoformat(), "jd_version": jd_version,
                 "questions": questions or []})
    job.conversation = conv[-MAX_CONVERSATION:]


# ---------------------------------------------------------------- creation
def on_created(db: Session, job: Job, source: str, role: Role, intro: str, questions: list[str] | None = None) -> None:
    """Every new position: status draft, JD version 1, the agent's first message, event."""
    job.status = "draft"
    jd = add_jd_version(db, job, job.raw_text, source, role.value if source == "upload" else "job_creation")
    say(job, "agent", intro, jd.version, questions)
    db.commit()
    orchestrator.emit(db, "recruitment_request_created", "job", job.id, {"source": source})


def attach_rubric(db: Session, job_id: int, rubric_id: int) -> None:
    """A rubric draft proposed from the latest JD version remembers that version (BR02)."""
    jd = latest_jd(db, job_id)
    rubric = db.get(Rubric, rubric_id)
    if jd is not None and rubric is not None and rubric.status != RubricStatus.approved_locked:
        rubric.jd_version_id = jd.id
    # Older drafts of the same position are superseded by the new proposal.
    for old in db.execute(select(Rubric).where(Rubric.job_id == job_id, Rubric.id != rubric_id,
                                               Rubric.status == RubricStatus.draft)).scalars():
        db.delete(old)
    db.flush()


# ---------------------------------------------------------------- Job Creation Agent conversation
class JDRevision(BaseModel):
    reply: str = Field(max_length=2000)
    changed: bool = False
    jd_text: str = Field(default="", max_length=20000)
    questions: list[str] = Field(default_factory=list, max_length=3)


def chat(db: Session, job_id: int, message: str, role: Role, llm: StructuredLLM) -> dict:
    """HR talks to the agent; the agent answers, asks what is missing and, when needed, writes a new JD
    version. The rubric is then out of date until HR asks for a new proposal (one button)."""
    from app.services.jd_agent import is_discriminatory

    job = get_job(db, job_id)
    if job.status not in ("draft", "open", "paused"):
        raise AppError("job_not_editable", "Vị trí đang chờ duyệt hoặc đã đóng; không sửa JD được.", 409)
    message = message.strip()
    if not message:
        raise AppError("empty_message", "Hãy nhập nội dung trao đổi.", 400)
    say(job, "hr", message)
    db.commit()
    name, version = REVISE_PROMPT
    history = "\n".join(f"{m['role'].upper()}: {m['text']}" for m in (job.conversation or [])[-12:])
    docs = [DocumentBlock("current_jd", job.raw_text[:12000]), DocumentBlock("conversation", history)]
    if job.requisition:
        from app.services.jd_agent import Requisition, _request_text
        try:
            docs.append(DocumentBlock("hiring_request", _request_text(Requisition(**job.requisition))))
        except Exception:
            pass
    with orchestrator.agent_run(db, "job_creation", None, f"job:{job_id}") as run:
        try:
            out, _meta = llm.generate(JDRevision, load_prompt(name, version),
                                      f"Tin nhắn mới nhất của HR: {message[:3000]}", docs, name, version)
        except LLMError as exc:
            raise AppError(exc.code, str(exc), 502) from exc
        jd_version = None
        removed = []
        if out.changed and out.jd_text.strip():
            lines = out.jd_text.strip().splitlines()
            kept = [ln for ln in lines if not is_discriminatory(ln)]
            removed = [ln for ln in lines if is_discriminatory(ln)]
            if job.status != "draft":
                # The JD of an approved position changes only through a new version that is approved again.
                new_rubric_version(db, job_id, role, reason="Sửa JD sau khi vị trí đã mở")
            jd = add_jd_version(db, job, "\n".join(kept), "agent_revision", "job_creation", message[:300])
            jd_version = jd.version
        reply = out.reply + (f"\n(Đã bỏ {len(removed)} dòng có yêu cầu có thể phân biệt đối xử.)" if removed else "")
        say(job, "agent", reply, jd_version, out.questions)
        run.output_summary = (f"Sửa JD thành phiên bản {jd_version}." if jd_version else "Trả lời HR, không sửa JD.")
        log_action(db, "job_creation", "jd_revised" if jd_version else "agent_replied", job_id, "job", str(job_id),
                   run.output_summary)
        db.commit()
    return detail(db, job_id)


def edit_jd(db: Session, job_id: int, text: str, role: Role) -> dict:
    job = get_job(db, job_id)
    if job.status not in ("draft", "open", "paused"):
        raise AppError("job_not_editable", "Vị trí đang chờ duyệt hoặc đã đóng; không sửa JD được.", 409)
    if job.status != "draft":
        new_rubric_version(db, job_id, role, reason="HR sửa JD sau khi vị trí đã mở")
    jd = add_jd_version(db, job, text.strip(), "hr_edit", role.value)
    say(job, "hr", f"HR tự sửa JD (phiên bản {jd.version}).", jd.version)
    log_action(db, role.value, "jd_edited", job_id, "job", str(job_id), f"HR sửa JD thành phiên bản {jd.version}")
    db.commit()
    return detail(db, job_id)


def propose_rubric(db: Session, job_id: int, role: Role, llm: StructuredLLM | None = None) -> dict:
    """Job Creation Agent analyses the latest JD into a rubric draft (Agent 1 pipeline)."""
    from app.services import workflow

    job = get_job(db, job_id)
    if job.status in ("pending_approval", "closed", "cancelled"):
        raise AppError("job_not_editable", "Vị trí đang chờ duyệt hoặc đã đóng.", 409)
    with orchestrator.agent_run(db, "job_creation", None, f"job:{job_id}") as run:
        out = workflow.run_job_analysis(db, job_id, llm)
        attach_rubric(db, job_id, out["rubric_id"])
        rubric = db.get(Rubric, out["rubric_id"])
        jd = latest_jd(db, job_id)
        say(job, "agent", f"Tôi đã đề xuất rubric v{rubric.version} từ JD phiên bản {jd.version if jd else '?'}: "
                          f"{len(rubric.criteria)} tiêu chí. HR xem tab Rubric, chỉnh nếu cần rồi gửi phê duyệt.",
            jd.version if jd else None)
        run.output_summary = f"Đề xuất rubric v{rubric.version} ({len(rubric.criteria)} tiêu chí)."
        log_action(db, "job_creation", "rubric_drafted", job_id, "rubric", str(rubric.id), run.output_summary)
        db.commit()
    return {"rubric": rubrics.serialize(rubric), "thread_id": out["thread_id"]}


def new_rubric_version(db: Session, job_id: int, role: Role, reason: str = "") -> Rubric:
    """After approval, a change is a new rubric version (draft) copied from the locked one."""
    latest = latest_rubric(db, job_id)
    if latest is not None and latest.status != RubricStatus.approved_locked:
        return latest  # a revision is already in progress
    src = locked_rubric(db, job_id)
    if src is None:
        raise AppError("no_rubric", "Vị trí chưa có rubric.", 409)
    copy = rubrics.new_version(db, src.id, role)
    log_action(db, role.value, "rubric_new_version", job_id, "rubric", str(copy.id),
               f"Tạo rubric v{copy.version} (nháp) từ v{src.version}. {reason}".strip())
    return copy


# ---------------------------------------------------------------- special requirements
def set_special_requirements(db: Session, job_id: int, items: list, role: Role) -> dict:
    """HR declares requirements on protected attributes (services/protected.py). Each one needs HR's
    confirmation and a job-related justification; it waits for the Hiring Manager's approval (given with the
    next JD/rubric approval) and is never scored by the AI: HR checks it by hand."""
    from app.services.protected import ATTRIBUTES

    job = get_job(db, job_id)
    if job.status in ("closed", "cancelled"):
        raise AppError("invalid_transition", "Vị trí đã đóng hoặc đã hủy.", 409)
    unconfirmed = [ATTRIBUTES[i.attribute] for i in items if not i.hr_confirmed]
    if unconfirmed:
        raise AppError("special_requirement_unconfirmed", "HR cần xác nhận từng yêu cầu đặc thù (có căn cứ phù hợp với "
                       "tính chất công việc) trước khi lưu.", 422, {"errors": unconfirmed})
    old = {(sr.get("attribute"), sr.get("requirement"), sr.get("justification")): sr for sr in job.special_requirements or []}
    out = []
    for i in items:
        key = (i.attribute, i.requirement.strip(), i.justification.strip())
        kept = old.get(key)
        out.append(kept if kept else {
            "attribute": i.attribute, "attribute_label": ATTRIBUTES[i.attribute], "requirement": key[1],
            "justification": key[2], "hr_confirmed": True, "status": "pending_approval", "approved_at": None})
    job.special_requirements = out
    labels = ", ".join(sr["attribute_label"] for sr in out) or "không có"
    log_action(db, role.value, "special_requirements_set", job_id, "job", str(job_id),
               f"HR cập nhật yêu cầu đặc thù: {labels}.")
    say(job, "hr", f"HR cập nhật yêu cầu đặc thù ({labels}); "
                   + ("chờ Hiring Manager phê duyệt." if any(sr["status"] != "approved" for sr in out) else "không có thay đổi cần duyệt."))
    db.commit()
    return detail(db, job_id)


# ---------------------------------------------------------------- approval
def submit_for_approval(db: Session, job_id: int, role: Role) -> dict:
    job = get_job(db, job_id)
    rubric = latest_rubric(db, job_id)
    jd = latest_jd(db, job_id)
    if job.status not in ("draft", "pending_approval", "open", "paused"):
        raise AppError("invalid_transition", "Vị trí không ở trạng thái gửi phê duyệt được.", 409)
    if rubric is None or rubric.status != RubricStatus.draft:
        raise AppError("no_draft_rubric", "Cần có rubric nháp (bấm “Đề xuất rubric”) trước khi gửi phê duyệt.", 409)
    if jd is not None and rubric.jd_version_id not in (None, jd.id):
        raise AppError("rubric_outdated", "JD đã được sửa sau khi đề xuất rubric. Hãy đề xuất lại rubric theo JD mới, "
                       "hoặc tự chỉnh rubric rồi gửi.", 409)
    if jd is not None:
        rubric.jd_version_id = jd.id
    rubrics.hr_review(db, rubric.id, role)
    if job.status == "draft":
        job.status = "pending_approval"
    job.review_comment = None
    say(job, "hr", f"HR gửi JD phiên bản {jd.version if jd else '?'} và rubric v{rubric.version} cho Hiring Manager phê duyệt.",
        jd.version if jd else None)
    db.commit()
    orchestrator.emit(db, "jd_submitted_for_approval", "job", job_id, {"rubric_id": rubric.id})
    return detail(db, job_id)


def approve(db: Session, job_id: int, role: Role) -> dict:
    from app.services import workflow

    job = get_job(db, job_id)
    rubric = latest_rubric(db, job_id)
    if rubric is None or rubric.status != RubricStatus.hr_reviewed:
        raise AppError("invalid_transition", "Chưa có JD và rubric nào HR gửi phê duyệt.", 409)
    previous = locked_rubric(db, job_id)
    rubrics.approve(db, rubric.id, role)
    # Special requirements (protected attributes) are approved together with the JD and rubric.
    if job.special_requirements:
        job.special_requirements = [
            {**sr, "status": "approved", "approved_at": sr.get("approved_at") or _now().isoformat(),
             "approved_by_role": sr.get("approved_by_role") or role.value} for sr in job.special_requirements]
    first_open = job.status == "pending_approval"
    if job.status in ("pending_approval",):
        job.status = "open"
    job.opened_at = job.opened_at or _now()
    job.review_comment = None
    say(job, "hiring_manager", f"Hiring Manager phê duyệt và khóa rubric v{rubric.version}"
                               + ("; vị trí mở." if first_open else "."))
    db.commit()
    resumed = workflow.resume_after_approval(db, rubric.id)
    if previous is not None:
        orchestrator.emit(db, "rubric_updated", "job", job_id, {"rubric_id": rubric.id, "previous": previous.id},
                          key=f"rubric_updated:{rubric.id}")
    if job.status == "open":
        orchestrator.emit(db, "job_approved", "job", job_id, {"rubric_id": rubric.id}, key=f"job_approved:{rubric.id}")
    return {**detail(db, job_id), "workflow": resumed}


def request_changes(db: Session, job_id: int, comment: str, role: Role) -> dict:
    job = get_job(db, job_id)
    rubric = latest_rubric(db, job_id)
    if rubric is None or rubric.status != RubricStatus.hr_reviewed:
        raise AppError("invalid_transition", "Không có bản nào đang chờ phê duyệt.", 409)
    if not comment.strip():
        raise AppError("comment_required", "Hãy ghi rõ cần chỉnh gì để HR sửa.", 400)
    rubric.status = RubricStatus.draft
    rubric.hr_reviewed_by_role, rubric.hr_reviewed_at = None, None
    if job.status == "pending_approval":
        job.status = "draft"
    job.review_comment = comment.strip()
    say(job, "hiring_manager", f"Yêu cầu chỉnh sửa: {comment.strip()}")
    log_action(db, role.value, "changes_requested", job_id, "job", str(job_id), f"Hiring Manager yêu cầu chỉnh sửa: {comment.strip()[:300]}")
    db.commit()
    orchestrator.emit(db, "job_changes_requested", "job", job_id, {"comment": comment.strip()[:500]})
    return detail(db, job_id)


TRANSITIONS = {
    "pause": ({"open"}, "paused", "Tạm dừng vị trí"),
    "reopen": ({"paused"}, "open", "Mở lại vị trí"),
    "close": ({"open", "paused"}, "closed", "Đóng vị trí"),
    "cancel": ({"draft", "pending_approval", "paused"}, "cancelled", "Hủy vị trí"),
}


def transition(db: Session, job_id: int, action: str, role: Role, reason: str | None = None) -> dict:
    job = get_job(db, job_id)
    if action not in TRANSITIONS:
        raise AppError("invalid_action", "Thao tác không hợp lệ.", 400)
    allowed, target, label = TRANSITIONS[action]
    if job.status not in allowed:
        raise AppError("invalid_transition", f"Không thể “{label.lower()}” khi vị trí đang ở trạng thái "
                       f"“{JOB_STATUS_VI.get(job.status, job.status)}”.", 409)
    job.status = target
    say(job, role.value, label + (f": {reason.strip()}" if reason and reason.strip() else ""))
    log_action(db, role.value, f"job_{action}", job_id, "job", str(job_id), label + (f" ({reason})" if reason else ""))
    db.commit()
    if target in ("closed", "cancelled", "paused"):
        orchestrator.emit(db, "job_closed", "job", job_id, {"status": target})
    return detail(db, job_id)


# ---------------------------------------------------------------- read
def display_title(db: Session, job: Job) -> str:
    if job.custom_title:
        return job.custom_title
    analysis = db.execute(select(JDAnalysisRecord.analysis).where(JDAnalysisRecord.job_id == job.id)
                          .order_by(JDAnalysisRecord.id.desc()).limit(1)).scalar_one_or_none()
    title = str((analysis or {}).get("title") or "").strip()
    if not title:
        return job.title
    return title.capitalize() if title.isupper() else title


def _match_counts(db: Session, job_id: int) -> dict:
    rows = db.execute(select(CandidateJobMatch.status, func.count()).where(CandidateJobMatch.job_id == job_id)
                      .group_by(CandidateJobMatch.status)).all()
    by = {s: n for s, n in rows}
    contacts = db.execute(select(func.count(func.distinct(CandidateContact.pool_candidate_id)))
                          .where(CandidateContact.job_id == job_id)).scalar() or 0
    return {"matches": sum(n for s, n in by.items() if s != "not_matched"), "evaluated": by.get("evaluated", 0),
            "needs_hr_review": by.get("needs_hr_review", 0), "stale": by.get("stale", 0),
            "in_progress": sum(by.get(s, 0) for s in ("queued", "matching", "evaluation_pending", "evaluating")),
            "contacted": contacts}


def _rubric_brief(r: Rubric | None) -> dict | None:
    return {"id": r.id, "version": r.version, "status": r.status.value, "jd_version_id": r.jd_version_id} if r else None


def summary(db: Session, job: Job) -> dict:
    latest, locked, jd = latest_rubric(db, job.id), locked_rubric(db, job.id), latest_jd(db, job.id)
    return {
        "id": job.id, "title": job.title, "display_title": display_title(db, job), "custom_title": job.custom_title,
        "department": job.department, "status": job.status, "status_label": JOB_STATUS_VI.get(job.status, job.status),
        "opened_at": job.opened_at, "created_at": job.created_at, "archived": bool(job.archived),
        "origin": job.origin, "source_filename": job.source_filename, "language": job.language,
        "latest_rubric": _rubric_brief(latest), "locked_rubric": _rubric_brief(locked),
        "jd_version": jd.version if jd else None,
        "rubric_outdated": bool(latest and latest.status == RubricStatus.draft and jd and latest.jd_version_id not in (None, jd.id)),
        "review_comment": job.review_comment, "requisition": job.requisition,
        "counts": _match_counts(db, job.id),
    }


def detail(db: Session, job_id: int) -> dict:
    job = get_job(db, job_id)
    analysis = db.execute(select(JDAnalysisRecord).where(JDAnalysisRecord.job_id == job_id)
                          .order_by(JDAnalysisRecord.id.desc()).limit(1)).scalar_one_or_none()
    jds = db.execute(select(JobDescription).where(JobDescription.job_id == job_id)
                     .order_by(JobDescription.version.desc())).scalars().all()
    rubs = db.execute(select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())).scalars().all()
    jd_ver = {j.id: j.version for j in jds}
    return {
        **summary(db, job), "raw_text": job.raw_text, "conversation": job.conversation or [],
        "analysis": analysis.analysis if analysis else None, "jd_draft": job.jd_draft,
        "special_requirements": job.special_requirements or [],
        "jd_versions": [{"id": j.id, "version": j.version, "source": j.source, "source_label": JD_SOURCE_VI.get(j.source, j.source),
                         "note": j.note, "created_by": j.created_by, "created_at": j.created_at, "text": j.text} for j in jds],
        "rubrics": [{"id": r.id, "version": r.version, "status": r.status.value, "created_at": r.created_at,
                     "approved_at": r.approved_at, "jd_version": jd_ver.get(r.jd_version_id)} for r in rubs],
    }


def list_jobs(db: Session, status: str | None = None, include_archived: bool = False) -> list[dict]:
    stmt = select(Job).order_by(Job.id.desc())
    if not include_archived:
        stmt = stmt.where(Job.archived.is_(False))
    if status:
        stmt = stmt.where(Job.status == status)
    return [summary(db, j) for j in db.execute(stmt).scalars()]
