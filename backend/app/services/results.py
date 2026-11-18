"""Run results for Agent 4: comparison, reference shortlist, radar, interview questions."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import tools
from app.agents.nodes.copilot import generate_questions
from app.core.errors import AppError
from app.db.models import (
    CandidateScoreRecord,
    CriterionAssessmentRecord,
    InterviewQuestionRecord,
    Rubric,
    ScreeningRun,
)
from app.services.comparison import MAX_RADAR_CANDIDATES, CandidateResultInfo, CriterionInfo
from app.services.llm import StructuredLLM


def load_results(db: Session, run_id: int):
    run = db.get(ScreeningRun, run_id)
    if run is None:
        raise AppError("run_not_found", "Không tìm thấy lượt sàng lọc.", 404)
    rubric = db.get(Rubric, run.rubric_id)
    criteria = [CriterionInfo(c.criterion_id, c.name, c.priority, c.weight_normalized, c.competency_group)
                for c in rubric.criteria]
    descriptions = {c.criterion_id: c.description for c in rubric.criteria}
    scores = db.execute(select(CandidateScoreRecord).where(CandidateScoreRecord.run_id == run_id)).scalars().all()
    recs = db.execute(select(CriterionAssessmentRecord).where(CriterionAssessmentRecord.run_id == run_id)).scalars().all()
    statuses: dict[str, dict] = {}
    rationales: dict[tuple[str, str], str] = {}
    for r in recs:
        statuses.setdefault(r.candidate_id, {})[r.criterion_id] = r.status
        rationales[(r.candidate_id, r.criterion_id)] = r.rationale or ""
    candidates = [
        CandidateResultInfo(s.candidate_id, s.total_score, s.group_scores, s.must_have_flags, statuses.get(s.candidate_id, {}))
        for s in scores
        if all(c.criterion_id in statuses.get(s.candidate_id, {}) for c in criteria)
    ]
    return run, rubric, criteria, candidates, descriptions, rationales


def comparison_view(db: Session, run_id: int) -> dict:
    run, rubric, criteria, candidates, _, _ = load_results(db, run_id)
    rows = tools.call("build_comparison", candidates=candidates, criteria=criteria)
    return {
        "run_id": run.id,
        "rubric_id": rubric.id,
        "competency_groups": rubric.competency_groups,
        "criteria": [{"criterion_id": c.criterion_id, "name": c.name, "priority": c.priority.value,
                      "weight_normalized": c.weight_normalized, "competency_group": c.competency_group} for c in criteria],
        "rows": [r.model_dump(mode="json") for r in rows],
        "group_scores": {c.candidate_id: c.group_scores for c in candidates},
        "notice": "Shortlist chỉ mang tính tham khảo, xếp theo điểm tổng, không có ngưỡng loại tự động. Hiring Manager quyết định.",
    }


def radar_view(db: Session, run_id: int, candidate_ids: list[str]) -> dict:
    if not candidate_ids:
        raise AppError("no_candidates", "Chọn ít nhất một ứng viên.", 400)
    if len(candidate_ids) > MAX_RADAR_CANDIDATES:
        raise AppError("too_many_candidates", f"Tối đa {MAX_RADAR_CANDIDATES} ứng viên trên một biểu đồ.", 400)
    _, rubric, _, candidates, _, _ = load_results(db, run_id)
    by_id = {c.candidate_id: c for c in candidates}
    unknown = [cid for cid in candidate_ids if cid not in by_id]
    if unknown:
        raise AppError("candidate_not_scored", "Ứng viên chưa có điểm trong lượt này.", 404, {"candidate_ids": unknown})
    data = tools.call("generate_radar_data", candidates=[by_id[c] for c in candidate_ids],
                      competency_groups=rubric.competency_groups)
    return data.model_dump()


def run_copilot(db: Session, llm: StructuredLLM, run_id: int) -> int:
    """Generates and stores interview questions for every scored candidate (one LLM call)."""
    _, _, criteria, candidates, descriptions, rationales = load_results(db, run_id)
    gap_names = {k.name for c in candidates for k in criteria if c.statuses[k.criterion_id].value != "supported"}
    hits = tools.call_optional("retrieve_knowledge", [], query=" ".join(sorted(gap_names))[:1500] or "phỏng vấn",
                      source="interview_question_bank", k=10)
    bank = [{"key": h["key"], "question": h["metadata"].get("question"), "competency": h["metadata"].get("competency"),
             "good_answer": h["metadata"].get("good_answer")}
            for h in hits]
    questions, _ = generate_questions(llm, candidates, criteria, descriptions, rationales, bank or None)
    db.execute(delete(InterviewQuestionRecord).where(InterviewQuestionRecord.run_id == run_id))
    for q in questions:
        db.add(InterviewQuestionRecord(run_id=run_id, **q.model_dump()))
    db.commit()
    return len(questions)


def questions_view(db: Session, run_id: int, candidate_id: str) -> dict:
    rows = db.execute(select(InterviewQuestionRecord).where(
        InterviewQuestionRecord.run_id == run_id, InterviewQuestionRecord.candidate_id == candidate_id
    ).order_by(InterviewQuestionRecord.id)).scalars().all()
    def item(r):
        return {"criterion_id": r.criterion_id, "question": r.question, "purpose": r.purpose, "look_for": r.look_for,
                "question_bank_ref": r.question_bank_ref, "guardrail_reason": r.guardrail_reason}
    return {"questions": [item(r) for r in rows if r.guardrail_passed],
            "rejected": [item(r) for r in rows if not r.guardrail_passed]}
