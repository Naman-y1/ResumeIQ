"""Transparent match score calculation, limitations notice, and ethical suggestion tests."""

from __future__ import annotations

from app.services.analyzer import JobMatchAnalyzer
from app.services.parser import parse_resume_file
from tests.conftest import SAMPLE_JOB_DESCRIPTION, SAMPLE_SYNTHETIC_RESUME_TEXT, make_pdf_bytes


def test_transparent_formula_and_score_differentiation(tmp_path):
    pdf_path = tmp_path / "aligned.pdf"
    pdf_path.write_bytes(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT))
    parsed_aligned = parse_resume_file(pdf_path, "pdf")

    unrelated_text = (
        "Pat Jordan\n"
        "pat@example.test\n\n"
        "Work Experience\n"
        "Store Associate - Retail Mart (2022 - 2024)\n"
        "- Assisted customers at checkout and organized store displays.\n\n"
        "Education\n"
        "High School Diploma\n"
    )
    pdf_unrelated = tmp_path / "unrelated.pdf"
    pdf_unrelated.write_bytes(make_pdf_bytes(unrelated_text))
    parsed_unrelated = parse_resume_file(pdf_unrelated, "pdf")

    analyzer = JobMatchAnalyzer()
    strong_out = analyzer.analyze(
        resume_text=parsed_aligned.raw_text,
        resume_metadata=parsed_aligned.metadata,
        resume_skills=None,
        job_description=SAMPLE_JOB_DESCRIPTION,
        job_title="Senior Python Backend Engineer",
        company_name="Example Corp",
        word_count=parsed_aligned.word_count,
        page_count=parsed_aligned.page_count,
        parse_status=parsed_aligned.parse_status,
    )
    weak_out = analyzer.analyze(
        resume_text=parsed_unrelated.raw_text,
        resume_metadata=parsed_unrelated.metadata,
        resume_skills=None,
        job_description=SAMPLE_JOB_DESCRIPTION,
        job_title="Senior Python Backend Engineer",
        company_name="Example Corp",
        word_count=parsed_unrelated.word_count,
        page_count=parsed_unrelated.page_count,
        parse_status=parsed_unrelated.parse_status,
    )

    assert strong_out.overall_score > weak_out.overall_score + 35.0
    assert strong_out.matched_skill_count >= 8
    assert strong_out.missing_skill_count >= 2

    # Exact weighted formula verification (50/20/20/10)
    expected = round(
        strong_out.skill_match_score * 0.50
        + strong_out.keyword_coverage_score * 0.20
        + strong_out.text_similarity_score * 0.20
        + strong_out.section_completeness_score * 0.10,
        1,
    )
    assert strong_out.overall_score == expected

    # Non-ATS disclaimer & ethical recommendations verified
    disclaimer = strong_out.score_explanation["disclaimer"].lower()
    assert "not an official applicant tracking system" in disclaimer
    assert "does not predict hiring" in disclaimer

    suggestion_text = " ".join(s["action"].lower() for s in strong_out.suggestions)
    assert "never" in suggestion_text or "truthful" in suggestion_text


def test_empty_resume_scores_zero_with_readability_suggestion():
    analyzer = JobMatchAnalyzer()
    out = analyzer.analyze(
        resume_text="",
        resume_metadata={},
        resume_skills=[],
        job_description=SAMPLE_JOB_DESCRIPTION,
        word_count=0,
        page_count=1,
        parse_status="scanned_pdf",
        parse_warning="Image-only PDF detected.",
    )
    assert out.overall_score == 0.0
    assert any(s["category"] == "Document Readability" for s in out.suggestions)
