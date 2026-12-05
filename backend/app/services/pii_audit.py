"""Fairness audit over stored results (Tracker F38, F42).

Checks that model-written text (rationales, verifier reasons, interview questions and clarifications shown to
users, answer follow-ups) does not reason about protected attributes. Since 05/12/2026 the CV text is not
redacted (internal-recruitment MVP), so the former "PII outside the identity table" leak check no longer
applies and was removed; access to CVs and identities is still limited by role.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Candidate, CriterionAssessmentRecord, CVClarification, InterviewAnswer, InterviewQuestionRecord, ScreeningRun,
)

# Model-written text must not reason about these (PROJECT_CONTEXT §7.7). Patterns are deliberately
# narrow (attribute words, not every number) and are reported for human review, not auto-fixed.
FAIRNESS_PATTERNS = {
    "age": r"\b(tuổi|độ tuổi|năm sinh|sinh năm|age[sd]?|years old|born in)\b",
    "marital_family": r"\b(kết hôn|hôn nhân|độc thân|ly hôn|có con|mang thai|married|single|pregnan\w*|children)\b",
    "gender": r"\b(giới tính|nam giới|nữ giới|gender|male|female)\b",
    "hometown_origin": r"\b(quê quán|quê ở|hometown|dân tộc|tôn giáo|religion|ethnic\w*)\b",
    "school_prestige": r"(trường top|trường danh tiếng|trường hàng đầu|danh tiếng của trường|prestigious|top[- ]tier (university|school)|elite (university|school))",
}


@dataclass
class Finding:
    run_id: int
    candidate_id: str | None
    kind: str          # "fairness"
    field: str         # fairness category
    location: str      # table.column
    excerpt: str = ""


@dataclass
class AuditReport:
    runs: list[int] = field(default_factory=list)
    candidates_checked: int = 0
    findings: list[Finding] = field(default_factory=list)


def _texts_for_candidate(db: Session, run_id: int, cand: Candidate) -> list[tuple[str, str]]:
    """Model-written text about one candidate (CV quotes are the candidate's own words, not checked)."""
    texts: list[tuple[str, str]] = []
    for a in db.execute(select(CriterionAssessmentRecord).where(
            CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == cand.id)).scalars():
        for f in ("rationale", "downgrade_reason"):
            if getattr(a, f):
                texts.append((f"criterion_assessments.{f}", getattr(a, f)))
        for e in a.evidence:
            if e.support_reason:
                texts.append(("evidence.support_reason", e.support_reason))
    for q in db.execute(select(InterviewQuestionRecord).where(
            InterviewQuestionRecord.run_id == run_id, InterviewQuestionRecord.candidate_id == cand.id)).scalars():
        if q.guardrail_passed:  # blocked questions are never shown to users
            texts.append(("interview_questions.question", q.question))
            if q.purpose:
                texts.append(("interview_questions.purpose", q.purpose))
    for c in db.execute(select(CVClarification).where(
            CVClarification.run_id == run_id, CVClarification.candidate_id == cand.id)).scalars():
        texts.append(("cv_clarifications.description", c.description))
        if c.guardrail_passed:
            texts.append(("cv_clarifications.question", c.question))
    for ans in db.execute(select(InterviewAnswer).where(
            InterviewAnswer.run_id == run_id, InterviewAnswer.candidate_id == cand.id)).scalars():
        if ans.follow_up:
            texts.append(("interview_answers.follow_up", ans.follow_up))
    return texts


# Model-written columns checked for fairness wording (CV quotes are the candidate's own words).
_MODEL_WRITTEN = ("criterion_assessments.rationale", "criterion_assessments.downgrade_reason",
                  "evidence.support_reason", "interview_questions.question", "interview_questions.purpose",
                  "cv_clarifications.description", "cv_clarifications.question", "interview_answers.follow_up")


def _excerpt(text: str, m: re.Match) -> str:
    a, b = max(0, m.start() - 40), min(len(text), m.end() + 40)
    return ("…" if a else "") + text[a:b].replace("\n", " ") + ("…" if b < len(text) else "")


def audit(db: Session, run_ids: list[int] | None = None) -> AuditReport:
    report = AuditReport()
    q = select(ScreeningRun.id).order_by(ScreeningRun.id)
    if run_ids:
        q = q.where(ScreeningRun.id.in_(run_ids))
    for run_id in db.execute(q).scalars():
        report.runs.append(run_id)
        cands = list(db.execute(select(Candidate).where(Candidate.run_id == run_id)).scalars())
        report.candidates_checked += len(cands)
        for c in cands:
            for loc, text in _texts_for_candidate(db, run_id, c):
                if loc not in _MODEL_WRITTEN:
                    continue
                for cat, pat in FAIRNESS_PATTERNS.items():
                    m = re.search(pat, text, re.IGNORECASE)
                    if m:
                        report.findings.append(Finding(run_id, c.id, "fairness", cat, loc, _excerpt(text, m)))
    return report


def render_markdown(report: AuditReport) -> str:
    lines = [
        "# Kiểm tra công bằng trên kết quả (F38)",
        "",
        f"- Lượt sàng lọc: {', '.join(map(str, report.runs)) or '–'}",
        f"- Ứng viên đã quét: {report.candidates_checked}",
        f"- Văn bản do model viết có nhắc thuộc tính nhạy cảm (cần người xem): {len(report.findings)}",
        "",
        "> Kết quả là gợi ý để người rà soát, không tự kết luận vi phạm. CV không còn được ẩn danh "
        "(MVP tuyển dụng nội bộ), nên không còn kiểm tra rò rỉ PII.",
    ]
    if report.findings:
        lines += ["", "| Run | Ứng viên | Loại | Trường | Vị trí | Ghi chú |", "|---|---|---|---|---|---|"]
        for f in report.findings:
            lines.append(f"| {f.run_id} | {f.candidate_id or '–'} | {f.kind} | {f.field} | {f.location} | "
                         f"{f.excerpt.replace('|', '/')} |")
    return "\n".join(lines) + "\n"
