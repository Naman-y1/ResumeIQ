"""Truthful STAR / XYZ Bullet-Point Coach for resume accomplishments.

Evaluates real bullet lines extracted from a resume on action-verb strength,
measurable evidence, and clarity—then generates fill-in-the-blank templates
grounded solely in the user's real text (never fabricating metrics or skills).
"""

from __future__ import annotations

import re
from typing import Any

from app.services.parser import ACTION_VERBS, QUANTIFIED_RE

PASSIVE_OPENERS_RE = re.compile(
    r"^(?:responsible\s+for|helped\s+(?:with|to)?|worked\s+on|assisted\s+(?:with|in)?|tasked\s+with|involved\s+in|participated\s+in|duties\s+included)\b",
    re.IGNORECASE,
)

BULLET_LINE_RE = re.compile(r"^(?:[-*•▪◦●–—]|\d+\.)\s+(.+)$")

METRIC_PROMPTS_BY_HINT: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(api|service|backend|query|database|sql|cache|latency|performance)\b", re.I), "[e.g., X% latency reduction, N requests/sec, or 99.9% uptime]"),
    (re.compile(r"\b(test|qa|ci/cd|pipeline|deploy|automation|build)\b", re.I), "[e.g., X% test coverage, Y minutes saved per deploy, or Z% fewer regressions]"),
    (re.compile(r"\b(ui|frontend|design|page|accessibility|mobile|user)\b", re.I), "[e.g., X% faster load time, N active users, or Y% higher completion rate]"),
    (re.compile(r"\b(data|etl|model|ml|analytics|report|dashboard)\b", re.I), "[e.g., N records processed/day, X% accuracy gain, or Y hours saved weekly]"),
    (re.compile(r"\b(team|mentor|lead|manage|stakeholder|client|customer|sales)\b", re.I), "[e.g., N engineers/stakeholders coordinated, X% faster delivery, or Y% satisfaction]"),
]


def _pick_metric_placeholder(bullet: str) -> str:
    for pattern, hint in METRIC_PROMPTS_BY_HINT:
        if pattern.search(bullet):
            return hint
    return "[insert your real metric: %, time saved, volume, or users impacted]"


def _suggest_action_verb(bullet: str) -> str:
    lowered = bullet.lower()
    if any(w in lowered for w in ("test", "ci", "pipeline", "script", "workflow")):
        return "Automated"
    if any(w in lowered for w in ("speed", "latency", "query", "performance", "cost", "memory")):
        return "Optimized"
    if any(w in lowered for w in ("design", "architect", "schema", "system")):
        return "Architected"
    if any(w in lowered for w in ("lead", "manage", "mentor", "coordinate")):
        return "Led"
    if any(w in lowered for w in ("analy", "report", "metric", "dashboard", "model")):
        return "Analyzed"
    return "Engineered"


def _build_star_template(bullet: str, has_passive: bool, has_verb: bool, has_metric: bool) -> str:
    cleaned = bullet.strip().rstrip(".")
    # Strip passive opener cleanly if present
    core = PASSIVE_OPENERS_RE.sub("", cleaned).strip(" :-,")
    if not core:
        core = cleaned

    verb = _suggest_action_verb(core)
    metric_hint = _pick_metric_placeholder(core)

    if has_passive or not has_verb:
        # Lowercase first letter of core if it's a normal word (keep acronyms like SQL/AWS uppercase)
        first_tok = core.split()[0] if core.split() else ""
        if first_tok and not first_tok.isupper() and len(first_tok) > 1:
            core_body = core[0].lower() + core[1:]
        else:
            core_body = core
        if not has_metric:
            return f"{verb} {core_body}, resulting in {metric_hint}."
        return f"{verb} {core_body}."

    if not has_metric:
        return f"{cleaned}, achieving {metric_hint}."

    return f"{cleaned}."


def coach_resume_bullets(raw_text: str, max_items: int = 12) -> dict[str, Any]:
    """Audit extracted bullet points and generate truthful STAR/XYZ coaching templates."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    for line in (raw_text or "").splitlines():
        match = BULLET_LINE_RE.match(line.strip())
        if not match:
            continue
        bullet = re.sub(r"\s+", " ", match.group(1)).strip()
        if len(bullet) < 15:
            continue
        key = bullet.lower()
        if key in seen:
            continue
        seen.add(key)

        words = re.findall(r"[A-Za-z0-9+#.-]+", bullet)
        first_alpha = re.findall(r"[A-Za-z]+", bullet)
        first_word = first_alpha[0].lower() if first_alpha else ""

        has_passive = bool(PASSIVE_OPENERS_RE.match(bullet))
        has_strong_verb = first_word in ACTION_VERBS and not has_passive
        has_metric = bool(QUANTIFIED_RE.search(bullet))
        too_short = len(words) < 7
        too_long = len(words) > 38

        issues: list[str] = []
        if has_passive:
            issues.append("Opens with passive duty phrasing ('Responsible for / Helped with')")
        elif not has_strong_verb:
            issues.append("Consider opening with a direct action verb")
        if not has_metric:
            issues.append("Missing measurable impact or scale")
        if too_short:
            issues.append("Too brief—add context on how or why it mattered")
        elif too_long:
            issues.append("Long bullet—tighten to 1-2 scannable lines")

        status = "strong" if (has_strong_verb and has_metric and not too_short and not too_long) else (
            "needs_metrics" if not has_metric else "polish"
        )

        items.append({
            "original": bullet,
            "word_count": len(words),
            "has_strong_verb": has_strong_verb,
            "has_metric": has_metric,
            "has_passive": has_passive,
            "status": status,
            "issues": issues,
            "template": _build_star_template(bullet, has_passive, has_strong_verb, has_metric),
            "metric_hint": _pick_metric_placeholder(bullet),
        })

        if len(items) >= max_items:
            break

    strong_count = sum(1 for item in items if item["status"] == "strong")
    needs_work_count = len(items) - strong_count

    return {
        "total_bullets": len(items),
        "strong_count": strong_count,
        "needs_work_count": needs_work_count,
        "items": items,
        "ethical_note": (
            "STAR / XYZ templates preserve only your real work. Replace bracketed placeholders "
            "with truthful numbers you can verify in an interview."
        ),
    }
