"""AI support for the interview stage, with the same "AI proposes, system verifies, human decides" rule
as screening.

1. Points to clarify (pre-interview): the AI reads the REDACTED CV and lists at most 5 issues
   (timeline, unsupported claim, vague result, unclear personal role, inconsistency). An issue is kept
   only if at least one quote passes the screening quote-existence check against the CV, and its
   question passes the Output Guardrail.
2. Answer evaluation (during/after the interview): the interviewer's notes are redacted, the answer
   signals are split from the question's "good answer" text by Python (stable list), the AI judges each
   signal with a verbatim quote from the notes, quotes are validated (unverifiable -> "not met"),
   the suggested 1-5 rating is computed by Python, and the final rating is set by a human.
"""

import json
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agents.nodes.cv_parsing import segments_for_llm
from app.agents.prompts import load_prompt
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    AuditEvent,
    Candidate,
    CandidateIdentity,
    CVClarification,
    CVDocument,
    InterviewAnswer,
    InterviewQuestionRecord,
    Rubric,
    ScreeningRun,
)
from app.schemas.cv import CVSegment
from app.services.llm import DocumentBlock, StructuredLLM
from app.services.pii import _sweep_patterns
from app.services.question_guardrail import check_text_safety
from app.services.validator import check_quote_existence

CLARIFY_PROMPT = ("cv_clarifications", "v1")
EVAL_PROMPT = ("answer_evaluation", "v1")
ISSUE_TYPES = ("timeline", "unsupported_claim", "vague_result", "role_unclear", "inconsistency")
MAX_CLARIFICATIONS = 5
MAX_SIGNALS = 5
NOTES_MIN, NOTES_MAX = 20, 4000
DEFAULT_SIGNALS = ["Trả lời đúng trọng tâm câu hỏi", "Có ví dụ cụ thể do chính ứng viên thực hiện"]


# ---------------------------------------------------------------- LLM schemas
class LLMQuote(BaseModel):
    segment_id: str = ""
    quote: str


class LLMClarification(BaseModel):
    issue_type: str
    description: str
    quotes: list[LLMQuote] = Field(default_factory=list)
    question: str
    look_for: str = ""


class LLMClarificationsOut(BaseModel):
    items: list[LLMClarification] = Field(default_factory=list)


class LLMSignal(BaseModel):
    index: int
    met: bool
    quote: str | None = None
    reason: str = ""


class LLMEvaluationOut(BaseModel):
    signals: list[LLMSignal] = Field(default_factory=list)
    follow_up: str = ""


# ---------------------------------------------------------------- helpers
def _candidate(db: Session, run_id: int, candidate_id: str) -> tuple[Candidate, ScreeningRun]:
    cand = db.get(Candidate, candidate_id)
    if cand is None or cand.run_id != run_id:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên trong lượt sàng lọc này.", 404)
    return cand, db.get(ScreeningRun, run_id)


def split_signals(look_for: str | None) -> list[str]:
    """Deterministic split of the "good answer" text into signals: by ';', else by commas outside
    parentheses. Keeps the list stable between evaluations of the same question."""
    text = re.sub(r"\s+", " ", (look_for or "")).strip().rstrip(".")
    if not text:
        return list(DEFAULT_SIGNALS)
    parts = [p for p in re.split(r"\s*;\s*", text) if p]
    if len(parts) == 1:
        parts, depth, cur = [], 0, ""
        for ch in text:
            depth += ch == "("
            depth -= ch == ")"
            if ch == "," and depth == 0:
                parts.append(cur)
                cur = ""
            else:
                cur += ch
        parts.append(cur)
    out = []
    for p in parts:
        p = re.sub(r"^(và|and)\s+", "", p.strip(), flags=re.I).strip(" .")
        if len(p) >= 8:
            out.append(p[0].upper() + p[1:])
    out = out or [text]
    if len(out) > MAX_SIGNALS:
        out = out[: MAX_SIGNALS - 1] + ["; ".join(out[MAX_SIGNALS - 1:])]
    return out


def suggested_rating(met: int, total: int) -> int | None:
    """Python, not the AI: 1 + 4 x share of signals met (1 = none, 5 = all)."""
    if total <= 0:
        return None
    return 1 + round(4 * met / total)


def redact_notes(text: str, identity: CandidateIdentity | None) -> str:
    """Removes the candidate's known identity values and generic PII patterns from interviewer notes
    before they are stored or sent to the AI."""
    out = text
    if identity is not None:
        pairs = [(identity.full_name, "[NAME]"), (identity.email, "[EMAIL]"), (identity.phone, "[PHONE]"),
                 (identity.national_id, "[NATIONAL_ID]"), (identity.address, "[ADDRESS]")]
        pairs += [(link, "[SOCIAL]") for link in (identity.social_links or [])]
        for value, token in pairs:
            if value and len(str(value).strip()) >= 3:
                out = re.sub(re.escape(str(value).strip()), token, out, flags=re.I)
    out, _ = _sweep_patterns(out, {})
    return out


# ---------------------------------------------------------------- 1. points to clarify
def clarifications_view(db: Session, run_id: int, candidate_id: str) -> dict:
    _candidate(db, run_id, candidate_id)
    rows = db.execute(select(CVClarification).where(CVClarification.candidate_id == candidate_id)
                      .order_by(CVClarification.id)).scalars().all()

    def item(r: CVClarification) -> dict:
        return {"id": r.id, "issue_type": r.issue_type, "description": r.description, "quotes": r.quotes,
                "question": r.question, "look_for": r.look_for, "signals": split_signals(r.look_for),
                "guardrail_reason": r.guardrail_reason}

    return {"generated": bool(rows), "items": [item(r) for r in rows if r.guardrail_passed],
            "rejected": [item(r) for r in rows if not r.guardrail_passed]}


def generate_clarifications(db: Session, llm: StructuredLLM, run_id: int, candidate_id: str, role: Role) -> dict:
    cand, run = _candidate(db, run_id, candidate_id)
    doc = db.get(CVDocument, candidate_id)
    if doc is None or not doc.redacted_segments:
        raise AppError("cv_not_parsed", "CV này chưa đọc được nên không rà soát được.", 409)
    segments = [CVSegment(**s) for s in doc.redacted_segments]
    rubric = db.get(Rubric, run.rubric_id)
    crit = [{"criterion_id": c.criterion_id, "name": c.name, "priority": c.priority.value} for c in rubric.criteria]
    name, version = CLARIFY_PROMPT
    out, _ = llm.generate(LLMClarificationsOut, load_prompt(name, version),
                          "Liệt kê các điểm cần làm rõ và trả về JSON theo schema.",
                          [DocumentBlock("rubric", json.dumps(crit, ensure_ascii=False)),
                           DocumentBlock("cv", segments_for_llm(segments))], name, version)

    old_ids = db.execute(select(CVClarification.id).where(CVClarification.candidate_id == candidate_id)).scalars().all()
    if old_ids:
        db.execute(delete(InterviewAnswer).where(InterviewAnswer.candidate_id == candidate_id,
                                                 InterviewAnswer.target_type == "clarification"))
        db.execute(delete(CVClarification).where(CVClarification.id.in_(old_ids)))
    for it in out.items[:MAX_CLARIFICATIONS]:
        ok, reason = True, None
        quotes = []
        for q in it.quotes[:2]:
            chk = check_quote_existence(q.quote[:300], segments)
            if chk.exists:
                quotes.append({"quote": chk.quote, "segment_id": chk.segment_id, "page": chk.page,
                               "match_type": chk.match_type.value})
        if it.issue_type not in ISSUE_TYPES:
            ok, reason = False, "Loại vấn đề không hợp lệ."
        elif not quotes:
            ok, reason = False, "Không có trích dẫn nào khớp với CV; không đủ căn cứ để nêu."
        else:
            for text in (it.question, it.description):
                safe, why = check_text_safety(text)
                if not safe:
                    ok, reason = False, why
                    break
        look_for = it.look_for.strip() or None
        if look_for and not check_text_safety(look_for)[0]:
            look_for = None
        db.add(CVClarification(run_id=run_id, candidate_id=candidate_id, issue_type=it.issue_type[:40],
                               description=it.description.strip(), quotes=quotes, question=it.question.strip(),
                               look_for=look_for, guardrail_passed=ok, guardrail_reason=reason,
                               prompt_version=f"{name}_{version}"))
    db.add(AuditEvent(actor_role=role.value, action="cv_clarifications_generated", entity_type="candidate",
                      entity_id=candidate_id))
    db.commit()
    return clarifications_view(db, run_id, candidate_id)


# ---------------------------------------------------------------- 2. answer evaluation
def _target(db: Session, candidate_id: str, target_type: str, target_id: int) -> tuple[str, str | None]:
    if target_type == "question":
        q = db.get(InterviewQuestionRecord, target_id)
        if q is None or q.candidate_id != candidate_id or not q.guardrail_passed:
            raise AppError("question_not_found", "Không tìm thấy câu hỏi của ứng viên này.", 404)
        return q.question, q.look_for
    if target_type == "clarification":
        c = db.get(CVClarification, target_id)
        if c is None or c.candidate_id != candidate_id or not c.guardrail_passed:
            raise AppError("question_not_found", "Không tìm thấy điểm cần làm rõ của ứng viên này.", 404)
        return c.question, c.look_for
    raise AppError("invalid_target", "Loại câu hỏi không hợp lệ.", 400)


def answer_view(a: InterviewAnswer) -> dict:
    return {"id": a.id, "target_type": a.target_type, "target_id": a.target_id, "notes": a.notes,
            "signals": a.signals, "follow_up": a.follow_up, "suggested_rating": a.suggested_rating,
            "human_rating": a.human_rating, "rated_by_role": a.rated_by_role,
            "evaluated_at": a.evaluated_at.isoformat() if a.evaluated_at else None}


def answers_view(db: Session, run_id: int, candidate_id: str) -> dict:
    _candidate(db, run_id, candidate_id)
    rows = db.execute(select(InterviewAnswer).where(InterviewAnswer.candidate_id == candidate_id)
                      .order_by(InterviewAnswer.id)).scalars().all()
    rated = [a.human_rating for a in rows if a.human_rating]
    return {"answers": [answer_view(a) for a in rows],
            "summary": {"rated": len(rated), "average": round(sum(rated) / len(rated), 2) if rated else None}}


def evaluate_answer(db: Session, llm: StructuredLLM, run_id: int, candidate_id: str, target_type: str,
                    target_id: int, notes: str, role: Role) -> dict:
    _candidate(db, run_id, candidate_id)
    raw = (notes or "").strip()
    if not NOTES_MIN <= len(raw) <= NOTES_MAX:
        raise AppError("invalid_notes", f"Ghi chú cần từ {NOTES_MIN} đến {NOTES_MAX} ký tự.", 422)
    question, look_for = _target(db, candidate_id, target_type, target_id)
    clean = redact_notes(raw, db.get(CandidateIdentity, candidate_id))
    signals = split_signals(look_for)

    name, version = EVAL_PROMPT
    q_doc = json.dumps({"question": question, "signals": [{"index": i, "signal": s} for i, s in enumerate(signals)]},
                       ensure_ascii=False)
    out, _ = llm.generate(LLMEvaluationOut, load_prompt(name, version),
                          "Đánh giá từng dấu hiệu và trả về JSON theo schema.",
                          [DocumentBlock("interview_question", q_doc), DocumentBlock("interview_notes", clean)],
                          name, version)

    notes_seg = [CVSegment(segment_id="notes", text=clean)]
    by_index = {s.index: s for s in out.signals}
    judged = []
    for i, sig in enumerate(signals):
        s = by_index.get(i)
        entry = {"signal": sig, "met": False, "quote": None, "reason": "", "verified": False}
        if s is None:
            entry["reason"] = "AI không đánh giá dấu hiệu này."
        elif s.met:
            chk = check_quote_existence((s.quote or "")[:300], notes_seg) if s.quote else None
            if chk is not None and chk.exists:
                entry.update(met=True, quote=chk.quote, reason=s.reason, verified=True)
            else:
                entry["reason"] = "AI cho là đạt nhưng trích dẫn không có trong ghi chú, nên tính là chưa đạt."
        else:
            entry["reason"] = s.reason
        judged.append(entry)
    met = sum(1 for e in judged if e["met"])
    follow_up = out.follow_up.strip() or None
    if follow_up and not check_text_safety(follow_up)[0]:
        follow_up = None

    row = db.execute(select(InterviewAnswer).where(InterviewAnswer.candidate_id == candidate_id,
                                                   InterviewAnswer.target_type == target_type,
                                                   InterviewAnswer.target_id == target_id)).scalar_one_or_none()
    if row is None:
        row = InterviewAnswer(run_id=run_id, candidate_id=candidate_id, target_type=target_type, target_id=target_id)
        db.add(row)
    row.notes, row.signals, row.follow_up = clean, judged, follow_up
    row.suggested_rating = suggested_rating(met, len(judged))
    row.prompt_version = f"{name}_{version}"
    row.evaluated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_role=role.value, action="interview_answer_evaluated", entity_type="candidate",
                      entity_id=candidate_id))
    db.commit()
    return answer_view(row)


def set_rating(db: Session, run_id: int, candidate_id: str, answer_id: int, rating: int | None, role: Role) -> dict:
    _candidate(db, run_id, candidate_id)
    row = db.get(InterviewAnswer, answer_id)
    if row is None or row.candidate_id != candidate_id:
        raise AppError("answer_not_found", "Không tìm thấy câu trả lời.", 404)
    if rating is not None and not 1 <= rating <= 5:
        raise AppError("invalid_rating", "Điểm phải từ 1 đến 5.", 422)
    row.human_rating = rating
    row.rated_by_role = role.value if rating else None
    db.add(AuditEvent(actor_role=role.value, action=f"interview_rating:{rating}", entity_type="candidate",
                      entity_id=candidate_id))
    db.commit()
    return answer_view(row)
