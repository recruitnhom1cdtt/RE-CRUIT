"""Protected attributes (Bộ luật Lao động 2019, Điều 8): gender, age, appearance, hometown, marital status
(plus religion and ethnicity).

Policy (same rule for the JD, matching and evaluation):
- By default the AI never uses these attributes as a criterion to evaluate or filter CVs. The CV text the AI
  sees has them removed (pii.py); JD drafts, JD revisions and rubric criteria that mention them are dropped
  by Python, whatever the model or the request said.
- A position may declare a *special requirement* (yêu cầu đặc thù) on one of these attributes only when HR
  confirms it, gives a justification tied to the nature of the job, and the Hiring Manager approves it
  together with the JD and rubric. Even then it is NOT scored by the AI: it is shown to the people involved
  and checked by HR by hand. Positions without one ignore the attributes entirely.
"""

import re

ATTRIBUTES = {
    "gender": "Giới tính",
    "age": "Độ tuổi",
    "appearance": "Ngoại hình",
    "hometown": "Quê quán",
    "marital_status": "Tình trạng hôn nhân",
}

_PROTECTED = re.compile(
    r"giới tính|\b(ưu tiên|chỉ tuyển|chỉ nhận|tuyển)\s+(nam|nữ)\b|\bnam giới\b|\bnữ giới\b|độ tuổi|\btuổi từ\b|dưới \d+ tuổi"
    r"|trên \d+ tuổi|\d+\s*[-–]\s*\d+\s*tuổi|ngoại hình|chiều cao|cân nặng|quê quán|hộ khẩu|tình trạng hôn nhân"
    r"|chưa lập gia đình|đã lập gia đình|chưa có con|tôn giáo|dân tộc|\bgender\b|\bmale\b|\bfemale\b"
    r"|years old|\bage\b|marital|appearance|\bheight\b|\bweight\b|religion|ethnicity",
    re.I,
)

RUBRIC_BLOCK_MESSAGE = ("Tiêu chí về giới tính, độ tuổi, ngoại hình, quê quán, tình trạng hôn nhân không được dùng để "
                        "chấm điểm hay lọc CV. Nếu vị trí thật sự có yêu cầu đặc thù, hãy khai báo ở mục "
                        "“Yêu cầu đặc thù” để Hiring Manager phê duyệt; HR kiểm tra thủ công, AI không chấm.")


def mentions_protected(text: str | None) -> bool:
    return bool(_PROTECTED.search(text or ""))
