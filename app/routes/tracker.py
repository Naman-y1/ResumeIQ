"""Job Application Tracker blueprint."""

from __future__ import annotations

from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from app.services.workspace_service import get_tracker_summary

tracker_bp = Blueprint("tracker", __name__, url_prefix="/tracker")


@tracker_bp.get("")
@login_required
def index():
    status_filter = (request.args.get("status", "") or "").strip().lower()
    search_query = (request.args.get("q", "") or "").strip()
    summary = get_tracker_summary(
        user=current_user,
        status_filter=status_filter,
        search_query=search_query,
    )
    return render_template(
        "tracker/index.html",
        summary=summary,
        selected_status=status_filter,
        search_query=search_query,
    )
