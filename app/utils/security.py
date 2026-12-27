"""Security helpers: safe redirects, ownership checks, and HTTP security headers."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

from flask import Response, abort, request

from app.extensions import db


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


def get_owned_record_or_abort(model, record_id: int, user_id: int):
    """Fetch a model row by PK and strictly verify ownership.

    Returns 404 when the record does not exist and 403 when it belongs to another user.
    """
    record = db.session.get(model, record_id)
    if record is None:
        abort(404)
    if getattr(record, "user_id", None) != user_id:
        abort(403)
    return record


def apply_security_headers(response: Response) -> Response:
    """Attach baseline security headers to every HTTP response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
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
