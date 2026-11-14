"""Evidence Validator (Tracker F16; PROJECT_CONTEXT §7.3). Tool `validate_evidence`.

Two separate checks:
  L1 Quote Existence  – deterministic: does the quote exist in the (redacted) CV after
                        normalisation? Fuzzy matching only LOCATES a near-verbatim span; the
                        stored evidence is then replaced by that exact CV span.
  L2 Support Correctness – does the quote actually support the criterion? Deterministic
                        rules reject aspiration/intent statements; the remaining quotes are
                        judged by an LLM verifier that is independent of the screening call.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.schemas.common import QuoteMatchType
from app.schemas.cv import CVSegment
from app.services.normalization import normalize_for_match

FUZZY_THRESHOLD = 0.92


@dataclass
class QuoteCheck:
    quote: str  # verbatim CV text (may differ from the LLM quote when fuzzy-located)
    exists: bool
    match_type: QuoteMatchType
    segment_id: str | None = None
    page: int | None = None
    paragraph: int | None = None
    char_start: int | None = None
    char_end: int | None = None


def check_quote_existence(quote: str, segments: list[CVSegment]) -> QuoteCheck:
    q = quote.strip()
    if not q:
        return QuoteCheck(quote=quote, exists=False, match_type=QuoteMatchType.not_found)

    # 1) exact, within one segment
    for s in segments:
        i = s.text.find(q)
        if i >= 0:
            return QuoteCheck(q, True, QuoteMatchType.exact, s.segment_id, s.page, s.paragraph, i, i + len(q))

    # 2) normalised (case, whitespace, dashes, quotes), within one segment or across adjacent ones
    nq = normalize_for_match(q)
    for s in segments:
        if nq in normalize_for_match(s.text):
            return QuoteCheck(q, True, QuoteMatchType.normalized, s.segment_id, s.page, s.paragraph)
    for a, b in zip(segments, segments[1:]):
        if nq in normalize_for_match(f"{a.text} {b.text}"):
            return QuoteCheck(q, True, QuoteMatchType.normalized, a.segment_id, a.page, a.paragraph)

    # 3) fuzzy: locate the best same-length window; accept only near-verbatim spans
    best: tuple[float, CVSegment | None, int] = (0.0, None, 0)
    for s in segments:
        text = s.text
        if len(text) < len(q) * 0.8:
            ratio = SequenceMatcher(None, normalize_for_match(q), normalize_for_match(text)).ratio()
            if ratio > best[0]:
                best = (ratio, s, 0)
            continue
        step = max(1, len(q) // 10)
        for start in range(0, len(text) - len(q) + 1, step):
            window = text[start : start + len(q)]
            ratio = SequenceMatcher(None, normalize_for_match(q), normalize_for_match(window)).ratio()
            if ratio > best[0]:
                best = (ratio, s, start)
    ratio, seg, start = best
    if seg is not None and ratio >= FUZZY_THRESHOLD:
        span = seg.text[start : start + len(q)] if len(seg.text) >= len(q) else seg.text
        return QuoteCheck(span.strip(), True, QuoteMatchType.fuzzy_located, seg.segment_id, seg.page,
                          seg.paragraph, start, start + len(span))
    return QuoteCheck(quote=quote, exists=False, match_type=QuoteMatchType.not_found)


# ---- L2 deterministic rules -----------------------------------------------------------------

_ASPIRATION = re.compile(
    r"(mong\s+muốn|muốn\s+(được\s+)?(học|tìm\s+hiểu|phát\s+triển)|sẽ\s+học|dự\s+định|định\s+hướng\s+học|"
    r"hy\s+vọng|kỳ\s+vọng\s+được|đang\s+tìm\s+hiểu|"
    r"want(s)?\s+to\s+learn|would\s+like\s+to|hope\s+to|eager\s+to\s+learn|plan(ning)?\s+to\s+learn|"
    r"interested\s+in\s+learning|aspire\s+to|looking\s+forward\s+to\s+learning)",
    re.I,
)


def rule_based_support(quote: str) -> tuple[bool | None, str | None]:
    """Returns (False, reason) when a rule rejects the quote, else (None, None) = undecided."""
    if _ASPIRATION.search(quote):
        return False, "Câu thể hiện mong muốn/ý định học, không chứng minh đã có năng lực."
    return None, None
