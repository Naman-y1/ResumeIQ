"""Transparent resume-to-job-description alignment analyzer and evidence-based coaching engine."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.semantic_matcher import compute_semantic_match
from app.services.skill_extractor import DetectedSkill, SkillExtractor

# Common filler/boilerplate terms in job descriptions excluded from high-signal keywords
JD_STOPWORDS = {
    "about", "above", "across", "after", "again", "against", "all", "also", "am", "an", "and",
    "any", "are", "as", "at", "be", "because", "been", "before", "being", "between", "both",
    "but", "by", "can", "could", "did", "do", "does", "doing", "done", "during", "each", "for",
    "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers", "him", "his",
    "how", "i", "if", "in", "into", "is", "it", "its", "just", "may", "me", "more", "most", "my",
    "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or", "other", "our", "out",
    "over", "own", "per", "same", "she", "should", "so", "some", "such", "than", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "those", "through", "to", "too",
    "under", "until", "up", "use", "used", "using", "very", "was", "we", "were", "what", "when",
    "where", "which", "while", "who", "will", "with", "work", "working", "would", "you", "your",
    "ability", "able", "applicant", "applicants", "apply", "applying", "benefits", "bonus",
    "candidate", "candidates", "company", "competitive", "culture", "day", "days", "degree",
    "description", "diverse", "diversity", "employer", "employment", "equal", "equivalent",
    "excellent", "experience", "experienced", "fast", "full", "good", "great", "help", "high",
    "highly", "hybrid", "ideal", "including", "join", "job", "knowledge", "level", "looking",
    "make", "member", "minimum", "must", "need", "new", "nice", "opportunity", "organization",
    "paced", "part", "people", "plus", "position", "preferred", "qualifications", "qualified",
    "related", "remote", "required", "requirements", "responsibilities", "role", "salary",
    "seeking", "skills", "strong", "team", "teams", "time", "understanding", "well", "within",
    "year", "years", "etc", "based", "build", "building", "collaborate", "driven", "ensure",
    "environment", "focus", "focused", "growth", "impact", "key", "multiple", "passion",
    "passionate", "proven", "self", "solutions", "support", "values", "world",
}

METHODOLOGY_DISCLAIMER = (
    "ResumeIQ calculates a transparent, heuristic text-and-skill alignment estimate based on "
    "detected taxonomy skills, job-description keywords, TF-IDF textual similarity, and resume structure. "
    "This score is NOT an official Applicant Tracking System (ATS) score and does NOT predict hiring "
    "outcomes or interview invitations."
)

METHODOLOGY_LIMITATIONS = [
    "Synonyms, niche acronyms, or proprietary internal tools outside the configured skill taxonomy may not be automatically matched.",
    "Text alignment measures wording overlap and structure; it cannot evaluate project complexity, employer context, or live interview performance.",
    "Scanned or image-only PDFs lose selectable text unless converted to a text PDF/DOCX or processed through an OCR provider.",
    "Always tailor your resume truthfully using real accomplishments—never fabricate skills or experience to raise a score.",
]


@dataclass
class AnalysisOutput:
    """Complete computed output for a single resume vs job description analysis."""

    overall_score: float
    skill_match_score: float
    keyword_coverage_score: float
    text_similarity_score: float
    section_completeness_score: float
    matched_skill_count: int
    missing_skill_count: int
    jd_skill_count: int
    skills_comparison: list[dict[str, Any]]
    score_explanation: dict[str, Any]
    keyword_analysis: dict[str, Any]
    section_feedback: list[dict[str, Any]]
    suggestions: list[dict[str, Any]]


def _extract_jd_keywords(job_description: str, limit: int = 24) -> list[str]:
    """Extract high-signal domain and technical keywords from a job description."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{2,}", job_description.lower())
    cleaned_tokens: list[str] = []
    for tok in tokens:
        norm = tok.strip(".-")
        if len(norm) < 3 or norm.isdigit() or norm in JD_STOPWORDS:
            continue
        cleaned_tokens.append(norm)

    counts = Counter(cleaned_tokens)
    return [term for term, _ in counts.most_common(limit)]


def _keyword_present(keyword: str, resume_lower: str) -> bool:
    escaped = re.escape(keyword)
    pattern = rf"(?<![A-Za-z0-9_+#]){escaped}(?![A-Za-z0-9_+#])"
    if re.search(pattern, resume_lower):
        return True
    # Gentle plural/singular stem check for regular English words >= 5 chars
    if len(keyword) >= 5 and keyword.endswith("s"):
        stem = re.escape(keyword[:-1])
        if re.search(rf"(?<![A-Za-z0-9_+#]){stem}(?![A-Za-z0-9_+#])", resume_lower):
            return True
    elif len(keyword) >= 5:
        plural = re.escape(f"{keyword}s")
        if re.search(rf"(?<![A-Za-z0-9_+#]){plural}(?![A-Za-z0-9_+#])", resume_lower):
            return True
    return False


def _compute_tfidf_similarity(resume_text: str, job_description: str) -> tuple[float, float]:
    """Return (raw_cosine_similarity, normalized_score_0_100) using scikit-learn TF-IDF."""
    clean_resume = (resume_text or "").strip()
    clean_jd = (job_description or "").strip()
    if len(clean_resume) < 15 or len(clean_jd) < 15:
        return 0.0, 0.0

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#.-]{1,}\b",
            sublinear_tf=True,
            max_features=3000,
        )
        matrix = vectorizer.fit_transform([clean_resume, clean_jd])
        raw_sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    except ValueError:
        return 0.0, 0.0

    raw_sim = max(0.0, min(1.0, raw_sim))
    # Resumes and JDs have different document styles, so real strong overlap typically falls in 0.25-0.60 cosine.
    # Scale transparently by capping at 0.55 raw cosine = 100 normalized points.
    normalized = min(100.0, round((raw_sim / 0.55) * 100.0, 1))
    return round(raw_sim, 4), normalized


def _evaluate_sections(
    metadata: dict[str, Any],
    word_count: int,
    page_count: int,
    detected_skill_count: int,
    parse_status: str,
) -> tuple[float, list[dict[str, Any]]]:
    """Audit core resume sections and formatting evidence, returning (score_0_100, feedback_list)."""
    contact = metadata.get("contact") or {}
    sections = metadata.get("sections") or {}
    metrics = metadata.get("metrics") or {}

    feedback: list[dict[str, Any]] = []
    earned_points = 0.0
    max_points = 100.0

    # 1. Contact details (15 pts)
    has_email = bool(contact.get("email"))
    has_phone = bool(contact.get("phone"))
    has_link = bool(contact.get("linkedin") or contact.get("github") or contact.get("portfolio"))
    contact_pts = (8 if has_email else 0) + (4 if has_phone else 0) + (3 if has_link else 0)
    earned_points += contact_pts
    if contact_pts >= 12:
        feedback.append({
            "section": "Contact Information",
            "status": "strong",
            "detail": "Email and direct contact details were detected clearly in selectable text.",
        })
    elif contact_pts >= 8:
        feedback.append({
            "section": "Contact Information",
            "status": "moderate",
            "detail": "Email was found, but consider ensuring phone or a professional profile link (LinkedIn/GitHub/portfolio) is visible.",
        })
    else:
        feedback.append({
            "section": "Contact Information",
            "status": "missing",
            "detail": "No email address was detected in selectable text. Avoid placing contact details inside images or graphics.",
        })

    # 2. Experience (25 pts)
    has_experience = bool(sections.get("experience"))
    if has_experience:
        earned_points += 25
        feedback.append({
            "section": "Work Experience",
            "status": "strong",
            "detail": "A clear Experience section heading was identified.",
        })
    else:
        feedback.append({
            "section": "Work Experience",
            "status": "missing",
            "detail": "No standard Experience heading was detected. Use a clear heading such as 'Work Experience' or 'Professional Experience'.",
        })

    # 3. Skills section & taxonomy coverage (20 pts)
    has_skills = bool(sections.get("skills"))
    if has_skills and detected_skill_count >= 5:
        earned_points += 20
        feedback.append({
            "section": "Skills",
            "status": "strong",
            "detail": f"Dedicated Skills section detected alongside {detected_skill_count} recognized taxonomy skills.",
        })
    elif detected_skill_count >= 3:
        earned_points += 12
        feedback.append({
            "section": "Skills",
            "status": "moderate",
            "detail": f"{detected_skill_count} skills were detected in text, though adding or labeling a concise 'Technical Skills' section improves scannability.",
        })
    else:
        feedback.append({
            "section": "Skills",
            "status": "missing",
            "detail": "Very few recognized skills or no dedicated Skills section were detected.",
        })

    # 4. Education (15 pts)
    if sections.get("education"):
        earned_points += 15
        feedback.append({
            "section": "Education",
            "status": "strong",
            "detail": "Education section detected clearly.",
        })
    else:
        feedback.append({
            "section": "Education",
            "status": "moderate",
            "detail": "No explicit 'Education' heading was found. Include relevant degrees, diplomas, or coursework if applicable.",
        })

    # 5. Projects / Summary / Certifications (10 pts)
    extra_sections = [
        label
        for key, label in (("summary", "Summary"), ("projects", "Projects"), ("certifications", "Certifications"))
        if sections.get(key)
    ]
    if len(extra_sections) >= 2:
        earned_points += 10
        feedback.append({
            "section": "Supporting Sections",
            "status": "strong",
            "detail": f"Detected supporting sections: {', '.join(extra_sections)}.",
        })
    elif len(extra_sections) == 1:
        earned_points += 6
        feedback.append({
            "section": "Supporting Sections",
            "status": "moderate",
            "detail": f"Detected {extra_sections[0]}. Adding a targeted Summary or Projects section can showcase real evidence of your skills.",
        })
    else:
        feedback.append({
            "section": "Supporting Sections",
            "status": "moderate",
            "detail": "No Summary, Projects, or Certifications headings detected. Adding a brief Projects section can demonstrate hands-on depth.",
        })

    # 6. Quantified impact & readability (15 pts)
    quantified_count = int(metrics.get("quantified_bullet_count") or 0)
    bullet_count = int(metrics.get("bullet_count") or 0)
    impact_pts = 0
    if quantified_count >= 3:
        impact_pts += 10
    elif quantified_count >= 1:
        impact_pts += 5
    if 220 <= word_count <= 1150:
        impact_pts += 5
    elif word_count >= 120:
        impact_pts += 2
    earned_points += impact_pts

    if parse_status in {"empty", "scanned_pdf"}:
        feedback.append({
            "section": "Readability & Impact",
            "status": "missing",
            "detail": "Text extraction was limited because the file is empty or image-based.",
        })
    elif quantified_count >= 3:
        feedback.append({
            "section": "Readability & Impact",
            "status": "strong",
            "detail": f"Found {quantified_count} measurable impact statement(s) across {word_count} words ({page_count} page(s)).",
        })
    else:
        feedback.append({
            "section": "Readability & Impact",
            "status": "moderate",
            "detail": (
                f"Found {quantified_count} measurable impact statement(s) and {bullet_count} bullet point(s) across {word_count} words. "
                "Adding real numbers (latency reduced, users served, revenue/time saved) strengthens evidence."
            ),
        })

    score = round(min(100.0, (earned_points / max_points) * 100.0), 1)
    return score, feedback


def _build_suggestions(
    *,
    parse_status: str,
    parse_warning: str | None,
    missing_skills: list[dict[str, Any]],
    extra_skills: list[dict[str, Any]],
    missing_keywords: list[str],
    metadata: dict[str, Any],
    word_count: int,
    page_count: int,
    job_title: str | None,
) -> list[dict[str, Any]]:
    """Generate prioritized, evidence-based, strictly ethical improvement recommendations."""
    suggestions: list[dict[str, Any]] = []
    role_label = job_title.strip() if job_title and job_title.strip() else "this target role"

    if parse_status in {"scanned_pdf", "empty"}:
        suggestions.append({
            "priority": "high",
            "category": "Document Readability",
            "title": "Upload a selectable-text PDF or DOCX resume",
            "rationale": parse_warning or "Almost no selectable text was extracted from your document.",
            "evidence": f"Detected {word_count} extractable words across {page_count} page(s) (status: {parse_status}).",
            "action": "Export your resume directly from Word, Google Docs, or LaTeX as a text-selectable PDF or .docx file rather than a scanned image.",
        })

    # Missing required vs standard/preferred skills
    required_missing = [s for s in missing_skills if s["importance"] == "required"]
    other_missing = [s for s in missing_skills if s["importance"] != "required"]

    if required_missing:
        names = [s["skill_name"] for s in required_missing[:6]]
        suggestions.append({
            "priority": "high",
            "category": "Core Skill Gaps",
            "title": f"Address high-priority skills requested for {role_label}",
            "rationale": "These skills appear in the primary requirements section of the job description but were not found in your resume.",
            "evidence": f"Missing required skills ({len(required_missing)}): {', '.join(names)}.",
            "action": (
                "If you genuinely have experience with any of these tools or practices, weave them into specific experience "
                "or project bullets with concrete outcomes. Never add skills you do not possess; for genuine gaps, consider "
                "highlighting adjacent transferable work or building a verifiable project."
            ),
        })

    if other_missing:
        by_cat: dict[str, list[str]] = {}
        for item in other_missing:
            by_cat.setdefault(item["category"], []).append(item["skill_name"])
        summary_parts = [f"{cat}: {', '.join(vals[:4])}" for cat, vals in list(by_cat.items())[:3]]
        suggestions.append({
            "priority": "high" if not required_missing else "medium",
            "category": "Missing Job-Description Skills",
            "title": "Review additional skills mentioned in the posting",
            "rationale": "Aligning terminology for skills you already practice helps both human reviewers and search filters recognize your fit.",
            "evidence": f"Not detected on resume ({len(other_missing)}): {'; '.join(summary_parts)}.",
            "action": (
                "Check whether you used an informal alias or omitted an existing skill you actually applied. "
                "Add only truthful skills supported by real projects, coursework, or employment."
            ),
        })

    # Missing high-signal domain keywords
    if missing_keywords:
        top_missing_kw = missing_keywords[:8]
        suggestions.append({
            "priority": "medium",
            "category": "Keyword Alignment",
            "title": "Mirror authentic role terminology where relevant",
            "rationale": "The job description repeatedly emphasizes domain terms that do not currently appear in your resume.",
            "evidence": f"Absent posting keywords: {', '.join(top_missing_kw)}.",
            "action": (
                "Where your real responsibilities overlap with these concepts, revise vague phrasing to use the clearer "
                "industry phrasing used in the role description without keyword stuffing."
            ),
        })

    # Quantified achievements
    metrics = metadata.get("metrics") or {}
    quantified_count = int(metrics.get("quantified_bullet_count") or 0)
    bullet_count = int(metrics.get("bullet_count") or 0)
    if parse_status not in {"scanned_pdf", "empty"} and quantified_count < 3:
        suggestions.append({
            "priority": "high" if quantified_count == 0 else "medium",
            "category": "Measurable Impact",
            "title": "Strengthen experience bullets with real, measurable outcomes",
            "rationale": "Concrete metrics show the scale and real-world impact of your work far better than duty lists.",
            "evidence": f"Detected {quantified_count} quantified statement(s) across {bullet_count} bullet point(s).",
            "action": (
                "Revise 3-5 key accomplishments using truthful numbers you can defend in an interview "
                "(e.g., percentage latency reduction, hours saved per week, users supported, test coverage raised, or team size)."
            ),
        })

    # Section completeness & contact checks
    sections = metadata.get("sections") or {}
    contact = metadata.get("contact") or {}
    missing_core = [
        label
        for key, label in (("experience", "Work Experience"), ("skills", "Technical Skills"), ("education", "Education"))
        if not sections.get(key)
    ]
    if parse_status not in {"scanned_pdf", "empty"} and missing_core:
        suggestions.append({
            "priority": "high",
            "category": "Section Structure",
            "title": f"Add clear standard headings ({', '.join(missing_core)})",
            "rationale": "Standard section headings make it quick for recruiters and automated parsers to locate your qualifications.",
            "evidence": f"Core headings not detected: {', '.join(missing_core)}.",
            "action": "Use plain, single-line section headings (e.g., 'Work Experience', 'Skills', 'Education') rather than decorative icons or split text boxes.",
        })

    if parse_status not in {"scanned_pdf", "empty"} and not contact.get("email"):
        suggestions.append({
            "priority": "medium",
            "category": "Contact Visibility",
            "title": "Ensure contact information is in plain selectable text",
            "rationale": "Recruiters need an immediately reachable email and professional profile link.",
            "evidence": "No email address was detected in extracted resume text.",
            "action": "Place your email address, phone number, and LinkedIn/GitHub URLs as standard text near the top of page 1.",
        })

    # Formatting & length balance
    if parse_status not in {"scanned_pdf", "empty"}:
        if word_count < 200:
            suggestions.append({
                "priority": "medium",
                "category": "Formatting & Depth",
                "title": "Expand thin project and role descriptions with concrete evidence",
                "rationale": "Very brief resumes often omit context, architecture decisions, and tools that substantiate your skills.",
                "evidence": f"Resume contains approximately {word_count} words across {page_count} page(s).",
                "action": "Add 2-4 concise, result-focused bullets under each recent role or project explaining what you built, how you built it, and the verified outcome.",
            })
        elif word_count > 1200 or page_count > 2:
            suggestions.append({
                "priority": "low",
                "category": "Formatting & Conciseness",
                "title": "Tighten resume length to prioritize role-relevant details",
                "rationale": "Longer resumes can bury your strongest role-relevant accomplishments.",
                "evidence": f"Resume contains {word_count} words across {page_count} page(s).",
                "action": "Trim older or unrelated details and lead with the most relevant experience, skills, and measurable achievements for this role.",
            })

    # Highlight transferable skills already on the resume
    if extra_skills:
        top_extras = [s["skill_name"] for s in extra_skills[:5]]
        suggestions.append({
            "priority": "low",
            "category": "Positioning Strengths",
            "title": "Highlight your additional relevant strengths strategically",
            "rationale": "Your resume demonstrates additional verified skills beyond those explicitly listed in the posting.",
            "evidence": f"Additional detected strengths: {', '.join(top_extras)}.",
            "action": "Keep the most relevant complementary skills visible, and de-emphasize unrelated tools so the core skills requested by the posting stand out first.",
        })

    if not suggestions:
        suggestions.append({
            "priority": "low",
            "category": "Final Polish",
            "title": "Your resume aligns strongly—focus on tailored narrative impact",
            "rationale": "Core skills, keywords, and section structure are already well represented.",
            "evidence": "No major structural or skill alignment gaps were detected.",
            "action": "Before submitting, verify that your top 3 bullets directly mirror the highest-priority responsibilities of the role and proofread dates and links.",
        })

    priority_order = {"high": 0, "medium": 1, "low": 2}
    suggestions.sort(key=lambda item: priority_order.get(item["priority"], 3))
    return suggestions


class JobMatchAnalyzer:
    """Service orchestrating transparent skill, keyword, TF-IDF, and structure analysis."""

    def __init__(self, skill_extractor: SkillExtractor | None = None) -> None:
        self.skill_extractor = skill_extractor or SkillExtractor()

    def analyze(
        self,
        *,
        resume_text: str,
        resume_metadata: dict[str, Any],
        resume_skills: list[DetectedSkill] | None,
        job_description: str,
        job_title: str | None = None,
        company_name: str | None = None,
        word_count: int = 0,
        page_count: int = 1,
        parse_status: str = "parsed",
        parse_warning: str | None = None,
    ) -> AnalysisOutput:
        """Compare a parsed resume against a job description and return full transparent metrics."""
        effective_resume_skills = (
            resume_skills if resume_skills is not None else self.skill_extractor.extract(resume_text)
        )
        resume_skill_map = {s.name: s for s in effective_resume_skills}
        jd_skill_map = self.skill_extractor.extract_with_importance(job_description)

        skills_comparison: list[dict[str, Any]] = []
        matched_count = 0
        missing_count = 0
        weighted_hits = 0.0
        weighted_total = 0.0
        importance_weights = {"required": 1.35, "standard": 1.0, "preferred": 0.75}

        category_stats: dict[str, dict[str, int]] = {}

        for skill_name, (jd_skill, importance) in jd_skill_map.items():
            in_resume = skill_name in resume_skill_map
            status = "matched" if in_resume else "missing"
            weight = importance_weights.get(importance, 1.0)
            weighted_total += weight

            cat_entry = category_stats.setdefault(jd_skill.category, {"matched": 0, "missing": 0})
            if in_resume:
                matched_count += 1
                weighted_hits += weight
                cat_entry["matched"] += 1
            else:
                missing_count += 1
                cat_entry["missing"] += 1

            skills_comparison.append({
                "skill_name": skill_name,
                "category": jd_skill.category,
                "status": status,
                "in_resume": in_resume,
                "in_job_description": True,
                "importance": importance,
            })

        # Skills present on resume but not mentioned in JD
        for skill_name, res_skill in resume_skill_map.items():
            if skill_name not in jd_skill_map:
                skills_comparison.append({
                    "skill_name": skill_name,
                    "category": res_skill.category,
                    "status": "extra_resume",
                    "in_resume": True,
                    "in_job_description": False,
                    "importance": "standard",
                })

        jd_skill_count = len(jd_skill_map)
        if jd_skill_count > 0 and weighted_total > 0:
            skill_match_score = round((weighted_hits / weighted_total) * 100.0, 1)
        else:
            skill_match_score = 0.0

        # Keyword coverage analysis
        jd_keywords = _extract_jd_keywords(job_description, limit=24)
        resume_lower = (resume_text or "").lower()
        matched_keywords = [kw for kw in jd_keywords if _keyword_present(kw, resume_lower)]
        missing_keywords = [kw for kw in jd_keywords if kw not in matched_keywords]
        coverage_ratio = (len(matched_keywords) / len(jd_keywords)) if jd_keywords else 0.0
        keyword_coverage_score = round(coverage_ratio * 100.0, 1)

        # TF-IDF + local conceptual semantic relevance
        semantic_res = compute_semantic_match(resume_text, job_description)
        raw_cosine = semantic_res.raw_tfidf_cosine
        text_similarity_score = semantic_res.blended_relevance_score

        # Resume section & evidence completeness
        effective_word_count = word_count or len(re.findall(r"[A-Za-z0-9+#.-]+", resume_text or ""))
        section_score, section_feedback = _evaluate_sections(
            metadata=resume_metadata or {},
            word_count=effective_word_count,
            page_count=page_count,
            detected_skill_count=len(resume_skill_map),
            parse_status=parse_status,
        )

        # Transparent weighted overall score
        if jd_skill_count > 0:
            weights = {
                "skill_match": 0.50,
                "keyword_coverage": 0.20,
                "text_similarity": 0.20,
                "section_completeness": 0.10,
            }
            formula_text = (
                "Overall Match = 50% Skill Alignment + 20% Keyword Coverage + "
                "20% Contextual Relevance (TF-IDF) + 10% Structure & Evidence"
            )
        else:
            weights = {
                "skill_match": 0.00,
                "keyword_coverage": 0.50,
                "text_similarity": 0.35,
                "section_completeness": 0.15,
            }
            formula_text = (
                "No taxonomy skills were detected in this job description, so weights adjusted transparently: "
                "50% Keyword Coverage + 35% Contextual Relevance (TF-IDF) + 15% Structure & Evidence"
            )

        overall_score = round(
            (skill_match_score * weights["skill_match"])
            + (keyword_coverage_score * weights["keyword_coverage"])
            + (text_similarity_score * weights["text_similarity"])
            + (section_score * weights["section_completeness"]),
            1,
        )

        if parse_status in {"empty", "scanned_pdf"} and effective_word_count < 10:
            overall_score = 0.0
            skill_match_score = 0.0
            keyword_coverage_score = 0.0
            text_similarity_score = 0.0

        components = [
            {
                "key": "skill_match",
                "label": "Skill Alignment",
                "weight_pct": int(round(weights["skill_match"] * 100)),
                "score": skill_match_score,
                "weighted_points": round(skill_match_score * weights["skill_match"], 1),
                "detail": (
                    f"{matched_count} of {jd_skill_count} detected job-description skills matched (required skills weighted 1.35x, preferred 0.75x)."
                    if jd_skill_count > 0
                    else "No structured taxonomy skills were detected in the job description."
                ),
            },
            {
                "key": "keyword_coverage",
                "label": "Keyword Coverage",
                "weight_pct": int(round(weights["keyword_coverage"] * 100)),
                "score": keyword_coverage_score,
                "weighted_points": round(keyword_coverage_score * weights["keyword_coverage"], 1),
                "detail": f"{len(matched_keywords)} of {len(jd_keywords)} high-signal posting keywords appeared in the resume.",
            },
            {
                "key": "text_similarity",
                "label": "Semantic & TF-IDF Relevance",
                "weight_pct": int(round(weights["text_similarity"] * 100)),
                "score": text_similarity_score,
                "weighted_points": round(text_similarity_score * weights["text_similarity"], 1),
                "detail": (
                    f"Blends 60% TF-IDF cosine ({raw_cosine:.3f} → {semantic_res.tfidf_score}%) "
                    f"with 40% conceptual capability overlap ({semantic_res.concept_overlap_score}% across "
                    f"{len(semantic_res.matched_concepts)}/{len(semantic_res.matched_concepts) + len(semantic_res.missing_concepts)} capability clusters)."
                ),
            },
            {
                "key": "section_completeness",
                "label": "Structure & Evidence",
                "weight_pct": int(round(weights["section_completeness"] * 100)),
                "score": section_score,
                "weighted_points": round(section_score * weights["section_completeness"], 1),
                "detail": "Evaluates standard section headings, selectable contact details, and measurable impact statements.",
            },
        ]

        category_breakdown = []
        for cat, counts in sorted(category_stats.items()):
            total = counts["matched"] + counts["missing"]
            pct = round((counts["matched"] / total) * 100.0, 1) if total else 0.0
            category_breakdown.append({
                "category": cat,
                "matched": counts["matched"],
                "missing": counts["missing"],
                "total": total,
                "coverage_pct": pct,
            })

        score_explanation = {
            "formula": formula_text,
            "weights": weights,
            "components": components,
            "raw_cosine_similarity": raw_cosine,
            "tfidf_score": semantic_res.tfidf_score,
            "concept_overlap_score": semantic_res.concept_overlap_score,
            "matched_concepts": semantic_res.matched_concepts,
            "missing_concepts": semantic_res.missing_concepts,
            "disclaimer": METHODOLOGY_DISCLAIMER,
            "limitations": METHODOLOGY_LIMITATIONS,
        }

        keyword_analysis = {
            "jd_keywords": jd_keywords,
            "matched_keywords": matched_keywords,
            "missing_keywords": missing_keywords,
            "coverage_ratio": round(coverage_ratio, 4),
            "coverage_pct": keyword_coverage_score,
            "category_breakdown": category_breakdown,
        }

        missing_skill_rows = [s for s in skills_comparison if s["status"] == "missing"]
        extra_skill_rows = [s for s in skills_comparison if s["status"] == "extra_resume"]

        suggestions = _build_suggestions(
            parse_status=parse_status,
            parse_warning=parse_warning,
            missing_skills=missing_skill_rows,
            extra_skills=extra_skill_rows,
            missing_keywords=missing_keywords,
            metadata=resume_metadata or {},
            word_count=effective_word_count,
            page_count=page_count,
            job_title=job_title,
        )

        return AnalysisOutput(
            overall_score=overall_score,
            skill_match_score=skill_match_score,
            keyword_coverage_score=keyword_coverage_score,
            text_similarity_score=text_similarity_score,
            section_completeness_score=section_score,
            matched_skill_count=matched_count,
            missing_skill_count=missing_count,
            jd_skill_count=jd_skill_count,
            skills_comparison=skills_comparison,
            score_explanation=score_explanation,
            keyword_analysis=keyword_analysis,
            section_feedback=section_feedback,
            suggestions=suggestions,
        )
