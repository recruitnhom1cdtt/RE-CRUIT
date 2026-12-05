"""Protected personal attributes: gender, age, appearance, height, hometown, marital status.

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
    "age": "Độ tuổi",
    "appearance": "Ngoại hình",
    "height": "Chiều cao",
    "hometown": "Quê quán",
    "marital_status": "Tình trạng hôn nhân",
}
Attribute = Literal["gender", "age", "appearance", "height", "hometown", "marital_status"]
GENDER_VI = {"male": "Nam", "female": "Nữ"}
MARITAL_VI = {"single": "Độc thân", "married": "Đã kết hôn"}
RESULT_VI = {"pass": "Đạt", "fail": "Không đạt", "unknown": "Chưa xác định, HR kiểm tra",
             "review": "Không khớp, HR xem xét (không tự loại)"}
# Gender, marital status and hometown are never grounds for removing a candidate automatically: a mismatch only
# sends the candidate to HR's review. Age and height (when HR declared them for the job) still filter.
REVIEW_ONLY = ("gender", "marital_status", "hometown")
# Version of the attribute reading; older cached readings are read again.
EXTRACT_VERSION = 2

_PROTECTED = re.compile(
    r"giới tính|\b(ưu tiên|chỉ tuyển|chỉ nhận|tuyển)\s+(nam|nữ)\b|\bnam giới\b|\bnữ giới\b|độ tuổi|\btuổi từ\b|dưới \d+ tuổi"
    r"|trên \d+ tuổi|\d+\s*[-–]\s*\d+\s*tuổi|ngoại hình|chiều cao|cân nặng|quê quán|hộ khẩu|tình trạng hôn nhân"
    r"|chưa lập gia đình|đã lập gia đình|chưa có con|tôn giáo|dân tộc|\bgender\b|\bmale\b|\bfemale\b"
    r"|years old|\bage\b|marital|appearance|\bheight\b|\bweight\b|religion|ethnicity",
    re.I,
)

RUBRIC_BLOCK_MESSAGE = ("Rubric chỉ chấm năng lực chuyên môn. Yêu cầu về giới tính, độ tuổi, ngoại hình, chiều cao, quê quán, "
                        "tình trạng hôn nhân không đưa vào rubric: nếu vị trí cần, khai báo ở mục “Yêu cầu đặc thù” của vị trí "
                        "để hệ thống lọc CV.")
RUBRIC_EXCLUDED_REASON = ("Yêu cầu đặc thù về thuộc tính cá nhân: tách khỏi rubric năng lực. Nếu cần lọc CV theo yêu cầu này, "
                          "khai báo ở mục “Yêu cầu đặc thù” của vị trí.")


def mentions_protected(text: str | None) -> bool:
    return bool(_PROTECTED.search(text or ""))


# ---------------------------------------------------------------- declaration
class SpecialRequirement(BaseModel):
    """One special requirement declared by HR. gender: value male|female. marital_status: value single|married.
    age (years) / height (cm): min_value and/or max_value. hometown: value = places, comma separated.
    appearance: value = description (cannot be read from a CV: always left to HR)."""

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
        if self.attribute == "marital_status" and v not in MARITAL_VI:
            raise ValueError(f"{label}: chọn Độc thân hoặc Đã kết hôn.")
        if self.attribute in ("age", "height"):
            if self.min_value is None and self.max_value is None:
                raise ValueError(f"{label}: nhập giá trị tối thiểu hoặc tối đa.")
            if self.min_value is not None and self.max_value is not None and self.min_value > self.max_value:
                raise ValueError(f"{label}: giá trị tối thiểu lớn hơn tối đa.")
        if self.attribute in ("hometown", "appearance") and len(v) < 2:
            raise ValueError(f"{label}: ghi rõ yêu cầu.")
        self.value = v or None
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
    elif a == "marital_status":
        text = MARITAL_VI.get(v, v or "")
    else:
        text = v or ""
    return f"{ATTRIBUTES.get(a, a)}: {text}"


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
    "hometown": re.compile(r"^(quê quán|nguyên quán|quê|hometown|place of birth|nơi sinh)$", re.I),
    "marital_status": re.compile(r"^(tình trạng hôn nhân|hôn nhân|marital status|marital)$", re.I),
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


def _marital(v: str) -> str | None:
    f = fold(v)
    if re.search(r"doc than|chua (ket hon|lap gia dinh)|single|unmarried", f):
        return "single"
    if re.search(r"da (ket hon|lap gia dinh|co gia dinh)|married", f):
        return "married"
    return None


def _height_cm(v: str) -> float | None:
    f = fold(v).replace(",", ".")
    m = re.search(r"\b1\s*m\s*(\d{2})\b", f) or re.search(r"\b1\.(\d{2})\s*m?\b", f)
    if m:
        return 100 + float(m.group(1))
    m = re.search(r"\b(1\d{2}|2[0-2]\d)\s*(cm)?\b", f)
    return float(m.group(1)) if m else None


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


_PLACE_PREFIX = re.compile(r"^(tinh|thanh pho|tp\.?|t\.p\.?|huyen|quan|thi xa|xa|phuong|province|city)\s+")
_PLACE_ALIAS = {
    "hcm": "ho chi minh", "tphcm": "ho chi minh", "tp hcm": "ho chi minh", "sai gon": "ho chi minh",
    "saigon": "ho chi minh", "ho chi minh city": "ho chi minh", "hn": "ha noi", "hanoi": "ha noi",
    "thua thien hue": "hue", "brvt": "ba ria vung tau", "ba ria - vung tau": "ba ria vung tau",
    "danang": "da nang", "haiphong": "hai phong", "cantho": "can tho",
}


def normalize_place(text: str) -> str:
    """One place name in a comparable form: accents folded, administrative prefixes dropped, common
    equivalent names mapped to one ("TP.HCM", "Sài Gòn" -> "ho chi minh")."""
    f = re.sub(r"[^\w\s.\-]", " ", fold(text)).replace("-", " ")
    f = re.sub(r"\s+", " ", f).strip(" .")
    prev = None
    while prev != f:
        prev, f = f, _PLACE_PREFIX.sub("", f).strip(" .")
    f = f.replace(".", " ").strip()
    f = re.sub(r"\s+", " ", f)
    return _PLACE_ALIAS.get(f, f)


def place_parts(value: str) -> set[str]:
    """The administrative parts of an address ("Xã A, Huyện B, Nam Định") as normalized names."""
    return {normalize_place(p) for p in re.split(r"[,;/\n]| - ", value) if p.strip()} - {""}


def extract_attributes(texts: list[str], today: date | None = None) -> dict:
    """Values written in the original CV text (labelled fields such as "Giới tính: Nữ", "Chiều cao: 1m65").
    Nothing is guessed: what the CV does not state stays absent. Only called for positions that declared a
    special requirement; never sent to the LLM."""
    today = today or date.today()
    found: dict = {}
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
                    if key == "gender" and "gender" not in found and (g := _gender(value)):
                        found["gender"] = g
                    elif key in ("dob", "age") and "age" not in found and "age_range" not in found:
                        if key == "dob":
                            rng = _age_from_dob(value, today)
                        else:
                            n = re.fullmatch(r"\s*(\d{2})\s*(tuổi|years?( old)?)?\s*", value, re.I)
                            rng = (int(n.group(1)), int(n.group(1))) if n else None
                        if rng is not None and 14 <= rng[0] and rng[1] <= 80:
                            if rng[0] == rng[1]:
                                found["age"] = rng[0]
                            else:
                                found["age_range"] = list(rng)  # only the birth year: age not exact
                    elif key == "height" and "height" not in found and (h := _height_cm(value)):
                        found["height"] = h
                    elif key == "hometown" and "hometown" not in found:
                        found["hometown"] = value[:200]
                    elif key == "marital_status" and "marital_status" not in found and (ms := _marital(value)):
                        found["marital_status"] = ms
                    break
        if "age" not in found and "age_range" not in found and (m := _AGE_INLINE.search(text)):
            found["age"] = int(m.group(1))
    found["_v"] = EXTRACT_VERSION
    return found


# ---------------------------------------------------------------- filtering (Python only)
def _check_one(sr: dict, found: dict) -> tuple[str, str | None]:
    a = sr.get("attribute")
    if a == "appearance":
        return "unknown", None  # cannot be read from a CV text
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
    if a == "marital_status":
        return ("pass" if v == sr.get("value") else "review"), MARITAL_VI.get(v, v)
    if a in ("age", "height"):
        ok = (lo is None or v >= lo) and (hi is None or v <= hi)
        return ("pass" if ok else "fail"), f"{_num(v)}{' tuổi' if a == 'age' else ' cm'}"
    if a == "hometown":
        # Whole place names after normalization, never a substring ("Nam" does not match "Hà Nam").
        wanted = {normalize_place(p) for p in re.split(r"[,;/]| hoặc | or ", sr.get("value") or "") if p.strip()} - {""}
        parts = place_parts(str(v))
        if not wanted or not parts:
            return "unknown", v
        return ("pass" if wanted & parts else "review"), v
    return "unknown", None


def check(requirements: list[dict], found: dict) -> dict:
    """Result kept on the match: overall `fail` if any declared requirement is clearly not met, `unknown` if
    the CV does not state some value (HR checks), else `pass`."""
    items = []
    for sr in requirements:
        result, value = _check_one(sr, found)
        items.append({"attribute": sr.get("attribute"), "requirement": sr.get("text") or describe(sr),
                      "value_found": value, "result": result, "result_label": RESULT_VI[result]})
    results = {i["result"] for i in items}
    overall = ("fail" if "fail" in results else "review" if "review" in results
               else "unknown" if "unknown" in results else "pass")
    return {"result": overall, "result_label": RESULT_VI[overall], "items": items}


def failed_text(chk: dict) -> str:
    return "; ".join(i["requirement"] for i in chk.get("items", []) if i["result"] == "fail")
