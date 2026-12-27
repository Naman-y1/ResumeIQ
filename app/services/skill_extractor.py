"""Configurable alias-aware skill extractor with strict token boundaries."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.skill_taxonomy import load_skill_taxonomy


@dataclass(frozen=True)
class DetectedSkill:
    """Single canonical skill detected in a document."""

    name: str
    category: str
    matched_alias: str
    frequency: int


def _compile_token_pattern(alias: str, case_sensitive: bool = False) -> re.Pattern[str]:
    """Compile a boundary-safe regex that handles symbols like C++, C#, Node.js, CI/CD."""
    escaped = re.escape(alias.strip())
    # Allow flexible internal whitespace for multi-word aliases
    escaped = re.sub(r"\\\s+", r"\\s+", escaped)
    pattern = rf"(?<![A-Za-z0-9_+#/]){escaped}(?![A-Za-z0-9_+#])"
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


# Additional guard for short case-sensitive language tokens (C, R, Go) so prose doesn't false-match
SHORT_TOKEN_CONTEXT_RE = {
    "C": re.compile(
        r"(?:(?<=[\s,;/|(•·-])C(?=[\s,;/|)\.])|(?<=^)C(?=[\s,;/|)\.])|\bC/C\+\+\b)"
    ),
    "R": re.compile(
        r"(?:(?<=[\s,;/|(•·-])R(?=[\s,;/|)\.])|(?<=^)R(?=[\s,;/|)\.])|\bR\s*\(programming\))"
    ),
    "Go": re.compile(
        r"(?:(?<=[\s,;/|(•·-])Go(?=[\s,;/|)\.])|\bGo\s+(?:services|backend|microservices|developer|engineer|programming)\b)"
    ),
}

# Avoid false matches when "Go" appears at the start of a sentence like "Go to market"
GO_FALSE_POSITIVE_RE = re.compile(r"\bGo\s+(?:to|through|beyond|from|into|with|ahead|fast|live|on)\b")


class SkillExtractor:
    """Extract canonical skills from resumes and job descriptions."""

    def __init__(
        self,
        custom_taxonomy_path: str | None = None,
        extra_entries: list[dict[str, Any]] | None = None,
    ) -> None:
        self._taxonomy = load_skill_taxonomy(custom_taxonomy_path, extra_entries=extra_entries)
        self._compiled: list[dict[str, Any]] = []
        for entry in self._taxonomy:
            ci_patterns = [
                (alias, _compile_token_pattern(alias, case_sensitive=False))
                for alias in entry.get("aliases", [])
                if alias and alias.strip()
            ]
            cs_patterns = [
                (alias, SHORT_TOKEN_CONTEXT_RE.get(alias, _compile_token_pattern(alias, case_sensitive=True)))
                for alias in entry.get("case_sensitive_aliases", [])
                if alias and alias.strip()
            ]
            self._compiled.append(
                {
                    "name": entry["name"],
                    "category": entry["category"],
                    "ci_patterns": ci_patterns,
                    "cs_patterns": cs_patterns,
                }
            )

    @property
    def categories(self) -> list[str]:
        seen: list[str] = []
        for entry in self._compiled:
            if entry["category"] not in seen:
                seen.append(entry["category"])
        return seen

    @property
    def taxonomy_size(self) -> int:
        return len(self._compiled)

    def extract(self, text: str | None) -> list[DetectedSkill]:
        """Return deduplicated canonical skills detected in ``text``."""
        if not text or not text.strip():
            return []

        results: list[DetectedSkill] = []
        for entry in self._compiled:
            total_hits = 0
            first_alias: str | None = None

            for alias, pattern in entry["ci_patterns"]:
                matches = pattern.findall(text)
                if matches:
                    total_hits += len(matches)
                    if first_alias is None:
                        first_alias = alias

            for alias, pattern in entry["cs_patterns"]:
                if alias == "Go":
                    # Filter out English sentence-start "Go to market", etc.
                    cleaned_text = GO_FALSE_POSITIVE_RE.sub("", text)
                    matches = pattern.findall(cleaned_text)
                else:
                    matches = pattern.findall(text)
                if matches:
                    total_hits += len(matches)
                    if first_alias is None:
                        first_alias = alias

            if total_hits > 0 and first_alias is not None:
                results.append(
                    DetectedSkill(
                        name=entry["name"],
                        category=entry["category"],
                        matched_alias=first_alias,
                        frequency=total_hits,
                    )
                )

        results.sort(key=lambda s: (s.category, s.name.lower()))
        return results

    def extract_with_importance(self, job_description: str) -> dict[str, tuple[DetectedSkill, str]]:
        """Extract JD skills and tag each as 'required', 'preferred', or 'standard' from context."""
        detected = self.extract(job_description)
        if not detected:
            return {}

        # Split JD into preferred/bonus section vs main requirements if clearly delineated
        preferred_split = re.split(
            r"(?im)^\s*(?:preferred|nice\s+to\s+have|bonus|plus|good\s+to\s+have|desired\s+qualifications?)\b[:\s-]*$",
            job_description,
            maxsplit=1,
        )
        main_block = preferred_split[0]
        preferred_block = preferred_split[1] if len(preferred_split) > 1 else ""

        required_section_re = re.compile(
            r"(?im)^\s*(?:required|requirements|must\s+have|minimum\s+qualifications|what\s+you(?:'ll|\s+will)?\s+bring|qualifications)\b"
        )
        has_explicit_required_block = bool(required_section_re.search(main_block))

        main_skills = {s.name for s in self.extract(main_block)}
        preferred_only_skills = {s.name for s in self.extract(preferred_block)} - main_skills

        tagged: dict[str, tuple[DetectedSkill, str]] = {}
        for skill in detected:
            if skill.name in preferred_only_skills:
                importance = "preferred"
            elif has_explicit_required_block and skill.name in main_skills:
                importance = "required"
            else:
                importance = "standard"
            tagged[skill.name] = (skill, importance)
        return tagged
