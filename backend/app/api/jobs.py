import re
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role, current_role, require_role
from app.db.models import (
    AuditEvent,
    Candidate,
    CandidateDecision,
    CandidateIdentity,
    CandidateScoreRecord,
    JDAnalysisRecord,
    Job,
    Rubric,
    ScreeningRun,
)
from app.db.session import get_db
from app.schemas.common import ParseStatus
from app.services import rubrics, workflow
from app.services.decisions import decision_view
from app.services.documents import parse_document, segments_to_text

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

DB = Annotated[Session, Depends(get_db)]


def _display_title(db: Session, job: Job) -> str:
    """Human-friendly JD name: the title HR typed, else the role title extracted by Agent 1, else the file's
    first line. The first line is often a company header ("Company Description", "TUYỂN DỤNG:")."""
    if job.custom_title:
        return job.custom_title
    analysis = db.execute(
        select(JDAnalysisRecord.analysis).where(JDAnalysisRecord.job_id == job.id).order_by(JDAnalysisRecord.id.desc()).limit(1)
    ).scalar_one_or_none()
    title = str((analysis or {}).get("title") or "").strip()
    if not title:
        return job.title
    if title.isupper():  # "CHUYÊN VIÊN PHÂN TÍCH" -> "Chuyên viên phân tích"
        title = title.capitalize()
    return title


def _position_stats(db: Session, job_id: int) -> dict:
    """Small dashboard numbers for the position list: runs, CVs received, CVs scored, best score."""
    run_ids = select(ScreeningRun.id).where(ScreeningRun.job_id == job_id)
    runs = db.execute(select(func.count()).select_from(ScreeningRun).where(ScreeningRun.job_id == job_id)).scalar() or 0
    cvs = db.execute(select(func.count()).select_from(Candidate).where(Candidate.run_id.in_(run_ids))).scalar() or 0
    scored, top = db.execute(select(func.count(), func.max(CandidateScoreRecord.total_score))
                             .where(CandidateScoreRecord.run_id.in_(run_ids))).one()
    return {"run_count": runs, "cv_count": cvs, "scored_count": scored or 0, "top_score": top}


def _job_summary(db: Session, job: Job) -> dict:
    latest = db.execute(
        select(Rubric).where(Rubric.job_id == job.id).order_by(Rubric.version.desc()).limit(1)
    ).scalar_one_or_none()
    return {
        **_position_stats(db, job.id),
        "id": job.id,
        "title": job.title,
        "display_title": _display_title(db, job),
        "custom_title": job.custom_title,
        "department": job.department,
        "source_filename": job.source_filename,
        "language": job.language,
        "created_at": job.created_at,
        "latest_rubric": {"id": latest.id, "version": latest.version, "status": latest.status.value} if latest else None,
        "archived": bool(job.archived),
        "origin": job.origin,
        "requisition": job.requisition,
        "jd_draft": job.jd_draft,
    }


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
    db.commit()
    return {**_job_summary(db, job), "raw_text": text, "warnings": [w.value for w in result.warnings]}


@router.get("")
def list_jobs(db: DB, _: Annotated[Role, Depends(current_role)], include_archived: bool = False):
    q = select(Job).order_by(Job.id.desc())
    if not include_archived:
        q = q.where(Job.archived.is_(False))
    return [_job_summary(db, j) for j in db.execute(q).scalars().all()]


@router.get("/{job_id}/candidates")
def list_job_candidates(job_id: int, db: DB, role: Annotated[Role, Depends(current_role)]):
    """Every candidate screened for this position, across all runs, newest first. Shows the candidate's
    name to both roles (decision 19/11/2026); contact details are not included. Access is audited."""
    if db.get(Job, job_id) is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    rows = db.execute(
        select(Candidate, ScreeningRun, Rubric, CandidateScoreRecord, CandidateIdentity, CandidateDecision)
        .join(ScreeningRun, ScreeningRun.id == Candidate.run_id)
        .join(Rubric, Rubric.id == ScreeningRun.rubric_id)
        .outerjoin(CandidateScoreRecord, (CandidateScoreRecord.run_id == Candidate.run_id)
                   & (CandidateScoreRecord.candidate_id == Candidate.id))
        .outerjoin(CandidateIdentity, CandidateIdentity.candidate_id == Candidate.id)
        .outerjoin(CandidateDecision, CandidateDecision.candidate_id == Candidate.id)
        .where(ScreeningRun.job_id == job_id)
        .order_by(Candidate.created_at.desc(), Candidate.id.desc())
    ).all()
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="job", entity_id=str(job_id)))
    db.commit()
    return [{
        "candidate_id": c.id, "run_id": run.id, "rubric_id": rub.id, "rubric_version": rub.version,
        "file_sha256": c.file_sha256,  # same CV screened again (new rubric version, re-upload) -> grouped in the UI
        "created_at": c.created_at, "parse_status": c.parse_status.value, "screening_error": c.screening_error,
        "total_score": score.total_score if score else None,
        "must_have_flags": list(score.must_have_flags) if score else [],
        "full_name": ident.full_name if ident else None,
        "original_filename": ident.original_filename if ident else None,
        "decision": decision_view(dec),
    } for c, run, rub, score, ident, dec in rows]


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
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    analysis = db.execute(
        select(JDAnalysisRecord).where(JDAnalysisRecord.job_id == job_id).order_by(JDAnalysisRecord.id.desc()).limit(1)
    ).scalar_one_or_none()
    return {**_job_summary(db, job), "raw_text": job.raw_text, "analysis": analysis.analysis if analysis else None}


class JDTextIn(BaseModel):
    raw_text: str = Field(min_length=50, max_length=30000)


@router.put("/{job_id}/text")
def edit_jd_text(job_id: int, body: JDTextIn, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """HR edits the JD (e.g. adds benefits to an agent draft). Only while no rubric of the position is locked:
    the locked rubric must keep matching the JD it was approved from. The rubric is then re-analysed."""
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    locked = db.execute(select(Rubric.id).where(Rubric.job_id == job_id, Rubric.status == "approved_locked")).first()
    if locked:
        raise AppError("jd_locked", "Rubric của vị trí này đã khóa nên JD không sửa được nữa. Hãy mở vị trí mới nếu yêu cầu thay đổi.", 409)
    job.raw_text = body.raw_text.strip()
    from app.services.agent_log import log_action
    log_action(db, role.value, "jd_edited", job.id, "job", str(job.id), "HR chỉnh sửa nội dung JD")
    db.commit()
    return analyze_job(job_id, db, role)


@router.post("/{job_id}/analyze")
def analyze_job(job_id: int, db: DB, _: Annotated[Role, Depends(require_role(Role.hr))]):
    result = workflow.run_job_analysis(db, job_id)
    rubric = rubrics.get_rubric(db, result["rubric_id"])
    from app.services.agent_log import log_action
    log_action(db, "jd_agent", "rubric_drafted", job_id, "rubric", str(rubric.id),
               f"Phân tích JD và đề xuất rubric v{rubric.version}; chờ HR rà soát")
    db.commit()
    return {"rubric": rubrics.serialize(rubric), "thread_id": result["thread_id"]}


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
