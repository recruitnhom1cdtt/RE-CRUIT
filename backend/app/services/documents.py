"""Document intake and text extraction for JD and CV (Tracker F10, F11; tool `parse_document`).

PDF -> PyMuPDF text blocks (page + block index); DOCX -> python-docx paragraphs and table cells.
Classifies the result into parsed / needs_ocr / parse_failed / unreadable_file. Never raises
for bad input: errors are returned as a controlled status.
"""

import io
import zipfile
from pathlib import Path

import pymupdf
from docx import Document

from app.core.config import get_settings
from app.schemas.common import ParseStatus, ParseWarning
from app.schemas.cv import CVSegment, ParseResult
from app.services.normalization import normalize_text

SUPPORTED_TYPES = {"pdf", "docx"}
MIN_TEXT_CHARS = 30  # below this a document is treated as having no usable text layer


def detect_file_type(filename: str, data: bytes) -> str | None:
    """Return 'pdf' | 'docx' only if extension AND magic bytes agree."""
    ext = Path(filename).suffix.lower().lstrip(".")
    # PDF readers accept the header anywhere in the first 1024 bytes (some exporters add a leading newline).
    if ext == "pdf" and b"%PDF-" in data[:1024]:
        return "pdf"
    if ext == "docx" and data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


def validate_upload(filename: str, data: bytes) -> tuple[str | None, ParseResult | None]:
    """Cheap checks before parsing. Returns (file_type, None) or (None, failed ParseResult)."""
    settings = get_settings()
    if not data:
        return None, ParseResult(status=ParseStatus.unreadable_file, error_message="empty_file")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        return None, ParseResult(status=ParseStatus.unreadable_file, error_message="file_too_large")
    file_type = detect_file_type(filename, data)
    if file_type is None:
        return None, ParseResult(status=ParseStatus.unreadable_file, error_message="unsupported_or_mismatched_type")
    return file_type, None


def _multi_column_suspected(page: "pymupdf.Page", blocks: list) -> bool:
    """Heuristic: several text blocks start in clearly separate horizontal bands that overlap
    vertically -> likely 2+ columns. Only produces a warning, never blocks."""
    width = page.rect.width
    left = [b for b in blocks if b[0] < width * 0.4 and b[2] < width * 0.6]
    right = [b for b in blocks if b[0] > width * 0.45]
    if len(left) < 2 or len(right) < 2:
        return False
    overlaps = sum(1 for lb in left for rb in right if lb[1] < rb[3] and rb[1] < lb[3])
    return overlaps >= 2


def _parse_pdf(data: bytes, max_pages: int) -> ParseResult:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        return ParseResult(status=ParseStatus.parse_failed, error_message="pdf_open_failed")
    if doc.needs_pass:
        return ParseResult(status=ParseStatus.unreadable_file, error_message="encrypted_pdf")
    if doc.page_count == 0:  # opened leniently but structurally broken
        return ParseResult(status=ParseStatus.parse_failed, error_message="no_pages")
    if doc.page_count > max_pages:
        return ParseResult(status=ParseStatus.unreadable_file, page_count=doc.page_count, error_message="too_many_pages")

    segments: list[CVSegment] = []
    warnings: set[ParseWarning] = set()
    has_images = False
    for pno, page in enumerate(doc, start=1):
        blocks = [b for b in page.get_text("blocks") if b[6] == 0]  # type 0 = text
        has_images = has_images or bool(page.get_images())
        if _multi_column_suspected(page, blocks):
            warnings.update({ParseWarning.multi_column_suspected, ParseWarning.needs_review})
        for bidx, b in enumerate(blocks):
            text = normalize_text(b[4])
            if text:
                segments.append(CVSegment(segment_id=f"p{pno}-b{bidx}", page=pno, paragraph=bidx, text=text))

    total = sum(len(s.text) for s in segments)
    if total < MIN_TEXT_CHARS:
        status = ParseStatus.needs_ocr if has_images or doc.page_count > 0 else ParseStatus.parse_failed
        return ParseResult(status=status, page_count=doc.page_count, error_message="no_text_layer")
    return ParseResult(status=ParseStatus.parsed, page_count=doc.page_count, segments=segments, warnings=sorted(warnings))


def _parse_docx(data: bytes) -> ParseResult:
    try:
        doc = Document(io.BytesIO(data))
    except Exception:
        return ParseResult(status=ParseStatus.parse_failed, error_message="docx_open_failed")
    segments: list[CVSegment] = []
    idx = 0
    for para in doc.paragraphs:
        text = normalize_text(para.text)
        if text:
            segments.append(CVSegment(segment_id=f"para{idx}", page=None, paragraph=idx, text=text))
        idx += 1
    for t_i, table in enumerate(doc.tables):
        for r_i, row in enumerate(table.rows):
            cells = []
            for cell in row.cells:
                ct = normalize_text(cell.text)
                if ct and ct not in cells:  # merged cells repeat text
                    cells.append(ct)
            if cells:
                segments.append(CVSegment(segment_id=f"t{t_i}-r{r_i}", page=None, paragraph=None, text=" | ".join(cells)))
    if sum(len(s.text) for s in segments) < MIN_TEXT_CHARS:
        return ParseResult(status=ParseStatus.parse_failed, error_message="no_text")
    return ParseResult(status=ParseStatus.parsed, segments=segments)


def parse_document(filename: str, data: bytes, max_pages: int | None = None) -> ParseResult:
    file_type, failed = validate_upload(filename, data)
    if failed:
        return failed
    max_pages = max_pages or get_settings().max_cv_pages
    try:
        return _parse_pdf(data, max_pages) if file_type == "pdf" else _parse_docx(data)
    except Exception:  # defensive: one bad file must never crash the caller
        return ParseResult(status=ParseStatus.parse_failed, error_message="unexpected_parse_error")


def segments_to_text(segments: list[CVSegment]) -> str:
    return "\n".join(s.text for s in segments)
