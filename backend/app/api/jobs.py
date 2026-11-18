from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role, current_role, require_role
from app.db.models import JDAnalysisRecord, Job, Rubric
from app.db.session import get_db
from app.schemas.common import ParseStatus
from app.services import rubrics, workflow
from app.services.documents import parse_document, segments_to_text

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

DB = Annotated[Session, Depends(get_db)]


def _display_title(db: Session, job: Job) -> str:
    """Human-friendly JD name: the role title extracted by Agent 1 if available, else the file's first line.
    The first line is often a company header ("Company Description", "TUYỂN DỤNG:"), so it is only a fallback."""
    analysis = db.execute(
        select(JDAnalysisRecord.analysis).where(JDAnalysisRecord.job_id == job.id).order_by(JDAnalysisRecord.id.desc()).limit(1)
    ).scalar_one_or_none()
    title = str((analysis or {}).get("title") or "").strip()
    if not title:
        return job.title
    if title.isupper():  # "CHUYÊN VIÊN PHÂN TÍCH" -> "Chuyên viên phân tích"
        title = title.capitalize()
    return title


def _job_summary(db: Session, job: Job) -> dict:
    latest = db.execute(
        select(Rubric).where(Rubric.job_id == job.id).order_by(Rubric.version.desc()).limit(1)
    ).scalar_one_or_none()
    return {
        "id": job.id,
        "title": job.title,
        "display_title": _display_title(db, job),
        "source_filename": job.source_filename,
        "language": job.language,
        "created_at": job.created_at,
        "latest_rubric": {"id": latest.id, "version": latest.version, "status": latest.status.value} if latest else None,
    }


@router.post("")
async def upload_jd(db: DB, file: Annotated[UploadFile, File()], role: Annotated[Role, Depends(require_role(Role.hr))]):
    data = await file.read()
    result = parse_document(file.filename or "jd", data)
    if result.status != ParseStatus.parsed:
        raise AppError("invalid_file", "Không đọc được JD. Chỉ hỗ trợ PDF/DOCX có văn bản.", 400,
                       {"parse_status": result.status.value, "reason": result.error_message})
    text = segments_to_text(result.segments)
    title = result.segments[0].text.splitlines()[0][:300] if result.segments else (file.filename or "JD")
    job = Job(title=title, source_filename=file.filename, raw_text=text)
    db.add(job)
    db.commit()
    return {**_job_summary(db, job), "raw_text": text, "warnings": [w.value for w in result.warnings]}


@router.get("")
def list_jobs(db: DB, _: Annotated[Role, Depends(current_role)]):
    jobs = db.execute(select(Job).order_by(Job.id.desc())).scalars().all()
    return [_job_summary(db, j) for j in jobs]


@router.get("/{job_id}")
def get_job(job_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    analysis = db.execute(
        select(JDAnalysisRecord).where(JDAnalysisRecord.job_id == job_id).order_by(JDAnalysisRecord.id.desc()).limit(1)
    ).scalar_one_or_none()
    return {**_job_summary(db, job), "raw_text": job.raw_text, "analysis": analysis.analysis if analysis else None}


@router.post("/{job_id}/analyze")
def analyze_job(job_id: int, db: DB, _: Annotated[Role, Depends(require_role(Role.hr))]):
    result = workflow.run_job_analysis(db, job_id)
    rubric = rubrics.get_rubric(db, result["rubric_id"])
    return {"rubric": rubrics.serialize(rubric), "thread_id": result["thread_id"]}


@router.get("/{job_id}/rubrics")
def list_rubrics(job_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    items = db.execute(select(Rubric).where(Rubric.job_id == job_id).order_by(Rubric.version.desc())).scalars().all()
    return [{"id": r.id, "version": r.version, "status": r.status.value, "created_at": r.created_at} for r in items]
