"""Public landing, privacy policy, and health check routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template

from app.services.skill_extractor import SkillExtractor

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def landing():
    extractor = SkillExtractor()
    return render_template(
        "landing.html",
        taxonomy_count=extractor.taxonomy_size,
        taxonomy_categories=extractor.categories,
    )


@main_bp.get("/privacy")
def privacy():
    return render_template("privacy.html")


@main_bp.get("/health")
def health():
    return jsonify({"status": "ok", "service": "ResumeIQ"}), 200
