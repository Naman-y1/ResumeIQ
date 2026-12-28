"""Resume upload, parsed detail inspection, layout audit, OCR review, private download, and deletion routes."""

from __future__ import annotations

import io

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from app.extensions import limiter
from app.models.resume import Resume
from app.services.bullet_coach import coach_resume_bullets
from app.services.ocr import get_ocr_provider
from app.services.workspace_service import (
    delete_resume_with_file,
    ingest_uploaded_resume,
    retry_resume_ocr,
    update_resume_extracted_text,
)
from app.utils.file_validation import FileValidationError, resolve_safe_upload_path
from app.utils.security import get_owned_record_or_abort

resume_bp = Blueprint("resume", __name__, url_prefix="/resumes")


@resume_bp.route("", methods=["GET", "POST"])
@login_required
@limiter.limit("15 per minute", methods=["POST"])
def upload_and_list():
    upload_error: str | None = None

    if request.method == "POST":
        file_storage = request.files.get("resume_file")
        try:
            resume = ingest_uploaded_resume(
                user=current_user,
                file_storage=file_storage,
                upload_folder=current_app.config["UPLOAD_FOLDER"],
                max_bytes=current_app.config["MAX_CONTENT_LENGTH"],
                ocr_provider_name=current_app.config.get("OCR_PROVIDER"),
                taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
            )
            if resume.parse_status in {"scanned_pdf", "empty"}:
                flash(
                    f"Uploaded '{resume.original_filename}', but text extraction had a warning: {resume.parse_warning}",
                    "warning",
                )
            else:
                flash(
                    f"Uploaded and parsed '{resume.original_filename}' ({len(resume.extracted_skills)} skills detected).",
                    "success",
                )
            return redirect(url_for("resume.detail", resume_id=resume.id))
        except FileValidationError as exc:
            upload_error = str(exc)

    resumes = (
        Resume.query.filter_by(user_id=current_user.id)
        .order_by(Resume.created_at.desc())
        .all()
    )
    return render_template("resumes/upload.html", resumes=resumes, upload_error=upload_error)


@resume_bp.get("/<int:resume_id>")
@login_required
def detail(resume_id: int):
    resume = get_owned_record_or_abort(Resume, resume_id, current_user.id)
    bullet_coach = coach_resume_bullets(resume.extracted_text or "")
    ocr_provider = get_ocr_provider(current_app.config.get("OCR_PROVIDER"))
    return render_template(
        "resumes/detail.html",
        resume=resume,
        bullet_coach=bullet_coach,
        ocr_available=ocr_provider.is_available(),
        ocr_provider_name=ocr_provider.name,
    )


@resume_bp.post("/<int:resume_id>/review-text")
@login_required
@limiter.limit("15 per minute")
def review_text(resume_id: int):
    resume = get_owned_record_or_abort(Resume, resume_id, current_user.id)
    corrected = (request.form.get("extracted_text", "") or "").strip()

    if len(corrected) > 100000:
        flash("Reviewed text exceeds the 100,000-character limit.", "danger")
        return redirect(url_for("resume.detail", resume_id=resume.id))

    updated = update_resume_extracted_text(
        resume=resume,
        user=current_user,
        corrected_text=corrected,
        taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
    )
    flash(
        f"Saved reviewed text and refreshed extraction ({updated.word_count} words, {len(updated.extracted_skills)} skills detected).",
        "success",
    )
    return redirect(url_for("resume.detail", resume_id=resume.id))


@resume_bp.post("/<int:resume_id>/retry-ocr")
@login_required
@limiter.limit("10 per minute")
def retry_ocr(resume_id: int):
    resume = get_owned_record_or_abort(Resume, resume_id, current_user.id)
    ok, msg = retry_resume_ocr(
        resume=resume,
        user=current_user,
        upload_folder=current_app.config["UPLOAD_FOLDER"],
        ocr_provider_name=current_app.config.get("OCR_PROVIDER"),
        taxonomy_path=current_app.config.get("SKILL_TAXONOMY_PATH"),
    )
    flash(msg, "success" if ok else "warning")
    return redirect(url_for("resume.detail", resume_id=resume.id))


@resume_bp.get("/<int:resume_id>/download")
@login_required
def download(resume_id: int):
    resume = get_owned_record_or_abort(Resume, resume_id, current_user.id)
    try:
        safe_path = resolve_safe_upload_path(current_app.config["UPLOAD_FOLDER"], resume.stored_filename)
    except FileValidationError:
        abort(404)

    if not safe_path.exists() or not safe_path.is_file():
        flash("The stored file for this resume could not be found on disk.", "danger")
        return redirect(url_for("resume.detail", resume_id=resume.id))

    file_bytes = safe_path.read_bytes()
    return send_file(
        io.BytesIO(file_bytes),
        mimetype=resume.mime_type,
        as_attachment=True,
        download_name=resume.original_filename,
        max_age=0,
    )


@resume_bp.post("/<int:resume_id>/delete")
@login_required
def delete(resume_id: int):
    resume = get_owned_record_or_abort(Resume, resume_id, current_user.id)
    filename = resume.original_filename
    delete_resume_with_file(resume, current_app.config["UPLOAD_FOLDER"])
    flash(f"Deleted resume '{filename}' and its associated analyses.", "info")

    next_target = request.form.get("next")
    if next_target == "dashboard":
        return redirect(url_for("dashboard.index"))
    return redirect(url_for("resume.upload_and_list"))
