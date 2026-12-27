"""User dashboard view and live JSON metrics endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from app.services.workspace_service import get_dashboard_summary

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/dashboard")
@login_required
def index():
    summary = get_dashboard_summary(current_user)
    return render_template("dashboard/index.html", summary=summary)


@dashboard_bp.get("/api/dashboard/metrics")
@login_required
def metrics_api():
    summary = get_dashboard_summary(current_user)
    return jsonify({
        "total_resumes": summary["total_resumes"],
        "total_analyses": summary["total_analyses"],
        "latest_score": summary["latest_score"],
        "avg_score": summary["avg_score"],
        "best_score": summary["best_score"],
        "score_trend": summary["score_trend"],
        "category_summary": summary["category_summary"],
        "top_missing_skills": summary["top_missing_skills"],
    }), 200
