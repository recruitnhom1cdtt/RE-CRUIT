"""PII / fairness audit over stored results (Tracker F38, F42).

Checks, for each screening run, that nothing outside the HR-only `candidate_identities` table
contains a candidate's PII, and that model-written text (rationales, verifier reasons, interview
questions shown to users) does not reason about protected attributes.

Scanned (non-PII tables): cv_documents (redacted text + structured view), criterion_assessments,
evidence, interview_questions, candidates (errors/warnings), screening_runs (error message).
Not scanned: original uploaded files (they ARE the CV, stored for HR) and candidate_identities.
Langfuse payloads are covered by a whitelist + unit test (tests/test_tracing.py).
"""

import json
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Candidate, CandidateIdentity, CriterionAssessmentRecord, CVClarification, CVDocument, InterviewAnswer,
    InterviewQuestionRecord, ScreeningRun,
)
from app.services.normalization import normalize_for_match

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
    kind: str          # "pii_leak" | "pii_weak" | "fairness"
    field: str         # which PII field / fairness category
    location: str      # table.column
    excerpt: str = ""  # never contains the PII value itself


@dataclass
class AuditReport:
    runs: list[int] = field(default_factory=list)
    candidates_checked: int = 0
    identities_checked: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def leaks(self) -> list[Finding]:
        return [f for f in self.findings if f.kind == "pii_leak"]


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _pii_values(ident: CandidateIdentity) -> list[tuple[str, str, bool]]:
    """(field, value, strong). Weak fields are common words (e.g. a city) and only warn."""
    out = []
    if ident.full_name and len(ident.full_name.split()) >= 2:
        out.append(("full_name", ident.full_name, True))
    for f in ("email", "address", "date_of_birth"):
        v = getattr(ident, f)
        if v and len(v.strip()) >= 6:
            out.append((f, v, True))
    for f in ("phone", "national_id"):
        v = getattr(ident, f)
        if v and len(_digits(v)) >= 8:
            out.append((f, v, True))
    for link in ident.social_links or []:
        if isinstance(link, str) and len(link) >= 8:
            out.append(("social_link", link, True))
    if ident.hometown and len(ident.hometown.strip()) >= 3:
        out.append(("hometown", ident.hometown, False))
    return out


def _texts_for_candidate(db: Session, run_id: int, cand: Candidate) -> list[tuple[str, str]]:
    texts: list[tuple[str, str]] = []
    doc = db.get(CVDocument, cand.id)
    if doc:
        texts.append(("cv_documents.redacted_segments",
                      " ".join(s.get("text", "") for s in doc.redacted_segments or [] if isinstance(s, dict))))
        if doc.structured:
            texts.append(("cv_documents.structured", json.dumps(doc.structured, ensure_ascii=False)))
    for f in ("parse_error", "screening_error"):
        if getattr(cand, f):
            texts.append((f"candidates.{f}", getattr(cand, f)))
    if cand.parse_warnings:
        texts.append(("candidates.parse_warnings", json.dumps(cand.parse_warnings, ensure_ascii=False)))
    for a in db.execute(select(CriterionAssessmentRecord).where(
            CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == cand.id)).scalars():
        for f in ("rationale", "downgrade_reason"):
            if getattr(a, f):
                texts.append((f"criterion_assessments.{f}", getattr(a, f)))
        for e in a.evidence:
            texts.append(("evidence.quote", e.quote))
            if e.support_reason:
                texts.append(("evidence.support_reason", e.support_reason))
    for q in db.execute(select(InterviewQuestionRecord).where(
            InterviewQuestionRecord.run_id == run_id, InterviewQuestionRecord.candidate_id == cand.id)).scalars():
        texts.append(("interview_questions.question" + ("" if q.guardrail_passed else "[blocked]"), q.question))
        if q.purpose:
            texts.append(("interview_questions.purpose", q.purpose))
    for c in db.execute(select(CVClarification).where(
            CVClarification.run_id == run_id, CVClarification.candidate_id == cand.id)).scalars():
        texts.append(("cv_clarifications.description", c.description))
        texts.append(("cv_clarifications.question" + ("" if c.guardrail_passed else "[blocked]"), c.question))
    for ans in db.execute(select(InterviewAnswer).where(
            InterviewAnswer.run_id == run_id, InterviewAnswer.candidate_id == cand.id)).scalars():
        texts.append(("interview_answers.notes", ans.notes))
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
        run = db.get(ScreeningRun, run_id)
        cands = list(db.execute(select(Candidate).where(Candidate.run_id == run_id)).scalars())
        # Every identity in the run is searched in every candidate's text (catches cross-candidate leaks).
        values = []
        for c in cands:
            ident = db.get(CandidateIdentity, c.id)
            if ident:
                report.identities_checked += 1
                values += [(c.id, *v) for v in _pii_values(ident)]
        blobs = [(c.id, loc, t) for c in cands for loc, t in _texts_for_candidate(db, run_id, c)]
        if run.error_message:
            blobs.append((None, "screening_runs.error_message", run.error_message))
        report.candidates_checked += len(cands)

        for cid, loc, text in blobs:
            norm, digits = normalize_for_match(text), _digits(text)
            for owner, fld, value, strong in values:
                hit = (_digits(value) in digits) if fld in ("phone", "national_id") else \
                      (normalize_for_match(value) in norm)
                if hit:
                    who = "chính ứng viên" if owner == cid else f"ứng viên {owner}"
                    report.findings.append(Finding(run_id, cid, "pii_leak" if strong else "pii_weak", fld, loc,
                                                   f"giá trị {fld} của {who}"))
            if loc in _MODEL_WRITTEN:
                for cat, pat in FAIRNESS_PATTERNS.items():
                    m = re.search(pat, text, re.IGNORECASE)
                    if m:
                        report.findings.append(Finding(run_id, cid, "fairness", cat, loc, _excerpt(text, m)))
    return report


def render_markdown(report: AuditReport) -> str:
    lines = [
        "# Kiểm tra PII và công bằng (F38)",
        "",
        f"- Lượt sàng lọc: {', '.join(map(str, report.runs)) or '–'}",
        f"- Ứng viên đã quét: {report.candidates_checked} (có bảng danh tính: {report.identities_checked})",
        f"- **Rò rỉ PII (giá trị định danh xuất hiện ngoài bảng danh tính): {len(report.leaks)}**",
        f"- Cảnh báo yếu (quê quán trùng với từ thường gặp, cần người xem): "
        f"{sum(f.kind == 'pii_weak' for f in report.findings)}",
        f"- Văn bản do model viết có nhắc thuộc tính nhạy cảm (cần người xem): "
        f"{sum(f.kind == 'fairness' for f in report.findings)}",
        "",
        "> Báo cáo không in giá trị PII. Câu hỏi bị guardrail chặn được đánh dấu `[blocked]` "
        "(không hiển thị cho người dùng). Kết quả `fairness` là gợi ý để người rà soát, không tự kết luận vi phạm.",
    ]
    if report.findings:
        lines += ["", "| Run | Ứng viên | Loại | Trường | Vị trí | Ghi chú |", "|---|---|---|---|---|---|"]
        for f in report.findings:
            lines.append(f"| {f.run_id} | {f.candidate_id or '–'} | {f.kind} | {f.field} | {f.location} | "
                         f"{f.excerpt.replace('|', '/')} |")
    return "\n".join(lines) + "\n"
