"""Downloadable PDF report generator verification tests."""

from __future__ import annotations

import io

import fitz
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models.user import User
from app.services.report_generator import generate_analysis_pdf
from app.services.workspace_service import create_job_analysis, ingest_uploaded_resume
from tests.conftest import SAMPLE_JOB_DESCRIPTION, SAMPLE_SYNTHETIC_RESUME_TEXT, make_pdf_bytes


def test_pdf_report_contains_scores_skills_and_disclaimer(app):
    with app.app_context():
        user = User(full_name="Report User", email="report@example.test")
        user.set_password("ReportPass123!")
        db.session.add(user)
        db.session.commit()

        fs = FileStorage(
            stream=io.BytesIO(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT)),
            filename="report_candidate.pdf",
            content_type="application/pdf",
        )
        resume = ingest_uploaded_resume(
            user=user,
            file_storage=fs,
            upload_folder=app.config["UPLOAD_FOLDER"],
            max_bytes=app.config["MAX_CONTENT_LENGTH"],
        )
        analysis = create_job_analysis(
            user=user,
            resume=resume,
            job_title="Senior Python Backend Engineer",
            company_name="Northstar Labs",
            job_description=SAMPLE_JOB_DESCRIPTION,
        )

        pdf_bytes = generate_analysis_pdf(analysis)
        assert pdf_bytes.startswith(b"%PDF-")

        with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf_doc:
            assert pdf_doc.page_count >= 1
            extracted = "\n".join(page.get_text("text") for page in pdf_doc)

        assert "ResumeIQ" in extracted
        assert "Senior Python Backend Engineer" in extracted
        assert "Northstar Labs" in extracted
        assert "Python" in extracted
        assert "Kubernetes" in extracted
        assert "NOT an official Applicant Tracking System" in extracted
