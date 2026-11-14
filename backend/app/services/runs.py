"""Screening runs (Tracker F10, F13, F21, F27).

A run = one locked rubric + up to MAX_CVS_PER_RUN CVs. Files are stored locally (gitignored,
may contain PII). The LangGraph workflow runs in the background; each CV branch uses its own DB
session so one bad CV cannot affect the others.
"""

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.agents.graph import WorkflowDeps, build_graph
from app.agents.nodes.cv_parsing import process_cv
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    AuditEvent,
    Candidate,
    CandidateIdentity,
    CVDocument,
    Rubric,
    ScreeningRun,
)
from app.db.session import SessionLocal
from app.schemas.common import RubricStatus, RunStatus
from app.services import rubrics
from app.services.llm import StructuredLLM, get_llm

IDENTITY_FIELDS = (
    "full_name", "email", "phone", "address", "date_of_birth", "gender", "hometown",
    "marital_status", "national_id",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_run(db: Session, rubric_id: int, files: list[tuple[str, bytes]]) -> tuple[ScreeningRun, list[dict]]:
    settings = get_settings()
    rubric = db.get(Rubric, rubric_id)
    if rubric is None:
        raise AppError("rubric_not_found", "Không tìm thấy rubric.", 404)
    if rubric.status != RubricStatus.approved_locked:
        raise AppError("rubric_not_locked", "Rubric chưa được Hiring Manager phê duyệt và khóa. Chưa thể sàng lọc CV.", 409)
    if not files:
        raise AppError("no_files", "Chưa chọn CV nào.", 400)
    if len(files) > settings.max_cvs_per_run:
        raise AppError("too_many_files", f"Tối đa {settings.max_cvs_per_run} CV mỗi lượt.", 400)

    run = ScreeningRun(job_id=rubric.job_id, rubric_id=rubric.id, status=RunStatus.pending,
                       model_name=settings.gemini_model, prompt_versions={}, thread_id=f"run-{uuid.uuid4().hex[:10]}")
    db.add(run)
    db.flush()

    run_dir = Path(settings.upload_dir) / f"run_{run.id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    cv_inputs = []
    for i, (filename, data) in enumerate(files, start=1):
        ext = Path(filename).suffix.lower().lstrip(".") or "bin"
        path = run_dir / f"{i:02d}_{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
        path.write_bytes(data)
        cv_inputs.append({"file_path": str(path), "file_type": ext, "original_filename": filename})
    db.commit()
    return run, cv_inputs


def _persist_candidate(db: Session, run_id: int, cv: dict, data: bytes, outcome) -> str:
    cid = db.execute(text("SELECT next_candidate_id()")).scalar_one()
    parse = outcome.parse
    db.add(Candidate(
        id=cid, run_id=run_id, file_sha256=hashlib.sha256(data).hexdigest(), file_type=cv.get("file_type", "bin"),
        page_count=parse.page_count, parse_status=parse.status,
        parse_warnings=[w.value for w in outcome.warnings], parse_error=parse.error_message or outcome.error,
    ))
    db.flush()
    identity = outcome.redaction.identity if outcome.redaction else {}
    db.add(CandidateIdentity(
        candidate_id=cid, original_filename=cv.get("original_filename"),
        social_links=identity.get("social_links", []), photo_present=bool(identity.get("photo_present")),
        **{k: (str(identity[k])[:200] if identity.get(k) else None) for k in IDENTITY_FIELDS},
    ))
    if outcome.redaction:
        db.add(CVDocument(
            candidate_id=cid,
            redacted_segments=[s.model_dump() for s in outcome.redaction.segments],
            structured=outcome.structured.model_dump() if outcome.structured else None,
            injection_suspected=outcome.injection,
        ))
    db.commit()
    return cid


def _deps(llm: StructuredLLM | None, session_factory=SessionLocal) -> WorkflowDeps:
    def get_status(rubric_id: int) -> str | None:
        with session_factory() as db:
            return rubrics.get_rubric_status(db, rubric_id)

    def parse_cv(branch):
        cv = branch["cv"]
        data = Path(cv["file_path"]).read_bytes()
        outcome = process_cv(llm, cv.get("original_filename") or cv["file_path"], data)
        with session_factory() as db:
            cid = _persist_candidate(db, branch["run_id"], cv, data, outcome)
        return {"candidate_id": cid, "parse_status": outcome.parse.status.value,
                "parse_warnings": [w.value for w in outcome.warnings], "error": outcome.error}

    def screen_cv(branch, parsed):
        # Phase 4 (Agent 3) replaces this stub: screening, evidence validation, Python scoring.
        return {**parsed, "score": None}

    return WorkflowDeps(get_rubric_status=get_status, parse_cv=parse_cv, screen_cv=screen_cv,
                        build_copilot=lambda state: {})


def execute_run(run_id: int, cv_inputs: list[dict], llm: StructuredLLM | None = None,
                session_factory=SessionLocal) -> None:
    """Background entry point. Never raises: failures are recorded on the run."""
    with session_factory() as db:
        run = db.get(ScreeningRun, run_id)
        run.status, run.started_at = RunStatus.running, _now()
        db.commit()
        rubric_id, thread_id = run.rubric_id, run.thread_id
    try:
        if llm is None:
            llm = get_llm()
        graph = build_graph(_deps(llm, session_factory))
        out = graph.invoke({"rubric_id": rubric_id, "run_id": run_id, "cv_inputs": cv_inputs},
                           {"configurable": {"thread_id": thread_id}, "max_concurrency": get_settings().max_parallel_cvs})
        status = RunStatus.stopped if out.get("stop_reason") else RunStatus.completed
        error = out.get("stop_reason")
    except Exception as exc:
        status, error = RunStatus.failed, f"{type(exc).__name__}: {str(exc)[:300]}"
    with session_factory() as db:
        run = db.get(ScreeningRun, run_id)
        run.status, run.error_message, run.finished_at = status, error, _now()
        run.prompt_versions = {"structure_cv": "v1"}
        db.commit()


def serialize_run(db: Session, run: ScreeningRun) -> dict:
    cands = db.execute(select(Candidate).where(Candidate.run_id == run.id).order_by(Candidate.id)).scalars().all()
    docs = {d.candidate_id: d for d in db.execute(
        select(CVDocument).where(CVDocument.candidate_id.in_([c.id for c in cands]))).scalars()}
    items = []
    for c in cands:
        d = docs.get(c.id)
        s = (d.structured or {}) if d else {}
        items.append({
            "candidate_id": c.id, "file_type": c.file_type, "page_count": c.page_count,
            "parse_status": c.parse_status.value, "parse_warnings": c.parse_warnings, "parse_error": c.parse_error,
            "structured_summary": {"experience": len(s.get("experience", [])), "skills": len(s.get("skills", []))} if d else None,
        })
    return {"id": run.id, "job_id": run.job_id, "rubric_id": run.rubric_id, "status": run.status.value,
            "model_name": run.model_name, "error_message": run.error_message, "created_at": run.created_at,
            "started_at": run.started_at, "finished_at": run.finished_at, "candidates": items}


def candidate_detail(db: Session, run_id: int, candidate_id: str) -> dict:
    c = db.get(Candidate, candidate_id)
    if c is None or c.run_id != run_id:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên.", 404)
    d = db.get(CVDocument, candidate_id)
    return {"candidate_id": c.id, "parse_status": c.parse_status.value, "parse_warnings": c.parse_warnings,
            "page_count": c.page_count, "segments": d.redacted_segments if d else [],
            "structured": d.structured if d else None, "injection_suspected": d.injection_suspected if d else False}


def identities(db: Session, run_id: int, role: Role) -> list[dict]:
    """HR-only PII mapping (PROJECT_CONTEXT §7.6). Every access is audited."""
    rows = db.execute(
        select(CandidateIdentity).join(Candidate, Candidate.id == CandidateIdentity.candidate_id)
        .where(Candidate.run_id == run_id).order_by(Candidate.id)
    ).scalars().all()
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="screening_run", entity_id=str(run_id)))
    db.commit()
    return [{"candidate_id": r.candidate_id, "original_filename": r.original_filename, "full_name": r.full_name,
             "email": r.email, "phone": r.phone} for r in rows]
