"""End-to-end user workflows, pagination, PDF download, and strict cross-user ownership tests."""

from __future__ import annotations

import io
from pathlib import Path

from app.models.analysis import Analysis
from app.models.resume import Resume
from tests.conftest import (
    SAMPLE_JOB_DESCRIPTION,
    SAMPLE_SYNTHETIC_RESUME_TEXT,
    extract_csrf,
    login_user_client,
    make_pdf_bytes,
    register_and_login,
)


def test_end_to_end_workflow_and_strict_ownership(app, client):
    # 1. User A registers and uploads a synthetic PDF resume
    register_and_login(client, full_name="Owner User", email="owner@example.test", password="OwnerPass123!")

    up_page = client.get("/resumes")
    csrf = extract_csrf(up_page.data)
    up_res = client.post(
        "/resumes",
        data={
            "csrf_token": csrf,
            "resume_file": (io.BytesIO(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT)), "owner_resume.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert up_res.status_code == 200
    assert b"owner_resume.pdf" in up_res.data

    with app.app_context():
        resume = Resume.query.first()
        assert resume is not None
        resume_id = resume.id
        stored_filename = resume.stored_filename

    # Uploads must NEVER be exposed publicly
    public_probe = client.get(f"/uploads/{stored_filename}")
    assert public_probe.status_code == 404

    # Owner can download their own resume
    dl_res = client.get(f"/resumes/{resume_id}/download")
    assert dl_res.status_code == 200
    assert dl_res.data.startswith(b"%PDF-")

    # 2. Owner runs 6 analyses to test results, PDF export, JSON API, and pagination (per_page=5)
    for idx in range(6):
        new_page = client.get(f"/analyses/new?resume_id={resume_id}")
        csrf_new = extract_csrf(new_page.data)
        post_res = client.post(
            "/analyses/new",
            data={
                "csrf_token": csrf_new,
                "resume_id": str(resume_id),
                "job_title": f"Python Backend Engineer {idx + 1}",
                "company_name": f"Company {idx + 1}",
                "job_description": SAMPLE_JOB_DESCRIPTION,
            },
            follow_redirects=True,
        )
        assert post_res.status_code == 200
        assert b"Transparent score breakdown" in post_res.data

    with app.app_context():
        analyses = Analysis.query.order_by(Analysis.id.asc()).all()
        assert len(analyses) == 6
        first_analysis_id = analyses[0].id

    # Verify PDF report download and JSON API for owner
    pdf_dl = client.get(f"/analyses/{first_analysis_id}/report.pdf")
    assert pdf_dl.status_code == 200
    assert pdf_dl.mimetype == "application/pdf"
    assert pdf_dl.data.startswith(b"%PDF-")

    json_res = client.get(f"/analyses/{first_analysis_id}/json")
    assert json_res.status_code == 200
    payload = json_res.get_json()
    assert payload["overall_score"] > 50
    assert len(payload["matched_skills"]) > 0

    # Verify paginated history page 1 and page 2
    hist_p1 = client.get("/analyses?page=1")
    hist_p2 = client.get("/analyses?page=2")
    assert hist_p1.status_code == 200
    assert hist_p2.status_code == 200
    assert b"Page" in hist_p1.data
    assert b"Python Backend Engineer 1" in hist_p2.data

    # Verify dashboard JSON metrics
    dash_api = client.get("/api/dashboard/metrics")
    assert dash_api.status_code == 200
    assert dash_api.get_json()["total_analyses"] == 6

    # 3. Sign out Owner and register User B (attacker) to test strict ownership isolation
    csrf_logout = extract_csrf(hist_p1.data)
    client.post("/logout", data={"csrf_token": csrf_logout}, follow_redirects=True)

    register_and_login(client, full_name="Other User", email="other@example.test", password="OtherPass123!")

    # Uniform 404 prevents authenticated ID existence enumeration while strictly blocking access
    assert client.get(f"/resumes/{resume_id}").status_code == 404
    assert client.get(f"/resumes/{resume_id}/download").status_code == 404
    assert client.get(f"/analyses/{first_analysis_id}").status_code == 404
    assert client.get(f"/analyses/{first_analysis_id}/report.pdf").status_code == 404
    assert client.get(f"/analyses/{first_analysis_id}/json").status_code == 404

    other_dash = client.get("/dashboard")
    csrf_other = extract_csrf(other_dash.data)
    assert client.post(f"/resumes/{resume_id}/delete", data={"csrf_token": csrf_other}).status_code == 404
    assert client.post(f"/analyses/{first_analysis_id}/delete", data={"csrf_token": csrf_other}).status_code == 404

    # User B cannot run an analysis using User A's resume_id
    other_new = client.post(
        "/analyses/new",
        data={
            "csrf_token": csrf_other,
            "resume_id": str(resume_id),
            "job_title": "Stolen Resume Attempt",
            "job_description": SAMPLE_JOB_DESCRIPTION,
        },
    )
    assert other_new.status_code == 200
    assert b"not found in your account" in other_new.data

    # 4. Sign back in as Owner and verify deleting resume removes stored file and cascades analyses
    client.post("/logout", data={"csrf_token": csrf_other}, follow_redirects=True)
    login_user_client(client, email="owner@example.test", password="OwnerPass123!")
    owner_page = client.get("/resumes")
    csrf_owner = extract_csrf(owner_page.data)

    del_res = client.post(f"/resumes/{resume_id}/delete", data={"csrf_token": csrf_owner}, follow_redirects=True)
    assert del_res.status_code == 200

    with app.app_context():
        assert Resume.query.count() == 0
        assert Analysis.query.count() == 0
    assert not (Path(app.config["UPLOAD_FOLDER"]) / stored_filename).exists()
