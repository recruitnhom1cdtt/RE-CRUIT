"""Deleting a position (job) or a single candidate CV, with their stored files. HR only, audited.

- Delete candidate: removes the CV, its identity (PII), assessments, evidence, score, questions and
  decision (FK cascades) plus the stored upload. Other candidates of the run are untouched; the
  comparison/radar are recomputed on read.
- Delete position: removes the JD, every rubric version (locked ones included, via the explicit
  purge flag of migration 0010), every screening run and all their candidates and files.
Audit rows keep only ids and counts (no names or CV content), so the deletion itself is traceable.
"""

import shutil
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import AuditEvent, Candidate, Job, Rubric, RubricCriterionRecord as RubricCriterion, ScreeningRun


def _upload_dir() -> Path:
    return Path(get_settings().upload_dir)


def delete_candidate(db: Session, run_id: int, candidate_id: str, role: Role) -> None:
    cand = db.get(Candidate, candidate_id)
    if cand is None or cand.run_id != run_id:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên trong lượt sàng lọc này.", 404)
    run = db.get(ScreeningRun, run_id)
    if run is not None and run.status.value in ("pending", "running"):
        raise AppError("run_in_progress", "Lượt sàng lọc đang chạy; chờ chạy xong rồi hãy xóa CV.", 409)
    sha = cand.file_sha256
    shared = db.execute(select(Candidate.id).where(
        Candidate.run_id == run_id, Candidate.file_sha256 == sha, Candidate.id != candidate_id)).first()
    db.delete(cand)
    db.add(AuditEvent(actor_role=role.value, action="candidate_deleted", entity_type="candidate", entity_id=candidate_id))
    db.commit()
    if sha and not shared:
        for f in (_upload_dir() / f"run_{run_id}").glob(f"*_{sha[:12]}.*"):
            f.unlink(missing_ok=True)


def delete_job(db: Session, job_id: int, role: Role) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy vị trí tuyển dụng.", 404)
    runs = db.execute(select(ScreeningRun).where(ScreeningRun.job_id == job_id)).scalars().all()
    if any(r.status.value in ("pending", "running") for r in runs):
        raise AppError("run_in_progress", "Vị trí đang có lượt sàng lọc chạy; chờ chạy xong rồi hãy xóa.", 409)
    run_ids = [r.id for r in runs]
    n_cands = db.execute(select(Candidate.id).where(Candidate.run_id.in_(run_ids))).all() if run_ids else []
    rubric_ids = db.execute(select(Rubric.id).where(Rubric.job_id == job_id).order_by(Rubric.id.desc())).scalars().all()

    # Only this transaction may delete locked rubrics (see migration 0010); UPDATE stays forbidden.
    db.execute(text("SET LOCAL recruit.purge = 'on'"))
    if run_ids:
        db.execute(delete(ScreeningRun).where(ScreeningRun.id.in_(run_ids)))
    if rubric_ids:
        db.execute(delete(RubricCriterion).where(RubricCriterion.rubric_id.in_(rubric_ids)))
        for rid in rubric_ids:  # newest first: a new version references its parent
            db.execute(delete(Rubric).where(Rubric.id == rid))
    db.execute(delete(Job).where(Job.id == job_id))
    db.add(AuditEvent(actor_role=role.value, action=f"job_deleted:runs={len(run_ids)},cvs={len(n_cands)}",
                      entity_type="job", entity_id=str(job_id)))
    db.commit()
    for rid in run_ids:
        shutil.rmtree(_upload_dir() / f"run_{rid}", ignore_errors=True)
    return {"job_id": job_id, "runs": len(run_ids), "cvs": len(n_cands), "rubrics": len(rubric_ids)}


def delete_pool_candidate(db: Session, pc_id: int, role: Role) -> dict:
    """Permanently deletes one person from the Candidate Pool: identity (PII), every CV version and stored file,
    normalized profiles, matches, evaluations (with their assessments, scores, feedback), contact history.
    Waiting automation for this person is skipped. The audit row keeps only the id and counts."""
    from app.db.models import (CandidateDocumentRecord, CandidateDocumentVersion, CandidateJobMatch, PoolCandidate,
                               WorkflowEvent)

    pc = db.get(PoolCandidate, pc_id)
    if pc is None:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên.", 404)
    busy = db.execute(select(CandidateJobMatch.id).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                         CandidateJobMatch.status.in_(("matching", "evaluating")))).first()
    if busy:
        raise AppError("candidate_busy", "Agent đang ghép hoặc đánh giá ứng viên này; chờ xong rồi hãy xóa.", 409)
    files = [p for (p,) in db.execute(
        select(CandidateDocumentVersion.file_path)
        .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
        .where(CandidateDocumentRecord.pool_candidate_id == pc_id)).all() if p]
    evaluations = db.execute(select(Candidate).where(Candidate.pool_candidate_id == pc_id)).scalars().all()
    for ev in evaluations:
        db.delete(ev)
    for ev in db.execute(select(WorkflowEvent).where(WorkflowEvent.entity_type == "pool_candidate",
                                                     WorkflowEvent.entity_id == str(pc_id),
                                                     WorkflowEvent.status == "pending")).scalars():
        ev.status = "skipped"
    db.delete(pc)  # identity, documents, versions, profiles, matches, contacts cascade
    db.add(AuditEvent(actor_role=role.value, action="pool_candidate_deleted", entity_type="pool_candidate",
                      entity_id=str(pc_id)))
    db.commit()
    root = _upload_dir().resolve()
    for p in files:
        f = Path(p)
        try:
            if f.resolve().is_relative_to(root):
                f.unlink(missing_ok=True)
                if f.parent.resolve() != root and not any(f.parent.iterdir()):
                    f.parent.rmdir()
        except OSError:
            pass
    return {"deleted": pc_id, "evaluations": len(evaluations), "files": len(files)}
