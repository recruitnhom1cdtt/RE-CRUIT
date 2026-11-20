"""F10/F11/F12 basics: intake validation, PDF/DOCX extraction, normalisation."""

import io

import pymupdf
import pytest
from docx import Document

from app.schemas.common import ParseStatus
from app.services.documents import parse_document, segments_to_text
from app.services.normalization import normalize_for_match, normalize_text
from tests.conftest import DATA


def test_real_jd_docx_parses():
    r = parse_document("JD_001.docx", (DATA / "jd_samples" / "JD_001.docx").read_bytes())
    assert r.status is ParseStatus.parsed
    text = segments_to_text(r.segments)
    assert "Business Analyst" in text and "ERD" in text


@pytest.mark.parametrize("jd", ["JD_001", "JD_002", "JD_003"])
def test_all_sample_cvs_parse_with_page_refs(jd):
    for pdf in sorted((DATA / "cv_samples" / jd).glob("*.pdf")):
        r = parse_document(pdf.name, pdf.read_bytes())
        assert r.status is ParseStatus.parsed, pdf
        assert all(s.page and s.page >= 1 for s in r.segments)
        assert not r.warnings, f"{pdf} unexpectedly flagged: {r.warnings}"


def test_empty_and_mismatched_files():
    assert parse_document("cv.pdf", b"").status is ParseStatus.unreadable_file
    assert parse_document("cv.pdf", b"PK\x03\x04 not a pdf").status is ParseStatus.unreadable_file
    assert parse_document("cv.txt", b"%PDF-1.7 ...").status is ParseStatus.unreadable_file


def test_corrupt_pdf_is_controlled():
    r = parse_document("cv.pdf", b"%PDF-1.7\n garbage garbage")
    assert r.status in (ParseStatus.parse_failed, ParseStatus.unreadable_file)


def test_pdf_without_text_layer_needs_ocr():
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), fill=(0, 0, 0))  # vector only, no text
    r = parse_document("scan.pdf", doc.tobytes())
    assert r.status in (ParseStatus.needs_ocr, ParseStatus.parse_failed)
    assert r.segments == []


def test_docx_paragraphs_and_tables():
    d = Document()
    d.add_paragraph("Kỹ năng: SQL cơ bản, Draw.io, Figma và Excel nâng cao")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "Đồ án"
    t.cell(0, 1).text = "Hệ thống quản lý nhân sự"
    buf = io.BytesIO()
    d.save(buf)
    r = parse_document("cv.docx", buf.getvalue())
    assert r.status is ParseStatus.parsed
    assert any("Đồ án | Hệ thống" in s.text for s in r.segments)


def test_normalization_nfc_whitespace_hyphen_bullets():
    decomposed = "Việt"  # "Việt" in NFD
    assert normalize_text(decomposed) == "Việt"
    assert normalize_text("a  \t b\r\n\n\n\nc") == "a b\n\nc"
    assert normalize_text("Use-\nCase") == "Use-Case"
    assert normalize_text("ꞏ Draw.io") == "• Draw.io"
    assert normalize_for_match("SQL  (JOIN – GROUP BY)") == normalize_for_match("sql (join - group by)")


def test_pdf_with_leading_bytes_before_header_is_accepted():
    """Real-world exporters sometimes write a newline before %PDF- (PDF spec: header within 1024 bytes)."""
    from app.services.documents import parse_document
    pdf = (DATA / "cv_samples" / "JD_001" / "CV_001.pdf").read_bytes()
    res = parse_document("cv.pdf", b"\n" + pdf)
    assert res.status.value == "parsed" and res.segments
