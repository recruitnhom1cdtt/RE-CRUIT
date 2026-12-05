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
from app.agents.nodes.screening import ScreeningCriterion, screen_candidate
from app.core import tracing
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    AuditEvent,
    Candidate,
    CandidateIdentity,
    CandidateScoreRecord,
    CriterionAssessmentRecord,
    CVDocument,
    EvidenceRecord,
    Rubric,
    ScreeningRun,
)
from app.schemas.cv import CVSegment
from app.db.session import SessionLocal
from app.schemas.common import STATUS_CONTRIBUTION, RubricStatus, RunStatus
from app.services import rubrics
from app.services.llm import LLMError, StructuredLLM, get_llm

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


def create_pool_run(db: Session, rubric_id: int, cv_inputs: list[dict]) -> ScreeningRun:
    """A screening run over CV versions already stored in the Candidate Pool (no re-upload)."""
    rubric = db.get(Rubric, rubric_id)
    if rubric is None or rubric.status != RubricStatus.approved_locked:
        raise AppError("rubric_not_locked", "Rubric chưa được Hiring Manager phê duyệt và khóa.", 409)
    run = ScreeningRun(job_id=rubric.job_id, rubric_id=rubric.id, status=RunStatus.pending,
                       model_name=get_settings().gemini_model, prompt_versions={},
                       thread_id=f"run-{uuid.uuid4().hex[:10]}")
    db.add(run)
    db.commit()
    return run


def create_retry_run(db: Session, run: ScreeningRun) -> tuple[ScreeningRun, list[dict]]:
    """New run (same locked rubric) for the CVs of `run` that were parsed but not scored. Uses the files
    saved for the original run; if the server lost them (e.g. hosting restart), HR must upload again."""
    failed = db.execute(
        select(Candidate, CandidateIdentity)
        .outerjoin(CandidateIdentity, CandidateIdentity.candidate_id == Candidate.id)
        .outerjoin(CandidateScoreRecord, (CandidateScoreRecord.run_id == Candidate.run_id)
                   & (CandidateScoreRecord.candidate_id == Candidate.id))
        .where(Candidate.run_id == run.id, CandidateScoreRecord.candidate_id.is_(None))
    ).all()
    failed = [(c, i) for c, i in failed if c.parse_status.value == "parsed"]
    if not failed:
        raise AppError("nothing_to_retry", "Lượt này không có CV nào cần chấm lại.", 400)
    run_dir = Path(get_settings().upload_dir) / f"run_{run.id}"
    files = []
    for cand, ident in failed:
        matches = sorted(run_dir.glob(f"*_{cand.file_sha256[:12]}.*")) if run_dir.exists() else []
        if not matches:
            raise AppError("files_gone", "Máy chủ không còn giữ file CV của lượt này (máy chủ đã khởi động lại). "
                           "Hãy tải lại các CV bị lỗi ở tab “Sàng lọc CV”.", 409)
        files.append(((ident.original_filename if ident else None) or matches[0].name, matches[0].read_bytes()))
    return create_run(db, run.rubric_id, files)


def _persist_candidate(db: Session, run_id: int, cv: dict, data: bytes, outcome) -> str:
    cid = db.execute(text("SELECT next_candidate_id()")).scalar_one()
    parse = outcome.parse
    link = cv.get("link") or {}
    db.add(Candidate(
        id=cid, run_id=run_id, pool_candidate_id=link.get("pool_candidate_id"),
        cv_version_id=link.get("cv_version_id"), match_id=link.get("match_id"), file_sha256=hashlib.sha256(data).hexdigest(), file_type=cv.get("file_type", "bin"),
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
            structured=outcome.structured.model_dump() if outcome.structured else cv.get("structured"),
            injection_suspected=outcome.injection,
        ))
    db.commit()
    return cid


def load_screening_rubric(db: Session, rubric_id: int) -> tuple[list[ScreeningCriterion], list[str]]:
    rubric = db.get(Rubric, rubric_id)
    criteria = [
        ScreeningCriterion(
            criterion_id=c.criterion_id, name=c.name, description=c.description, priority=c.priority,
            weight_normalized=c.weight_normalized, competency_group=c.competency_group,
            supported_descriptor=c.level_descriptors.get("supported", ""),
            partial_descriptor=c.level_descriptors.get("partial", ""),
            accepted_evidence_types=tuple(c.accepted_evidence_types or []),
        )
        for c in rubric.criteria
    ]
    return criteria, list(rubric.competency_groups)


def _persist_screening(db: Session, run_id: int, outcome) -> None:
    for a in outcome.assessments:
        rec = CriterionAssessmentRecord(
            run_id=run_id, candidate_id=a.candidate_id, criterion_id=a.criterion_id, status=a.status,
            attempts=a.attempts, downgraded=a.downgraded, downgrade_reason=a.downgrade_reason, rationale=a.rationale,
        )
        rec.evidence = [EvidenceRecord(candidate_id=a.candidate_id, **e.model_dump()) for e in a.evidence]
        db.add(rec)
    sc = outcome.score
    db.add(CandidateScoreRecord(run_id=run_id, candidate_id=sc.candidate_id, total_score=sc.total_score,
                                group_scores=sc.group_scores, must_have_flags=sc.must_have_flags,
                                scoring_version=sc.scoring_version))
    db.commit()


def _deps(llm: StructuredLLM | None, session_factory=SessionLocal, rubric_data=None) -> WorkflowDeps:
    def get_status(rubric_id: int) -> str | None:
        with session_factory() as db:
            return rubrics.get_rubric_status(db, rubric_id)

    def parse_cv(branch):
        cv = branch["cv"]
        data = Path(cv["file_path"]).read_bytes()
        # Pool CVs are already normalized by the Candidate Intelligence Agent: no second structuring call.
        structuring_llm = llm if get_settings().structure_cv_enabled and not cv.get("skip_structure") else None
        outcome = process_cv(structuring_llm, cv.get("original_filename") or cv["file_path"], data)
        if cv.get("redacted_segments") is not None and outcome.redaction is not None:
            # Pool CV: exactly the redacted text of its CV version (as checked by HR), not a fresh redaction.
            outcome.redaction.segments = [CVSegment(**s) for s in cv["redacted_segments"]]
        with session_factory() as db:
            cid = _persist_candidate(db, branch["run_id"], cv, data, outcome)
        return {"candidate_id": cid, "parse_status": outcome.parse.status.value,
                "parse_warnings": [w.value for w in outcome.warnings], "error": outcome.error}

    def screen_cv(branch, parsed):
        criteria, groups = rubric_data
        cid = parsed["candidate_id"]
        if "pii_redaction_uncertain" in parsed.get("parse_warnings", []) and branch["cv"].get("redacted_segments") is None:
            # Uncertain PII separation (batch screening has no HR check step): never sent to the LLM.
            message = ("Chưa chắc đã ẩn hết thông tin cá nhân nên CV không được gửi cho AI. "
                       "Tải CV vào Candidate Pool để HR kiểm tra ẩn danh rồi đánh giá.")
            with session_factory() as db:
                db.get(Candidate, cid).screening_error = message
                db.commit()
            return {**parsed, "score": None, "error": message}
        with session_factory() as db:
            doc = db.get(CVDocument, cid)
            segments = [CVSegment(**s) for s in doc.redacted_segments]
        try:
            outcome = screen_candidate(llm, cid, branch["rubric_id"], criteria, groups, segments)
        except Exception as exc:  # recorded and shown to HR; never hidden, never scored
            message = str(exc) if isinstance(exc, LLMError) else f"Lỗi khi chấm điểm ({type(exc).__name__})."
            with session_factory() as db:
                db.get(Candidate, cid).screening_error = message
                db.commit()
            return {**parsed, "score": None, "error": message}
        with session_factory() as db:
            _persist_screening(db, branch["run_id"], outcome)
        return {**parsed, "score": outcome.score.model_dump(),
                "assessments": [a.model_dump(mode="json") for a in outcome.assessments]}

    def build_copilot(state):
        # Agent 4: comparison/radar are computed on read (deterministic); questions need one LLM call.
        from app.services import results
        if not any(c.get("score") for c in state.get("candidates", [])):
            return {}
        try:
            with session_factory() as db:
                n = results.run_copilot(db, llm, state["run_id"])
            return {"questions": [{"count": n}]}
        except Exception as exc:
            message = str(exc) if isinstance(exc, LLMError) else type(exc).__name__
            return {"questions": [{"error": f"Chưa sinh được câu hỏi phỏng vấn: {message}"}]}

    return WorkflowDeps(get_rubric_status=get_status, parse_cv=parse_cv, screen_cv=screen_cv,
                        build_copilot=build_copilot)


def execute_run(run_id: int, cv_inputs: list[dict], llm: StructuredLLM | None = None,
                session_factory=SessionLocal) -> None:
    """Background entry point. Never raises: failures are recorded on the run."""
    with session_factory() as db:
        run = db.get(ScreeningRun, run_id)
        run.status, run.started_at = RunStatus.running, _now()
        db.commit()
        rubric_id, thread_id = run.rubric_id, run.thread_id
    trace_id = None
    try:
        if llm is None:
            llm = get_llm()
        with session_factory() as db:
            rubric_data = load_screening_rubric(db, rubric_id)
        graph = build_graph(_deps(llm, session_factory, rubric_data))
        with tracing.trace(f"run-{run_id}", run_id=run_id, rubric_id=rubric_id, cv_count=len(cv_inputs)) as trace_id:
            out = graph.invoke({"rubric_id": rubric_id, "run_id": run_id, "cv_inputs": cv_inputs},
                               {"configurable": {"thread_id": thread_id},
                                "max_concurrency": get_settings().max_parallel_cvs})
        status = RunStatus.stopped if out.get("stop_reason") else RunStatus.completed
        error = out.get("stop_reason")
        q_err = next((q["error"] for q in out.get("questions") or [] if "error" in q), None)
        failed = [c for c in out.get("candidates", []) if c.get("parse_status") == "parsed" and c.get("score") is None]
        if failed and not error:
            reason = failed[0].get("error") or "lỗi không xác định"
            error = f"{len(failed)} CV đọc được nhưng chưa chấm điểm được: {reason}"
        if q_err:
            error = f"{error} | {q_err}" if error else q_err
    except Exception as exc:
        status, error = RunStatus.failed, f"{type(exc).__name__}: {str(exc)[:300]}"
    with session_factory() as db:
        run = db.get(ScreeningRun, run_id)
        run.status, run.error_message, run.finished_at = status, error, _now()
        if trace_id:
            run.langfuse_trace_id = trace_id
        from app.agents.nodes.copilot import QUESTIONS_PROMPT

        run.prompt_versions = {"structure_cv": "v1", "screen_cv": "v1", "verify_support": "v1",
                              "interview_questions": QUESTIONS_PROMPT[1]}
        db.commit()


def serialize_run(db: Session, run: ScreeningRun) -> dict:
    cands = db.execute(select(Candidate).where(Candidate.run_id == run.id).order_by(Candidate.id)).scalars().all()
    docs = {d.candidate_id: d for d in db.execute(
        select(CVDocument).where(CVDocument.candidate_id.in_([c.id for c in cands]))).scalars()}
    scores = {r.candidate_id: r for r in db.execute(
        select(CandidateScoreRecord).where(CandidateScoreRecord.run_id == run.id)).scalars()}
    items = []
    for c in cands:
        d = docs.get(c.id)
        sc = scores.get(c.id)
        s = (d.structured or {}) if d else {}
        items.append({
            "candidate_id": c.id, "file_type": c.file_type, "page_count": c.page_count,
            "parse_status": c.parse_status.value, "parse_warnings": c.parse_warnings, "parse_error": c.parse_error,
            "structured_summary": {"experience": len(s.get("experience", [])), "skills": len(s.get("skills", []))} if d else None,
            "total_score": sc.total_score if sc else None,
            "group_scores": sc.group_scores if sc else None,
            "must_have_flags": sc.must_have_flags if sc else [],
            "screening_error": c.screening_error,
        })
    return {"id": run.id, "job_id": run.job_id, "rubric_id": run.rubric_id, "status": run.status.value,
            "model_name": run.model_name, "error_message": run.error_message, "created_at": run.created_at,
            "started_at": run.started_at, "finished_at": run.finished_at, "candidates": items}


def candidate_detail(db: Session, run_id: int, candidate_id: str) -> dict:
    c = db.get(Candidate, candidate_id)
    if c is None or c.run_id != run_id:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên.", 404)
    d = db.get(CVDocument, candidate_id)
    run = db.get(ScreeningRun, run_id)
    rubric = db.get(Rubric, run.rubric_id)
    crit = {cr.criterion_id: cr for cr in rubric.criteria}
    order = {cr.criterion_id: i for i, cr in enumerate(rubric.criteria)}
    recs = db.execute(select(CriterionAssessmentRecord).where(
        CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == candidate_id)).scalars().all()
    assessments = []
    for r in sorted(recs, key=lambda r: order.get(r.criterion_id, 999)):
        cr = crit.get(r.criterion_id)
        contribution = float(STATUS_CONTRIBUTION[r.status]) * (cr.weight_normalized if cr else 0)
        assessments.append({
            "criterion_id": r.criterion_id, "name": cr.name if cr else r.criterion_id,
            "priority": cr.priority.value if cr else None, "competency_group": cr.competency_group if cr else None,
            "weight_normalized": cr.weight_normalized if cr else None, "status": r.status.value,
            "contribution": round(contribution, 2), "attempts": r.attempts, "downgraded": r.downgraded,
            "downgrade_reason": r.downgrade_reason, "rationale": r.rationale,
            "evidence": [{k: getattr(e, k) for k in ("quote", "segment_id", "page", "paragraph", "quote_exists",
                                                     "support_correct", "support_reason", "retry_count")}
                         | {"match_type": e.match_type.value} for e in r.evidence],
        })
    sc = db.get(CandidateScoreRecord, (run_id, candidate_id))
    return {"context": evaluation_context(db, candidate_id, rubric), "candidate_id": c.id, "parse_status": c.parse_status.value, "parse_warnings": c.parse_warnings,
            "page_count": c.page_count, "segments": d.redacted_segments if d else [],
            "structured": d.structured if d else None, "injection_suspected": d.injection_suspected if d else False,
            "competency_groups": rubric.competency_groups, "assessments": assessments,
            "score": {"total_score": sc.total_score, "group_scores": sc.group_scores,
                      "must_have_flags": sc.must_have_flags, "scoring_version": sc.scoring_version} if sc else None}


def evaluation_context(db: Session, evaluation_id: str, rubric: Rubric) -> dict | None:
    """Which candidate x position this evaluation belongs to (pool flow), so the page can show the position,
    link the profile and record feedback / contact in one place. None for legacy batch runs."""
    from app.db.models import CandidateContact, CandidateDocumentVersion, CandidateJobMatch, Job
    from app.services import pool
    from app.services.positions import display_title

    m = db.execute(select(CandidateJobMatch).where(CandidateJobMatch.evaluation_id == evaluation_id)).scalars().first()
    ev = db.get(Candidate, evaluation_id)
    if m is None:
        return None
    job = db.get(Job, m.job_id)
    pc = pool.get_candidate(db, m.pool_candidate_id)
    ver = db.get(CandidateDocumentVersion, ev.cv_version_id) if ev is not None and ev.cv_version_id else None
    contact = db.execute(select(CandidateContact).where(CandidateContact.pool_candidate_id == m.pool_candidate_id,
                                                        CandidateContact.job_id == m.job_id)
                         .order_by(CandidateContact.id.desc())).scalars().first()
    return {"match_id": m.id, "match_status": m.status, "stale": m.status == "stale",
            "pool_candidate_id": m.pool_candidate_id, "candidate_code": pool.code(m.pool_candidate_id),
            "candidate_status": pc.status, "job_id": m.job_id, "job_title": display_title(db, job) if job else None,
            "job_status": job.status if job else None, "rubric_version": rubric.version,
            "cv_version": ver.version if ver else None, "contact_status": contact.status if contact else None,
            "special_check": m.special_check}


def identities(db: Session, run_id: int, role: Role) -> list[dict]:
    """Display mapping CAND-xxx -> candidate (team decision 19/11/2026: HR and Hiring Manager both see the
    name so they know whose CV it is). The LLM still only ever receives redacted text (§7.6 unchanged).
    Contact details (email, phone) stay HR-only. Every access is audited."""
    rows = db.execute(
        select(CandidateIdentity).join(Candidate, Candidate.id == CandidateIdentity.candidate_id)
        .where(Candidate.run_id == run_id).order_by(Candidate.id)
    ).scalars().all()
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="screening_run", entity_id=str(run_id)))
    db.commit()
    hr = role == Role.hr
    return [{"candidate_id": r.candidate_id, "original_filename": r.original_filename, "full_name": r.full_name,
             "email": r.email if hr else None, "phone": r.phone if hr else None} for r in rows]
