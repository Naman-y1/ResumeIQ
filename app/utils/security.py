"""Security helpers: safe redirects, canonical URLs, ownership checks, and HTTP security headers."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

from flask import Response, abort, current_app, g, request, session, url_for
from flask_login import current_user

from app.extensions import db

SENSITIVE_NO_CACHE_ENDPOINTS = {
    "auth.login",
    "auth.register",
    "auth.forgot_password",
    "auth.reset_password",
    "auth.verify_email",
    "auth.profile",
    "resume.download",
    "analysis.download_pdf",
    "analysis.detail_json",
    "dashboard.metrics_api",
}

NO_REFERRER_ENDPOINTS = {
    "auth.reset_password",
    "auth.verify_email",
}


def is_safe_redirect_url(target: str | None) -> bool:
    """Verify a redirect target stays on the same origin."""
    if not target:
        return False
    # Reject protocol-relative URLs like //evil.com
    if target.startswith("//") or "\\" in target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def build_external_url(endpoint: str, **values) -> str:
    """Build an external URL anchored to APP_BASE_URL when configured to prevent Host header injection."""
    base_url = (current_app.config.get("APP_BASE_URL") or "").strip().rstrip("/")
    if base_url:
        parsed = urlparse(base_url)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            path = url_for(endpoint, _external=False, **values)
            return f"{base_url}{path}"
    return url_for(endpoint, _external=True, **values)


def get_owned_record_or_abort(model, record_id: int, user_id: int):
    """Fetch a model row by PK and strictly verify ownership.

    Returns 404 uniformly for both missing and unowned records to prevent authenticated ID enumeration.
    """
    record = db.session.get(model, record_id)
    if record is None or getattr(record, "user_id", None) != user_id:
        abort(404)
    return record


def rotate_session_state() -> None:
    """Clear pre-auth session state, drop cached CSRF token in g, and enable session timeout."""
    session.clear()
    g.pop("csrf_token", None)
    session.permanent = True


def escape_like_pattern(term: str) -> str:
    """Escape SQL LIKE wildcard characters (%, _, \\) safely."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def apply_security_headers(response: Response) -> Response:
    """Attach hardened security headers to every HTTP response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )

    endpoint = request.endpoint or ""
    if endpoint in NO_REFERRER_ENDPOINTS:
        response.headers["Referrer-Policy"] = "no-referrer"
    else:
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    if current_app.config.get("SESSION_COOKIE_SECURE") or request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )

    if current_user.is_authenticated or endpoint in SENSITIVE_NO_CACHE_ENDPOINTS:
        response.headers["Cache-Control"] = "no-store, private, max-age=0"
        response.headers["Pragma"] = "no-cache"

    csp = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )
    response.headers.setdefault("Content-Security-Policy", csp)
    return response
