"""Position-level analytics: every scored candidate of one rubric version, across screening runs.

Scores are only comparable within the same locked rubric version, so the view is always scoped to one
rubric. A CV screened several times under that rubric counts once (newest screening). Everything here
is computed by Python from stored statuses and scores; no LLM call.
"""

from statistics import mean, median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import (
    Candidate,
    CandidateDecision,
    CandidateIdentity,
    CandidateScoreRecord,
    CriterionAssessmentRecord,
    Job,
    Rubric,
    ScreeningRun,
)
from app.schemas.common import RequirementStatus
from app.services.decisions import decision_view

STATUSES = [s.value for s in RequirementStatus]


def _scored_rows(db: Session, job_id: int):
    return db.execute(
        select(Candidate, ScreeningRun, CandidateScoreRecord, CandidateIdentity, CandidateDecision)
        .join(ScreeningRun, ScreeningRun.id == Candidate.run_id)
        .join(CandidateScoreRecord, (CandidateScoreRecord.run_id == Candidate.run_id)
              & (CandidateScoreRecord.candidate_id == Candidate.id))
        .outerjoin(CandidateIdentity, CandidateIdentity.candidate_id == Candidate.id)
        .outerjoin(CandidateDecision, CandidateDecision.candidate_id == Candidate.id)
        .where(ScreeningRun.job_id == job_id)
        .order_by(Candidate.created_at.desc(), Candidate.id.desc())
    ).all()


def job_analytics(db: Session, job_id: int, rubric_id: int | None = None) -> dict:
    if db.get(Job, job_id) is None:
        raise AppError("job_not_found", "Không tìm thấy vị trí tuyển dụng.", 404)
    rows = _scored_rows(db, job_id)

    # Rubric versions that have scored candidates (choices for the UI).
    per_rubric: dict[int, set[str]] = {}
    for c, run, *_ in rows:
        per_rubric.setdefault(run.rubric_id, set()).add(c.file_sha256)
    rubric_ids = sorted(per_rubric, reverse=True)
    choices = []
    for rid in rubric_ids:
        r = db.get(Rubric, rid)
        choices.append({"rubric_id": rid, "version": r.version, "candidates": len(per_rubric[rid])})
    if not rubric_ids:
        return {"rubrics": [], "rubric_id": None, "candidates": [], "criteria": [], "competency_groups": [], "summary": None}
    if rubric_id is None or rubric_id not in per_rubric:
        rubric_id = max(rubric_ids, key=lambda r: (len(per_rubric[r]), r))  # most candidates, newest on tie
    rubric = db.get(Rubric, rubric_id)
    criteria = list(rubric.criteria)

    seen: set[str] = set()
    picked = []
    for c, run, score, ident, dec in rows:
        if run.rubric_id != rubric_id or c.file_sha256 in seen:
            continue
        seen.add(c.file_sha256)
        picked.append((c, run, score, ident, dec))

    ids = [c.id for c, *_ in picked]
    statuses: dict[str, dict[str, str]] = {}
    if ids:
        for a in db.execute(select(CriterionAssessmentRecord).where(CriterionAssessmentRecord.candidate_id.in_(ids))).scalars():
            statuses.setdefault(a.candidate_id, {})[a.criterion_id] = a.status.value

    cands = [{
        "candidate_id": c.id, "run_id": run.id,
        "full_name": ident.full_name if ident else None,
        "original_filename": ident.original_filename if ident else None,
        "total_score": score.total_score, "must_have_flags": list(score.must_have_flags),
        "group_scores": score.group_scores, "statuses": statuses.get(c.id, {}),
        "decision": decision_view(dec),
    } for c, run, score, ident, dec in picked]

    coverage = []
    for k in criteria:
        counts = {s: 0 for s in STATUSES}
        for cd in cands:
            st = cd["statuses"].get(k.criterion_id)
            if st:
                counts[st] += 1
        coverage.append({"criterion_id": k.criterion_id, "name": k.name, "priority": k.priority.value,
                         "competency_group": k.competency_group, "counts": counts})

    scores = [cd["total_score"] for cd in cands]
    groups = list(rubric.competency_groups or [])
    group_avg = {g: round(mean(cd["group_scores"].get(g, 0.0) for cd in cands), 1) for g in groups} if cands else {}
    decisions: dict[str, int] = {}
    for cd in cands:
        key = cd["decision"]["status"] if cd["decision"] else "none"
        decisions[key] = decisions.get(key, 0) + 1
    summary = {
        "count": len(cands),
        "mean": round(mean(scores), 1) if scores else None,
        "median": round(median(scores), 1) if scores else None,
        "max": max(scores) if scores else None,
        "min": min(scores) if scores else None,
        "with_must_have_flags": sum(1 for cd in cands if cd["must_have_flags"]),
        "decisions": decisions,
        "group_avg": group_avg,
    }
    return {"rubrics": choices, "rubric_id": rubric_id, "rubric_version": rubric.version,
            "competency_groups": groups,
            "criteria": [{"criterion_id": k.criterion_id, "name": k.name, "priority": k.priority.value} for k in criteria],
            "coverage": coverage, "candidates": cands, "summary": summary}
