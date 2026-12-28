"""Phase 5 Security Regression Test Suite covering all audit findings (FIND-01 through FIND-12)."""

from __future__ import annotations

import io
import logging
import secrets
import time
import zipfile
from pathlib import Path

import docx
import fitz
import pytest
from werkzeug.datastructures import FileStorage

from app import create_app
from app.models.user import User
from app.services.email_service import generate_password_reset_token, send_transactional_email
from app.services.parser import EMAIL_RE, URL_RE
from app.utils.file_validation import FileValidationError, validate_and_store_resume
from tests.conftest import (
    SAMPLE_JOB_DESCRIPTION,
    SAMPLE_SYNTHETIC_RESUME_TEXT,
    extract_csrf,
    login_user_client,
    make_pdf_bytes,
    register_and_login,
)


def test_find01_production_rejects_placeholder_and_short_secrets(tmp_path: Path):
    weak_candidates = [
        "",
        "short-key",
        "dev-only-change-before-production-resumeiq-key",
        "replace-with-a-real-random-64-char-secret-key-before-deploy",
        "change_me_super_long_placeholder_secret_12345",
    ]
    for candidate in weak_candidates:
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_app(
                "production",
                config_override={
                    "SECRET_KEY": candidate,
                    "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                    "UPLOAD_FOLDER": str(tmp_path / "up"),
                },
            )

    strong = secrets.token_hex(32)
    prod_app = create_app(
        "production",
        config_override={
            "SECRET_KEY": strong,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "UPLOAD_FOLDER": str(tmp_path / "up_ok"),
        },
    )
    assert prod_app.config["SECRET_KEY"] == strong


def test_find02_password_reset_token_is_strictly_single_use(app, client):
    register_and_login(client, email="replay@example.test", password="OriginalPass1!")
    dash = client.get("/dashboard")
    client.post("/logout", data={"csrf_token": extract_csrf(dash.data)}, follow_redirects=True)

    with app.app_context():
        user = User.query.filter_by(email="replay@example.test").first()
        token = generate_password_reset_token(user.email, user.password_hash)

    # First use succeeds
    r1_get = client.get(f"/reset-password/{token}")
    assert r1_get.status_code == 200
    assert r1_get.headers.get("Referrer-Policy") == "no-referrer"
    assert "no-store" in (r1_get.headers.get("Cache-Control") or "")

    r1_post = client.post(
        f"/reset-password/{token}",
        data={
            "csrf_token": extract_csrf(r1_get.data),
            "new_password": "RotatedPass2!",
            "confirm_password": "RotatedPass2!",
        },
        follow_redirects=True,
    )
    assert b"password has been reset" in r1_post.data

    # Replaying the exact same token within the 30-minute window must be rejected
    replay_get = client.get(f"/reset-password/{token}", follow_redirects=True)
    assert b"already been used or superseded" in replay_get.data


def test_find03_host_header_injection_blocked_by_app_base_url(app, client, monkeypatch):
    app.config["APP_BASE_URL"] = "https://resumeiq.example.com"
    register_and_login(client, email="hosttest@example.test", password="HostPass123!")
    dash = client.get("/dashboard")
    client.post("/logout", data={"csrf_token": extract_csrf(dash.data)}, follow_redirects=True)

    captured_urls: list[str] = []
    import app.routes.auth as auth_mod

    orig_send = auth_mod.send_transactional_email

    def _spy_send(*, to_email, subject, text_body, action_url=None):
        if action_url:
            captured_urls.append(action_url)
        return orig_send(to_email=to_email, subject=subject, text_body=text_body, action_url=action_url)

    monkeypatch.setattr(auth_mod, "send_transactional_email", _spy_send)

    fp_get = client.get("/forgot-password", headers={"Host": "evil.attacker.example"})
    fp_post = client.post(
        "/forgot-password",
        data={"csrf_token": extract_csrf(fp_get.data), "email": "hosttest@example.test"},
        headers={"Host": "evil.attacker.example"},
    )
    assert fp_post.status_code == 200

    assert len(captured_urls) == 1
    assert captured_urls[0].startswith("https://resumeiq.example.com/reset-password/")
    assert "evil.attacker.example" not in captured_urls[0]


def test_find04_password_change_revokes_other_active_sessions(app):
    client_a = app.test_client()
    client_b = app.test_client()

    register_and_login(client_a, email="sessions@example.test", password="FirstPass123!")
    login_user_client(client_b, email="sessions@example.test", password="FirstPass123!")

    # Both clients currently have valid authenticated access
    assert client_a.get("/dashboard").status_code == 200
    b_dash = client_b.get("/dashboard")
    assert b_dash.status_code == 200
    assert "no-store" in (b_dash.headers.get("Cache-Control") or "")

    # Client B changes password
    prof_get = client_b.get("/profile")
    b_change = client_b.post(
        "/profile",
        data={
            "csrf_token": extract_csrf(prof_get.data),
            "action": "change_password",
            "current_password": "FirstPass123!",
            "new_password": "SecondPass456!",
            "confirm_new_password": "SecondPass456!",
        },
        follow_redirects=True,
    )
    assert b"other active sessions were signed out" in b_change.data

    # Client B stays logged in with rotated session; Client A's old session is immediately revoked
    assert client_b.get("/dashboard").status_code == 200
    a_after = client_a.get("/dashboard", follow_redirects=False)
    assert a_after.status_code == 302
    assert "/login" in a_after.headers["Location"]


def test_find05_custom_skill_cap_enforced(app, client):
    app.config["MAX_CUSTOM_SKILLS_PER_USER"] = 2
    register_and_login(client, email="cap@example.test", password="CapPass123!")

    for idx in range(2):
        page = client.get("/taxonomy")
        res = client.post(
            "/taxonomy/skills",
            data={
                "csrf_token": extract_csrf(page.data),
                "skill_name": f"CustomTool{idx}",
                "category": "Domain",
                "aliases": "",
            },
            follow_redirects=True,
        )
        assert res.status_code == 200

    # 3rd custom skill exceeds cap of 2
    page3 = client.get("/taxonomy")
    res3 = client.post(
        "/taxonomy/skills",
        data={
            "csrf_token": extract_csrf(page3.data),
            "skill_name": "CustomToolOverflow",
            "category": "Domain",
            "aliases": "",
        },
    )
    assert b"maximum limit of 2 custom skills" in res3.data

    # Activating an industry pack exceeding cap is also blocked
    pack_res = client.post(
        "/taxonomy/packs/healthcare/activate",
        data={"csrf_token": extract_csrf(page3.data)},
        follow_redirects=True,
    )
    assert b"exceed your limit of 2 custom skills" in pack_res.data


def test_find06_pdf_page_bomb_and_docx_dtd_and_entry_count_rejected(tmp_path: Path):
    # 1. PDF with 26 pages exceeds MAX_PDF_PAGES (25)
    doc = fitz.open()
    for _ in range(26):
        doc.new_page()
    pdf_bytes = doc.tobytes()
    doc.close()
    fs_pdf = FileStorage(stream=io.BytesIO(pdf_bytes), filename="bomb.pdf", content_type="application/pdf")
    with pytest.raises(FileValidationError, match="maximum allowed limit of 25 pages"):
        validate_and_store_resume(fs_pdf, tmp_path)

    # 2. DOCX containing <!DOCTYPE / <!ENTITY declaration is rejected
    base_doc = docx.Document()
    base_doc.add_paragraph("Resume text")
    src = io.BytesIO()
    base_doc.save(src)
    src.seek(0)
    dtd_buf = io.BytesIO()
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dtd_buf, "w") as zout:
        for info in zin.infolist():
            raw = zin.read(info.filename)
            if info.filename == "word/document.xml":
                raw = b'<!DOCTYPE foo [<!ENTITY x "y">]>' + raw.split(b"?>", 1)[-1]
            zout.writestr(info, raw)
    dtd_buf.seek(0)
    fs_dtd = FileStorage(
        stream=dtd_buf,
        filename="dtd.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    with pytest.raises(FileValidationError, match="DTD or entity"):
        validate_and_store_resume(fs_dtd, tmp_path)

    # 3. DOCX archive with > 200 entries is rejected
    many_buf = io.BytesIO()
    with zipfile.ZipFile(many_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document/>")
        for i in range(205):
            zf.writestr(f"extra/file_{i}.txt", "x")
    many_buf.seek(0)
    fs_many = FileStorage(
        stream=many_buf,
        filename="many.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    with pytest.raises(FileValidationError, match="too many internal entries"):
        validate_and_store_resume(fs_many, tmp_path)


def test_find07_email_and_url_regex_stay_linear_on_100kb_adversarial_input():
    adversarial_email = "a@" + ("a." * 50000) + "!"
    adversarial_url = "https://" + ("a." * 50000) + "!"

    t0 = time.perf_counter()
    assert EMAIL_RE.search(adversarial_email) is None
    dt_email_ms = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    assert URL_RE.search(adversarial_url) is None
    dt_url_ms = (time.perf_counter() - t1) * 1000

    assert dt_email_ms < 50.0, f"EMAIL_RE too slow: {dt_email_ms:.1f}ms"
    assert dt_url_ms < 50.0, f"URL_RE too slow: {dt_url_ms:.1f}ms"

    # Confirm valid addresses still extract cleanly
    assert EMAIL_RE.search("Contact: jane.doe+work@sub.example.co.uk now").group(0) == "jane.doe+work@sub.example.co.uk"
    assert URL_RE.search("Site: https://portfolio.example.org/projects/1").group(0) == "https://portfolio.example.org/projects/1"


def test_find08_sri_hashes_and_hsts_header(app, client):
    landing = client.get("/")
    html = landing.data.decode("utf-8")
    assert 'integrity="sha384-QWTKZyjpPEjISv5WaRU9OFeRpok6YctnYmDr5pNlyT2bRjXh0JMhjY6hW+ALEwIH"' in html
    assert 'integrity="sha384-YvpcrYf0tY3lHB60NNkmXc5s9fDVZLESaAA55NDzOxhy9GkcIdslK1eN7N6jIeHz"' in html
    assert 'integrity="sha384-uTYyvsSSUZeaPhb5RbKlQa0zY/WpX/QHfvg2mczXyBQOpkWPEDy9lczyp+w7SKXu"' in html

    app.config["SESSION_COOKIE_SECURE"] = True
    secure_res = client.get("/health")
    assert "max-age=31536000" in (secure_res.headers.get("Strict-Transport-Security") or "")


def test_find09_tokens_never_logged_outside_debug(app, caplog):
    app.debug = False
    app.config["MAIL_SERVER"] = ""
    secret_link = "https://resumeiq.example.com/reset-password/SUPER_SECRET_TOKEN_XYZ"
    with app.app_context(), caplog.at_level(logging.INFO):
        send_transactional_email(
            to_email="user@example.test",
            subject="Reset",
            text_body="Reset link",
            action_url=secret_link,
        )
    assert "SUPER_SECRET_TOKEN_XYZ" not in caplog.text


def test_find11_ilike_wildcards_escaped_in_history_search(app, client):
    register_and_login(client, email="wild@example.test", password="WildPass123!")
    up_page = client.get("/resumes")
    client.post(
        "/resumes",
        data={
            "csrf_token": extract_csrf(up_page.data),
            "resume_file": (io.BytesIO(make_pdf_bytes(SAMPLE_SYNTHETIC_RESUME_TEXT)), "wild.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    from app.models.resume import Resume

    with app.app_context():
        rid = Resume.query.first().id

    new_page = client.get("/analyses/new")
    client.post(
        "/analyses/new",
        data={
            "csrf_token": extract_csrf(new_page.data),
            "resume_id": str(rid),
            "job_title": "Data Engineer",
            "company_name": "Acme Corp",
            "job_description": SAMPLE_JOB_DESCRIPTION,
        },
        follow_redirects=True,
    )

    # Searching literal '%' must NOT act as wildcard matching "Data Engineer"
    res = client.get("/analyses?q=%25")
    assert res.status_code == 200
    assert b"Data Engineer at Acme Corp" not in res.data
