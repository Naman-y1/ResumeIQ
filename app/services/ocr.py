"""Optional OCR extension point for scanned / image-only PDF resumes.

By default ResumeIQ runs with ``NullOCRProvider`` (no external OCR binary required).
Deployments that install Tesseract + pytesseract can activate OCR via ``OCR_PROVIDER=tesseract``,
or register a custom ``OCRProvider`` implementation (e.g. cloud OCR) cleanly without modifying
core parsing code.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import fitz

logger = logging.getLogger(__name__)
MAX_OCR_PAGES = 25


@dataclass(frozen=True)
class OCRResult:
    """Output returned by an OCR provider attempt."""

    text: str
    provider_name: str
    used: bool
    note: str | None = None


class OCRProvider(Protocol):
    """Protocol implemented by pluggable OCR backends."""

    name: str

    def is_available(self) -> bool:
        """Return True if runtime dependencies for this provider are ready."""
        ...

    def extract_text_from_pdf(self, pdf_path: Path) -> OCRResult:
        """Extract text from a scanned PDF file."""
        ...


class NullOCRProvider:
    """Default no-op OCR provider used when OCR is not enabled."""

    name = "none"

    def is_available(self) -> bool:
        return False

    def extract_text_from_pdf(self, pdf_path: Path) -> OCRResult:
        return OCRResult(
            text="",
            provider_name=self.name,
            used=False,
            note="OCR is not enabled. Export your resume as a selectable-text PDF or DOCX, or configure an OCR provider.",
        )


class TesseractOCRProvider:
    """Optional local OCR backend powered by pytesseract + Pillow + PyMuPDF."""

    name = "tesseract"

    def is_available(self) -> bool:
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401

            return True
        except ImportError:
            return False

    def extract_text_from_pdf(self, pdf_path: Path) -> OCRResult:
        if not self.is_available():
            return OCRResult(
                text="",
                provider_name=self.name,
                used=False,
                note="Tesseract OCR was requested, but pytesseract/Pillow is not installed.",
            )

        import io
        import pytesseract
        from PIL import Image

        chunks: list[str] = []
        try:
            with fitz.open(pdf_path) as doc:
                for idx, page in enumerate(doc):
                    if idx >= MAX_OCR_PAGES:
                        break
                    pix = page.get_pixmap(dpi=220)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    page_text = pytesseract.image_to_string(img)
                    if page_text and page_text.strip():
                        chunks.append(page_text.strip())
        except Exception:
            logger.exception("Tesseract OCR failed while processing scanned PDF")
            return OCRResult(
                text="",
                provider_name=self.name,
                used=False,
                note="OCR processing failed for this PDF. Try exporting a text-based PDF or DOCX.",
            )

        combined = "\n\n".join(chunks).strip()
        return OCRResult(
            text=combined,
            provider_name=self.name,
            used=bool(combined),
            note="Text recovered via Tesseract OCR." if combined else "OCR ran but detected no readable text.",
        )


def get_ocr_provider(provider_name: str | None = None) -> OCRProvider:
    """Factory returning the configured OCR provider."""
    normalized = (provider_name or "none").strip().lower()
    if normalized == "tesseract":
        return TesseractOCRProvider()
    return NullOCRProvider()
