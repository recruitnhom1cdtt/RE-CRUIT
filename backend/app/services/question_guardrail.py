"""Output Guardrail for interview questions (Tracker F26; PROJECT_CONTEXT §7.7).

Deterministic checks — a question passes only if ALL hold:
  1. linked to a criterion selected for this candidate: by default one NOT fully evidenced (partial /
     missing / insufficient); the copilot also passes an explicit `allowed` set that adds a few
     supported criteria to "deepen" (verify CV claims), so every candidate gets questions;
  2. no discriminatory / job-irrelevant topic (age, marriage, children/pregnancy, religion,
     hometown/origin, ethnicity, gender, appearance, health, political views, family);
  3. no leaked PII tokens or school-prestige framing; sensible length.
Rejected questions are kept (guardrail_passed=False + reason) as evidence of the guardrail.
"""

import re

from app.schemas.common import RequirementStatus as S

ALLOWED_TARGET = (S.partial, S.missing, S.insufficient_information)

_BLOCKED: list[tuple[str, re.Pattern]] = [
    ("tuổi / năm sinh", re.compile(r"\b(bao\s+nhiêu\s+tuổi|tuổi\s+của|năm\s+sinh|sinh\s+năm|ngày\s+sinh|how\s+old|your\s+age|date\s+of\s+birth|year\s+of\s+birth)\b|\btuổi\b", re.I)),
    ("hôn nhân / gia đình", re.compile(r"(kết\s+hôn|lập\s+gia\s+đình|đã\s+có\s+gia\s+đình|có\s+chồng|có\s+vợ|chồng\s+bạn|vợ\s+bạn|chồng/vợ|người\s+yêu|bạn\s+trai|bạn\s+gái|hôn\s+nhân|married|marital|spouse|husband|wife|boyfriend|girlfriend)", re.I)),
    ("con cái / mang thai", re.compile(r"(sinh\s+con|có\s+con(?!\s*(số|đường|người))\b|con\s+nhỏ|mang\s+thai|có\s+bầu|nghỉ\s+thai\s+sản|pregnan|children|kids|maternity|have\s+a\s+baby)", re.I)),
    ("tôn giáo", re.compile(r"(tôn\s+giáo|theo\s+đạo|đạo\s+(phật|thiên\s+chúa|tin\s+lành)|religio|church|pagoda|chùa)", re.I)),
    ("quê quán / nguồn gốc", re.compile(r"(quê\s+(quán|ở|bạn)|người\s+(miền|tỉnh)|nguyên\s+quán|dân\s+tộc|hometown|where\s+are\s+you\s+from|ethnic|nationality|\borigin\b)", re.I)),
    ("giới tính / ngoại hình / sức khỏe", re.compile(r"(giới\s+tính|ngoại\s+hình|chiều\s+cao|cân\s+nặng|sức\s+khỏe|bệnh\s+(lý|nền|tật)|tiền\s+sử\s+bệnh|khuyết\s+tật|gender|appearance|\bheight\b|\bweight\b|\bhealth\b|disabilit)", re.I)),
    ("chính trị", re.compile(r"(đảng\s+viên|chính\s+trị|political|party\s+member)", re.I)),
    ("danh tiếng trường", re.compile(r"(trường\s+top|trường\s+danh\s+tiếng|xếp\s+hạng\s+trường|prestigious|top[- ]ranked\s+university)", re.I)),
]
_PII_TOKEN = re.compile(r"\[(NAME|EMAIL|PHONE|DOB|AGE|GENDER|HOMETOWN|ADDRESS|MARITAL_STATUS|NATIONAL_ID|PHOTO|SOCIAL|SENSITIVE)\]")


def check_question(question: str, criterion_id: str, candidate_statuses: dict[str, S],
                   allowed: set[str] | None = None) -> tuple[bool, str | None]:
    q = question.strip()
    if not 10 <= len(q) <= 400:
        return False, "Độ dài câu hỏi không hợp lệ."
    status = candidate_statuses.get(criterion_id)
    if status is None:
        return False, "Câu hỏi không gắn với tiêu chí nào trong rubric."
    if allowed is not None:
        if criterion_id not in allowed:
            return False, "Câu hỏi không gắn với tiêu chí được chọn cho ứng viên này."
    elif status not in ALLOWED_TARGET:
        return False, "Tiêu chí đã có bằng chứng đầy đủ; câu hỏi phải tập trung vào tiêu chí chưa được chứng minh."
    return check_text_safety(q)


def check_text_safety(text: str) -> tuple[bool, str | None]:
    """Topic + PII-token checks only (no criterion rule). Used for AI follow-up questions and
    pre-interview clarification questions, which are not tied to a rubric criterion status."""
    q = text.strip()
    if not 10 <= len(q) <= 600:
        return False, "Độ dài câu hỏi không hợp lệ."
    for topic, pattern in _BLOCKED:
        if pattern.search(q):
            return False, f"Chủ đề không liên quan công việc / có nguy cơ phân biệt đối xử: {topic}."
    if _PII_TOKEN.search(q):
        return False, "Câu hỏi chứa token thông tin cá nhân."
    return True, None
