"""Authentication, password security, CSRF, profile, and account deletion tests."""

from __future__ import annotations

import io
from pathlib import Path

from app.extensions import db
from app.models.resume import Resume
from app.models.user import User
from tests.conftest import (
    SAMPLE_SYNTHETIC_RESUME_TEXT,
    extract_csrf,
    login_user_client,
    make_pdf_bytes,
    register_and_login,
)


def test_registration_hashes_password_and_enforces_unique_email(app, client):
    register_and_login(client, full_name="Taylor Reed", email="taylor@example.test", password="StrongPassword1!")

    with app.app_context():
        user = User.query.filter_by(email="taylor@example.test").first()
        assert user is not None
        assert user.full_name == "Taylor Reed"
        assert user.password_hash != "StrongPassword1!"
        assert user.check_password("StrongPassword1!") is True
        assert user.check_password("WrongPassword1!") is False

    # Sign out and attempt duplicate registration
    dash = client.get("/dashboard")
    csrf = extract_csrf(dash.data)
    client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)

    reg_get = client.get("/register")
    csrf2 = extract_csrf(reg_get.data)
    dup_res = client.post(
        "/register",
        data={
            "csrf_token": csrf2,
            "full_name": "Another User",
            "email": "TAYLOR@example.test",
            "password": "StrongPassword1!",
            "confirm_password": "StrongPassword1!",
            "privacy_consent": "on",
        },
    )
    assert dup_res.status_code == 200
    assert b"already exists" in dup_res.data


def test_registration_server_side_validation(client):
    reg_get = client.get("/register")
    token = extract_csrf(reg_get.data)
    res = client.post(
        "/register",
        data={
            "csrf_token": token,
            "full_name": "A",
            "email": "not-an-email",
            "password": "weak",
            "confirm_password": "different",
        },
    )
    assert res.status_code == 200
    assert b"at least 2 characters" in res.data
    assert b"valid email address" in res.data
    assert b"at least 8 characters" in res.data
    assert b"Passwords do not match" in res.data


def test_protected_routes_require_login(client):
    for route in ("/dashboard", "/resumes", "/analyses", "/analyses/new", "/profile", "/api/dashboard/metrics"):
        res = client.get(route)
        assert res.status_code == 302
        assert "/login" in res.headers["Location"]


def test_csrf_protection_rejects_missing_token(client):
    res = client.post(
        "/login",
        data={"email": "nobody@example.test", "password": "Password123!"},
    )
    assert res.status_code == 400


def test_login_logout_and_open_redirect_protection(client):
    register_and_login(client, email="jordan@example.test", password="ValidPassword9!")
    dash = client.get("/dashboard")
    csrf = extract_csrf(dash.data)
    client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)

    # Wrong password rejected
    bad_login = login_user_client(client, email="jordan@example.test", password="WrongPassword9!")
    assert b"Invalid email address or password" in bad_login.data

    # External next redirect must be ignored
    login_get = client.get("/login?next=https://evil.example.com/phish")
    token = extract_csrf(login_get.data)
    res = client.post(
        "/login?next=https://evil.example.com/phish",
        data={"csrf_token": token, "email": "jordan@example.test", "password": "ValidPassword9!"},
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/dashboard")


def test_profile_update_and_account_deletion_removes_files(app, client):
    register_and_login(client, email="delete.me@example.test", password="DeletePass123!")

    # Upload a resume first to confirm account deletion wipes stored file too
    up_get = client.get("/resumes")
    csrf = extract_csrf(up_get.data)
    client.post(
        "/resumes",
        data={
            "csrf_token": csrf,
            "resume_file": (io.BytesIO(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT)), "candidate.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    with app.app_context():
        resume = Resume.query.first()
        assert resume is not None
        stored_path = Path(app.config["UPLOAD_FOLDER"]) / resume.stored_filename
        assert stored_path.exists()

    # Update profile
    prof_get = client.get("/profile")
    csrf_prof = extract_csrf(prof_get.data)
    upd = client.post(
        "/profile",
        data={
            "csrf_token": csrf_prof,
            "action": "update_profile",
            "full_name": "Updated Name",
            "target_role": "Data Engineer",
            "headline": "Building reliable ETL systems",
        },
        follow_redirects=True,
    )
    assert b"Profile settings updated" in upd.data

    # Delete account permanently
    csrf_del = extract_csrf(upd.data)
    del_res = client.post(
        "/profile/delete",
        data={
            "csrf_token": csrf_del,
            "delete_password": "DeletePass123!",
            "delete_confirmation": "DELETE",
        },
        follow_redirects=True,
    )
    assert b"permanently deleted" in del_res.data

    with app.app_context():
        assert User.query.filter_by(email="delete.me@example.test").first() is None
        assert Resume.query.count() == 0
    assert not stored_path.exists()
