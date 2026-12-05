import re
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role, current_role, require_role
from app.db.models import AuditEvent, Job, Rubric
from app.db.session import get_db
from app.schemas.common import ParseStatus
from app.services import matching, positions
from app.services.documents import parse_document, segments_to_text
from app.services.protected import SpecialRequirement

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

DB = Annotated[Session, Depends(get_db)]


def _job_summary(db: Session, job: Job) -> dict:
    return positions.summary(db, job)


_CV_MARKERS = re.compile(r"curriculum vitae|\bresume\b|họ và tên|họ tên\s*:|ngày sinh|date of birth|mục tiêu nghề nghiệp|career objective"
                         r"|hồ sơ ứng viên|thông tin cá nhân|personal information", re.I)
# JD section headings at the start of a line (a CV may say "requirements gathering" in its skills, so
# words alone are not enough), plus a few phrases only job ads use.
_JD_MARKERS = re.compile(
    r"^\W*(mô tả công việc|yêu cầu ứng viên|yêu cầu công việc|yêu cầu\s*:|quyền lợi|phúc lợi|job description|responsibilities"
    r"|key responsibilities|requirements|qualifications|benefits|what we offer|how to apply|cách thức ứng tuyển)\b"
    r"|we are looking for|chúng tôi đang tìm|tuyển dụng\s*:", re.I | re.M)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(\+84|0)[\s.\-]?\d{2,3}([\s.\-]?\d{3}){2}(?!\d)")


def looks_like_cv(text: str) -> bool:
    """Heuristic guard against uploading a CV as a JD (seen in the hosted trial). A JD can contain an HR
    email, so we only flag text that has CV markers or personal contact data AND no JD markers."""
    head = text[:3000]
    cv_signals = bool(_CV_MARKERS.search(head)) + bool(_EMAIL.search(head) and _PHONE.search(head))
    return cv_signals >= 1 and not _JD_MARKERS.search(text)


@router.post("")
async def upload_jd(db: DB, file: Annotated[UploadFile, File()], role: Annotated[Role, Depends(require_role(Role.hr))],
                    force: Annotated[bool, Form()] = False):
    data = await file.read()
    result = parse_document(file.filename or "jd", data)
    if result.status != ParseStatus.parsed:
        raise AppError("invalid_file", "Không đọc được JD. Chỉ hỗ trợ PDF/DOCX có văn bản.", 400,
                       {"parse_status": result.status.value, "reason": result.error_message})
    text = segments_to_text(result.segments)
    if not force and looks_like_cv(text):
        raise AppError("looks_like_cv", "File này có vẻ là một CV chứ không phải JD (có thông tin cá nhân, không có phần "
                       "mô tả công việc / yêu cầu). CV phải tải ở phần “Sàng lọc CV” trong trang của một JD.", 400)
    title = result.segments[0].text.splitlines()[0][:300] if result.segments else (file.filename or "JD")
    job = Job(title=title, source_filename=file.filename, raw_text=text)
    db.add(job)
    db.flush()
    from app.services.agent_log import log_action
    log_action(db, role.value, "jd_uploaded", job.id, "job", str(job.id), "HR tải lên file JD")
    positions.on_created(db, job, "upload", role, "HR đã tải JD lên (phiên bản 1). Tôi có thể đề xuất rubric từ JD này, "
                         "hoặc HR nhắn để tôi chỉnh JD trước.")
    return {**positions.detail(db, job.id), "warnings": [w.value for w in result.warnings]}


@router.get("")
def list_jobs(db: DB, _: Annotated[Role, Depends(current_role)], include_archived: bool = False,
              status: str | None = None):
    return positions.list_jobs(db, status, include_archived)


@router.get("/{job_id}/matches")
def list_job_matches(job_id: int, db: DB, role: Annotated[Role, Depends(current_role)], status: str | None = None):
    """Candidates matched to this position (from the pool), with their evaluation and contact state.
    Names are shown to both roles (decision 19/11/2026); access is audited."""
    positions.get_job(db, job_id)
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="job", entity_id=str(job_id)))
    db.commit()
    return matching.list_matches(db, role, job_id=job_id, status=status)


class PositionIn(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    department: str | None = Field(default=None, max_length=200)


@router.patch("/{job_id}")
def update_position(job_id: int, body: PositionIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR sets the position name and department (the extracted title stays as a fallback)."""
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    job.custom_title = (body.title or "").strip() or None
    job.department = (body.department or "").strip() or None
    db.add(AuditEvent(actor_role=role.value, action="position_updated", entity_type="job", entity_id=str(job_id)))
    db.commit()
    return _job_summary(db, job)


class ArchiveIn(BaseModel):
    archived: bool


@router.post("/{job_id}/archive")
def archive_job(job_id: int, body: ArchiveIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Hide/unhide a JD (wrong upload, duplicate). Nothing is deleted; locked rubrics and runs are kept."""
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    job.archived = body.archived
    db.add(AuditEvent(actor_role=role.value, action="job_archived" if body.archived else "job_unarchived",
                      entity_type="job", entity_id=str(job_id)))
    db.commit()
    return _job_summary(db, job)


@router.get("/{job_id}")
def get_job(job_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return positions.detail(db, job_id)


class JDTextIn(BaseModel):
    raw_text: str = Field(min_length=50, max_length=30000)


@router.put("/{job_id}/text")
def edit_jd_text(job_id: int, body: JDTextIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR edits the JD: a new JD version. After approval this opens a new rubric version (approved again)."""
    return positions.edit_jd(db, job_id, body.raw_text, role)


@router.post("/{job_id}/analyze")
def analyze_job(job_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Job Creation Agent proposes a rubric draft from the latest JD version."""
    return positions.propose_rubric(db, job_id, role, _llm())


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=3000)


@router.post("/{job_id}/chat")
def chat(job_id: int, body: ChatIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR talks to the Job Creation Agent about the JD."""
    return positions.chat(db, job_id, body.message, role, _llm())


class SpecialRequirementsIn(BaseModel):
    items: list[SpecialRequirement] = Field(default_factory=list, max_length=6)


@router.put("/{job_id}/special-requirements")
def set_special_requirements(job_id: int, body: SpecialRequirementsIn, db: DB,
                             role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR declares special requirements on personal attributes; used at once to filter matched CVs."""
    return positions.set_special_requirements(db, job_id, body.items, role)


class SelectIn(BaseModel):
    pool_candidate_ids: list[int] = Field(min_length=1, max_length=50)


@router.post("/{job_id}/candidates")
def select_candidates(job_id: int, body: SelectIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR confirms candidates picked from the Candidate Pool; matching starts for each of them."""
    return matching.select_candidates(db, job_id, body.pool_candidate_ids, role)


@router.delete("/{job_id}/candidates/{pc_id}")
def remove_candidate(job_id: int, pc_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Takes a candidate off the position; the profile stays in the pool."""
    return matching.serialize(db, matching.remove_from_job(db, job_id, pc_id, role), role)


class ReevaluateIn(BaseModel):
    match_ids: list[int] = Field(min_length=1, max_length=50)


@router.post("/{job_id}/reevaluate")
def reevaluate(job_id: int, body: ReevaluateIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Selective re-evaluation of the candidates HR picked (e.g. stale after a CV or rubric change)."""
    return matching.request_reevaluation(db, job_id, body.match_ids, role)


@router.post("/{job_id}/submit-approval")
def submit_approval(job_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    return positions.submit_for_approval(db, job_id, role)


@router.post("/{job_id}/approve")
def approve(job_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hiring_manager))]):
    return positions.approve(db, job_id, role)


class CommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=2000)


@router.post("/{job_id}/request-changes")
def request_changes(job_id: int, body: CommentIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hiring_manager))]):
    return positions.request_changes(db, job_id, body.comment, role)


class TransitionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/{job_id}/new-rubric-version")
def new_rubric_version(job_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Change an approved position: a new rubric version (draft) that must be approved again."""
    positions.new_rubric_version(db, job_id, role, reason="HR muốn thay đổi tiêu chí")
    db.commit()
    return positions.detail(db, job_id)


@router.post("/{job_id}/{action}")
def lifecycle(job_id: int, action: str, body: TransitionIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """pause | reopen | close | cancel."""
    if action not in positions.TRANSITIONS:
        raise AppError("not_found", "Không tìm thấy thao tác.", 404)
    return positions.transition(db, job_id, action, role, body.reason)


def _llm():
    from app.services import orchestrator
    from app.services.llm import LLMError, get_llm

    if "llm" in orchestrator.overrides:
        return orchestrator.overrides["llm"]
    try:
        return get_llm()
    except LLMError as exc:
        raise AppError(exc.code, str(exc), 502) from exc


@router.get("/{job_id}/rubrics")
def list_rubrics(job_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    items = db.execute(select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())).scalars().all()
    return [{"id": r.id, "version": r.version, "status": r.status.value, "created_at": r.created_at} for r in items]


@router.delete("/{job_id}")
def delete_job(job_id: int, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Permanently deletes the position: JD, every rubric version, every screening run, CV and result."""
    from app.services import deletion

    return deletion.delete_job(db, job_id, role)


@router.get("/{job_id}/analytics")
def job_analytics(job_id: int, db: DB, role: Annotated[Role, Depends(current_role)], rubric_id: int | None = None):
    """Statistics over every scored candidate of one rubric version (score distribution, coverage per
    criterion, competency averages) plus per-candidate data for a free-choice radar. Names are shown
    to both roles (decision 19/11/2026); access is audited."""
    from app.services import analytics

    data = analytics.job_analytics(db, job_id, rubric_id)
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="job", entity_id=str(job_id)))
    db.commit()
    return data
