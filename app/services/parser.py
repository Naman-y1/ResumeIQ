"""PDF and DOCX resume text extraction and evidence-based information parsing.

Strict design rule: Never invent missing contact info, dates, titles, or sections.
Everything returned is directly extracted from document text or left as None / empty.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import docx
import fitz

from app.services.ocr import OCRProvider, get_ocr_provider

logger = logging.getLogger(__name__)

# Linear-time, non-overlapping label patterns immune to polynomial ReDoS backtracking
EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9_%+-]{1,64}(?:\.[A-Za-z0-9_%+-]{1,64}){0,8}@(?:[A-Za-z0-9-]{1,63}\.){1,8}[A-Za-z]{2,24}\b"
)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)"
)
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]{1,120}/?", re.IGNORECASE)
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9\-_]{1,80}/?", re.IGNORECASE)
URL_RE = re.compile(
    r"https?://(?:[A-Za-z0-9-]{1,63}\.){1,8}[A-Za-z]{2,24}(?:/[^\s,;|)]{0,300})?",
    re.IGNORECASE,
)

# Date range lookalike guard for phone numbers (e.g., 2020-2024 or 01/2021-05/2024)
YEAR_RANGE_RE = re.compile(r"^\s*(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}\s*$")

SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "summary": re.compile(
        r"^(?:professional\s+summary|executive\s+summary|summary|profile|about\s+me|career\s+objective|objective)$",
        re.IGNORECASE,
    ),
    "experience": re.compile(
        r"^(?:work\s+experience|professional\s+experience|experience|employment\s+history|career\s+history|relevant\s+experience|work\s+history|internships?)$",
        re.IGNORECASE,
    ),
    "education": re.compile(
        r"^(?:education|academic\s+background|academic\s+qualifications|degrees?|education\s+&\s+training)$",
        re.IGNORECASE,
    ),
    "projects": re.compile(
        r"^(?:projects|key\s+projects|selected\s+projects|personal\s+projects|technical\s+projects|academic\s+projects|portfolio)$",
        re.IGNORECASE,
    ),
    "skills": re.compile(
        r"^(?:skills|technical\s+skills|core\s+skills|core\s+competencies|competencies|technologies|tech\s+stack|tools\s+&\s+technologies|skills\s+&\s+tools)$",
        re.IGNORECASE,
    ),
    "certifications": re.compile(
        r"^(?:certifications?|licenses?\s*&\s*certifications?|professional\s+certifications?|credentials|awards\s*&\s*certifications?)$",
        re.IGNORECASE,
    ),
}

QUANTIFIED_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*%|\$\s*\d+(?:[.,]\d+)?\s*[KMBkmb]?|\b\d+(?:\.\d+)?\s*[xX]\b|\b\d{1,3}(?:,\d{3})+\+?|\b\d+\+\s*(?:users|customers|clients|engineers|developers|projects|services|apis|endpoints|ms|seconds|hours|days|teams|markets|countries|TB|GB|MB)\b|\b(?:reduced|increased|improved|cut|grew|saved|boosted|accelerated|scaled)\b[^.\n]{0,45}\b\d+)",
    re.IGNORECASE,
)

ACTION_VERBS = {
    "architected", "automated", "built", "collaborated", "created", "delivered", "deployed",
    "designed", "developed", "drove", "engineered", "enhanced", "established", "implemented",
    "improved", "increased", "launched", "led", "maintained", "migrated", "modernized",
    "optimized", "orchestrated", "owned", "pioneered", "reduced", "refactored", "scaled",
    "shipped", "spearheaded", "streamlined", "tested", "transformed",
}

KEYWORD_STOPWORDS = {
    "about", "above", "across", "after", "again", "against", "all", "also", "am", "an", "and",
    "any", "are", "as", "at", "be", "because", "been", "before", "being", "between", "both",
    "but", "by", "can", "could", "did", "do", "does", "doing", "done", "during", "each", "for",
    "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers", "him", "his",
    "how", "i", "if", "in", "into", "is", "it", "its", "just", "may", "me", "more", "most", "my",
    "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or", "other", "our", "out",
    "over", "own", "per", "same", "she", "should", "so", "some", "such", "than", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "those", "through", "to", "too",
    "under", "until", "up", "use", "used", "using", "very", "was", "we", "were", "what", "when",
    "where", "which", "while", "who", "will", "with", "work", "worked", "working", "would", "you",
    "your", "resume", "curriculum", "vitae", "page", "present", "current", "jan", "feb", "mar",
    "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "january", "february",
    "march", "april", "june", "july", "august", "september", "october", "november", "december",
}


@dataclass
class ResumeParseResult:
    """Structured output of parsing a PDF or DOCX resume."""

    raw_text: str
    page_count: int
    word_count: int
    parse_status: str  # parsed | empty | scanned_pdf | ocr_used | error
    parse_warning: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def _extract_pdf_text(file_path: Path, ocr_provider: OCRProvider) -> tuple[str, int, str, str | None]:
    """Extract selectable text from PDF using PyMuPDF, with scanned-PDF detection & OCR hook."""
    page_texts: list[str] = []
    image_count = 0

    with fitz.open(file_path) as doc:
        page_count = doc.page_count
        for page in doc:
            text = page.get_text("text") or ""
            if text.strip():
                page_texts.append(text.strip())
            image_count += len(page.get_images(full=False))

    combined = "\n\n".join(page_texts).strip()
    meaningful_chars = len(re.sub(r"\s+", "", combined))

    if meaningful_chars >= 35:
        return combined, page_count, "parsed", None

    # Likely a scanned / image-based PDF
    if image_count > 0:
        if ocr_provider.is_available():
            ocr_res = ocr_provider.extract_text_from_pdf(file_path)
            if ocr_res.used and len(re.sub(r"\s+", "", ocr_res.text)) >= 20:
                return (
                    ocr_res.text,
                    page_count,
                    "ocr_used",
                    f"Selectable text was missing; text was extracted using {ocr_res.provider_name} OCR. Review detected fields carefully.",
                )
        warning = (
            "This PDF appears to be scanned or image-based with little to no selectable text. "
            "Export your resume as a text-based PDF or DOCX for accurate analysis, or enable the optional OCR provider."
        )
        return combined, page_count, "scanned_pdf", warning

    # Empty document without images
    warning = (
        "No readable text could be extracted from this PDF. Please verify the file is not blank and re-upload."
    )
    return combined, page_count, "empty", warning


def _extract_docx_text(file_path: Path) -> tuple[str, int, str, str | None]:
    """Extract text from DOCX paragraphs, tables, headers, and footers."""
    document = docx.Document(file_path)
    lines: list[str] = []
    seen_header_footer: set[str] = set()

    # Headers often hold name/contact info
    for section in document.sections:
        for container in (section.header, section.footer):
            if container is None:
                continue
            for para in container.paragraphs:
                text = para.text.strip()
                if text and text not in seen_header_footer:
                    seen_header_footer.add(text)
                    lines.append(text)

    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)

    # Many resumes use tables for two-column or aligned headers
    for table in document.tables:
        for row in table.rows:
            cell_texts: list[str] = []
            seen_cells: set[int] = set()
            for cell in row.cells:
                if id(cell._tc) in seen_cells:
                    continue
                seen_cells.add(id(cell._tc))
                val = _clean_line(cell.text)
                if val:
                    cell_texts.append(val)
            if cell_texts:
                lines.append(" | ".join(cell_texts))

    combined = "\n".join(lines).strip()
    words = re.findall(r"[A-Za-z0-9+#.-]+", combined)
    # Approximate page count for DOCX (~450 words/page, at least 1 if non-empty)
    approx_pages = max(1, (len(words) + 449) // 450) if words else 0

    if len(re.sub(r"\s+", "", combined)) < 15:
        return (
            combined,
            approx_pages,
            "empty",
            "This DOCX file contains no readable text. Ensure content is entered as text rather than embedded images.",
        )
    return combined, approx_pages, "parsed", None


def _detect_candidate_name(lines: list[str]) -> str | None:
    """Conservatively identify candidate name near the top of the resume; return None if unsure."""
    for raw_line in lines[:6]:
        line = _clean_line(raw_line)
        if not line or len(line) > 60:
            continue
        # Skip contact lines, URLs, headings, or lines containing numbers
        if "@" in line or "http" in line.lower() or "linkedin" in line.lower() or "github" in line.lower():
            continue
        if re.search(r"\d", line):
            continue
        # Strip decorative pipe/bullet suffix if name is followed by title on same line
        candidate = re.split(r"[|•·—–-]{1}", line)[0].strip()
        if not candidate:
            continue
        # Exclude known section headings
        if any(pat.match(candidate) for pat in SECTION_PATTERNS.values()):
            continue
        if candidate.lower() in {"resume", "curriculum vitae", "cv", "confidential"}:
            continue
        words = candidate.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z][A-Za-z'.-]*$", w) for w in words):
            return candidate
    return None


def _detect_phone(text: str) -> str | None:
    for match in PHONE_RE.finditer(text):
        candidate = match.group(0).strip()
        if YEAR_RANGE_RE.match(candidate):
            continue
        digits = re.sub(r"\D", "", candidate)
        if 7 <= len(digits) <= 15:
            return candidate
    return None


def _extract_contact(text: str, lines: list[str]) -> dict[str, str | None]:
    email_match = EMAIL_RE.search(text)
    linkedin_match = LINKEDIN_RE.search(text)
    github_match = GITHUB_RE.search(text)

    portfolio = None
    for url_match in URL_RE.finditer(text):
        url = url_match.group(0).rstrip(".,;)")
        lowered = url.lower()
        if "linkedin.com" not in lowered and "github.com" not in lowered:
            portfolio = url
            break

    return {
        "name": _detect_candidate_name(lines),
        "email": email_match.group(0) if email_match else None,
        "phone": _detect_phone(text),
        "linkedin": linkedin_match.group(0) if linkedin_match else None,
        "github": github_match.group(0) if github_match else None,
        "portfolio": portfolio,
    }


def _segment_sections(lines: list[str]) -> tuple[dict[str, bool], dict[str, list[str]]]:
    """Segment resume lines by recognized headings without fabricating missing sections."""
    presence = {key: False for key in SECTION_PATTERNS}
    buckets: dict[str, list[str]] = {key: [] for key in SECTION_PATTERNS}
    current_section: str | None = None

    for raw_line in lines:
        cleaned = _clean_line(raw_line)
        if not cleaned:
            continue

        # Normalize trailing colon / decorative dashes on headings
        heading_candidate = re.sub(r"^[\W_]+|[\W_]+$", "", cleaned)
        matched_heading: str | None = None
        if len(heading_candidate) <= 45:
            for key, pattern in SECTION_PATTERNS.items():
                if pattern.match(heading_candidate):
                    matched_heading = key
                    break

        if matched_heading is not None:
            current_section = matched_heading
            presence[matched_heading] = True
            continue

        if current_section is not None and len(buckets[current_section]) < 25:
            buckets[current_section].append(cleaned)

    # Compact preview items for UI rendering (max 8 concise entries per section)
    compact_items: dict[str, list[str]] = {}
    for key, items in buckets.items():
        compact_items[key] = [item[:220] for item in items[:8]]

    return presence, compact_items


def _analyze_writing_metrics(lines: list[str], word_count: int, page_count: int) -> dict[str, Any]:
    bullet_lines: list[str] = []
    quantified_lines: list[str] = []
    action_verb_hits = 0

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        is_bullet = bool(re.match(r"^(?:[-*•▪◦●–—]|\d+\.)\s+", stripped))
        content = re.sub(r"^(?:[-*•▪◦●–—]|\d+\.)\s+", "", stripped).strip()
        if is_bullet:
            bullet_lines.append(content)
            first_word = re.findall(r"[A-Za-z]+", content)
            if first_word and first_word[0].lower() in ACTION_VERBS:
                action_verb_hits += 1

        if len(content) >= 18 and QUANTIFIED_RE.search(content):
            if not EMAIL_RE.search(content) and not YEAR_RANGE_RE.match(content):
                quantified_lines.append(content[:180])

    # Deduplicate quantified examples while preserving order
    unique_quantified = list(dict.fromkeys(quantified_lines))
    avg_words_per_page = round(word_count / max(page_count, 1), 1) if word_count else 0.0

    return {
        "bullet_count": len(bullet_lines),
        "quantified_bullet_count": len(unique_quantified),
        "action_verb_count": action_verb_hits,
        "avg_words_per_page": avg_words_per_page,
        "quantified_examples": unique_quantified[:5],
    }


def _extract_top_keywords(text: str, limit: int = 18) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{2,}", text.lower())
    filtered = [
        tok.strip(".-")
        for tok in tokens
        if tok.strip(".-") not in KEYWORD_STOPWORDS
        and len(tok.strip(".-")) >= 3
        and not tok.isdigit()
    ]
    counts = Counter(filtered)
    return [word for word, _ in counts.most_common(limit)]


def _inspect_pdf_layout(file_path: Path) -> dict[str, Any]:
    """Audit PDF layout characteristics that affect automated parser reading order."""
    multi_column_pages = 0
    total_images = 0
    total_links = 0
    page_count = 0

    with fitz.open(file_path) as doc:
        page_count = doc.page_count
        for page in doc:
            width = float(page.rect.width or 612.0)
            mid_x = width * 0.48
            total_images += len(page.get_images(full=False))
            total_links += len(page.get_links())

            # Detect side-by-side text blocks occupying overlapping vertical bands
            blocks = [
                b for b in page.get_text("blocks")
                if len(b) >= 5 and isinstance(b[4], str) and len(b[4].strip()) >= 20
            ]
            left_blocks = [b for b in blocks if b[2] <= width * 0.55]
            right_blocks = [b for b in blocks if b[0] >= mid_x * 0.90]
            overlapping_pairs = 0
            for lb in left_blocks:
                for rb in right_blocks:
                    # Vertical overlap check
                    if min(lb[3], rb[3]) - max(lb[1], rb[1]) > 14:
                        overlapping_pairs += 1
            if overlapping_pairs >= 2:
                multi_column_pages += 1

    findings: list[str] = []
    score = 100
    is_multi_column = multi_column_pages > 0

    if is_multi_column:
        score -= 22
        findings.append(
            f"Multi-column text layout detected on {multi_column_pages} page(s). "
            "Some parsers read columns out of order—verify the raw text preview below."
        )
    else:
        findings.append("Clean single-column reading flow detected.")

    if total_images >= 3:
        score -= 18
        findings.append(
            f"Contains {total_images} embedded images/graphics. Ensure important skills and dates are not inside graphics."
        )
    elif total_images > 0:
        findings.append(f"Contains {total_images} embedded image(s).")

    if total_links > 0:
        findings.append(f"Detected {total_links} clickable hyperlink(s) in PDF metadata.")
    else:
        findings.append("No clickable PDF link annotations detected (plain-text URLs still work).")

    if page_count > 2:
        score -= 10
        findings.append(f"Document spans {page_count} pages; consider condensing to 1-2 pages unless targeting academic/senior roles.")

    score = max(20, min(100, score))
    status = "clean" if score >= 85 else ("caution" if score >= 65 else "risk")
    return {
        "file_type": "pdf",
        "is_multi_column": is_multi_column,
        "multi_column_pages": multi_column_pages,
        "image_count": total_images,
        "link_count": total_links,
        "has_tables": False,
        "parser_friendliness_score": score,
        "status": status,
        "findings": findings,
    }


def _inspect_docx_layout(file_path: Path) -> dict[str, Any]:
    """Audit DOCX layout characteristics (tables, embedded drawings, structure)."""
    document = docx.Document(file_path)
    table_count = len(document.tables)
    image_count = len(document.inline_shapes)
    findings: list[str] = []
    score = 100

    if table_count >= 2:
        score -= 15
        findings.append(
            f"Contains {table_count} Word tables. ResumeIQ extracts table cells, but simpler paragraph layouts parse more consistently across hiring systems."
        )
    elif table_count == 1:
        findings.append("Contains 1 Word table (extracted cleanly by ResumeIQ).")
    else:
        findings.append("Clean paragraph-based DOCX layout without layout tables.")

    if image_count > 0:
        score -= 10 if image_count >= 2 else 0
        findings.append(f"Contains {image_count} inline image(s). Keep text outside images.")

    status = "clean" if score >= 85 else ("caution" if score >= 65 else "risk")
    return {
        "file_type": "docx",
        "is_multi_column": table_count >= 2,
        "multi_column_pages": 0,
        "image_count": image_count,
        "link_count": 0,
        "has_tables": table_count > 0,
        "table_count": table_count,
        "parser_friendliness_score": score,
        "status": status,
        "findings": findings,
    }


def build_metadata_from_text(
    raw_text: str,
    page_count: int = 1,
    layout_diagnostics: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Build factual resume metadata from extracted or OCR-reviewed text."""
    lines = [line for line in (raw_text or "").splitlines() if line.strip()]
    words = re.findall(r"[A-Za-z0-9+#.-]+", raw_text or "")
    word_count = len(words)

    if word_count < 5:
        metadata: dict[str, Any] = {
            "contact": {
                "name": None,
                "email": None,
                "phone": None,
                "linkedin": None,
                "github": None,
                "portfolio": None,
            },
            "sections": {key: False for key in SECTION_PATTERNS},
            "section_items": {key: [] for key in SECTION_PATTERNS},
            "metrics": {
                "bullet_count": 0,
                "quantified_bullet_count": 0,
                "action_verb_count": 0,
                "avg_words_per_page": 0.0,
                "quantified_examples": [],
            },
            "top_keywords": [],
            "layout_diagnostics": layout_diagnostics or {},
        }
        return word_count, metadata

    contact = _extract_contact(raw_text, lines)
    sections_present, section_items = _segment_sections(lines)
    metrics = _analyze_writing_metrics(lines, word_count, max(page_count, 1))
    top_keywords = _extract_top_keywords(raw_text)

    metadata = {
        "contact": contact,
        "sections": sections_present,
        "section_items": section_items,
        "metrics": metrics,
        "top_keywords": top_keywords,
        "layout_diagnostics": layout_diagnostics or {},
    }
    return word_count, metadata


def parse_resume_file(
    file_path: str | Path,
    file_extension: str,
    ocr_provider_name: str | None = None,
) -> ResumeParseResult:
    """Parse a validated PDF or DOCX resume and return extracted text & factual metadata."""
    path = Path(file_path)
    ext = file_extension.lower().strip()
    ocr_provider = get_ocr_provider(ocr_provider_name)
    layout_diag: dict[str, Any] = {}

    try:
        if ext == "pdf":
            raw_text, page_count, status, warning = _extract_pdf_text(path, ocr_provider)
            layout_diag = _inspect_pdf_layout(path)
        elif ext == "docx":
            raw_text, page_count, status, warning = _extract_docx_text(path)
            layout_diag = _inspect_docx_layout(path)
        else:
            return ResumeParseResult(
                raw_text="",
                page_count=0,
                word_count=0,
                parse_status="error",
                parse_warning=f"Unsupported file extension: {ext}",
                metadata={},
            )
    except Exception:
        logger.exception("Resume parsing failed for extension=%s", ext)
        return ResumeParseResult(
            raw_text="",
            page_count=0,
            word_count=0,
            parse_status="error",
            parse_warning="The document could not be parsed cleanly. Please re-export it as a standard PDF or DOCX and try again.",
            metadata={},
        )

    word_count, metadata = build_metadata_from_text(
        raw_text=raw_text,
        page_count=page_count,
        layout_diagnostics=layout_diag,
    )

    return ResumeParseResult(
        raw_text=raw_text,
        page_count=page_count,
        word_count=word_count,
        parse_status=status,
        parse_warning=warning,
        metadata=metadata,
    )
