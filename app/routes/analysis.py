"""Job match analysis creation, comparison, tracking, detailed report, PDF export, history, and deletion."""

from __future__ import annotations

import io
import re

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from app.extensions import db, limiter
from app.models.analysis import APPLICATION_STATUSES, VALID_APPLICATION_STATUS_KEYS, Analysis
from app.models.resume import Resume
from app.services.bullet_coach import coach_resume_bullets
from app.services.report_generator import generate_analysis_pdf
from app.services.workspace_service import (
    compare_resume_versions,
    create_job_analysis,
    ingest_uploaded_resume,
    update_analysis_tracking,
)
from app.utils.file_validation import FileValidationError
from app.utils.security import escape_like_pattern, get_owned_record_or_abort
from app.utils.validators import (
    validate_job_description,
    validate_optional_http_url,
    validate_optional_iso_date,
    validate_optional_short_text,
)

analysis_bp = Blueprint("analysis", __name__, url_prefix="/analyses")


@analysis_bp.route("/new", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per minute", methods=["POST"])
def new_analysis():
    resumes = (
        Resume.query.filter_by(user_id=current_user.id)
        .order_by(Resume.created_at.desc())
        .all()
    )
    selected_resume_id = request.args.get("resume_id", type=int)
    if selected_resume_id and not any(r.id == selected_resume_id for r in resumes):
        selected_resume_id = None
    if selected_resume_id is None and resumes:
        selected_resume_id = resumes[0].id

    form_data = {
        "resume_id": str(selected_resume_id or ""),
        "job_title": "",
        "company_name": "",
        "job_url": "",
        "job_description": "",
    }
    errors: dict[str, str] = {}

    if request.method == "POST":
        raw_resume_id = request.form.get("resume_id", "").strip()
        job_title, title_err = validate_optional_short_text(request.form.get("job_title", ""), "Job title", 150)
        company_name, company_err = validate_optional_short_text(request.form.get("company_name", ""), "Company name", 150)
        job_url, url_err = validate_optional_http_url(request.form.get("job_url", ""), "Job posting URL")
        job_description, jd_err = validate_job_description(request.form.get("job_description", ""))
        uploaded_file = request.files.get("resume_file")
        has_inline_upload = bool(uploaded_file and (uploaded_file.filename or "").strip())

        form_data = {
            "resume_id": raw_resume_id,
            "job_title": job_title or "",
            "company_name": company_name or "",
            "job_url": job_url or "",
            "job_description": job_description,
        }

        if title_err:
            errors["job_title"] = title_err
        if company_err:
            errors["company_name"] = company_err
        if url_err:
            errors["job_url"] = url_err
        if jd_err:
            errors["job_description"] = jd_err

        target_resume: Resume | None = None

        if not has_inline_upload:
            if not raw_resume_id:
                errors["resume"] = "Select an existing resume or upload a new PDF/DOCX file."
            else:
                try:
                    rid = int(raw_resume_id)
                except ValueError:
                    errors["resume"] = "Invalid resume selection."
                else:
                    candidate = db.session.get(Resume, rid)
                    if candidate is None or candidate.user_id != current_user.id:
                        errors["resume"] = "Selected resume was not found in your account."
                    else:
                        target_resume = candidate

        if not errors and has_inline_upload:
            try:
                target_resume = ingest_uploaded_resume(
                    user=current_user,
                    file_storage=uploaded_file,
                    upload_folder=current_app.config["UPLOAD_FOLDER"],
                    max_bytes=current_app.config["MAX_CONTENT_LENGTH"],
                    ocr_provider_name=current_app.config.get("OCR_PROVIDER"),
                    taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
                )
            except FileValidationError as exc:
                errors["resume"] = str(exc)

        if not errors and target_resume is not None:
            analysis = create_job_analysis(
                user=current_user,
                resume=target_resume,
                job_title=job_title,
                company_name=company_name,
                job_url=job_url,
                job_description=job_description,
                taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
            )
            flash("Job match analysis complete.", "success")
            return redirect(url_for("analysis.detail", analysis_id=analysis.id))

    return render_template(
        "analysis/new.html",
        resumes=resumes,
        form_data=form_data,
        errors=errors,
    )


@analysis_bp.route("/compare", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per minute", methods=["POST"])
def compare():
    """Compare two uploaded resume versions (Before vs. After) against the same job description."""
    resumes = (
        Resume.query.filter_by(user_id=current_user.id)
        .order_by(Resume.created_at.desc())
        .all()
    )
    saved_analyses = (
        Analysis.query.filter_by(user_id=current_user.id)
        .order_by(Analysis.created_at.desc())
        .limit(15)
        .all()
    )

    prefill_analysis_id = request.args.get("from_analysis_id", type=int)
    prefill_analysis = None
    if prefill_analysis_id:
        candidate = db.session.get(Analysis, prefill_analysis_id)
        if candidate is not None and candidate.user_id == current_user.id:
            prefill_analysis = candidate

    form_data = {
        "resume_before_id": str(resumes[1].id) if len(resumes) >= 2 else (str(resumes[0].id) if resumes else ""),
        "resume_after_id": str(resumes[0].id) if resumes else "",
        "job_title": prefill_analysis.job_title or "" if prefill_analysis else "",
        "company_name": prefill_analysis.company_name or "" if prefill_analysis else "",
        "job_description": prefill_analysis.job_description if prefill_analysis else "",
    }
    errors: dict[str, str] = {}
    comparison = None

    if request.method == "POST":
        raw_before = request.form.get("resume_before_id", "").strip()
        raw_after = request.form.get("resume_after_id", "").strip()
        job_title, title_err = validate_optional_short_text(request.form.get("job_title", ""), "Job title", 150)
        company_name, company_err = validate_optional_short_text(request.form.get("company_name", ""), "Company name", 150)
        job_description, jd_err = validate_job_description(request.form.get("job_description", ""))

        form_data = {
            "resume_before_id": raw_before,
            "resume_after_id": raw_after,
            "job_title": job_title or "",
            "company_name": company_name or "",
            "job_description": job_description,
        }

        if title_err:
            errors["job_title"] = title_err
        if company_err:
            errors["company_name"] = company_err
        if jd_err:
            errors["job_description"] = jd_err

        resume_before = None
        resume_after = None

        try:
            bid = int(raw_before)
            cand_b = db.session.get(Resume, bid)
            if cand_b is None or cand_b.user_id != current_user.id:
                errors["resume_before_id"] = "Select a valid baseline resume from your account."
            else:
                resume_before = cand_b
        except ValueError:
            errors["resume_before_id"] = "Select a baseline ('Before') resume."

        try:
            aid = int(raw_after)
            cand_a = db.session.get(Resume, aid)
            if cand_a is None or cand_a.user_id != current_user.id:
                errors["resume_after_id"] = "Select a valid revised resume from your account."
            else:
                resume_after = cand_a
        except ValueError:
            errors["resume_after_id"] = "Select a revised ('After') resume."

        if resume_before is not None and resume_after is not None and resume_before.id == resume_after.id:
            errors["resume_after_id"] = "Choose two different resume versions to compare."

        if not errors and resume_before is not None and resume_after is not None:
            comparison = compare_resume_versions(
                user=current_user,
                resume_before=resume_before,
                resume_after=resume_after,
                job_description=job_description,
                job_title=job_title,
                company_name=company_name,
                taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
            )

    return render_template(
        "analysis/compare.html",
        resumes=resumes,
        saved_analyses=saved_analyses,
        form_data=form_data,
        errors=errors,
        comparison=comparison,
    )


@analysis_bp.get("/<int:analysis_id>")
@login_required
def detail(analysis_id: int):
    analysis = get_owned_record_or_abort(Analysis, analysis_id, current_user.id)

    matched_by_cat: dict[str, list] = {}
    missing_by_cat: dict[str, list] = {}
    extra_by_cat: dict[str, list] = {}

    for skill in analysis.analysis_skills:
        if skill.status == "matched":
            matched_by_cat.setdefault(skill.category, []).append(skill)
        elif skill.status == "missing":
            missing_by_cat.setdefault(skill.category, []).append(skill)
        else:
            extra_by_cat.setdefault(skill.category, []).append(skill)

    chart_payload = {
        "overall_score": round(analysis.overall_score, 1),
        "components": (analysis.score_explanation_json or {}).get("components", []),
        "category_breakdown": (analysis.keyword_analysis_json or {}).get("category_breakdown", []),
        "matched_count": analysis.matched_skill_count,
        "missing_count": analysis.missing_skill_count,
    }

    bullet_coach = coach_resume_bullets(analysis.resume.extracted_text if analysis.resume else "")

    return render_template(
        "analysis/detail.html",
        analysis=analysis,
        matched_by_cat=matched_by_cat,
        missing_by_cat=missing_by_cat,
        extra_by_cat=extra_by_cat,
        chart_payload=chart_payload,
        bullet_coach=bullet_coach,
        application_statuses=APPLICATION_STATUSES,
    )


@analysis_bp.post("/<int:analysis_id>/tracking")
@login_required
def update_tracking(analysis_id: int):
    analysis = get_owned_record_or_abort(Analysis, analysis_id, current_user.id)

    status = (request.form.get("application_status", "saved") or "saved").strip().lower()
    if status not in VALID_APPLICATION_STATUS_KEYS:
        flash("Invalid application status selected.", "danger")
        return redirect(url_for("analysis.detail", analysis_id=analysis.id))

    job_url, url_err = validate_optional_http_url(request.form.get("job_url", ""), "Job posting URL")
    follow_up_date, date_err = validate_optional_iso_date(request.form.get("follow_up_date", ""), "Follow-up date")
    notes, notes_err = validate_optional_short_text(request.form.get("application_notes", ""), "Application notes", 2000)

    if url_err or date_err or notes_err:
        flash(url_err or date_err or notes_err, "danger")
    else:
        update_analysis_tracking(
            analysis=analysis,
            application_status=status,
            job_url=job_url,
            follow_up_date=follow_up_date,
            application_notes=notes,
        )
        flash(f"Updated tracker status for '{analysis.display_title}' to {analysis.status_label}.", "success")

    next_target = request.form.get("next", "")
    if next_target == "tracker":
        return redirect(url_for("tracker.index"))
    return redirect(url_for("analysis.detail", analysis_id=analysis.id))


@analysis_bp.get("/<int:analysis_id>/report.pdf")
@login_required
@limiter.limit("20 per minute")
def download_pdf(analysis_id: int):
    analysis = get_owned_record_or_abort(Analysis, analysis_id, current_user.id)
    pdf_bytes = generate_analysis_pdf(analysis)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", analysis.display_title).strip("-").lower()[:48] or f"analysis-{analysis.id}"
    filename = f"resumeiq-{slug}-{analysis.id}.pdf"
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
        max_age=0,
    )


@analysis_bp.get("/<int:analysis_id>/json")
@login_required
def detail_json(analysis_id: int):
    analysis = get_owned_record_or_abort(Analysis, analysis_id, current_user.id)
    return jsonify({
        "id": analysis.id,
        "job_title": analysis.job_title,
        "company_name": analysis.company_name,
        "display_title": analysis.display_title,
        "application_status": analysis.application_status,
        "job_url": analysis.job_url,
        "follow_up_date": analysis.follow_up_date.isoformat() if analysis.follow_up_date else None,
        "resume_id": analysis.resume_id,
        "resume_filename": analysis.resume.original_filename if analysis.resume else None,
        "overall_score": analysis.overall_score,
        "skill_match_score": analysis.skill_match_score,
        "keyword_coverage_score": analysis.keyword_coverage_score,
        "text_similarity_score": analysis.text_similarity_score,
        "section_completeness_score": analysis.section_completeness_score,
        "matched_skills": [s.skill_name for s in analysis.matched_skills],
        "missing_skills": [s.skill_name for s in analysis.missing_skills],
        "score_explanation": analysis.score_explanation_json,
        "keyword_analysis": analysis.keyword_analysis_json,
        "section_feedback": analysis.section_feedback_json,
        "suggestions": analysis.suggestions_json,
        "created_at": analysis.created_at.isoformat() if analysis.created_at else None,
    }), 200


@analysis_bp.get("")
@login_required
def history():
    page = max(1, request.args.get("page", 1, type=int) or 1)
    query_str = (request.args.get("q", "") or "").strip()[:120]
    band = (request.args.get("band", "") or "").strip().lower()
    per_page = current_app.config.get("ANALYSES_PER_PAGE", 10)

    q = Analysis.query.join(Resume, Resume.id == Analysis.resume_id).filter(Analysis.user_id == current_user.id)

    if query_str:
        like_term = f"%{escape_like_pattern(query_str)}%"
        q = q.filter(
            or_(
                Analysis.job_title.ilike(like_term, escape="\\"),
                Analysis.company_name.ilike(like_term, escape="\\"),
                Resume.original_filename.ilike(like_term, escape="\\"),
            )
        )

    if band == "strong":
        q = q.filter(Analysis.overall_score >= 75)
    elif band == "moderate":
        q = q.filter(Analysis.overall_score >= 50, Analysis.overall_score < 75)
    elif band == "developing":
        q = q.filter(Analysis.overall_score < 50)

    pagination = q.order_by(Analysis.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)

    return render_template(
        "analysis/history.html",
        pagination=pagination,
        analyses=pagination.items,
        search_query=query_str,
        selected_band=band,
    )


@analysis_bp.post("/<int:analysis_id>/delete")
@login_required
def delete(analysis_id: int):
    analysis = get_owned_record_or_abort(Analysis, analysis_id, current_user.id)
    title = analysis.display_title
    db.session.delete(analysis)
    db.session.commit()
    flash(f"Deleted analysis '{title}'.", "info")

    next_target = request.form.get("next")
    if next_target == "dashboard":
        return redirect(url_for("dashboard.index"))
    if next_target == "tracker":
        return redirect(url_for("tracker.index"))
    return redirect(url_for("analysis.history"))
