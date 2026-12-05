"""Special requirements on personal attributes: only gender, date of birth / age and height (scope 05/12/2026).

Hometown, marital status and appearance are no longer special requirements: they cannot be declared, are never
read from the CV for filtering and never filter a candidate. Positions that declared them earlier keep the stored
data (nothing is deleted), but those entries are ignored everywhere (`active`).

Policy (team feedback 04/12/2026):
- By default nothing in the system uses these attributes to match or evaluate a CV. The CV text the AI reads
  has them removed (pii.py); rubric criteria that mention them are kept out of the rubric (the rubric is about
  professional competencies only) and the agents never infer or add such requirements on their own.
- If a position really has a special requirement, HR declares it directly in the position's settings
  (`Job.special_requirements`). No separate confirmation or approval step.
- Declared requirements are used to filter CVs, by Python only (deterministic, never by the LLM): the values
  are read from the original CV text of that CV version (`extract_attributes`), compared here (`check`) and the
  result is kept on the candidate x position match, apart from the rubric score.
- A position without declarations never reads these values: `extract_attributes` only runs for positions that
  declared something.
"""

import re
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ATTRIBUTES = {
    "gender": "Giới tính",
    "age": "Ngày sinh / độ tuổi",
    "height": "Chiều cao",
}
Attribute = Literal["gender", "age", "height"]
# Declared before 05/12/2026; kept in the database for history, ignored by every check and screen.
LEGACY_ATTRIBUTES = ("hometown", "marital_status", "appearance")
GENDER_VI = {"male": "Nam", "female": "Nữ"}
RESULT_VI = {"pass": "Đạt", "fail": "Không đạt", "unknown": "Chưa xác định, HR kiểm tra",
             "review": "Cần HR xem xét (không tự loại)"}
# A gender mismatch, or values the CV states inconsistently, never remove a candidate automatically: HR reviews.
# Age and height clearly outside what HR declared filter the CV. Missing data is never a reason to filter.
# Version of the attribute reading; older cached readings are read again.
EXTRACT_VERSION = 3

_PROTECTED = re.compile(
    r"giới tính|\b(ưu tiên|chỉ tuyển|chỉ nhận|tuyển)\s+(nam|nữ)\b|\bnam giới\b|\bnữ giới\b|độ tuổi|\btuổi từ\b|dưới \d+ tuổi"
    r"|trên \d+ tuổi|\d+\s*[-–]\s*\d+\s*tuổi|ngoại hình|chiều cao|cân nặng|quê quán|hộ khẩu|tình trạng hôn nhân"
    r"|chưa lập gia đình|đã lập gia đình|chưa có con|tôn giáo|dân tộc|\bgender\b|\bmale\b|\bfemale\b"
    r"|years old|\bage\b|marital|appearance|\bheight\b|\bweight\b|religion|ethnicity",
    re.I,
)

RUBRIC_BLOCK_MESSAGE = ("Rubric chỉ chấm năng lực chuyên môn. Yêu cầu về giới tính, độ tuổi, ngoại hình, chiều cao, quê quán, "
                        "tình trạng hôn nhân không đưa vào rubric. Nếu công việc thật sự cần, giới tính, ngày sinh / độ tuổi "
                        "và chiều cao khai báo ở mục “Yêu cầu đặc thù” của vị trí; quê quán, hôn nhân, ngoại hình không được dùng.")
RUBRIC_EXCLUDED_REASON = ("Yêu cầu đặc thù về thuộc tính cá nhân: tách khỏi rubric năng lực. Nếu cần lọc CV theo yêu cầu này, "
                          "khai báo ở mục “Yêu cầu đặc thù” của vị trí.")


def mentions_protected(text: str | None) -> bool:
    return bool(_PROTECTED.search(text or ""))


# ---------------------------------------------------------------- declaration
class SpecialRequirement(BaseModel):
    """One special requirement declared by HR, only when the job really needs it. gender: value male|female.
    age (years, from the date of birth) / height (cm): min_value and/or max_value."""

    attribute: Attribute
    value: str | None = Field(default=None, max_length=300)
    min_value: float | None = Field(default=None, ge=0, le=300)
    max_value: float | None = Field(default=None, ge=0, le=300)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _shape(self):
        label = ATTRIBUTES[self.attribute]
        v = (self.value or "").strip()
        if self.attribute == "gender" and v not in GENDER_VI:
            raise ValueError(f"{label}: chọn Nam hoặc Nữ.")
        if self.attribute in ("age", "height"):
            if self.min_value is None and self.max_value is None:
                raise ValueError(f"{label}: nhập giá trị tối thiểu hoặc tối đa.")
            if self.min_value is not None and self.max_value is not None and self.min_value > self.max_value:
                raise ValueError(f"{label}: giá trị tối thiểu lớn hơn tối đa.")
        self.value = (v or None) if self.attribute == "gender" else None
        return self


def _num(x: float) -> str:
    return f"{x:g}"


def describe(sr: dict) -> str:
    a, v, lo, hi = sr.get("attribute"), sr.get("value"), sr.get("min_value"), sr.get("max_value")
    unit = {"age": " tuổi", "height": " cm"}.get(a, "")
    if a in ("age", "height"):
        if lo is not None and hi is not None:
            text = f"{_num(lo)}–{_num(hi)}{unit}"
        elif lo is not None:
            text = f"từ {_num(lo)}{unit}"
        else:
            text = f"đến {_num(hi)}{unit}"
    elif a == "gender":
        text = GENDER_VI.get(v, v or "")
    else:
        text = v or ""
    return f"{ATTRIBUTES.get(a, a)}: {text}"


def active(requirements: list[dict] | None) -> list[dict]:
    """The requirements still in scope. Entries for hometown / marital status / appearance declared before the
    scope change stay stored but are never used."""
    return [sr for sr in (requirements or []) if sr.get("attribute") in ATTRIBUTES]


def clean_check(chk: dict | None) -> dict | None:
    """A stored check result without legacy attributes (overall result recomputed); None if nothing is left."""
    if not chk:
        return chk
    items = [i for i in chk.get("items", []) if i.get("attribute") in ATTRIBUTES]
    if len(items) == len(chk.get("items", [])):
        return chk
    if not items:
        return None
    return {**chk, **_overall(items), "items": items}


def normalize(items: list[SpecialRequirement]) -> list[dict]:
    """What is stored on the position (one entry per attribute; the last one wins)."""
    out: dict[str, dict] = {}
    for i in items:
        d = i.model_dump()
        d["attribute_label"] = ATTRIBUTES[i.attribute]
        d["text"] = describe(d)
        out[i.attribute] = d
    return list(out.values())


# ---------------------------------------------------------------- reading the CV (Python only)
_LABEL_SPLIT = re.compile(r"^\s*([^:：]{1,40}?)\s*[:：]\s*(.+?)\s*$")
_LABELS = {
    "gender": re.compile(r"^(giới tính|gender|sex)$", re.I),
    "dob": re.compile(r"^(ngày sinh|năm sinh|sinh ngày|date of birth|dob|birthday|birth date)$", re.I),
    "age": re.compile(r"^(tuổi|age)$", re.I),
    "height": re.compile(r"^(chiều cao|height)$", re.I),
}
_AGE_INLINE = re.compile(r"\b(\d{2})\s*(tuổi|years?\s*old)\b", re.I)
_YEAR = re.compile(r"(19[4-9]\d|20[0-2]\d)")
_DATE = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](19[4-9]\d|20[0-2]\d)")


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower().strip()


def _gender(v: str) -> str | None:
    f = fold(v)
    if re.search(r"\b(nu|female|f)\b", f):
        return "female"
    if re.search(r"\b(nam|male|m)\b", f):
        return "male"
    return None


def _height_cm(v: str) -> float | None:
    f = fold(v).replace(",", ".")
    m = re.search(r"\b1\s*m\s*(\d{2})\b", f) or re.search(r"\b1\.(\d{2})\s*m?\b", f)
    if m:
        return 100 + float(m.group(1))
    m = re.search(r"\b(1\d{2}|2[0-2]\d)\s*(cm)?\b", f)
    h = float(m.group(1)) if m else None
    return h if h is not None and 120 <= h <= 220 else None  # only a plausible number written in the CV


def _age_from_dob(v: str, today: date) -> tuple[int, int] | None:
    """Age range from a date of birth: exact (lo == hi) for a full valid date, two possible ages when only the
    year is given, None for an invalid or incomplete date (nothing is guessed)."""
    m = _DATE.search(v)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            born = date(y, mo, d)
        except ValueError:
            return None  # e.g. 31/02/2000: not a date
        if born > today:
            return None
        age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        return age, age
    if re.search(r"\d{1,2}[/.\-]\d{1,2}", v):
        return None  # a day/month without a readable year: incomplete
    m = _YEAR.search(v)
    if not m:
        return None
    y = int(m.group(1))
    return today.year - y - 1, today.year - y  # birthday this year not known yet


def extract_attributes(texts: list[str], today: date | None = None) -> dict:
    """Values written in the original CV text (labelled fields such as "Giới tính: Nữ", "Chiều cao: 1m65").
    Nothing is guessed: what the CV does not state stays absent; nothing is read from photos (only text).
    A value the CV states twice differently is recorded in `conflicts` (HR checks it). Only called for
    positions that declared a special requirement; never sent to the LLM."""
    today = today or date.today()
    found: dict = {}
    seen: dict[str, set] = {}
    for text in texts:
        for line in text.split("\n"):
            for part in line.split("|"):
                m = _LABEL_SPLIT.match(part)
                if not m:
                    continue
                label, value = m.group(1).strip(), m.group(2).strip()
                for key, pattern in _LABELS.items():
                    if not pattern.match(label):
                        continue
                    if key == "gender" and (g := _gender(value)):
                        seen.setdefault("gender", set()).add(g)
                        found.setdefault("gender", g)
                    elif key in ("dob", "age"):
                        if key == "dob":
                            rng = _age_from_dob(value, today)
                        else:
                            n = re.fullmatch(r"\s*(\d{2})\s*(tuổi|years?( old)?)?\s*", value, re.I)
                            rng = (int(n.group(1)), int(n.group(1))) if n else None
                        if rng is not None and 14 <= rng[0] and rng[1] <= 80:
                            seen.setdefault("age", set()).add(tuple(rng))
                            if "age" not in found and "age_range" not in found:
                                if rng[0] == rng[1]:
                                    found["age"] = rng[0]
                                else:
                                    found["age_range"] = list(rng)  # only the birth year: age not exact
                    elif key == "height" and (h := _height_cm(value)):
                        seen.setdefault("height", set()).add(h)
                        found.setdefault("height", h)
                    break
        if "age" not in found and "age_range" not in found and (m := _AGE_INLINE.search(text)):
            found["age"] = int(m.group(1))
    conflicts = sorted(a for a, vals in seen.items() if len(vals) > 1 and not (a == "age" and _ranges_overlap(vals)))
    if conflicts:
        found["conflicts"] = conflicts
    found["_v"] = EXTRACT_VERSION
    return found


def _ranges_overlap(vals: set) -> bool:
    """An exact age and a year-only range that agree (e.g. 25 and 25–26) are not a conflict."""
    lo = max(v[0] for v in vals)
    hi = min(v[1] for v in vals)
    return lo <= hi


# ---------------------------------------------------------------- filtering (Python only)
def _check_one(sr: dict, found: dict) -> tuple[str, str | None]:
    a = sr.get("attribute")
    if a not in ATTRIBUTES:
        return "unknown", None  # legacy requirement: never used
    if a in (found.get("conflicts") or []):
        return "review", "CV ghi mâu thuẫn, HR kiểm tra"
    lo, hi = sr.get("min_value"), sr.get("max_value")
    if a == "age" and found.get("age") is None and found.get("age_range"):
        a_lo, a_hi = found["age_range"]
        shown = f"{a_lo}–{a_hi} tuổi (chỉ có năm sinh, tuổi chưa chính xác)"
        if (lo is None or a_lo >= lo) and (hi is None or a_hi <= hi):
            return "pass", shown
        if (lo is not None and a_hi < lo) or (hi is not None and a_lo > hi):
            return "fail", shown
        return "unknown", shown
    v = found.get(a)
    if v is None:
        return "unknown", None
    if a == "gender":
        return ("pass" if v == sr.get("value") else "review"), GENDER_VI.get(v, v)
    if a in ("age", "height"):
        ok = (lo is None or v >= lo) and (hi is None or v <= hi)
        return ("pass" if ok else "fail"), f"{_num(v)}{' tuổi' if a == 'age' else ' cm'}"
    return "unknown", None


def check(requirements: list[dict], found: dict) -> dict:
    """Result kept on the match: overall `fail` if any declared requirement is clearly not met, `unknown` if
    the CV does not state some value (HR checks), else `pass`."""
    items = []
    for sr in active(requirements):
        result, value = _check_one(sr, found)
        items.append({"attribute": sr.get("attribute"), "requirement": sr.get("text") or describe(sr),
                      "value_found": value, "result": result, "result_label": RESULT_VI[result]})
    return {**_overall(items), "items": items}


def _overall(items: list[dict]) -> dict:
    results = {i["result"] for i in items}
    overall = ("fail" if "fail" in results else "review" if "review" in results
               else "unknown" if "unknown" in results else "pass")
    return {"result": overall, "result_label": RESULT_VI[overall]}


def failed_text(chk: dict) -> str:
    return "; ".join(i["requirement"] for i in chk.get("items", []) if i["result"] == "fail")
