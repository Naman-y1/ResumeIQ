"""Shared pytest fixtures and synthetic PDF/DOCX resume generators (no real personal data)."""

from __future__ import annotations

import io
import re
from pathlib import Path

import docx
import fitz
import pytest
from PIL import Image

from app import create_app
from app.extensions import db

CSRF_RE = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')


@pytest.fixture()
def app(tmp_path: Path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "test_resumeiq.sqlite3"
    application = create_app(
        config_name="testing",
        config_override={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
            "UPLOAD_FOLDER": str(upload_dir),
            "ANALYSES_PER_PAGE": 5,
        },
    )
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


def extract_csrf(response_data: bytes) -> str:
    html = response_data.decode("utf-8", errors="ignore")
    match = CSRF_RE.search(html)
    assert match is not None, "CSRF token not found in HTML response."
    return match.group(1)


def register_and_login(
    client,
    *,
    full_name: str = "Alex Morgan",
    email: str = "alex.morgan@example.test",
    password: str = "SecurePass123!",
):
    get_res = client.get("/register")
    token = extract_csrf(get_res.data)
    res = client.post(
        "/register",
        data={
            "csrf_token": token,
            "full_name": full_name,
            "email": email,
            "target_role": "Python Engineer",
            "password": password,
            "confirm_password": password,
            "privacy_consent": "on",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Account created" in res.data or b"Overview" in res.data
    return res


def login_user_client(client, *, email: str, password: str):
    get_res = client.get("/login")
    token = extract_csrf(get_res.data)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": password,
        },
        follow_redirects=True,
    )


def make_pdf_bytes(text: str) -> bytes:
    """Create a valid selectable-text synthetic PDF in memory via PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    if text:
        page.insert_text((48, 48), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def make_empty_pdf_bytes() -> bytes:
    """Create a valid blank PDF containing no text or images."""
    doc = fitz.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def make_scanned_pdf_bytes() -> bytes:
    """Create a synthetic image-only PDF simulating a scanned resume with zero selectable text."""
    img_buf = io.BytesIO()
    img = Image.new("RGB", (400, 520), color=(245, 245, 245))
    img.save(img_buf, format="PNG")
    img_bytes = img_buf.getvalue()

    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(fitz.Rect(20, 20, 420, 540), stream=img_bytes)
    data = doc.tobytes()
    doc.close()
    return data


def make_docx_bytes(
    paragraphs: list[str],
    table_rows: list[list[str]] | None = None,
    header_text: str | None = None,
) -> bytes:
    """Create a valid synthetic DOCX resume in memory."""
    document = docx.Document()
    if header_text:
        document.sections[0].header.paragraphs[0].text = header_text
    for line in paragraphs:
        document.add_paragraph(line)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, cell_val in enumerate(row):
                table.cell(r_idx, c_idx).text = cell_val
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


SAMPLE_SYNTHETIC_RESUME_TEXT = (
    "Alex Morgan\n"
    "alex.morgan@example.test | +1 (555) 100-2020 | linkedin.com/in/alexmorgan | github.com/alexmorgan\n\n"
    "Professional Summary\n"
    "Backend engineer experienced in Python web APIs, relational databases, and automated testing.\n\n"
    "Work Experience\n"
    "Backend Engineer - Example Cloud Corp (2022 - Present)\n"
    "- Built Flask and SQLAlchemy REST APIs serving 50,000 monthly users with 99.9% uptime.\n"
    "- Reduced MySQL query latency by 38% via index optimization and Redis caching.\n"
    "- Automated Pytest CI/CD workflows in GitHub Actions, raising test coverage to 92%.\n\n"
    "Projects\n"
    "Resume Analytics CLI\n"
    "- Implemented Python and scikit-learn text matching pipeline deployed in Docker.\n\n"
    "Technical Skills\n"
    "Python, Flask, SQLAlchemy, SQL, MySQL, PostgreSQL, Redis, Docker, Git, GitHub Actions, Pytest, REST APIs, scikit-learn, Linux\n\n"
    "Education\n"
    "B.S. Computer Science, Example University (2021)\n"
)

SAMPLE_JOB_DESCRIPTION = (
    "Senior Python Backend Engineer\n"
    "Requirements:\n"
    "- Strong experience with Python, Flask, SQLAlchemy, and REST APIs.\n"
    "- Hands-on MySQL or PostgreSQL database design and Redis caching.\n"
    "- Automated testing with Pytest, Docker containerization, and GitHub Actions CI/CD.\n"
    "- Production deployment on AWS with Application Security awareness.\n"
    "Preferred:\n"
    "- Familiarity with Kubernetes and Terraform.\n"
)
