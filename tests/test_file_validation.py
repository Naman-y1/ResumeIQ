"""Strict file validation, magic-byte verification, size limit, and path traversal tests."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from werkzeug.datastructures import FileStorage

from app.utils.file_validation import (
    FileValidationError,
    resolve_safe_upload_path,
    sanitize_display_filename,
    validate_and_store_resume,
)
from tests.conftest import make_docx_bytes, make_pdf_bytes


def test_rejects_disallowed_extension(tmp_path: Path):
    fs = FileStorage(stream=io.BytesIO(b"hello world"), filename="resume.txt", content_type="text/plain")
    with pytest.raises(FileValidationError, match="Unsupported file format"):
        validate_and_store_resume(fs, tmp_path)


def test_rejects_spoofed_pdf_content(tmp_path: Path):
    fake_pdf = FileStorage(
        stream=io.BytesIO(b"<html><body>Not actually a PDF</body></html>"),
        filename="malicious.pdf",
        content_type="application/pdf",
    )
    with pytest.raises(FileValidationError, match="valid PDF signature"):
        validate_and_store_resume(fake_pdf, tmp_path)


def test_rejects_spoofed_docx_zip_without_word_xml(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "Not a real Word document")
    buf.seek(0)
    fake_docx = FileStorage(
        stream=buf,
        filename="fake.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    with pytest.raises(FileValidationError, match="not a valid Microsoft Word"):
        validate_and_store_resume(fake_docx, tmp_path)


def test_rejects_empty_and_oversized_files(tmp_path: Path):
    empty_fs = FileStorage(stream=io.BytesIO(b""), filename="empty.pdf", content_type="application/pdf")
    with pytest.raises(FileValidationError, match="empty"):
        validate_and_store_resume(empty_fs, tmp_path)

    valid_pdf = make_pdf_bytes("Synthetic resume content")
    oversized_fs = FileStorage(stream=io.BytesIO(valid_pdf), filename="big.pdf", content_type="application/pdf")
    with pytest.raises(FileValidationError, match="exceeds the maximum"):
        validate_and_store_resume(oversized_fs, tmp_path, max_bytes=100)


def test_randomized_filename_and_path_traversal_prevention(tmp_path: Path):
    pdf_bytes = make_pdf_bytes("Synthetic Candidate\nPython Flask MySQL")
    fs = FileStorage(
        stream=io.BytesIO(pdf_bytes),
        filename="../../evil/../../my_resume.pdf",
        content_type="application/pdf",
    )
    stored = validate_and_store_resume(fs, tmp_path)

    assert stored.original_filename == "my_resume.pdf"
    assert re.match(r"^[a-f0-9]{32}\.pdf$", stored.stored_filename)
    assert stored.storage_path.parent == tmp_path.resolve()
    assert stored.storage_path.exists()

    # Path traversal checks on resolver
    with pytest.raises(FileValidationError):
        resolve_safe_upload_path(tmp_path, "../secret.pdf")
    with pytest.raises(FileValidationError):
        resolve_safe_upload_path(tmp_path, "..\\secret.pdf")
    with pytest.raises(FileValidationError):
        resolve_safe_upload_path(tmp_path, "arbitrary_name.pdf")


def test_valid_docx_passes_validation(tmp_path: Path):
    docx_bytes = make_docx_bytes(["Sam Taylor", "Skills: Python, Flask, MySQL"])
    fs = FileStorage(
        stream=io.BytesIO(docx_bytes),
        filename="sam_resume.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    stored = validate_and_store_resume(fs, tmp_path)
    assert stored.file_extension == "docx"
    assert stored.storage_path.exists()
    assert sanitize_display_filename("C:\\Users\\test\\resume.docx") == "resume.docx"
