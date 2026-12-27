"""Server-side validation helpers for authentication, profile, tracker, taxonomy, and analysis inputs."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlparse

from email_validator import EmailNotValidError, validate_email

CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize_whitespace(text: str | None) -> str:
    if not text:
        return ""
    cleaned = CONTROL_CHAR_RE.sub("", text)
    return cleaned.strip()


def validate_full_name(value: str | None) -> tuple[str, str | None]:
    name = re.sub(r"\s+", " ", normalize_whitespace(value))
    if len(name) < 2:
        return name, "Full name must be at least 2 characters."
    if len(name) > 120:
        return name, "Full name must be 120 characters or fewer."
    return name, None


def validate_email_input(value: str | None) -> tuple[str, str | None]:
    raw = normalize_whitespace(value).lower()
    if not raw:
        return "", "Email address is required."
    if len(raw) > 255:
        return raw, "Email address is too long."
    try:
        info = validate_email(raw, check_deliverability=False, test_environment=True)
        return info.normalized.lower(), None
    except EmailNotValidError:
        return raw, "Please enter a valid email address."


def validate_password(password: str | None) -> str | None:
    if not password:
        return "Password is required."
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one number."
    return None


def validate_optional_short_text(
    value: str | None,
    label: str,
    max_length: int = 150,
) -> tuple[str | None, str | None]:
    cleaned = re.sub(r"\s+", " ", normalize_whitespace(value))
    if not cleaned:
        return None, None
    if len(cleaned) > max_length:
        return cleaned, f"{label} must be {max_length} characters or fewer."
    return cleaned, None


def validate_job_description(value: str | None) -> tuple[str, str | None]:
    cleaned = normalize_whitespace(value)
    if not cleaned:
        return "", "Please paste a job description to run an analysis."
    words = re.findall(r"[A-Za-z0-9+#.-]+", cleaned)
    if len(cleaned) < 40 or len(words) < 8:
        return cleaned, "Job description is too short. Paste at least a few sentences (40+ characters) for meaningful matching."
    if len(cleaned) > 25000:
        return cleaned, "Job description exceeds the 25,000-character limit."
    return cleaned, None


def validate_optional_http_url(value: str | None, label: str = "Job URL") -> tuple[str | None, str | None]:
    cleaned = normalize_whitespace(value)
    if not cleaned:
        return None, None
    if len(cleaned) > 500:
        return cleaned, f"{label} must be 500 characters or fewer."
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return cleaned, f"{label} must be a valid http:// or https:// web address."
    return cleaned, None


def validate_optional_iso_date(value: str | None, label: str = "Follow-up date") -> tuple[date | None, str | None]:
    cleaned = normalize_whitespace(value)
    if not cleaned:
        return None, None
    try:
        return date.fromisoformat(cleaned), None
    except ValueError:
        return None, f"{label} must be a valid date (YYYY-MM-DD)."


def validate_custom_skill(
    skill_name: str | None,
    category: str | None,
    aliases_csv: str | None,
) -> tuple[dict | None, dict[str, str]]:
    errors: dict[str, str] = {}
    clean_name = re.sub(r"\s+", " ", normalize_whitespace(skill_name))
    clean_cat = re.sub(r"\s+", " ", normalize_whitespace(category))

    if len(clean_name) < 2 or len(clean_name) > 100:
        errors["skill_name"] = "Skill name must be between 2 and 100 characters."
    if len(clean_cat) < 2 or len(clean_cat) > 64:
        errors["category"] = "Category must be between 2 and 64 characters."

    raw_aliases = [
        re.sub(r"\s+", " ", part).strip().lower()
        for part in normalize_whitespace(aliases_csv).split(",")
        if part.strip()
    ]
    aliases: list[str] = []
    if clean_name:
        aliases.append(clean_name.lower())
    for alias in raw_aliases:
        if 1 <= len(alias) <= 80 and alias not in aliases:
            aliases.append(alias)
    if len(aliases) > 15:
        errors["aliases"] = "Please provide 15 or fewer aliases per skill."

    if errors:
        return None, errors
    return {"skill_name": clean_name, "category": clean_cat, "aliases": aliases}, {}
