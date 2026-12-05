"""JD agent: hiring request (yêu cầu tuyển dụng) -> JD -> rubric draft, ready for human review.

Business flow (job analysis precedes the JD; the JD precedes the selection criteria):
1. The Hiring Manager (or HR on their behalf) files a hiring request: title, level, headcount, main
   duties, must-have and nice-to-have requirements.
2. The agent gathers context (approved competency knowledge, the organisation's existing JDs for a similar
   title) and drafts the JD with one LLM call.
3. Python checks the draft and, if needed, sends it back once with the problems found (self-correction):
   - every must-have of the request must appear as a must-have requirement;
   - the agent may not add must-haves of its own (it may only suggest should/nice-to-haves): an AI
     must-have that matches nothing in the request is lowered to should-have;
   - discriminatory requirements (gender, age, appearance, hometown, marital status...) are removed,
     whether they came from the model or from the request (Labour Code 2019, art. 8).
4. The JD becomes a position and Agent 1 immediately analyses it into a rubric draft (same pipeline as an
   uploaded JD). The agent stops there: HR reviews JD + rubric, the Hiring Manager approves and locks.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import tools
from app.agents.prompts import load_prompt
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import Job
from app.services.agent_log import log_action
from app.services.llm import DocumentBlock, LLMError, StructuredLLM
from app.services.normalization import normalize_for_match
from app.services.protected import SpecialRequirement, mentions_protected, normalize as normalize_special

DRAFT_PROMPT = ("draft_jd", "v3")  # v2: 7-section JD; v3: keep HR's own special requirements, never add any
MAX_ROUNDS = 2  # first draft + one correction round

LEVELS = {"intern": "Thực tập sinh", "fresher": "Fresher", "junior": "Junior", "middle": "Middle",
          "senior": "Senior", "lead": "Trưởng nhóm"}
PRIORITY_VI = {"must_have": "Yêu cầu bắt buộc", "should_have": "Yêu cầu ưu tiên", "nice_to_have": "Điểm cộng"}

# The 7 sections every JD follows (team feedback 04/12/2026).
SECTIONS = ("1. Thông tin vị trí", "2. Tổng quan công việc", "3. Trách nhiệm chính", "4. Yêu cầu bắt buộc",
            "5. Yêu cầu ưu tiên", "6. Lương và phúc lợi", "7. Thông tin ứng tuyển")


class Requisition(BaseModel):
    """Hiring request filed by the Hiring Manager (or HR on their behalf)."""

    title: str = Field(min_length=2, max_length=200)
    department: str | None = Field(default=None, max_length=200)
    # Core info is enough: a short description of the need; the agent drafts the rest (HR reviews).
    brief: str | None = Field(default=None, max_length=2000, description="Mô tả ngắn nhu cầu tuyển dụng")
    hiring_manager: str | None = Field(default=None, max_length=200, description="Người phụ trách / Hiring Manager (nội bộ)")
    level: Literal["intern", "fresher", "junior", "middle", "senior", "lead"] | None = None
    headcount: int = Field(default=1, ge=1, le=50)
    employment_type: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    reason: str | None = Field(default=None, max_length=300, description="Lý do tuyển: thay thế, mở rộng...")
    summary: str | None = Field(default=None, max_length=2000, description="Mục đích và vai trò của vị trí")
    responsibilities: str = Field(default="", max_length=3000)
    must_have: str = Field(default="", max_length=3000)
    nice_to_have: str | None = Field(default=None, max_length=3000)
    salary_benefits: str | None = Field(default=None, max_length=2000, description="Lương, thưởng, đãi ngộ (HR nhập)")
    application_deadline: str | None = Field(default=None, max_length=100)
    application_documents: str | None = Field(default=None, max_length=1000)
    application_guide: str | None = Field(default=None, max_length=1000)
    special_requirements: list[SpecialRequirement] = Field(default_factory=list, max_length=6)
    notes: str | None = Field(default=None, max_length=2000)
    language: Literal["vi", "en"] = "vi"

    @model_validator(mode="after")
    def _enough_to_draft(self):
        if not any(len((v or "").strip()) >= 10 for v in (self.brief, self.must_have, self.responsibilities, self.summary)):
            raise ValueError("Hãy mô tả ngắn nhu cầu tuyển dụng (ít nhất 10 ký tự) để agent soạn JD.")
        return self


class DraftRequirement(BaseModel):
    text: str
    priority: Literal["must_have", "should_have", "nice_to_have"]
    from_request: bool = False


class LLMJDDraft(BaseModel):
    title: str
    summary: str
    responsibilities: list[str]
    requirements: list[DraftRequirement]
    open_questions: list[str] = []


# ---------------------------------------------------------------- Python checks
_WORD = re.compile(r"[\w+#.]+", re.UNICODE)
_STOP = {"có", "và", "các", "của", "cho", "với", "the", "and", "for", "with", "biết", "khả", "năng", "trong", "một"}


def is_discriminatory(text: str) -> bool:
    return mentions_protected(text)


def split_items(text: str | None) -> list[str]:
    """Free-text list from the request form: one item per line, bullet or semicolon."""
    parts = re.split(r"[\n;•]+|(?:^|\s)[-*]\s", text or "")
    return [p.strip(" .-*\t") for p in parts if len(p.strip(" .-*\t")) >= 2]


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(normalize_for_match(text)) if len(w) >= 2 and w not in _STOP}


def covers(item: str, requirement: str) -> bool:
    """A requirement covers a requested item if it contains it or shares most of its key words."""
    a, b = normalize_for_match(item), normalize_for_match(requirement)
    if a and a in b:
        return True
    ta = _tokens(item)
    return bool(ta) and len(ta & _tokens(requirement)) / len(ta) >= 0.6


def _request_items(req: Requisition) -> list[str]:
    return split_items(req.must_have) + split_items(req.nice_to_have) + split_items(req.notes) + split_items(req.responsibilities)


def _asked_by_hr(text: str, asked: list[str]) -> bool:
    """A requirement on a personal attribute is kept only when HR wrote it; the agent never adds one."""
    return any(covers(m, text) or covers(text, m) for m in asked)


def check_draft(req: Requisition, draft: LLMJDDraft) -> dict:
    """Problems that send the draft back to the model, plus the facts later shown to the reviewers."""
    must_items = split_items(req.must_have)
    musts = [r.text for r in draft.requirements if r.priority == "must_have"]
    missing = [m for m in must_items if not any(covers(m, r) for r in musts)]
    asked = _request_items(req)
    biased = [r.text for r in draft.requirements if is_discriminatory(r.text) and not _asked_by_hr(r.text, asked)]
    biased += [t for t in draft.responsibilities if is_discriminatory(t) and not _asked_by_hr(t, asked)]
    added_musts = [r for r in musts if not any(covers(m, r) for m in must_items)]
    problems = []
    if missing:
        problems.append("Thiếu yêu cầu bắt buộc của Hiring Manager: " + "; ".join(missing))
    if biased:
        problems.append("Không tự thêm yêu cầu về thuộc tính cá nhân mà HR không nêu, hãy bỏ: " + "; ".join(biased))
    if added_musts and must_items:  # with no HR must-haves, the agent's ones are simply lowered (see finalize)
        problems.append("Không được tự thêm yêu cầu bắt buộc, hãy hạ xuống should_have: " + "; ".join(added_musts))
    if not 4 <= len(draft.requirements) <= 12:
        problems.append(f"Cần 4–12 yêu cầu (hiện có {len(draft.requirements)}).")
    if not 3 <= len(draft.responsibilities) <= 8:
        problems.append(f"Cần 3–8 nhiệm vụ (hiện có {len(draft.responsibilities)}).")
    return {"problems": problems, "missing": missing, "biased": biased, "added_musts": added_musts,
            "must_items": must_items}


def finalize(req: Requisition, draft: LLMJDDraft) -> tuple[LLMJDDraft, list[dict]]:
    """Deterministic last pass (whatever the model did): drop requirements on personal attributes that the
    agent added on its own (HR's own are kept), lower AI-added must-haves, append requested must-haves the
    model still missed. Returns the notes for reviewers."""
    chk = check_draft(req, draft)
    asked = _request_items(req)
    notes = []
    reqs = []
    for r in draft.requirements:
        if is_discriminatory(r.text) and not _asked_by_hr(r.text, asked):
            notes.append({"type": "removed_ai_protected", "text": r.text})
            continue
        from_request = any(covers(m, r.text) for m in chk["must_items"] + split_items(req.nice_to_have))
        if r.priority == "must_have" and not any(covers(m, r.text) for m in chk["must_items"]):
            notes.append({"type": "lowered_ai_must_have", "text": r.text})
            r = DraftRequirement(text=r.text, priority="should_have", from_request=False)
        reqs.append(DraftRequirement(text=r.text, priority=r.priority, from_request=from_request))
    for m in chk["missing"]:
        notes.append({"type": "added_missing_must_have", "text": m})
        reqs.append(DraftRequirement(text=m[0].upper() + m[1:], priority="must_have", from_request=True))
    duties = [t for t in draft.responsibilities if not is_discriminatory(t) or _asked_by_hr(t, asked)]
    order = {"must_have": 0, "should_have": 1, "nice_to_have": 2}
    reqs.sort(key=lambda r: order[r.priority])
    return LLMJDDraft(title=draft.title.strip() or req.title, summary=draft.summary.strip(), responsibilities=duties,
                      requirements=reqs, open_questions=draft.open_questions[:5]), notes


def render_jd(req: Requisition, draft: LLMJDDraft) -> str:
    """The JD in the 7 fixed sections. Salary and application info are HR's own words (the agent never
    invents them). Special requirements HR declared are listed in section 4; the rubric analysis keeps them
    out of the rubric (they filter CVs through `protected.check`, not through scoring)."""
    def bullets(items: list[str], empty: str) -> list[str]:
        return [f"- {t}" for t in items] if items else [f"- {empty}"]

    info = [("Tên vị trí", draft.title), ("Phòng ban", req.department), ("Địa điểm", req.location),
            ("Hình thức làm việc", req.employment_type), ("Cấp bậc", LEVELS.get(req.level or "")),
            ("Số lượng cần tuyển", str(req.headcount))]
    lines = [SECTIONS[0]] + [f"{k}: {v}" for k, v in info if v]
    lines += ["", SECTIONS[1], draft.summary or (req.summary or req.brief or "").strip()]
    lines += ["", SECTIONS[2]] + bullets(draft.responsibilities, "(HR bổ sung)")
    lines += ["", SECTIONS[3]] + bullets([r.text for r in draft.requirements if r.priority == "must_have"]
                                         + [f"Yêu cầu đặc thù – {sr['text']}" for sr in special_requirements_for(req)],
                                         "(HR bổ sung)")
    lines += ["", SECTIONS[4]] + bullets([r.text for r in draft.requirements if r.priority != "must_have"], "Không có")
    lines += ["", SECTIONS[5]] + bullets(split_items(req.salary_benefits), "(HR bổ sung: mức lương, thưởng, chế độ đãi ngộ)")
    apply = [(k, v) for k, v in (("Hạn ứng tuyển", req.application_deadline), ("Hồ sơ", req.application_documents),
                                  ("Hướng dẫn ứng tuyển", req.application_guide)) if v and v.strip()]
    lines += ["", SECTIONS[6]] + ([f"- {k}: {v.strip()}" for k, v in apply] if apply
                                  else ["- (HR bổ sung: hạn ứng tuyển, hồ sơ cần nộp, cách nộp)"])
    return "\n".join(lines)


def special_requirements_for(req: Requisition) -> list[dict]:
    """Special requirements HR declared in the request; stored on the position and used to filter CVs."""
    return normalize_special(req.special_requirements)


# ---------------------------------------------------------------- agent
def _context(db: Session, req: Requisition) -> list[DocumentBlock]:
    """Approved competency knowledge + up to two of the organisation's JDs with a similar title."""
    docs = []
    hits = tools.call_optional("retrieve_knowledge", [], query=f"{req.title} {req.brief or ''} {req.must_have}"[:1500], k=6)
    if hits:
        docs.append(DocumentBlock("knowledge", "\n".join(f"[{h['source']}:{h['key']}] {h['content']}" for h in hits)))
    want = _tokens(req.title)
    similar = []
    for job in db.execute(select(Job).where(Job.archived.is_(False)).order_by(Job.id.desc()).limit(200)).scalars():
        name = job.custom_title or job.title
        overlap = len(want & _tokens(name)) / len(want) if want else 0
        if overlap >= 0.5:
            similar.append((overlap, job))
    for _, job in sorted(similar, key=lambda x: -x[0])[:2]:
        docs.append(DocumentBlock("reference_jd", job.raw_text[:3000]))
    return docs


def _request_text(req: Requisition) -> str:
    rows = [("Vị trí", req.title), ("Bộ phận", req.department), ("Cấp bậc", LEVELS.get(req.level or "")),
            ("Mô tả ngắn nhu cầu (HR)", req.brief), ("Hạn tuyển", req.application_deadline),
            ("Số lượng", str(req.headcount)), ("Hình thức", req.employment_type), ("Địa điểm", req.location),
            ("Lý do tuyển", req.reason), ("Tổng quan công việc (HR)", req.summary),
            ("Nhiệm vụ chính", req.responsibilities),
            ("Yêu cầu bắt buộc", req.must_have), ("Yêu cầu ưu tiên", req.nice_to_have), ("Ghi chú", req.notes),
            ("Ngôn ngữ JD", req.language)]
    return "\n".join(f"{k}: {v}" for k, v in rows if v)


def draft_jd(db: Session, llm: StructuredLLM, req: Requisition) -> tuple[LLMJDDraft, dict]:
    name, version = DRAFT_PROMPT
    docs = [DocumentBlock("hiring_request", _request_text(req))] + _context(db, req)
    task = "Soạn JD cho yêu cầu tuyển dụng dưới đây và trả về JSON theo schema."
    rounds, feedback, draft = [], "", None
    for _ in range(MAX_ROUNDS):
        t = task if not feedback else f"{task}\nBản nháp trước chưa đạt. Hãy sửa các vấn đề sau:\n{feedback}"
        draft, _meta = llm.generate(LLMJDDraft, load_prompt(name, version), t, docs, name, version)
        problems = check_draft(req, draft)["problems"]
        rounds.append(problems)
        if not problems:
            break
        feedback = "\n".join(f"- {p}" for p in problems)
    final, notes = finalize(req, draft)
    meta = {"rounds": len(rounds), "problems_per_round": rounds, "notes": notes,
            "requirements": [r.model_dump() for r in final.requirements], "open_questions": final.open_questions,
            "context_docs": [d.kind for d in docs[1:]], "prompt_version": f"{name}_{version}"}
    return final, meta


def create_position(db: Session, llm: StructuredLLM, req: Requisition, role: Role) -> dict:
    """Hiring request -> JD (agent) -> position -> rubric draft (Agent 1). Stops at the human review gate."""
    from app.services import workflow

    log_action(db, role.value, "requisition_submitted", None, "hiring_request", None,
               f"Gửi yêu cầu tuyển dụng: {req.title} ({req.headcount} người)")
    try:
        draft, meta = draft_jd(db, llm, req)
    except LLMError as exc:
        db.rollback()
        raise AppError(exc.code, str(exc), 502) from exc
    job = Job(title=draft.title[:300], custom_title=draft.title[:300], department=req.department,
              raw_text=render_jd(req, draft), language=req.language, origin="jd_agent",
              requisition=req.model_dump(), jd_draft=meta, source_filename=None,
              special_requirements=special_requirements_for(req))
    db.add(job)
    db.flush()
    from app.services import positions

    questions = [q for q in (meta.get("open_questions") or [])][:3]
    intro = (f"Tôi đã soạn JD phiên bản 1 cho “{draft.title}” sau {meta['rounds']} vòng tự kiểm tra"
             + (f"; {len(meta['notes'])} điểm cần HR lưu ý" if meta["notes"] else "") + ". "
             "HR có thể nhắn để tôi sửa, rồi bấm “Đề xuất rubric” và gửi Hiring Manager phê duyệt.")
    positions.on_created(db, job, "jd_agent", role, intro, questions)
    n_notes = len(meta["notes"])
    log_action(db, "jd_agent", "jd_drafted", job.id, "job", str(job.id),
               f"Soạn JD sau {meta['rounds']} vòng tự kiểm tra; {n_notes} điểm cần người duyệt lưu ý",
               {"rounds": meta["rounds"], "notes": meta["notes"]})
    db.commit()
    result = {"job_id": job.id, "rubric_id": None, "analysis_error": None}
    try:
        out = workflow.run_job_analysis(db, job.id, llm)
        positions.attach_rubric(db, job.id, out["rubric_id"])
        result["rubric_id"] = out["rubric_id"]
        log_action(db, "jd_agent", "rubric_drafted", job.id, "rubric", str(out["rubric_id"]),
                   "Phân tích JD và đề xuất rubric v1; chờ HR rà soát")
        db.commit()
    except AppError as exc:  # the JD is kept; HR can run the analysis again from the position page
        result["analysis_error"] = exc.message
    return result
