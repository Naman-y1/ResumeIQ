"""Strict file validation, content verification, and safe private storage."""

from __future__ import annotations

import hashlib
import io
import os
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

import docx
import fitz
from werkzeug.datastructures import FileStorage

ALLOWED_EXTENSIONS = {"pdf", "docx"}
MAX_PDF_PAGES = 25
MAX_ZIP_ENTRIES = 200
MAX_ZIP_UNCOMPRESSED_BYTES = 30 * 1024 * 1024  # 30 MB streamed decompression guard
STORED_FILENAME_PATTERN = re.compile(r"^[a-f0-9]{32}\.(pdf|docx)$")

CANONICAL_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

ALLOWED_DECLARED_MIMES = {
    "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream", ""},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
        "",
    },
}


class FileValidationError(ValueError):
    """Raised when an uploaded resume fails extension, size, or content validation."""


@dataclass(frozen=True)
class ValidatedUpload:
    """Result of validating and storing a resume file safely on disk."""

    original_filename: str
    stored_filename: str
    file_extension: str
    mime_type: str
    file_size_bytes: int
    file_sha256: str
    storage_path: Path


def sanitize_display_filename(filename: str | None) -> str:
    """Create a clean, safe display filename without path separators or control chars."""
    raw = (filename or "").strip()
    # Remove any Unix or Windows directory prefixes
    raw = raw.replace("\\", "/").split("/")[-1]
    raw = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "", raw).strip(" .")
    if not raw:
        return "resume"
    if len(raw) > 200:
        stem, dot, ext = raw.rpartition(".")
        if dot and len(ext) <= 10:
            raw = f"{stem[:185]}.{ext}"
        else:
            raw = raw[:200]
    return raw


def extract_extension(filename: str | None) -> str:
    """Extract normalized lowercase file extension."""
    cleaned = sanitize_display_filename(filename)
    if "." not in cleaned:
        return ""
    return cleaned.rsplit(".", 1)[-1].lower().strip()


def _validate_pdf_bytes(data: bytes) -> None:
    """Verify PDF magic bytes and structural validity via PyMuPDF."""
    if not data.startswith(b"%PDF-"):
        raise FileValidationError(
            "The uploaded file does not have a valid PDF signature. Please upload a genuine PDF file."
        )
    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.is_encrypted:
                raise FileValidationError(
                    "Password-protected PDF files cannot be analyzed. Please upload an unlocked PDF."
                )
            if doc.page_count < 1:
                raise FileValidationError("The PDF file contains no readable pages.")
            if doc.page_count > MAX_PDF_PAGES:
                raise FileValidationError(
                    f"The PDF exceeds the maximum allowed limit of {MAX_PDF_PAGES} pages."
                )
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError(
            "The PDF file appears corrupted or unreadable. Please export a clean PDF and try again."
        ) from exc


def _validate_docx_bytes(data: bytes) -> None:
    """Verify DOCX ZIP magic bytes, archive safety, required XML parts, and python-docx readability."""
    if not (data.startswith(b"PK\x03\x04") or data.startswith(b"PK\x05\x06")):
        raise FileValidationError(
            "The uploaded file does not have a valid DOCX signature. Please upload a genuine .docx document."
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise FileValidationError(
                    f"The DOCX archive contains too many internal entries (limit: {MAX_ZIP_ENTRIES})."
                )
            names = {info.filename for info in infos}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise FileValidationError(
                    "The uploaded file is a ZIP archive, not a valid Microsoft Word (.docx) document."
                )

            total_uncompressed = 0
            for info in infos:
                member = info.filename
                if member.startswith("/") or member.startswith("\\") or ".." in Path(member).parts:
                    raise FileValidationError("The DOCX archive contains unsafe internal paths.")
                if info.file_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise FileValidationError("The DOCX file expands beyond the allowed safety limit.")

                # Stream member bytes to enforce actual decompressed size (never trusting header metadata alone)
                is_xml = member.lower().endswith((".xml", ".rels"))
                xml_prefix = bytearray()
                with zf.open(info, "r") as member_stream:
                    while True:
                        chunk = member_stream.read(65536)
                        if not chunk:
                            break
                        total_uncompressed += len(chunk)
                        if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                            raise FileValidationError("The DOCX file expands beyond the allowed safety limit.")
                        if is_xml:
                            xml_prefix.extend(chunk)
                            lowered_xml = bytes(xml_prefix).lower()
                            if b"<!doctype" in lowered_xml or b"<!entity" in lowered_xml:
                                raise FileValidationError(
                                    "The DOCX XML contains disallowed DTD or entity declarations."
                                )
                            # Keep trailing overlap window for boundary-spanning tag checks
                            if len(xml_prefix) > 64:
                                xml_prefix = xml_prefix[-64:]
    except FileValidationError:
        raise
    except zipfile.BadZipFile as exc:
        raise FileValidationError("The DOCX file is invalid or corrupted.") from exc

    try:
        docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise FileValidationError(
            "Unable to open the DOCX document. Please re-save it in .docx format and try again."
        ) from exc


def resolve_safe_upload_path(upload_folder: str | Path, stored_filename: str) -> Path:
    """Resolve stored_filename inside upload_folder while strictly preventing path traversal."""
    if not stored_filename or not STORED_FILENAME_PATTERN.match(stored_filename):
        raise FileValidationError("Invalid stored filename format.")
    base_dir = Path(upload_folder).resolve()
    candidate = (base_dir / stored_filename).resolve()
    try:
        candidate.relative_to(base_dir)
    except ValueError as exc:
        raise FileValidationError("Unsafe file path detected.") from exc
    return candidate


def validate_and_store_resume(
    file_storage: FileStorage | None,
    upload_folder: str | Path,
    max_bytes: int = 5 * 1024 * 1024,
) -> ValidatedUpload:
    """Validate uploaded PDF/DOCX file rigorously and save with a randomized filename."""
    if file_storage is None or not (file_storage.filename or "").strip():
        raise FileValidationError("Please choose a PDF or DOCX resume file to upload.")

    display_name = sanitize_display_filename(file_storage.filename)
    ext = extract_extension(display_name)
    if ext not in ALLOWED_EXTENSIONS:
        raise FileValidationError("Unsupported file format. Only PDF (.pdf) and Word (.docx) files are allowed.")

    declared_mime = (file_storage.mimetype or "").split(";")[0].strip().lower()
    if declared_mime and declared_mime not in ALLOWED_DECLARED_MIMES[ext]:
        raise FileValidationError(
            f"The file MIME type ({declared_mime}) does not match the .{ext} extension."
        )

    stream = file_storage.stream
    stream.seek(0)
    data = stream.read(max_bytes + 1)
    if len(data) == 0:
        raise FileValidationError("The uploaded file is empty (0 bytes).")
    if len(data) > max_bytes:
        limit_mb = round(max_bytes / (1024 * 1024), 1)
        raise FileValidationError(f"File exceeds the maximum allowed size of {limit_mb:g} MB.")

    if ext == "pdf":
        _validate_pdf_bytes(data)
    elif ext == "docx":
        _validate_docx_bytes(data)

    sha256_hex = hashlib.sha256(data).hexdigest()
    stored_filename = f"{uuid.uuid4().hex}.{ext}"

    base_dir = Path(upload_folder).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    target_path = resolve_safe_upload_path(base_dir, stored_filename)

    # Atomic write using temp file inside the same private directory
    tmp_path = target_path.with_suffix(f".{ext}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, target_path)

    return ValidatedUpload(
        original_filename=display_name,
        stored_filename=stored_filename,
        file_extension=ext,
        mime_type=CANONICAL_MIME[ext],
        file_size_bytes=len(data),
        file_sha256=sha256_hex,
        storage_path=target_path,
    )


def delete_stored_file(upload_folder: str | Path, stored_filename: str) -> bool:
    """Safely remove a stored resume file from private storage."""
    try:
        path = resolve_safe_upload_path(upload_folder, stored_filename)
    except FileValidationError:
        return False
    try:
        if path.exists() and path.is_file():
            path.unlink()
            return True
    except OSError:
        return False
    return False
