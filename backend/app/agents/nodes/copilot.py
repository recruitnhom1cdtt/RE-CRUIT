"""Agent 4 – Recruitment Copilot: interview questions (Tracker F25) + Output Guardrail (F26).

ONE LLM call per run (all candidates batched) to save API quota. Every generated question goes
through the deterministic guardrail; rejected questions are kept with the reason.
"""

import json

from pydantic import BaseModel

from app.agents.prompts import load_prompt
from app.schemas.common import RequirementStatus as S
from app.schemas.scoring import InterviewQuestion
from app.services.comparison import CandidateResultInfo, CriterionInfo
from app.services.llm import DocumentBlock, LLMCallMeta, StructuredLLM
from app.services.question_guardrail import ALLOWED_TARGET, check_question

# v2: one question per gap criterion (up to MAX_TARGETS, Must-have flags first) + `look_for`
# (signals of a good answer) so interviewers can score answers consistently (structured interview).
QUESTIONS_PROMPT = ("interview_questions", "v2")
MAX_TARGETS = 6
MAX_QUESTIONS_KEPT = 6


class LLMQuestion(BaseModel):
    criterion_id: str
    question: str
    purpose: str = ""
    look_for: str = ""
    question_bank_ref: str | None = None


class LLMCandidateQuestions(BaseModel):
    candidate_id: str
    questions: list[LLMQuestion]


class LLMQuestionsOut(BaseModel):
    candidates: list[LLMCandidateQuestions]


def target_criteria(c: CandidateResultInfo, criteria: list[CriterionInfo]) -> list[CriterionInfo]:
    """Must-have flags first, then partial, then other gaps; heavier weight first."""
    def key(k: CriterionInfo):
        st = c.statuses[k.criterion_id]
        tier = 0 if k.criterion_id in c.must_have_flags else (1 if st is S.partial else 2)
        return (tier, -k.weight_normalized)
    gaps = [k for k in criteria if c.statuses[k.criterion_id] in ALLOWED_TARGET]
    return sorted(gaps, key=key)[:MAX_TARGETS]


def generate_questions(
    llm: StructuredLLM,
    candidates: list[CandidateResultInfo],
    criteria: list[CriterionInfo],
    descriptions: dict[str, str],
    rationales: dict[tuple[str, str], str],
    question_bank: list[dict] | None = None,
) -> tuple[list[InterviewQuestion], LLMCallMeta | None]:
    payload = []
    for c in candidates:
        targets = target_criteria(c, criteria)
        if targets:
            payload.append({
                "candidate_id": c.candidate_id,
                "criteria_to_verify": [
                    {"criterion_id": k.criterion_id, "name": k.name, "description": descriptions.get(k.criterion_id, ""),
                     "priority": k.priority.value, "status": c.statuses[k.criterion_id].value,
                     "must_have_flag": k.criterion_id in c.must_have_flags,
                     "note": rationales.get((c.candidate_id, k.criterion_id), "")}
                    for k in targets
                ],
            })
    if not payload:
        return [], None

    name, version = QUESTIONS_PROMPT
    docs = [DocumentBlock("candidates", json.dumps(payload, ensure_ascii=False, indent=1))]
    if question_bank:
        docs.append(DocumentBlock("question_bank", json.dumps(question_bank, ensure_ascii=False, indent=1)))
    out, meta = llm.generate(LLMQuestionsOut, load_prompt(name, version),
                             "Đề xuất câu hỏi phỏng vấn cho từng ứng viên và trả về JSON theo schema.", docs, name, version)

    statuses = {c.candidate_id: c.statuses for c in candidates}
    allowed_ids = {p["candidate_id"] for p in payload}
    results: list[InterviewQuestion] = []
    for block in out.candidates:
        if block.candidate_id not in allowed_ids:
            continue  # ignore invented candidate ids
        kept = 0
        for q in block.questions:
            ok, reason = check_question(q.question, q.criterion_id, statuses[block.candidate_id])
            if ok and kept >= MAX_QUESTIONS_KEPT:
                ok, reason = False, "Vượt quá số câu hỏi tối đa cho một ứng viên."
            kept += ok
            # The guidance text is shown to interviewers too, so it must pass the same guardrail.
            look_for = q.look_for.strip() or None
            if look_for and not check_question(look_for, q.criterion_id, statuses[block.candidate_id])[0]:
                look_for = None
            results.append(InterviewQuestion(
                candidate_id=block.candidate_id,
                criterion_id=q.criterion_id if q.criterion_id.startswith("C") and q.criterion_id[1:].isdigit() else "C00",
                question=q.question.strip() or "(trống)",
                purpose=q.purpose,
                look_for=look_for,
                question_bank_ref=q.question_bank_ref,
                guardrail_passed=ok,
                guardrail_reason=reason,
            ))
    return results, meta
