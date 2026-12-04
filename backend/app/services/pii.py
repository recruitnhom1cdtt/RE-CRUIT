"""Deterministic PII separation (Tracker F13; PROJECT_CONTEXT §7.6; decision CXN-6).

Runs BEFORE any LLM call, so Gemini never sees raw CV identity data. Works per segment and
replaces values in place with tokens, keeping segment ids / pages intact for evidence tracing.

Strategy:
1. Labelled fields ("Họ tên:", "Email:", "Date of birth:", ... ) — each line is split on "|"
   and every labelled part has its value replaced with a token.
2. Pattern sweep over all text: emails, phone numbers, national-ID-like digit runs,
   social-network URLs, "22 tuổi"/"22 years old".
3. The captured full name is then replaced everywhere it appears.
If no name could be found from a label, a conservative header heuristic is tried and the CV
gets the `pii_redaction_uncertain` + `needs_review` warnings.
"""

import re
from dataclasses import dataclass, field

from app.schemas.common import ParseWarning
from app.schemas.cv import CVSegment

# label regex -> (identity field, token)
_LABELS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"^(họ\s*(và)?\s*tên|tên|full\s*name|name)$", re.I), "full_name", "[NAME]"),
    (re.compile(r"^(e-?mail|thư điện tử)$", re.I), "email", "[EMAIL]"),
    (re.compile(r"^(điện thoại|số điện thoại|sđt|đt|di động|phone|mobile|tel|telephone)$", re.I), "phone", "[PHONE]"),
    (re.compile(r"^(ngày sinh|năm sinh|sinh ngày|date of birth|dob|birthday|birth date)$", re.I), "date_of_birth", "[DOB]"),
    (re.compile(r"^(tuổi|age)$", re.I), "date_of_birth", "[AGE]"),
    (re.compile(r"^(giới tính|gender|sex)$", re.I), "gender", "[GENDER]"),
    (re.compile(r"^(quê quán|nguyên quán|quê|hometown|place of birth|nơi sinh)$", re.I), "hometown", "[HOMETOWN]"),
    (re.compile(r"^(địa chỉ|chỗ ở|nơi ở|address)$", re.I), "address", "[ADDRESS]"),
    (re.compile(r"^(tình trạng hôn nhân|hôn nhân|marital status|marital)$", re.I), "marital_status", "[MARITAL_STATUS]"),
    (re.compile(r"^(cccd|cmnd|căn cước|số cccd|số cmnd|id number|id no\.?|national id|passport)$", re.I), "national_id", "[NATIONAL_ID]"),
    (re.compile(r"^(ảnh|ảnh chân dung|photo|picture)$", re.I), "photo", "[PHOTO]"),
    (re.compile(r"^(facebook|fb|zalo|instagram|tiktok|linkedin|twitter|x)$", re.I), "social", "[SOCIAL]"),
    (re.compile(r"^(tôn giáo|religion|dân tộc|ethnicity)$", re.I), "other_sensitive", "[SENSITIVE]"),
    (re.compile(r"^(chiều cao|cân nặng|ngoại hình|height|weight|appearance)$", re.I), "other_sensitive", "[SENSITIVE]"),
]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(\+84|0084|0)[\s.\-]?\d{2,3}([\s.\-]?\d{3}){2}(?!\d)")
_NATIONAL_ID = re.compile(r"(?<!\d)\d{12}(?!\d)|(?<!\d)\d{9}(?!\d)")
_SOCIAL_URL = re.compile(
    r"(https?://)?(www\.)?(facebook|fb|instagram|tiktok|zalo|twitter|x|linkedin)\.(com|me|vn)/\S+", re.I
)
_AGE = re.compile(r"\(?\b\d{2}\s*(tuổi|years?\s*old)\)?", re.I)
_LABEL_SPLIT = re.compile(r"^\s*([^:：]{1,40}?)\s*[:：]\s*(.+?)\s*$")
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
_CONTACT_TOKENS = ("[EMAIL]", "[PHONE]")


@dataclass
class RedactionResult:
    segments: list[CVSegment]
    identity: dict = field(default_factory=dict)
    warnings: list[ParseWarning] = field(default_factory=list)
    replaced: int = 0


def _looks_like_name(text: str) -> bool:
    words = text.split()
    if not 2 <= len(words) <= 5 or len(text) > 40:
        return False
    if any(w.lower() in _HEADER_STOPWORDS for w in words):
        return False
    return all(_NAME_TOKEN.match(w) for w in words)


def _redact_labelled(text: str, identity: dict) -> tuple[str, int]:
    out_lines, count = [], 0
    for line in text.split("\n"):
        parts = line.split("|")
        new_parts = []
        for part in parts:
            m = _LABEL_SPLIT.match(part)
            if m:
                label, value = m.group(1).strip(), m.group(2).strip()
                for pattern, key, token in _LABELS:
                    if pattern.match(label):
                        if key == "photo":
                            identity["photo_present"] = True
                        elif key == "social":
                            identity.setdefault("social_links", []).append(value)
                        elif key != "other_sensitive":
                            identity.setdefault(key, value)
                        lead = part[: len(part) - len(part.lstrip())]
                        part = f"{lead}{label}: {token} "
                        count += 1
                        break
            new_parts.append(part)
        out_lines.append("|".join(new_parts).rstrip())
    return "\n".join(out_lines), count


def _sweep_patterns(text: str, identity: dict) -> tuple[str, int]:
    count = 0

    def sub(pattern: re.Pattern, token: str, key: str | None, text: str) -> str:
        nonlocal count

        def _repl(m: re.Match) -> str:
            nonlocal count
            if key == "social_links":
                identity.setdefault("social_links", []).append(m.group(0))
            elif key:
                identity.setdefault(key, m.group(0))
            count += 1
            return token

        return pattern.sub(_repl, text)

    text = sub(_EMAIL, "[EMAIL]", "email", text)
    text = sub(_SOCIAL_URL, "[SOCIAL]", "social_links", text)
    text = sub(_PHONE, "[PHONE]", "phone", text)
    text = sub(_NATIONAL_ID, "[NATIONAL_ID]", "national_id", text)
    text = sub(_AGE, "[AGE]", None, text)
    return text, count


# "@Ho Bao Ngoc Anh" / "@hobaongocanh" at the end of a contact line: a social handle printed without its URL.
# Emails are already tokenised when this runs, so any remaining "@" starts a handle.
_HANDLE = re.compile(r"(?<![\w.])@[A-Za-zÀ-ỹ][\wÀ-ỹ.\- ]{1,40}?(?=[ \t]*$)", re.M)
_LEADING_JUNK = re.compile(r"^[^A-Za-zÀ-ỹ]+")
# Tail of a profile URL that the PDF wrapped onto its own line ("facebook.com" + "/nguyenvana123/").
_URL_TAIL = re.compile(r"^[ \t]*/[\w.\-]{3,}/?\??[ \t]*$", re.M)


def _strip_accents(text: str) -> str:
    import unicodedata

    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _fold(text: str) -> str:
    """'Hồ Bảo Ngọc Anh' / 'hobaongocanh22' -> 'hobaongocanh' (letters only, no accents, lower case)."""
    return re.sub(r"[^a-z]", "", _strip_accents(text).lower())


def _accent_class(ch: str) -> str:
    """'a' -> '[aàáạảãâầấậẩẫăằắặẳẵ...]': one letter matching every accented spelling of it."""
    base = _strip_accents(ch).lower()
    if len(base) != 1 or not base.isalpha():
        return re.escape(ch)
    return "[" + "".join(sorted(_ACCENT_VARIANTS.get(base, {base}))) + "]"


_ACCENT_VARIANTS: dict[str, set[str]] = {}
for _cp in [*range(0x41, 0x5B), *range(0x61, 0x7B), *range(0xC0, 0x250), *range(0x1E00, 0x1F00)]:
    _c = chr(_cp)
    _b = _strip_accents(_c).lower()
    if len(_b) == 1 and _b.isascii() and _b.isalpha():
        _ACCENT_VARIANTS.setdefault(_b, set()).update({_c.lower(), _c.upper()})


def _name_candidates(segments: list[CVSegment], handles: list[str]) -> list[str]:
    seen, out = set(), []
    lines = [_LEADING_JUNK.sub("", ln).strip() for seg in segments for ln in seg.text.split("\n")]
    for cand in lines + [h.lstrip("@").strip() for h in handles]:
        if cand and cand not in seen and _looks_like_name(cand):
            seen.add(cand)
            out.append(cand)
    return out


_QUOTED = re.compile(r"[\"“”'‘’(\[][^\"“”'‘’)\]]*[\"“”'‘’)\]]")
_PLAIN_WORD = re.compile(r"^[A-Za-zÀ-ỹ]+$")


def _name_from_hints(segments: list[CVSegment], handles: list[str], hints: list[str]) -> tuple[str, str] | None:
    """A line whose letters also appear in the file name, the email address or a social handle
    ('Nguyen Van An' <-> nguyenvanan303@…, CV_NguyenVanAn.pdf). Because the match itself is strong
    evidence, the shape test is looser than the header heuristic: any letter case ('Đỗ minh khoa') and
    a nickname in quotes ('Linh Tran “Lily” Vo') are accepted. Returns (name, line as printed)."""
    folded = [_fold(h) for h in hints if h]
    best: tuple[str, str] | None = None
    raw_lines = [_LEADING_JUNK.sub("", ln).strip() for seg in segments for ln in seg.text.split("\n")]
    for raw in raw_lines + [h.lstrip("@").strip() for h in handles]:
        clean = " ".join(_QUOTED.sub(" ", raw).split())
        words = clean.split()
        if not 2 <= len(words) <= 5 or len(clean) > 40 or not all(_PLAIN_WORD.match(w) for w in words):
            continue
        if any(w.lower() in _HEADER_STOPWORDS for w in words):
            continue
        f = _fold(clean)
        if len(f) >= 6 and any(f in h for h in folded) and (best is None or len(f) > len(_fold(best[0]))):
            best = (clean, raw)
    return best


def _name_near_contact(segments: list[CVSegment]) -> str | None:
    for seg in segments:
        lines = seg.text.split("\n")
        for i, line in enumerate(lines):
            if any(t in line for t in _CONTACT_TOKENS):
                for j in range(max(0, i - 3), min(len(lines), i + 2)):
                    if _looks_like_name(lines[j].strip()):
                        return lines[j].strip()
    return None


def redact_segments(segments: list[CVSegment], hints: list[str] | None = None) -> RedactionResult:
    """`hints`: other places the candidate's name may be spelled (the uploaded file name). Used only to
    recognise the name in the CV text; the hints themselves are never sent to the LLM."""
    identity: dict = {}
    warnings: list[ParseWarning] = []
    total = 0
    out: list[CVSegment] = []
    handles: list[str] = []
    for seg in segments:
        text, n1 = _redact_labelled(seg.text, identity)
        text, n2 = _sweep_patterns(text, identity)

        def _handle(m: re.Match) -> str:
            handles.append(m.group(0).strip())
            return "[SOCIAL]"

        text, n3 = _HANDLE.subn(_handle, text)
        text, n4 = _URL_TAIL.subn("[SOCIAL]", text)
        total += n1 + n2 + n3 + n4
        out.append(seg.model_copy(update={"text": text}))
    if handles:
        identity.setdefault("social_links", []).extend(handles)

    name = identity.get("full_name")
    candidates = _name_candidates(out, handles)
    printed: set[str] = set()
    if not name:
        # 1) A name line that matches the file name / email / handle is the strongest signal.
        email = identity.get("email", "")
        hit = _name_from_hints(out, handles, [*(hints or []), email.split("@")[0], *handles])
        if hit:
            name = hit[0]
            printed.add(hit[1])
        # 2) Header heuristic: first lines of the first segments.
        if not name:
            for seg in out[:3]:
                for line in seg.text.split("\n")[:3]:
                    if _looks_like_name(line.strip()):
                        name = line.strip()
                        break
                if name:
                    break
        # 3) Contact-block heuristic: the name usually sits just above (or below) the email/phone
        #    line, wherever that block is (e.g. a sidebar that the parser emits at the end).
        if not name:
            name = _name_near_contact(out)
        if name:
            identity["full_name"] = name
        warnings += [ParseWarning.pii_redaction_uncertain, ParseWarning.needs_review]

    if name:
        # Also remove the unaccented spelling ("Ho Bao Ngoc Anh") and shorter forms made only of the
        # name's own words ("Anh Ho" in a header): over-redacting a word is safer than leaking a name.
        words = {_fold(w) for w in name.split()}
        forms = {name, _strip_accents(name), *printed}
        forms |= {c for c in candidates if c != name and {_fold(w) for w in c.split()} <= words}
        forms |= {_strip_accents(f) for f in list(forms)}
        # Accent-insensitive: "Ho Bao Ngoc Anh" found -> "Hồ Bảo Ngọc Anh" elsewhere is removed too.
        name_re = re.compile("|".join("".join(_accent_class(c) for c in f)
                                      for f in sorted(forms, key=len, reverse=True)), re.I)
        final = []
        for seg in out:
            new, n = name_re.subn("[NAME]", seg.text)
            total += n
            final.append(seg.model_copy(update={"text": new}))
        out = final

    return RedactionResult(segments=out, identity=identity, warnings=warnings, replaced=total)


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
