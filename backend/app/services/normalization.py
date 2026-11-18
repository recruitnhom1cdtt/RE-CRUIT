"""Text normalisation (Tracker F12; PROJECT_CONTEXT §6 Agent 2).

Used both when storing document text and when checking quote existence, so the SAME function
must be applied to both sides of any comparison.
"""

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
# Common bullet glyphs (incl. ones produced by broken PDF ToUnicode maps) -> "•"
_BULLETS = re.compile(r"[·•‣⁃▪●◦ꞏ]")
_DASHES = re.compile(r"[‐‑‒–—−]")


def normalize_text(text: str) -> str:
    """NFC, unify whitespace/line breaks, join words hyphenated across line breaks."""
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace(" ", " ")
    # Soft hyphen: invisible unless at a line break; drop it.
    text = re.sub(r"­\n?", "", text)
    # A hyphen at a line break joins the two parts ("Use-\nCase" -> "Use-Case"). We keep the
    # hyphen instead of deleting it: Vietnamese syllables are separate words, so removing it
    # could merge two words.
    text = re.sub(r"(\w)-\n(\w)", r"\1-\2", text)
    text = _BULLETS.sub("•", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_for_match(text: str) -> str:
    """Stricter form for quote matching: single-line, unified dashes, casefolded."""
    text = normalize_text(text)
    text = _DASHES.sub("-", text)
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    text = re.sub(r"\s+", " ", text)
    return text.casefold().strip()


def _strip_bullets(text: str) -> str:
    return re.sub(r"(^|\s)[•\-*+]\s+", r"\1", text)


def verify_jd_source(quote: str | None, jd_text: str) -> bool | None:
    """Traceability check for a rubric criterion: is its cited JD requirement really in the JD?
    Same normalisation as CV quote checks (case, whitespace, dashes, quotes); bullet markers and
    trailing punctuation are ignored. None when there is nothing to check."""
    if not quote or not quote.strip() or not jd_text:
        return None
    q = _strip_bullets(normalize_for_match(quote)).strip(" .;:,")
    if not q:
        return None
    return q in _strip_bullets(normalize_for_match(jd_text))
