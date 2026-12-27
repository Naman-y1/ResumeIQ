"""PDF/DOCX text extraction, empty/scanned document handling, OCR hook, and non-fabrication tests."""

from __future__ import annotations

from pathlib import Path

from app.services import parser
from app.services.ocr import OCRResult
from tests.conftest import (
    SAMPLE_SYNTHETIC_RESUME_TEXT,
    make_docx_bytes,
    make_empty_pdf_bytes,
    make_pdf_bytes,
    make_scanned_pdf_bytes,
)


def test_pdf_parsing_extracts_structure_and_contact(tmp_path: Path):
    pdf_path = tmp_path / "synthetic.pdf"
    pdf_path.write_bytes(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT))

    result = parser.parse_resume_file(pdf_path, "pdf")
    assert result.parse_status == "parsed"
    assert result.parse_warning is None
    assert result.page_count == 1
    assert result.word_count > 60

    contact = result.metadata["contact"]
    assert contact["name"] == "Alex Morgan"
    assert contact["email"] == "alex.morgan@example.test"
    assert contact["phone"] is not None
    assert "linkedin.com/in/alexmorgan" in (contact["linkedin"] or "").lower()
    assert "github.com/alexmorgan" in (contact["github"] or "").lower()

    sections = result.metadata["sections"]
    assert sections["experience"] is True
    assert sections["skills"] is True
    assert sections["education"] is True
    assert sections["projects"] is True
    assert sections["certifications"] is False  # Never invented

    metrics = result.metadata["metrics"]
    assert metrics["quantified_bullet_count"] >= 2


def test_docx_parsing_reads_paragraphs_tables_and_headers(tmp_path: Path):
    docx_path = tmp_path / "synthetic.docx"
    docx_bytes = make_docx_bytes(
        paragraphs=[
            "Work Experience",
            "- Engineered FastAPI services reducing p95 latency by 45%.",
            "Education",
            "B.S. Data Science, Sample State University",
        ],
        table_rows=[["Technical Skills", "Python, PostgreSQL, Docker, Kubernetes"]],
        header_text="Casey Lin | casey.lin@example.test",
    )
    docx_path.write_bytes(docx_bytes)

    result = parser.parse_resume_file(docx_path, "docx")
    assert result.parse_status == "parsed"
    assert "FastAPI" in result.raw_text
    assert "Kubernetes" in result.raw_text
    assert result.metadata["contact"]["email"] == "casey.lin@example.test"
    assert result.metadata["contact"]["phone"] is None  # Missing fields stay None
    assert result.metadata["sections"]["experience"] is True
    assert result.metadata["sections"]["education"] is True


def test_empty_pdf_and_empty_docx_handled_gracefully(tmp_path: Path):
    empty_pdf = tmp_path / "blank.pdf"
    empty_pdf.write_bytes(make_empty_pdf_bytes())
    pdf_res = parser.parse_resume_file(empty_pdf, "pdf")
    assert pdf_res.parse_status == "empty"
    assert pdf_res.parse_warning is not None
    assert pdf_res.word_count == 0

    empty_docx = tmp_path / "blank.docx"
    empty_docx.write_bytes(make_docx_bytes([]))
    docx_res = parser.parse_resume_file(empty_docx, "docx")
    assert docx_res.parse_status == "empty"
    assert docx_res.parse_warning is not None


def test_scanned_pdf_detected_and_ocr_extension_point_works(tmp_path: Path, monkeypatch):
    scanned_path = tmp_path / "scanned.pdf"
    scanned_path.write_bytes(make_scanned_pdf_bytes())

    # Default NullOCRProvider flags scanned PDF gracefully
    res_no_ocr = parser.parse_resume_file(scanned_path, "pdf", ocr_provider_name="none")
    assert res_no_ocr.parse_status == "scanned_pdf"
    assert "scanned" in (res_no_ocr.parse_warning or "").lower()

    # Pluggable OCR extension hook can supply recovered text
    class FakeOCRProvider:
        name = "mock_ocr"

        def is_available(self) -> bool:
            return True

        def extract_text_from_pdf(self, pdf_path: Path) -> OCRResult:
            return OCRResult(
                text="Jamie Park\njamie@example.test\nSkills\nPython, Flask, MySQL, Docker",
                provider_name=self.name,
                used=True,
            )

    monkeypatch.setattr(parser, "get_ocr_provider", lambda _name=None: FakeOCRProvider())
    res_with_ocr = parser.parse_resume_file(scanned_path, "pdf", ocr_provider_name="mock_ocr")
    assert res_with_ocr.parse_status == "ocr_used"
    assert "Python" in res_with_ocr.raw_text
    assert res_with_ocr.metadata["contact"]["email"] == "jamie@example.test"
