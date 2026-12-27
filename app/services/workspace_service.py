"""Workspace orchestration service keeping database transactions and business logic out of routes."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models.analysis import APPLICATION_STATUSES, Analysis, AnalysisSkill
from app.models.resume import ExtractedSkill, Resume
from app.models.user import User, UserCustomSkill, utcnow
from app.services.analyzer import JobMatchAnalyzer
from app.services.ocr import get_ocr_provider
from app.services.parser import build_metadata_from_text, parse_resume_file
from app.services.skill_extractor import DetectedSkill, SkillExtractor
from app.services.skill_taxonomy import INDUSTRY_TAXONOMY_PACKS
from app.utils.file_validation import delete_stored_file, resolve_safe_upload_path, validate_and_store_resume


def get_user_extra_taxonomy(user: User | None) -> list[dict[str, Any]]:
    """Return all user-defined and industry-pack taxonomy entries for ``user``."""
    if user is None:
        return []
    rows = UserCustomSkill.query.filter_by(user_id=user.id).all()
    return [row.to_taxonomy_entry() for row in rows]


def ingest_uploaded_resume(
    *,
    user: User,
    file_storage: FileStorage | None,
    upload_folder: str | Path,
    max_bytes: int,
    ocr_provider_name: str | None = None,
    taxonomy_path: str | None = None,
) -> Resume:
    """Validate, securely store, parse, and persist a resume with extracted skills."""
    validated = validate_and_store_resume(
        file_storage=file_storage,
        upload_folder=upload_folder,
        max_bytes=max_bytes,
    )

    try:
        parsed = parse_resume_file(
            file_path=validated.storage_path,
            file_extension=validated.file_extension,
            ocr_provider_name=ocr_provider_name,
        )
        extractor = SkillExtractor(
            custom_taxonomy_path=taxonomy_path or None,
            extra_entries=get_user_extra_taxonomy(user),
        )
        detected_skills = extractor.extract(parsed.raw_text)

        resume = Resume(
            user_id=user.id,
            original_filename=validated.original_filename,
            stored_filename=validated.stored_filename,
            file_extension=validated.file_extension,
            mime_type=validated.mime_type,
            file_size_bytes=validated.file_size_bytes,
            file_sha256=validated.file_sha256,
            page_count=parsed.page_count,
            word_count=parsed.word_count,
            parse_status=parsed.parse_status,
            parse_warning=parsed.parse_warning,
            extracted_text=parsed.raw_text,
            parsed_metadata_json=parsed.metadata,
        )
        db.session.add(resume)
        db.session.flush()

        for skill in detected_skills:
            db.session.add(
                ExtractedSkill(
                    resume_id=resume.id,
                    skill_name=skill.name,
                    category=skill.category,
                    matched_alias=skill.matched_alias,
                    frequency=skill.frequency,
                )
            )

        db.session.commit()
        return resume
    except Exception:
        db.session.rollback()
        delete_stored_file(upload_folder, validated.stored_filename)
        raise


def update_resume_extracted_text(
    *,
    resume: Resume,
    user: User,
    corrected_text: str,
    taxonomy_path: str | None = None,
    parse_status: str = "reviewed",
    parse_warning: str | None = None,
) -> Resume:
    """Save user-reviewed or OCR-corrected text and re-run factual metadata & skill extraction."""
    existing_layout = (resume.parsed_metadata_json or {}).get("layout_diagnostics") or {}
    word_count, metadata = build_metadata_from_text(
        raw_text=corrected_text,
        page_count=max(resume.page_count, 1),
        layout_diagnostics=existing_layout,
    )

    extractor = SkillExtractor(
        custom_taxonomy_path=taxonomy_path or None,
        extra_entries=get_user_extra_taxonomy(user),
    )
    detected_skills = extractor.extract(corrected_text)

    resume.extracted_text = corrected_text
    resume.word_count = word_count
    resume.parsed_metadata_json = metadata
    resume.parse_status = parse_status if word_count >= 5 else "empty"
    resume.parse_warning = parse_warning if word_count >= 5 else "Corrected text is too short (fewer than 5 words)."

    ExtractedSkill.query.filter_by(resume_id=resume.id).delete()
    db.session.flush()

    for skill in detected_skills:
        db.session.add(
            ExtractedSkill(
                resume_id=resume.id,
                skill_name=skill.name,
                category=skill.category,
                matched_alias=skill.matched_alias,
                frequency=skill.frequency,
            )
        )

    db.session.commit()
    return resume


def retry_resume_ocr(
    *,
    resume: Resume,
    user: User,
    upload_folder: str | Path,
    ocr_provider_name: str | None = None,
    taxonomy_path: str | None = None,
) -> tuple[bool, str]:
    """Attempt OCR recovery on a stored PDF resume using the configured OCRProvider."""
    if resume.file_extension.lower() != "pdf":
        return False, "OCR retry is only supported for PDF resumes."

    provider = get_ocr_provider(ocr_provider_name)
    if not provider.is_available():
        return (
            False,
            "No OCR provider is active (OCR_PROVIDER=none or pytesseract unavailable). "
            "You can still paste or correct extracted text manually in the review box below.",
        )

    safe_path = resolve_safe_upload_path(upload_folder, resume.stored_filename)
    if not safe_path.exists():
        return False, "Stored PDF file could not be found on disk."

    ocr_res = provider.extract_text_from_pdf(safe_path)
    if not ocr_res.used or not ocr_res.text.strip():
        return False, ocr_res.note or "OCR ran but could not detect readable text."

    update_resume_extracted_text(
        resume=resume,
        user=user,
        corrected_text=ocr_res.text,
        taxonomy_path=taxonomy_path,
        parse_status="ocr_used",
        parse_warning=f"Text extracted via {ocr_res.provider_name} OCR. Review and edit any OCR typos below.",
    )
    return True, f"Recovered text via {ocr_res.provider_name} OCR. Review the detected text and skills below."


def create_job_analysis(
    *,
    user: User,
    resume: Resume,
    job_description: str,
    job_title: str | None = None,
    company_name: str | None = None,
    job_url: str | None = None,
    taxonomy_path: str | None = None,
) -> Analysis:
    """Run transparent job-match analysis and persist normalized results."""
    extractor = SkillExtractor(
        custom_taxonomy_path=taxonomy_path or None,
        extra_entries=get_user_extra_taxonomy(user),
    )
    analyzer = JobMatchAnalyzer(skill_extractor=extractor)

    # Re-extract against current user taxonomy so newly added custom skills apply immediately
    resume_skills = extractor.extract(resume.extracted_text or "")

    output = analyzer.analyze(
        resume_text=resume.extracted_text or "",
        resume_metadata=resume.parsed_metadata_json or {},
        resume_skills=resume_skills,
        job_description=job_description,
        job_title=job_title,
        company_name=company_name,
        word_count=resume.word_count,
        page_count=resume.page_count,
        parse_status=resume.parse_status,
        parse_warning=resume.parse_warning,
    )

    analysis = Analysis(
        user_id=user.id,
        resume_id=resume.id,
        job_title=job_title,
        company_name=company_name,
        job_url=job_url,
        job_description=job_description,
        application_status="saved",
        overall_score=output.overall_score,
        skill_match_score=output.skill_match_score,
        keyword_coverage_score=output.keyword_coverage_score,
        text_similarity_score=output.text_similarity_score,
        section_completeness_score=output.section_completeness_score,
        matched_skill_count=output.matched_skill_count,
        missing_skill_count=output.missing_skill_count,
        jd_skill_count=output.jd_skill_count,
        score_explanation_json=output.score_explanation,
        keyword_analysis_json=output.keyword_analysis,
        section_feedback_json=output.section_feedback,
        suggestions_json=output.suggestions,
    )
    db.session.add(analysis)
    db.session.flush()

    for row in output.skills_comparison:
        db.session.add(
            AnalysisSkill(
                analysis_id=analysis.id,
                skill_name=row["skill_name"],
                category=row["category"],
                status=row["status"],
                in_resume=row["in_resume"],
                in_job_description=row["in_job_description"],
                importance=row["importance"],
            )
        )

    db.session.commit()
    return analysis


def compare_resume_versions(
    *,
    user: User,
    resume_before: Resume,
    resume_after: Resume,
    job_description: str,
    job_title: str | None = None,
    company_name: str | None = None,
    taxonomy_path: str | None = None,
) -> dict[str, Any]:
    """Compare two resume versions side-by-side against the same job description."""
    extractor = SkillExtractor(
        custom_taxonomy_path=taxonomy_path or None,
        extra_entries=get_user_extra_taxonomy(user),
    )
    analyzer = JobMatchAnalyzer(skill_extractor=extractor)

    out_a = analyzer.analyze(
        resume_text=resume_before.extracted_text or "",
        resume_metadata=resume_before.parsed_metadata_json or {},
        resume_skills=extractor.extract(resume_before.extracted_text or ""),
        job_description=job_description,
        job_title=job_title,
        company_name=company_name,
        word_count=resume_before.word_count,
        page_count=resume_before.page_count,
        parse_status=resume_before.parse_status,
        parse_warning=resume_before.parse_warning,
    )
    out_b = analyzer.analyze(
        resume_text=resume_after.extracted_text or "",
        resume_metadata=resume_after.parsed_metadata_json or {},
        resume_skills=extractor.extract(resume_after.extracted_text or ""),
        job_description=job_description,
        job_title=job_title,
        company_name=company_name,
        word_count=resume_after.word_count,
        page_count=resume_after.page_count,
        parse_status=resume_after.parse_status,
        parse_warning=resume_after.parse_warning,
    )

    matched_a = {s["skill_name"] for s in out_a.skills_comparison if s["status"] == "matched"}
    matched_b = {s["skill_name"] for s in out_b.skills_comparison if s["status"] == "matched"}
    missing_b = {s["skill_name"] for s in out_b.skills_comparison if s["status"] == "missing"}

    gained_skills = sorted(matched_b - matched_a)
    dropped_skills = sorted(matched_a - matched_b)
    retained_skills = sorted(matched_a & matched_b)
    still_missing = sorted(missing_b)

    quant_a = int(((resume_before.parsed_metadata_json or {}).get("metrics") or {}).get("quantified_bullet_count", 0))
    quant_b = int(((resume_after.parsed_metadata_json or {}).get("metrics") or {}).get("quantified_bullet_count", 0))

    deltas = {
        "overall": round(out_b.overall_score - out_a.overall_score, 1),
        "skill_match": round(out_b.skill_match_score - out_a.skill_match_score, 1),
        "keyword_coverage": round(out_b.keyword_coverage_score - out_a.keyword_coverage_score, 1),
        "text_similarity": round(out_b.text_similarity_score - out_a.text_similarity_score, 1),
        "section_completeness": round(out_b.section_completeness_score - out_a.section_completeness_score, 1),
        "quantified_bullets": quant_b - quant_a,
    }

    winner = "after" if deltas["overall"] > 0.2 else ("before" if deltas["overall"] < -0.2 else "tie")

    chart_data = {
        "labels": ["Overall Match", "Skill Alignment", "Keyword Coverage", "Semantic / TF-IDF", "Structure"],
        "before_label": resume_before.original_filename[:26],
        "after_label": resume_after.original_filename[:26],
        "before_scores": [
            out_a.overall_score,
            out_a.skill_match_score,
            out_a.keyword_coverage_score,
            out_a.text_similarity_score,
            out_a.section_completeness_score,
        ],
        "after_scores": [
            out_b.overall_score,
            out_b.skill_match_score,
            out_b.keyword_coverage_score,
            out_b.text_similarity_score,
            out_b.section_completeness_score,
        ],
    }

    return {
        "resume_before": resume_before,
        "resume_after": resume_after,
        "before": out_a,
        "after": out_b,
        "deltas": deltas,
        "winner": winner,
        "gained_skills": gained_skills,
        "dropped_skills": dropped_skills,
        "retained_skills": retained_skills,
        "still_missing": still_missing,
        "quant_before": quant_a,
        "quant_after": quant_b,
        "chart_data": chart_data,
    }


def update_analysis_tracking(
    *,
    analysis: Analysis,
    application_status: str,
    job_url: str | None,
    follow_up_date: date | None,
    application_notes: str | None,
) -> Analysis:
    """Update job application pipeline status and notes on an owned Analysis."""
    previous_status = analysis.application_status
    analysis.application_status = application_status
    analysis.job_url = job_url
    analysis.follow_up_date = follow_up_date
    analysis.application_notes = application_notes

    if application_status == "applied" and previous_status != "applied" and analysis.applied_at is None:
        analysis.applied_at = utcnow()
    elif application_status == "saved":
        analysis.applied_at = None

    db.session.commit()
    return analysis


def get_tracker_summary(
    user: User,
    status_filter: str = "",
    search_query: str = "",
) -> dict[str, Any]:
    """Build status counts and filtered analyses list for the Job Application Tracker."""
    all_user_analyses = (
        Analysis.query.filter_by(user_id=user.id)
        .order_by(Analysis.created_at.desc())
        .all()
    )

    counts = {key: 0 for key, _ in APPLICATION_STATUSES}
    for item in all_user_analyses:
        key = item.application_status or "saved"
        counts[key] = counts.get(key, 0) + 1

    filtered = all_user_analyses
    if status_filter and status_filter in counts:
        filtered = [a for a in filtered if (a.application_status or "saved") == status_filter]
    if search_query:
        q = search_query.lower()
        filtered = [
            a
            for a in filtered
            if q in (a.job_title or "").lower()
            or q in (a.company_name or "").lower()
            or q in (a.application_notes or "").lower()
        ]

    today = date.today()
    due_followups = [
        a
        for a in all_user_analyses
        if a.follow_up_date is not None
        and a.follow_up_date <= today
        and a.application_status not in {"rejected", "archived", "offer"}
    ]

    return {
        "counts": counts,
        "total": len(all_user_analyses),
        "items": filtered,
        "due_followups": due_followups,
        "statuses": APPLICATION_STATUSES,
    }


def activate_industry_pack(user: User, pack_key: str) -> int:
    """Install all skills from a prebuilt industry taxonomy pack for the user."""
    pack = INDUSTRY_TAXONOMY_PACKS.get(pack_key)
    if not pack:
        return 0

    existing_names = {
        row.skill_name.lower()
        for row in UserCustomSkill.query.filter_by(user_id=user.id).all()
    }
    added = 0
    for item in pack["skills"]:
        if item["name"].lower() in existing_names:
            continue
        db.session.add(
            UserCustomSkill(
                user_id=user.id,
                skill_name=item["name"],
                category=item["category"],
                aliases_json=item["aliases"],
                pack_name=pack_key,
            )
        )
        added += 1

    db.session.commit()
    return added


def remove_industry_pack(user: User, pack_key: str) -> int:
    """Remove all user custom skills previously added from ``pack_key``."""
    deleted = UserCustomSkill.query.filter_by(user_id=user.id, pack_name=pack_key).delete()
    db.session.commit()
    return int(deleted)


def delete_resume_with_file(resume: Resume, upload_folder: str | Path) -> None:
    """Delete a resume and its dependent records from DB, then remove private file on disk."""
    stored_filename = resume.stored_filename
    db.session.delete(resume)
    db.session.commit()
    delete_stored_file(upload_folder, stored_filename)


def delete_user_account_and_files(user: User, upload_folder: str | Path) -> None:
    """Permanently delete a user's account, all DB rows, and every stored resume file."""
    stored_files = [r.stored_filename for r in user.resumes]
    db.session.delete(user)
    db.session.commit()
    for fname in stored_files:
        delete_stored_file(upload_folder, fname)


def get_dashboard_summary(user: User) -> dict[str, Any]:
    """Assemble real backend metrics and chart series for the user's dashboard."""
    total_resumes = Resume.query.filter_by(user_id=user.id).count()
    total_analyses = Analysis.query.filter_by(user_id=user.id).count()

    recent_resumes = (
        Resume.query.filter_by(user_id=user.id)
        .order_by(Resume.created_at.desc())
        .limit(5)
        .all()
    )
    recent_analyses = (
        Analysis.query.filter_by(user_id=user.id)
        .order_by(Analysis.created_at.desc())
        .limit(6)
        .all()
    )

    latest_analysis = recent_analyses[0] if recent_analyses else None
    previous_analysis = recent_analyses[1] if len(recent_analyses) > 1 else None
    latest_score = round(latest_analysis.overall_score, 1) if latest_analysis else None
    score_delta = (
        round(latest_analysis.overall_score - previous_analysis.overall_score, 1)
        if latest_analysis and previous_analysis
        else None
    )

    all_scores = [
        row[0]
        for row in db.session.query(Analysis.overall_score)
        .filter(Analysis.user_id == user.id)
        .all()
    ]
    avg_score = round(sum(all_scores) / len(all_scores), 1) if all_scores else None
    best_score = round(max(all_scores), 1) if all_scores else None

    # Active application pipeline counts
    active_applications = (
        Analysis.query.filter(
            Analysis.user_id == user.id,
            Analysis.application_status.in_(["applied", "interview", "offer"]),
        ).count()
    )

    # Chronological last 10 analyses for progression line chart
    trend_rows = (
        Analysis.query.filter_by(user_id=user.id)
        .order_by(Analysis.created_at.desc())
        .limit(10)
        .all()
    )
    trend_rows.reverse()

    score_trend = {
        "labels": [
            (a.job_title or a.company_name or f"Analysis #{a.id}")[:22]
            for a in trend_rows
        ],
        "dates": [a.created_at.strftime("%b %d") for a in trend_rows],
        "overall": [round(a.overall_score, 1) for a in trend_rows],
        "skill_match": [round(a.skill_match_score, 1) for a in trend_rows],
        "keyword_coverage": [round(a.keyword_coverage_score, 1) for a in trend_rows],
    }

    # Aggregate skill category coverage across user's analyses
    cat_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"matched": 0, "missing": 0})
    skill_rows = (
        db.session.query(AnalysisSkill.category, AnalysisSkill.status)
        .join(Analysis, Analysis.id == AnalysisSkill.analysis_id)
        .filter(Analysis.user_id == user.id, AnalysisSkill.status.in_(["matched", "missing"]))
        .all()
    )
    for category, status in skill_rows:
        cat_counts[category][status] += 1

    category_summary = []
    for cat, counts in sorted(cat_counts.items(), key=lambda kv: -(kv[1]["matched"] + kv[1]["missing"])):
        total = counts["matched"] + counts["missing"]
        pct = round((counts["matched"] / total) * 100.0, 1) if total else 0.0
        category_summary.append({
            "category": cat,
            "matched": counts["matched"],
            "missing": counts["missing"],
            "total": total,
            "coverage_pct": pct,
        })

    # Top recurring missing skills across analyses
    missing_freq: dict[str, int] = defaultdict(int)
    missing_rows = (
        db.session.query(AnalysisSkill.skill_name)
        .join(Analysis, Analysis.id == AnalysisSkill.analysis_id)
        .filter(Analysis.user_id == user.id, AnalysisSkill.status == "missing")
        .all()
    )
    for (skill_name,) in missing_rows:
        missing_freq[skill_name] += 1
    top_missing_skills = sorted(missing_freq.items(), key=lambda kv: (-kv[1], kv[0]))[:6]

    return {
        "total_resumes": total_resumes,
        "total_analyses": total_analyses,
        "active_applications": active_applications,
        "latest_analysis": latest_analysis,
        "latest_score": latest_score,
        "score_delta": score_delta,
        "avg_score": avg_score,
        "best_score": best_score,
        "recent_resumes": recent_resumes,
        "recent_analyses": recent_analyses,
        "score_trend": score_trend,
        "category_summary": category_summary[:6],
        "top_missing_skills": [{"skill": k, "count": v} for k, v in top_missing_skills],
    }
