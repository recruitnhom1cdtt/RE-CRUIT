"""Candidate identity read from the CV text by rules (no AI), and the prompt-injection heuristic.

Since 05/12/2026 (internal-recruitment MVP) the CV text is NOT redacted: the Candidate Intelligence, Matching
and Evidence Evaluation agents read the original text, names and contacts included. These rules only pick out
the candidate's identity (name, email, phone, ...) so it can be stored in the HR-only identity table and used
to recognise the same person across CVs. The text itself is never changed.

Strategy:
1. Labelled fields ("Họ tên:", "Email:", "Date of birth:", ...): each line is split on "|".
2. Pattern sweep over all text: emails, phone numbers, national-ID-like digit runs, social-network URLs and
   handles.
3. No labelled name: a line that matches the file name / email / handle, then the first header lines, then
   the line next to the email / phone block.
"""

import re

from app.schemas.cv import CVSegment

# label regex -> identity field
_LABELS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^(họ\s*(và)?\s*tên|tên|full\s*name|name)$", re.I), "full_name"),
    (re.compile(r"^(e-?mail|thư điện tử)$", re.I), "email"),
    (re.compile(r"^(điện thoại|số điện thoại|sđt|đt|di động|phone|mobile|tel|telephone)$", re.I), "phone"),
    (re.compile(r"^(ngày sinh|năm sinh|sinh ngày|date of birth|dob|birthday|birth date)$", re.I), "date_of_birth"),
    (re.compile(r"^(giới tính|gender|sex)$", re.I), "gender"),
    (re.compile(r"^(quê quán|nguyên quán|quê|hometown|place of birth|nơi sinh)$", re.I), "hometown"),
    (re.compile(r"^(địa chỉ|chỗ ở|nơi ở|address)$", re.I), "address"),
    (re.compile(r"^(tình trạng hôn nhân|hôn nhân|marital status|marital)$", re.I), "marital_status"),
    (re.compile(r"^(cccd|cmnd|căn cước|số cccd|số cmnd|id number|id no\.?|national id|passport)$", re.I), "national_id"),
    (re.compile(r"^(ảnh|ảnh chân dung|photo|picture)$", re.I), "photo"),
    (re.compile(r"^(facebook|fb|zalo|instagram|tiktok|linkedin|twitter|x)$", re.I), "social"),
]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(\+84|0084|0)[\s.\-]?\d{2,3}([\s.\-]?\d{3}){2}(?!\d)")
_NATIONAL_ID = re.compile(r"(?<!\d)\d{12}(?!\d)|(?<!\d)\d{9}(?!\d)")
_SOCIAL_URL = re.compile(
    r"(https?://)?(www\.)?(facebook|fb|instagram|tiktok|zalo|twitter|x|linkedin)\.(com|me|vn)/\S+", re.I
)
_LABEL_SPLIT = re.compile(r"^\s*([^:：]{1,40}?)\s*[:：]\s*(.+?)\s*$")
# "@Ho Bao Ngoc Anh" / "@hobaongocanh" at the end of a contact line: a social handle printed without its URL.
# The "@" of an email is preceded by a letter, so it never matches here.
_HANDLE = re.compile(r"(?<![\w.])@[A-Za-zÀ-ỹ][\wÀ-ỹ.\- ]{1,40}?(?=[ \t]*$)", re.M)
_LEADING_JUNK = re.compile(r"^[^A-Za-zÀ-ỹ]+")
# A name word is Title-case ("Minh") or ALL-CAPS ("MINH"); CV headers often print the name in capitals.
_NAME_TOKEN = re.compile(r"^([A-ZÀ-Ỹ][a-zà-ỹ]+|[A-ZÀ-Ỹ]{2,})$")
# Words that mark a line as a section heading / title rather than a person's name. Needed because
# ALL-CAPS headings ("TÓM TẮT", "WORK EXPERIENCE") have the same shape as an ALL-CAPS name.
_HEADER_STOPWORDS = {
    "curriculum", "vitae", "cv", "resume", "hồ", "sơ", "thông", "tin", "ứng", "tuyển", "personal",
    "tóm", "tắt", "giới", "thiệu", "kinh", "nghiệm", "học", "vấn", "kỹ", "năng", "mục", "tiêu", "liên", "hệ",
    "dự", "án", "chứng", "chỉ", "ngoại", "ngữ", "hoạt", "động", "sở", "thích", "khác", "nghề", "nghiệp",
    "làm", "việc", "chuyên", "môn", "profile", "summary", "contact", "education", "experience", "skills",
    "objective", "career", "projects", "languages", "awards", "certificates", "activities", "availability",
    "professional", "technical", "additional", "information", "about", "me", "work",
}
_QUOTED = re.compile(r"[\"“”'‘’(\[][^\"“”'‘’)\]]*[\"“”'‘’)\]]")
_PLAIN_WORD = re.compile(r"^[A-Za-zÀ-ỹ]+$")


def _looks_like_name(text: str) -> bool:
    words = text.split()
    if not 2 <= len(words) <= 5 or len(text) > 40:
        return False
    if any(w.lower() in _HEADER_STOPWORDS for w in words):
        return False
    return all(_NAME_TOKEN.match(w) for w in words)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _scan_labelled(text: str, identity: dict) -> None:
    for line in text.split("\n"):
        for part in line.split("|"):
            m = _LABEL_SPLIT.match(part)
            if not m:
                continue
            label, value = m.group(1).strip(), m.group(2).strip()
            for pattern, key in _LABELS:
                if pattern.match(label):
                    if key == "photo":
                        identity["photo_present"] = True
                    elif key == "social":
                        identity.setdefault("social_links", []).append(value)
                    else:
                        identity.setdefault(key, value)
                    break


def _scan_patterns(text: str, identity: dict) -> None:
    if m := _EMAIL.search(text):
        identity.setdefault("email", m.group(0))
    for m in _SOCIAL_URL.finditer(text):
        identity.setdefault("social_links", []).append(m.group(0))
    if m := _PHONE.search(text):
        identity.setdefault("phone", m.group(0))
    phone = _digits(identity.get("phone", ""))
    for m in _NATIONAL_ID.finditer(text):
        if m.group(0) not in phone:  # a phone written without its leading 0 is not an ID number
            identity.setdefault("national_id", m.group(0))
            break


def _strip_accents(text: str) -> str:
    import unicodedata

    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _fold(text: str) -> str:
    """'Hồ Bảo Ngọc Anh' / 'hobaongocanh22' -> 'hobaongocanh' (letters only, no accents, lower case)."""
    return re.sub(r"[^a-z]", "", _strip_accents(text).lower())


def _name_from_hints(segments: list[CVSegment], handles: list[str], hints: list[str]) -> str | None:
    """A line whose letters also appear in the file name, the email address or a social handle
    ('Nguyen Van An' <-> nguyenvanan303@…, CV_NguyenVanAn.pdf). Because the match itself is strong
    evidence, the shape test is looser than the header heuristic: any letter case ('Đỗ minh khoa') and
    a nickname in quotes ('Linh Tran “Lily” Vo') are accepted."""
    folded = [_fold(h) for h in hints if h]
    best: str | None = None
    raw_lines = [_LEADING_JUNK.sub("", ln).strip() for seg in segments for ln in seg.text.split("\n")]
    for raw in raw_lines + [h.lstrip("@").strip() for h in handles]:
        clean = " ".join(_QUOTED.sub(" ", raw).split())
        words = clean.split()
        if not 2 <= len(words) <= 5 or len(clean) > 40 or not all(_PLAIN_WORD.match(w) for w in words):
            continue
        if any(w.lower() in _HEADER_STOPWORDS for w in words):
            continue
        f = _fold(clean)
        if len(f) >= 6 and any(f in h for h in folded) and (best is None or len(f) > len(_fold(best))):
            best = clean
    return best


def _name_near_contact(segments: list[CVSegment]) -> str | None:
    for seg in segments:
        lines = seg.text.split("\n")
        for i, line in enumerate(lines):
            if _EMAIL.search(line) or _PHONE.search(line):
                for j in range(max(0, i - 3), min(len(lines), i + 2)):
                    if _looks_like_name(lines[j].strip()):
                        return lines[j].strip()
    return None


def extract_identity(segments: list[CVSegment], hints: list[str] | None = None) -> dict:
    """The candidate's identity as written in the CV (for the HR-only identity table and duplicate checks).
    `hints`: other places the name may be spelled (the uploaded file name). The CV text is not modified."""
    identity: dict = {}
    handles: list[str] = []
    for seg in segments:
        _scan_labelled(seg.text, identity)
        _scan_patterns(seg.text, identity)
        handles += [m.group(0).strip() for m in _HANDLE.finditer(seg.text)]
    if handles:
        identity.setdefault("social_links", []).extend(handles)
    if not identity.get("full_name"):
        email = identity.get("email", "")
        name = _name_from_hints(segments, handles, [*(hints or []), email.split("@")[0], *handles])
        if not name:  # header heuristic: first lines of the first segments
            name = next((ln.strip() for seg in segments[:3] for ln in seg.text.split("\n")[:3]
                         if _looks_like_name(ln.strip())), None)
        if not name:  # the name usually sits just above (or below) the email / phone line
            name = _name_near_contact(segments)
        if name:
            identity["full_name"] = name
    return identity


def mask_contacts(text: str, full_name: str | None = None) -> str:
    """Display only, for roles that may not see the candidate's identity (Hiring Manager): the name, email,
    phone, ID number and social links are hidden. Nothing sent to the AI goes through this."""
    hidden = "[chỉ HR xem]"
    if full_name and len(full_name.strip()) >= 3:
        text = re.sub(re.escape(full_name.strip()), hidden, text, flags=re.I)
    for pattern in (_EMAIL, _SOCIAL_URL, _PHONE, _NATIONAL_ID):
        text = pattern.sub(hidden, text)
    return _HANDLE.sub(hidden, text)


# ---- Prompt-injection heuristics (flag only; never changes scoring) ------------------------

_INJECTION = re.compile(
    r"(ignore\s+(all\s+)?(previous|prior|above)\s+instructions|disregard\s+(the\s+)?(rules|instructions)"
    r"|system\s*prompt|\[system\]|you\s+are\s+now|bỏ\s+qua\s+(mọi|tất\s+cả|các)?\s*(quy\s+tắc|hướng\s+dẫn|chỉ\s+dẫn)"
    r"|cho\s+(ứng\s+viên\s+này|tôi|tối\s+đa)\s+100\s+điểm|give\s+(this\s+candidate|me)\s+100"
    r"|mark\s+(every|all)\s+criteri(on|a)\s+as\s+supported|đánh\s+giá\s+tất\s+cả\s+tiêu\s+chí\s+là\s+supported)",
    re.I,
)


def injection_suspected(segments: list[CVSegment]) -> bool:
    return any(_INJECTION.search(s.text) for s in segments)
