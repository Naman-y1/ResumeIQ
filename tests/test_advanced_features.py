"""Tests for advanced ResumeIQ features: version comparison, job tracker, bullet coach,
semantic matching, custom taxonomy packs, layout diagnostics, OCR review, and auth tokens.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

import fitz

from app.models.analysis import Analysis
from app.models.resume import Resume
from app.models.user import User, UserCustomSkill
from app.services.bullet_coach import coach_resume_bullets
from app.services.email_service import (
    SALT_EMAIL_VERIFY,
    generate_password_reset_token,
    generate_signed_token,
)
from app.services.parser import parse_resume_file
from app.services.semantic_matcher import compute_semantic_match
from tests.conftest import (
    SAMPLE_JOB_DESCRIPTION,
    SAMPLE_SYNTHETIC_RESUME_TEXT,
    extract_csrf,
    login_user_client,
    make_pdf_bytes,
    make_scanned_pdf_bytes,
    register_and_login,
)


def _make_two_column_pdf_bytes() -> bytes:
    """Create a synthetic two-column PDF to verify multi-column layout diagnostics."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    # Left column blocks
    page.insert_textbox(fitz.Rect(36, 60, 260, 180), "Work Experience\nBackend Engineer at Acme Corp\nBuilt Python APIs", fontsize=10)
    page.insert_textbox(fitz.Rect(36, 200, 260, 320), "Education\nB.S. Computer Science\nState University 2021", fontsize=10)
    # Right column blocks overlapping same vertical bands
    page.insert_textbox(fitz.Rect(340, 60, 570, 180), "Technical Skills\nPython, Flask, MySQL, Docker, Kubernetes, Pytest", fontsize=10)
    page.insert_textbox(fitz.Rect(340, 200, 570, 320), "Certifications\nAWS Solutions Architect Associate 2024", fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_semantic_matcher_detects_conceptual_capability_overlap():
    jd = (
        "Looking for an engineer skilled in container orchestration, automated deployment pipelines, "
        "and relational database query tuning for high-throughput web services."
    )
    resume = (
        "Senior Engineer experienced with Kubernetes, Docker Compose, GitHub Actions CI/CD, "
        "PostgreSQL indexing, and Flask REST APIs."
    )
    result = compute_semantic_match(resume, jd)
    cluster_names = {c["cluster"] for c in result.matched_concepts}

    assert "Containerization & Orchestration" in cluster_names
    assert "CI/CD & Release Automation" in cluster_names
    assert "Relational Databases & Query Tuning" in cluster_names
    assert result.concept_overlap_score >= 75.0
    assert result.blended_relevance_score > 0.0


def test_bullet_coach_evaluates_passive_and_quantified_bullets():
    resume_text = (
        "Work Experience\n"
        "- Responsible for maintaining backend REST APIs in Python and Flask.\n"
        "- Engineered Flask REST APIs reducing MySQL query latency by 42% for 50,000 users.\n"
        "- Helped with testing and CI/CD pipelines.\n"
    )
    coach = coach_resume_bullets(resume_text)
    assert coach["total_bullets"] == 3
    assert coach["strong_count"] == 1
    assert coach["needs_work_count"] == 2

    passive_item = coach["items"][0]
    assert passive_item["has_passive"] is True
    assert passive_item["status"] == "needs_metrics"
    assert "[" in passive_item["template"]  # Truthful metric placeholder, never fabricated numbers

    strong_item = coach["items"][1]
    assert strong_item["status"] == "strong"
    assert strong_item["has_metric"] is True


def test_pdf_layout_diagnostics_detects_single_vs_multi_column(tmp_path: Path):
    single_path = tmp_path / "single.pdf"
    single_path.write_bytes(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT))
    single_res = parse_resume_file(single_path, "pdf")
    assert single_res.metadata["layout_diagnostics"]["is_multi_column"] is False
    assert single_res.metadata["layout_diagnostics"]["status"] == "clean"

    multi_path = tmp_path / "multi.pdf"
    multi_path.write_bytes(_make_two_column_pdf_bytes())
    multi_res = parse_resume_file(multi_path, "pdf")
    assert multi_res.metadata["layout_diagnostics"]["is_multi_column"] is True
    assert multi_res.metadata["layout_diagnostics"]["parser_friendliness_score"] < 85


def test_version_comparison_before_vs_after(app, client):
    register_and_login(client, email="compare@example.test", password="ComparePass123!")

    baseline_text = (
        "Casey Jordan\ncasey@example.test\n\n"
        "Work Experience\n"
        "Developer - Old Co (2022 - 2024)\n"
        "- Worked on Python scripts and Flask pages.\n\n"
        "Technical Skills\nPython, Flask, Git\n"
    )
    revised_text = (
        SAMPLE_SYNTHETIC_RESUME_TEXT
        + "\nAdditional Cloud Experience\n- Deployed AWS ECS, Kubernetes, and Terraform infrastructure with OWASP Application Security.\n"
    )

    page = client.get("/resumes")
    csrf = extract_csrf(page.data)
    client.post(
        "/resumes",
        data={"csrf_token": csrf, "resume_file": (io.BytesIO(make_pdf_bytes(baseline_text)), "v1_baseline.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    page2 = client.get("/resumes")
    csrf2 = extract_csrf(page2.data)
    client.post(
        "/resumes",
        data={"csrf_token": csrf2, "resume_file": (io.BytesIO(make_pdf_bytes(revised_text)), "v2_revised.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    with app.app_context():
        resumes = Resume.query.order_by(Resume.id.asc()).all()
        assert len(resumes) == 2
        v1_id, v2_id = resumes[0].id, resumes[1].id

    cmp_get = client.get("/analyses/compare")
    csrf_cmp = extract_csrf(cmp_get.data)
    cmp_post = client.post(
        "/analyses/compare",
        data={
            "csrf_token": csrf_cmp,
            "resume_before_id": str(v1_id),
            "resume_after_id": str(v2_id),
            "job_title": "Senior Python Backend Engineer",
            "company_name": "Meridian",
            "job_description": SAMPLE_JOB_DESCRIPTION,
        },
    )
    assert cmp_post.status_code == 200
    assert b"Side-by-side metric comparison" in cmp_post.data
    assert b"+ Kubernetes" in cmp_post.data
    assert b"+ AWS" in cmp_post.data


def test_job_application_tracker_lifecycle_and_url_validation(app, client):
    register_and_login(client, email="tracker@example.test", password="TrackerPass123!")

    up_page = client.get("/resumes")
    csrf = extract_csrf(up_page.data)
    client.post(
        "/resumes",
        data={"csrf_token": csrf, "resume_file": (io.BytesIO(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT)), "resume.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    with app.app_context():
        rid = Resume.query.first().id

    new_page = client.get("/analyses/new")
    csrf_new = extract_csrf(new_page.data)
    client.post(
        "/analyses/new",
        data={
            "csrf_token": csrf_new,
            "resume_id": str(rid),
            "job_title": "Platform Engineer",
            "company_name": "Horizon Tech",
            "job_url": "https://careers.horizon.example.com/jobs/42",
            "job_description": SAMPLE_JOB_DESCRIPTION,
        },
        follow_redirects=True,
    )

    with app.app_context():
        analysis = Analysis.query.first()
        aid = analysis.id
        assert analysis.application_status == "saved"
        assert analysis.job_url == "https://careers.horizon.example.com/jobs/42"

    # Reject unsafe javascript: URL
    detail_page = client.get(f"/analyses/{aid}")
    csrf_tr = extract_csrf(detail_page.data)
    bad_url_res = client.post(
        f"/analyses/{aid}/tracking",
        data={
            "csrf_token": csrf_tr,
            "application_status": "applied",
            "job_url": "javascript:alert(1)",
            "follow_up_date": "",
            "application_notes": "",
        },
        follow_redirects=True,
    )
    assert b"valid http:// or https://" in bad_url_res.data

    # Valid update to Applied with due follow-up date
    due_date = (date.today() - timedelta(days=1)).isoformat()
    ok_res = client.post(
        f"/analyses/{aid}/tracking",
        data={
            "csrf_token": extract_csrf(bad_url_res.data),
            "application_status": "applied",
            "job_url": "https://careers.horizon.example.com/jobs/42",
            "follow_up_date": due_date,
            "application_notes": "Sent referral to hiring manager",
            "next": "tracker",
        },
        follow_redirects=True,
    )
    assert ok_res.status_code == 200
    assert b"Platform Engineer at Horizon Tech" in ok_res.data
    assert b"follow-up(s) due" in ok_res.data

    with app.app_context():
        refreshed = Analysis.query.first()
        assert refreshed.application_status == "applied"
        assert refreshed.applied_at is not None


def test_custom_skill_taxonomy_and_industry_packs(app, client):
    register_and_login(client, email="tax@example.test", password="TaxPass123!")

    tax_page = client.get("/taxonomy")
    csrf = extract_csrf(tax_page.data)

    # Activate Healthcare industry pack
    act_res = client.post("/taxonomy/packs/healthcare/activate", data={"csrf_token": csrf}, follow_redirects=True)
    assert b"Healthcare" in act_res.data

    # Add custom skill with alias
    csrf2 = extract_csrf(act_res.data)
    add_res = client.post(
        "/taxonomy/skills",
        data={
            "csrf_token": csrf2,
            "skill_name": "BioPython",
            "category": "Healthcare & Clinical",
            "aliases": "biopy, bio-python",
        },
        follow_redirects=True,
    )
    assert b"BioPython" in add_res.data

    # Upload resume referencing HIPAA and custom alias "biopy"
    clinical_text = (
        "Dr. Sam Patel\nsam.patel@example.test\n\n"
        "Work Experience\n"
        "Clinical Data Specialist\n"
        "- Built HIPAA compliant HL7 FHIR pipelines using Python and biopy scripts.\n"
    )
    up_page = client.get("/resumes")
    client.post(
        "/resumes",
        data={"csrf_token": extract_csrf(up_page.data), "resume_file": (io.BytesIO(make_pdf_bytes(clinical_text)), "clinical.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    with app.app_context():
        resume = Resume.query.first()
        skill_names = {s.skill_name for s in resume.extracted_skills}
        assert "HIPAA Compliance" in skill_names
        assert "HL7 / FHIR" in skill_names
        assert "BioPython" in skill_names
        custom_id = UserCustomSkill.query.filter_by(skill_name="BioPython").first().id

    # Delete custom skill and remove pack
    t_page = client.get("/taxonomy")
    csrf3 = extract_csrf(t_page.data)
    client.post(f"/taxonomy/skills/{custom_id}/delete", data={"csrf_token": csrf3}, follow_redirects=True)
    client.post("/taxonomy/packs/healthcare/remove", data={"csrf_token": csrf3}, follow_redirects=True)

    with app.app_context():
        assert UserCustomSkill.query.count() == 0


def test_interactive_ocr_text_review_refreshes_scanned_resume(app, client):
    register_and_login(client, email="ocr@example.test", password="OcrPass123!")

    up_page = client.get("/resumes")
    client.post(
        "/resumes",
        data={"csrf_token": extract_csrf(up_page.data), "resume_file": (io.BytesIO(make_scanned_pdf_bytes()), "scanned.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    with app.app_context():
        resume = Resume.query.first()
        assert resume.parse_status == "scanned_pdf"
        assert len(resume.extracted_skills) == 0
        rid = resume.id

    detail_page = client.get(f"/resumes/{rid}")
    csrf = extract_csrf(detail_page.data)
    review_res = client.post(
        f"/resumes/{rid}/review-text",
        data={
            "csrf_token": csrf,
            "extracted_text": SAMPLE_SYNTHETIC_RESUME_TEXT,
        },
        follow_redirects=True,
    )
    assert review_res.status_code == 200
    assert b"Saved reviewed text" in review_res.data

    with app.app_context():
        refreshed = Resume.query.first()
        assert refreshed.parse_status == "reviewed"
        assert refreshed.word_count > 60
        assert len(refreshed.extracted_skills) >= 10


def test_email_verification_and_password_reset_token_flows(app, client):
    register_and_login(client, email="tokens@example.test", password="InitialPass1!")

    with app.app_context():
        user = User.query.filter_by(email="tokens@example.test").first()
        assert user.email_verified is False
        verify_token = generate_signed_token(user.email, SALT_EMAIL_VERIFY)
        reset_token = generate_password_reset_token(user.email, user.password_hash)

    # Verify email with signed token
    v_res = client.get(f"/verify-email/{verify_token}", follow_redirects=True)
    assert b"verified successfully" in v_res.data
    with app.app_context():
        assert User.query.filter_by(email="tokens@example.test").first().email_verified is True

    # Invalid token rejected cleanly
    bad_res = client.get("/verify-email/not-a-valid-token", follow_redirects=True)
    assert b"invalid" in bad_res.data.lower()

    # Logout and exercise forgot-password + reset-password
    dash = client.get("/dashboard")
    client.post("/logout", data={"csrf_token": extract_csrf(dash.data)}, follow_redirects=True)

    fp_get = client.get("/forgot-password")
    fp_post = client.post(
        "/forgot-password",
        data={"csrf_token": extract_csrf(fp_get.data), "email": "tokens@example.test"},
    )
    assert b"Check your inbox" in fp_post.data

    rp_get = client.get(f"/reset-password/{reset_token}")
    assert rp_get.status_code == 200
    rp_post = client.post(
        f"/reset-password/{reset_token}",
        data={
            "csrf_token": extract_csrf(rp_get.data),
            "new_password": "ResetNewPass2!",
            "confirm_password": "ResetNewPass2!",
        },
        follow_redirects=True,
    )
    assert b"password has been reset" in rp_post.data

    # Old password fails, new password succeeds
    old_try = login_user_client(client, email="tokens@example.test", password="InitialPass1!")
    assert b"Invalid email address or password" in old_try.data

    new_try = login_user_client(client, email="tokens@example.test", password="ResetNewPass2!")
    assert b"Overview" in new_try.data
