"""Signed expiring tokens (itsdangerous) and pluggable SMTP transactional email service."""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

logger = logging.getLogger(__name__)

SALT_EMAIL_VERIFY = "resumeiq-email-verify-v1"
SALT_PASSWORD_RESET = "resumeiq-password-reset-v1"


@dataclass(frozen=True)
class EmailDispatchResult:
    """Outcome of sending a transactional email."""

    sent_via_smtp: bool
    note: str
    dev_link: str | None = None


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def generate_signed_token(email: str, salt: str) -> str:
    """Create a tamper-proof, timestamped token for email verification or password reset."""
    return _get_serializer().dumps(email.strip().lower(), salt=salt)


def verify_signed_token(token: str, salt: str, max_age: int | None = None) -> tuple[str | None, str | None]:
    """Validate a signed token and return ``(email, error_message)``."""
    ttl = max_age if max_age is not None else int(current_app.config.get("TOKEN_MAX_AGE_SECONDS", 1800))
    try:
        email = _get_serializer().loads(token, salt=salt, max_age=ttl)
        return str(email).strip().lower(), None
    except SignatureExpired:
        return None, "This security link has expired. Please request a new one."
    except BadSignature:
        return None, "This security link is invalid."


def send_transactional_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    action_url: str | None = None,
) -> EmailDispatchResult:
    """Send an email via SMTP when MAIL_SERVER is configured, or log safely in development."""
    mail_server = (current_app.config.get("MAIL_SERVER") or "").strip()
    mail_port = int(current_app.config.get("MAIL_PORT", 1025))
    sender = current_app.config.get("MAIL_DEFAULT_SENDER", "no-reply@resumeiq.local")

    if not mail_server:
        logger.info("[ResumeIQ Mail Dev Preview] To=%s | Subject=%s | Link=%s", to_email, subject, action_url)
        dev_link = action_url if (current_app.debug or current_app.testing) else None
        return EmailDispatchResult(
            sent_via_smtp=False,
            note="SMTP is not configured (MAIL_SERVER unset); link logged in development mode.",
            dev_link=dev_link,
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(text_body)

    username = (current_app.config.get("MAIL_USERNAME") or "").strip()
    password = current_app.config.get("MAIL_PASSWORD") or ""
    use_ssl = bool(current_app.config.get("MAIL_USE_SSL", False))
    use_tls = bool(current_app.config.get("MAIL_USE_TLS", False))

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(mail_server, mail_port, timeout=10) as smtp:
                if username:
                    smtp.login(username, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(mail_server, mail_port, timeout=10) as smtp:
                if use_tls:
                    smtp.starttls()
                if username:
                    smtp.login(username, password)
                smtp.send_message(msg)
        return EmailDispatchResult(sent_via_smtp=True, note="Email delivered via SMTP.")
    except Exception as exc:
        logger.warning("Failed to deliver email via SMTP (%s:%s): %s", mail_server, mail_port, exc)
        return EmailDispatchResult(
            sent_via_smtp=False,
            note="SMTP delivery failed; verify MAIL_SERVER settings.",
            dev_link=action_url if current_app.debug else None,
        )
