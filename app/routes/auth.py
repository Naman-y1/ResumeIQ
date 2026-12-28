"""Authentication, email verification, password reset, profile settings, and account deletion routes."""

from __future__ import annotations

import hmac

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db, limiter
from app.models.analysis import Analysis
from app.models.resume import Resume
from app.models.user import User, utcnow
from app.services.email_service import (
    SALT_EMAIL_VERIFY,
    generate_password_reset_token,
    generate_signed_token,
    password_hash_fingerprint,
    send_transactional_email,
    verify_password_reset_token,
    verify_signed_token,
)
from app.services.workspace_service import delete_user_account_and_files
from app.utils.security import build_external_url, is_safe_redirect_url, rotate_session_state
from app.utils.validators import (
    validate_email_input,
    validate_full_name,
    validate_optional_short_text,
    validate_password,
)

auth_bp = Blueprint("auth", __name__)


def _dispatch_verification_email(user: User):
    token = generate_signed_token(user.email, SALT_EMAIL_VERIFY)
    verify_url = build_external_url("auth.verify_email", token=token)
    body = (
        f"Hi {user.full_name},\n\n"
        f"Please verify your ResumeIQ email address by opening the link below:\n{verify_url}\n\n"
        "This link expires in 30 minutes. If you did not create this account, you can safely ignore this message.\n"
    )
    return send_transactional_email(
        to_email=user.email,
        subject="Verify your ResumeIQ email address",
        text_body=body,
        action_url=verify_url,
    )


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute; 30 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form_data = {"full_name": "", "email": "", "target_role": ""}
    errors: dict[str, str] = {}

    if request.method == "POST":
        raw_name = request.form.get("full_name", "")
        raw_email = request.form.get("email", "")
        raw_target_role = request.form.get("target_role", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        privacy_consent = request.form.get("privacy_consent") == "on"

        full_name, name_err = validate_full_name(raw_name)
        email, email_err = validate_email_input(raw_email)
        target_role, role_err = validate_optional_short_text(raw_target_role, "Target role", 120)
        pw_err = validate_password(password)

        form_data = {
            "full_name": full_name,
            "email": email,
            "target_role": target_role or "",
        }

        if name_err:
            errors["full_name"] = name_err
        if email_err:
            errors["email"] = email_err
        if role_err:
            errors["target_role"] = role_err
        if pw_err:
            errors["password"] = pw_err
        if password != confirm_password:
            errors["confirm_password"] = "Passwords do not match."
        if not privacy_consent:
            errors["privacy_consent"] = "Please acknowledge the ResumeIQ privacy notice to create an account."

        if not errors:
            existing = User.query.filter_by(email=email).first()
            if existing is not None:
                errors["email"] = "An account with this email address already exists."

        if not errors:
            user = User(
                full_name=full_name,
                email=email,
                target_role=target_role,
                last_login_at=utcnow(),
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            _dispatch_verification_email(user)
            rotate_session_state()
            login_user(user, remember=False)
            flash("Account created. Upload your first resume to start analyzing job matches.", "success")
            return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html", form_data=form_data, errors=errors)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form_data = {"email": ""}
    error_message: str | None = None

    if request.method == "POST":
        email, email_err = validate_email_input(request.form.get("email", ""))
        password = request.form.get("password", "")
        remember = request.form.get("remember_me") == "on"
        form_data["email"] = email

        if email_err or not password:
            error_message = "Please enter a valid email address and password."
        else:
            user = User.query.filter_by(email=email).first()
            if user is None or not user.check_password(password) or not user.is_active:
                error_message = "Invalid email address or password."
            else:
                user.last_login_at = utcnow()
                db.session.commit()
                rotate_session_state()
                login_user(user, remember=remember)

                next_url = request.args.get("next") or request.form.get("next")
                if next_url and is_safe_redirect_url(next_url):
                    return redirect(next_url)
                return redirect(url_for("dashboard.index"))

    return render_template(
        "auth/login.html",
        form_data=form_data,
        error_message=error_message,
        next_url=request.args.get("next", ""),
    )


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute; 15 per hour", methods=["POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    submitted = False
    dev_reset_link: str | None = None
    error_message: str | None = None

    if request.method == "POST":
        email, email_err = validate_email_input(request.form.get("email", ""))
        if email_err:
            error_message = email_err
        else:
            submitted = True
            user = User.query.filter_by(email=email).first()
            if user is not None and user.is_active:
                token = generate_password_reset_token(user.email, user.password_hash)
                reset_url = build_external_url("auth.reset_password", token=token)
                body = (
                    f"Hi {user.full_name},\n\n"
                    f"Reset your ResumeIQ password using the secure link below:\n{reset_url}\n\n"
                    "This link expires in 30 minutes and can only be used once. If you did not request a reset, ignore this email.\n"
                )
                dispatch = send_transactional_email(
                    to_email=user.email,
                    subject="Reset your ResumeIQ password",
                    text_body=body,
                    action_url=reset_url,
                )
                if dispatch.dev_link and current_app.debug:
                    dev_reset_link = dispatch.dev_link

    return render_template(
        "auth/forgot_password.html",
        submitted=submitted,
        error_message=error_message,
        dev_reset_link=dev_reset_link,
    )


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def reset_password(token: str):
    email, token_fp, token_err = verify_password_reset_token(token)
    if token_err or not email or not token_fp:
        flash(token_err or "Invalid password reset link.", "danger")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email).first()
    if user is None or not user.is_active:
        flash("Account associated with this reset link was not found.", "danger")
        return redirect(url_for("auth.forgot_password"))

    if not hmac.compare_digest(token_fp, password_hash_fingerprint(user.password_hash)):
        flash("This password reset link has already been used or superseded. Please request a new one.", "danger")
        return redirect(url_for("auth.forgot_password"))

    errors: dict[str, str] = {}
    if request.method == "POST":
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")
        pw_err = validate_password(new_pw)
        if pw_err:
            errors["new_password"] = pw_err
        if new_pw != confirm_pw:
            errors["confirm_password"] = "Passwords do not match."

        if not errors:
            user.set_password(new_pw)
            db.session.commit()
            flash("Your password has been reset. You can now sign in with your new password.", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token, errors=errors)


@auth_bp.get("/verify-email/<token>")
def verify_email(token: str):
    email, token_err = verify_signed_token(token, SALT_EMAIL_VERIFY)
    if token_err or not email:
        flash(token_err or "Invalid verification link.", "danger")
        return redirect(url_for("dashboard.index" if current_user.is_authenticated else "auth.login"))

    user = User.query.filter_by(email=email).first()
    if user is None:
        flash("Account could not be verified.", "danger")
        return redirect(url_for("auth.login"))

    if not user.email_verified:
        user.email_verified = True
        user.email_verified_at = utcnow()
        db.session.commit()
    flash("Email address verified successfully.", "success")
    return redirect(url_for("auth.profile" if current_user.is_authenticated else "auth.login"))


@auth_bp.post("/profile/resend-verification")
@login_required
@limiter.limit("5 per hour")
def resend_verification():
    if current_user.email_verified:
        flash("Your email address is already verified.", "info")
        return redirect(url_for("auth.profile"))

    dispatch = _dispatch_verification_email(current_user)
    if dispatch.sent_via_smtp:
        flash("A new verification link has been sent to your email address.", "success")
    elif dispatch.dev_link and current_app.debug:
        flash(f"SMTP not configured (dev mode). Open this verification link: {dispatch.dev_link}", "info")
    else:
        flash("Verification link generated. Configure MAIL_SERVER in .env to deliver emails via SMTP.", "info")
    return redirect(url_for("auth.profile"))


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out securely.", "info")
    return redirect(url_for("main.landing"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per minute", methods=["POST"])
def profile():
    profile_errors: dict[str, str] = {}
    password_errors: dict[str, str] = {}
    delete_error: str | None = None

    if request.method == "POST":
        action = request.form.get("action", "update_profile")

        if action == "update_profile":
            full_name, name_err = validate_full_name(request.form.get("full_name", ""))
            target_role, role_err = validate_optional_short_text(request.form.get("target_role", ""), "Target role", 120)
            headline, headline_err = validate_optional_short_text(request.form.get("headline", ""), "Headline", 200)

            if name_err:
                profile_errors["full_name"] = name_err
            if role_err:
                profile_errors["target_role"] = role_err
            if headline_err:
                profile_errors["headline"] = headline_err

            if not profile_errors:
                current_user.full_name = full_name
                current_user.target_role = target_role
                current_user.headline = headline
                db.session.commit()
                flash("Profile settings updated.", "success")
                return redirect(url_for("auth.profile"))

        elif action == "change_password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_new_password", "")

            if not current_user.check_password(current_pw):
                password_errors["current_password"] = "Current password is incorrect."
            pw_err = validate_password(new_pw)
            if pw_err:
                password_errors["new_password"] = pw_err
            if new_pw != confirm_pw:
                password_errors["confirm_new_password"] = "New passwords do not match."
            if not password_errors and current_pw == new_pw:
                password_errors["new_password"] = "New password must be different from your current password."

            if not password_errors:
                current_user.set_password(new_pw)
                db.session.commit()
                # Rotate active session with the new password fingerprint; all other sessions are invalidated
                user_ref = db.session.get(User, current_user.id)
                rotate_session_state()
                if user_ref is not None:
                    login_user(user_ref, remember=False)
                flash("Your password has been updated and other active sessions were signed out.", "success")
                return redirect(url_for("auth.profile"))

    resume_count = Resume.query.filter_by(user_id=current_user.id).count()
    analysis_count = Analysis.query.filter_by(user_id=current_user.id).count()

    return render_template(
        "auth/profile.html",
        profile_errors=profile_errors,
        password_errors=password_errors,
        delete_error=delete_error,
        resume_count=resume_count,
        analysis_count=analysis_count,
    )


@auth_bp.post("/profile/delete")
@login_required
@limiter.limit("5 per 15 minutes")
def delete_account():
    password = request.form.get("delete_password", "")
    confirmation = (request.form.get("delete_confirmation", "") or "").strip().upper()

    if not current_user.check_password(password):
        flash("Account deletion cancelled: password did not match.", "danger")
        return redirect(url_for("auth.profile"))

    if confirmation != "DELETE":
        flash("Account deletion cancelled: please type DELETE to confirm.", "danger")
        return redirect(url_for("auth.profile"))

    user = db.session.get(User, current_user.id)
    logout_user()
    if user is not None:
        delete_user_account_and_files(user, current_app.config["UPLOAD_FOLDER"])

    flash("Your account, uploaded resumes, and analysis history have been permanently deleted.", "info")
    return redirect(url_for("main.landing"))
