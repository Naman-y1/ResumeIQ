"""Application configuration classes driven by environment variables."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def build_database_uri() -> str:
    """Build SQLAlchemy database URI from DATABASE_URL or MySQL 8 env variables."""
    direct_url = os.getenv("DATABASE_URL", "").strip()
    if direct_url:
        return direct_url

    host = os.getenv("MYSQL_HOST", "127.0.0.1").strip()
    port = os.getenv("MYSQL_PORT", "3306").strip()
    user = quote_plus(os.getenv("MYSQL_USER", "resumeiq_user").strip())
    password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
    database = os.getenv("MYSQL_DATABASE", "resumeiq").strip()
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{database}?charset=utf8mb4"


def _resolve_upload_folder() -> str:
    raw = os.getenv("UPLOAD_FOLDER", "uploads").strip() or "uploads"
    path = Path(raw)
    if not path.is_absolute():
        path = (BASE_DIR / path).resolve()
    return str(path)


class BaseConfig:
    """Shared base configuration for ResumeIQ."""

    APP_NAME = "ResumeIQ"
    APP_TAGLINE = "Make your next career move count."

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-before-production-resumeiq-key")

    SQLALCHEMY_DATABASE_URI = build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else {
            "pool_pre_ping": True,
            "pool_recycle": 280,
        }
    )

    UPLOAD_FOLDER = _resolve_upload_folder()
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(5 * 1024 * 1024)))
    ALLOWED_EXTENSIONS = {"pdf", "docx"}

    # Session and cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), default=False)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = _as_bool(os.getenv("REMEMBER_COOKIE_SECURE"), default=False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    # CSRF protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Rate limiting
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_ENABLED = True

    # Services & optional extension points
    OCR_PROVIDER = os.getenv("OCR_PROVIDER", "none").strip().lower()
    SKILL_TAXONOMY_PATH = os.getenv("SKILL_TAXONOMY_PATH", "").strip()
    ANALYSES_PER_PAGE = 10
    MAX_CUSTOM_SKILLS_PER_USER = int(os.getenv("MAX_CUSTOM_SKILLS_PER_USER", "100"))

    # Canonical external base URL & reverse proxy trust settings
    APP_BASE_URL = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    TRUST_PROXY_COUNT = max(0, int(os.getenv("TRUST_PROXY_COUNT", "0")))

    # Email / SMTP settings for email verification and password reset (optional in local dev)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "").strip()
    MAIL_PORT = int(os.getenv("MAIL_PORT", "1025"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "").strip()
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_USE_TLS = _as_bool(os.getenv("MAIL_USE_TLS"), default=False)
    MAIL_USE_SSL = _as_bool(os.getenv("MAIL_USE_SSL"), default=False)
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "no-reply@resumeiq.local").strip()
    TOKEN_MAX_AGE_SECONDS = int(os.getenv("TOKEN_MAX_AGE_SECONDS", "1800"))

    # Optional opt-in AI bullet rewriter hook (never enabled without explicit API key)
    AI_REWRITE_PROVIDER = os.getenv("AI_REWRITE_PROVIDER", "none").strip().lower()
    AI_REWRITE_API_KEY = os.getenv("AI_REWRITE_API_KEY", "").strip()


class DevelopmentConfig(BaseConfig):
    """Local development settings."""

    DEBUG = True


class TestingConfig(BaseConfig):
    """Isolated testing settings using an ephemeral SQLite database."""

    TESTING = True
    DEBUG = False
    SECRET_KEY = "test-secret-key-resumeiq-suite"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = True
    RATELIMIT_ENABLED = False
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), default=True)
    REMEMBER_COOKIE_SECURE = _as_bool(os.getenv("REMEMBER_COOKIE_SECURE"), default=True)


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
