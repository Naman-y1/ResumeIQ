"""Flask application factory, error handlers, security hooks, and CLI commands."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import click
import fitz
from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.datastructures import FileStorage
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import CONFIG_MAP, DevelopmentConfig
from app.extensions import csrf, db, limiter, login_manager, migrate
from app.utils.security import apply_security_headers


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Enforce ON DELETE CASCADE when running against SQLite in tests or local fallback."""
    module_name = type(dbapi_connection).__module__
    if "sqlite" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


event.listen(Engine, "connect", _enable_sqlite_foreign_keys)


def _wants_json_response() -> bool:
    if request.path.startswith("/api/") or request.path.endswith("/json"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return best == "application/json" and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        if _wants_json_response():
            return jsonify({"error": "Invalid or expired CSRF token.", "code": 400}), 400
        return render_template("errors/400.html", message="Your security session token expired. Please refresh and submit again."), 400

    @app.errorhandler(400)
    def bad_request(error):
        if _wants_json_response():
            return jsonify({"error": "Bad request.", "code": 400}), 400
        return render_template("errors/400.html", message=getattr(error, "description", "The request could not be processed.")), 400

    @app.errorhandler(403)
    def forbidden(_error):
        if _wants_json_response():
            return jsonify({"error": "You do not have permission to access this resource.", "code": 403}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        if _wants_json_response():
            return jsonify({"error": "The requested resource was not found.", "code": 404}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def request_entity_too_large(_error):
        limit_mb = round(app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024) / (1024 * 1024), 1)
        msg = f"Uploaded file exceeds the maximum allowed limit of {limit_mb:g} MB."
        if _wants_json_response():
            return jsonify({"error": msg, "code": 413}), 413
        return render_template("errors/413.html", limit_mb=limit_mb), 413

    @app.errorhandler(429)
    def too_many_requests(_error):
        msg = "Too many attempts. Please wait a moment before trying again."
        if _wants_json_response():
            return jsonify({"error": msg, "code": 429}), 429
        return render_template("errors/429.html"), 429

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        if _wants_json_response():
            return jsonify({"error": "An unexpected internal error occurred.", "code": 500}), 500
        return render_template("errors/500.html"), 500


def _register_template_filters(app: Flask) -> None:
    @app.template_filter("fmt_date")
    def fmt_date(value):
        if value is None:
            return "—"
        return value.strftime("%b %d, %Y")

    @app.template_filter("fmt_datetime")
    def fmt_datetime(value):
        if value is None:
            return "—"
        return value.strftime("%b %d, %Y · %H:%M UTC")

    @app.template_filter("fmt_filesize")
    def fmt_filesize(num_bytes):
        try:
            size = float(num_bytes)
        except (TypeError, ValueError):
            return "0 KB"
        if size < 1024:
            return f"{int(size)} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / (1024 * 1024):.2f} MB"

    @app.context_processor
    def inject_brand():
        return {
            "app_name": app.config.get("APP_NAME", "ResumeIQ"),
            "app_tagline": app.config.get("APP_TAGLINE", "Make your next career move count."),
            "max_upload_mb": round(app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024) / (1024 * 1024), 1),
        }


def _register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_command():
        """Create all database tables directly from SQLAlchemy models."""
        db.create_all()
        click.echo("ResumeIQ database tables initialized.")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Development-only command to seed a synthetic sample account and analyses."""
        if not app.debug:
            raise click.ClickException("seed-demo can only be executed in debug development mode.")

        from app.models.user import User
        from app.services.workspace_service import create_job_analysis, ingest_uploaded_resume

        db.create_all()
        demo_email = "demo@resumeiq.app"
        user = User.query.filter_by(email=demo_email).first()
        if user is None:
            user = User(
                full_name="Jordan Avery",
                email=demo_email,
                target_role="Backend Python Engineer",
                headline="Python & distributed web APIs",
            )
            user.set_password("DemoPass123!")
            db.session.add(user)
            db.session.commit()

        # Build a synthetic sample PDF resume in memory
        doc = fitz.open()
        page = doc.new_page()
        sample_resume_text = (
            "Jordan Avery\n"
            "jordan.avery@example.com | +1 (555) 234-5678 | linkedin.com/in/jordanavery | github.com/jordanavery\n\n"
            "Professional Summary\n"
            "Backend software engineer with 4+ years building Python web services, REST APIs, and relational data models.\n\n"
            "Work Experience\n"
            "Software Engineer - Northwind Cloud (2022 - Present)\n"
            "- Engineered Flask and SQLAlchemy REST APIs serving 85,000 monthly active users with 99.95% uptime.\n"
            "- Reduced MySQL query latency by 42% through composite indexing and Redis response caching.\n"
            "- Built automated pytest suites and GitHub Actions CI/CD pipelines raising test coverage to 91%.\n"
            "Junior Developer - Harbor Systems (2020 - 2022)\n"
            "- Developed Dockerized Python microservices and PostgreSQL reporting workflows saving 12 hours per week.\n\n"
            "Projects\n"
            "MetricPulse Telemetry API\n"
            "- Built a FastAPI and Docker analytics collector processing 250,000 events/day.\n\n"
            "Technical Skills\n"
            "Python, Flask, FastAPI, SQLAlchemy, SQL, MySQL, PostgreSQL, Redis, Docker, Git, GitHub Actions, Pytest, REST APIs, Linux, HTML5, CSS3, JavaScript\n\n"
            "Education\n"
            "B.S. in Computer Science, State University (2020)\n"
        )
        page.insert_text((50, 50), sample_resume_text, fontsize=10)
        pdf_bytes = doc.tobytes()
        doc.close()

        fs = FileStorage(
            stream=io.BytesIO(pdf_bytes),
            filename="jordan_avery_backend_resume.pdf",
            content_type="application/pdf",
        )
        resume = ingest_uploaded_resume(
            user=user,
            file_storage=fs,
            upload_folder=app.config["UPLOAD_FOLDER"],
            max_bytes=app.config["MAX_CONTENT_LENGTH"],
            ocr_provider_name=app.config.get("OCR_PROVIDER"),
            taxonomy_path=app.config.get("SKILL_TAXONOMY_PATH"),
        )

        jd_one = (
            "We are hiring a Senior Python Backend Engineer to build scalable web applications and internal platforms.\n"
            "Requirements:\n"
            "- 3+ years of production experience with Python, Flask or FastAPI, and SQLAlchemy.\n"
            "- Strong relational database experience with MySQL or PostgreSQL and Redis caching.\n"
            "- Experience building REST APIs, automated testing with Pytest, Docker containerization, and CI/CD via GitHub Actions.\n"
            "- Familiarity with AWS cloud infrastructure and Application Security best practices (OWASP, CSRF, JWT).\n"
            "Preferred:\n"
            "- Experience with Kubernetes, Terraform, and Prometheus observability."
        )
        jd_two = (
            "Full-Stack Platform Engineer\n"
            "Requirements:\n"
            "- Proficiency in TypeScript, React, Next.js, Node.js, and GraphQL APIs.\n"
            "- Experience with PostgreSQL, AWS, Docker, and Kubernetes deployments.\n"
            "- Strong communication, cross-functional collaboration, and unit testing skills."
        )

        create_job_analysis(
            user=user,
            resume=resume,
            job_title="Senior Python Backend Engineer",
            company_name="Meridian FinTech",
            job_description=jd_one,
            taxonomy_path=app.config.get("SKILL_TAXONOMY_PATH"),
        )
        create_job_analysis(
            user=user,
            resume=resume,
            job_title="Full-Stack Platform Engineer",
            company_name="Looma Labs",
            job_description=jd_two,
            taxonomy_path=app.config.get("SKILL_TAXONOMY_PATH"),
        )
        click.echo("Seeded synthetic development demo account: demo@resumeiq.app / DemoPass123!")


def create_app(
    config_name: str | None = None,
    config_override: dict[str, Any] | None = None,
) -> Flask:
    """Create and configure the ResumeIQ Flask application instance."""
    root_path = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        template_folder=str(root_path / "templates"),
        static_folder=str(root_path / "static"),
    )

    env_name = (config_name or os.getenv("FLASK_ENV") or "development").strip().lower()
    config_cls = CONFIG_MAP.get(env_name, DevelopmentConfig)
    app.config.from_object(config_cls)

    if config_override:
        app.config.update(config_override)

    # Ensure SQLite URIs never carry MySQL-only pool options
    db_uri = str(app.config.get("SQLALCHEMY_DATABASE_URI", ""))
    if db_uri.startswith("sqlite"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}

    if env_name == "production" and not app.config.get("TESTING"):
        secret = str(app.config.get("SECRET_KEY", "") or "")
        lowered_secret = secret.lower()
        weak_markers = ("dev-only", "replace-with", "change_me", "changeme", "secret-key", "example")
        if not secret or len(secret) < 32 or any(marker in lowered_secret for marker in weak_markers):
            raise RuntimeError(
                "SECRET_KEY must be configured with a strong random value (32+ chars, non-placeholder) in production."
            )

    proxy_hops = int(app.config.get("TRUST_PROXY_COUNT", 0) or 0)
    if proxy_hops > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_hops,
            x_proto=proxy_hops,
            x_host=proxy_hops,
            x_prefix=proxy_hops,
        )

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    # Initialize Flask extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Ensure models are imported so SQLAlchemy & Flask-Migrate register metadata
    from app import models  # noqa: F401
    from app.routes import analysis_bp, auth_bp, dashboard_bp, main_bp, resume_bp, taxonomy_bp, tracker_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(resume_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(tracker_bp)
    app.register_blueprint(taxonomy_bp)

    _register_error_handlers(app)
    _register_template_filters(app)
    _register_cli(app)

    app.after_request(apply_security_headers)

    return app
