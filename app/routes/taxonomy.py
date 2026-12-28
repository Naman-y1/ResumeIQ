"""Custom Skill Taxonomy Manager & prebuilt industry packs blueprint."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db, limiter
from app.models.user import UserCustomSkill
from app.services.skill_extractor import SkillExtractor
from app.services.skill_taxonomy import INDUSTRY_TAXONOMY_PACKS
from app.services.workspace_service import activate_industry_pack, get_user_extra_taxonomy, remove_industry_pack
from app.utils.security import get_owned_record_or_abort
from app.utils.validators import validate_custom_skill

taxonomy_bp = Blueprint("taxonomy", __name__, url_prefix="/taxonomy")


@taxonomy_bp.get("")
@login_required
def index():
    user_skills = (
        UserCustomSkill.query.filter_by(user_id=current_user.id)
        .order_by(UserCustomSkill.category, UserCustomSkill.skill_name)
        .all()
    )
    active_packs = {row.pack_name for row in user_skills if row.pack_name}

    base_extractor = SkillExtractor()
    merged_extractor = SkillExtractor(extra_entries=get_user_extra_taxonomy(current_user))

    return render_template(
        "taxonomy/index.html",
        user_skills=user_skills,
        packs=INDUSTRY_TAXONOMY_PACKS,
        active_packs=active_packs,
        builtin_count=base_extractor.taxonomy_size,
        merged_count=merged_extractor.taxonomy_size,
        builtin_categories=base_extractor.categories,
        form_data={"skill_name": "", "category": "", "aliases": ""},
        errors={},
    )


@taxonomy_bp.post("/skills")
@login_required
@limiter.limit("30 per minute")
def add_skill():
    raw_name = request.form.get("skill_name", "")
    raw_category = request.form.get("category", "")
    raw_aliases = request.form.get("aliases", "")

    parsed, errors = validate_custom_skill(raw_name, raw_category, raw_aliases)

    max_skills = int(current_app.config.get("MAX_CUSTOM_SKILLS_PER_USER", 100))
    current_count = UserCustomSkill.query.filter_by(user_id=current_user.id).count()
    if not errors and current_count >= max_skills:
        errors["skill_name"] = f"You have reached the maximum limit of {max_skills} custom skills."

    if not errors and parsed is not None:
        existing = (
            UserCustomSkill.query.filter_by(user_id=current_user.id)
            .filter(db.func.lower(UserCustomSkill.skill_name) == parsed["skill_name"].lower())
            .first()
        )
        if existing is not None:
            errors["skill_name"] = f"'{parsed['skill_name']}' is already in your custom taxonomy."

    if errors or parsed is None:
        user_skills = (
            UserCustomSkill.query.filter_by(user_id=current_user.id)
            .order_by(UserCustomSkill.category, UserCustomSkill.skill_name)
            .all()
        )
        active_packs = {row.pack_name for row in user_skills if row.pack_name}
        base_extractor = SkillExtractor()
        merged_extractor = SkillExtractor(extra_entries=get_user_extra_taxonomy(current_user))
        return render_template(
            "taxonomy/index.html",
            user_skills=user_skills,
            packs=INDUSTRY_TAXONOMY_PACKS,
            active_packs=active_packs,
            builtin_count=base_extractor.taxonomy_size,
            merged_count=merged_extractor.taxonomy_size,
            builtin_categories=base_extractor.categories,
            form_data={"skill_name": raw_name, "category": raw_category, "aliases": raw_aliases},
            errors=errors,
        ), 200

    skill = UserCustomSkill(
        user_id=current_user.id,
        skill_name=parsed["skill_name"],
        category=parsed["category"],
        aliases_json=parsed["aliases"],
        pack_name=None,
    )
    db.session.add(skill)
    db.session.commit()
    flash(f"Added '{skill.skill_name}' to your custom skill taxonomy.", "success")
    return redirect(url_for("taxonomy.index"))


@taxonomy_bp.post("/skills/<int:skill_id>/delete")
@login_required
def delete_skill(skill_id: int):
    skill = get_owned_record_or_abort(UserCustomSkill, skill_id, current_user.id)
    name = skill.skill_name
    db.session.delete(skill)
    db.session.commit()
    flash(f"Removed '{name}' from your custom taxonomy.", "info")
    return redirect(url_for("taxonomy.index"))


@taxonomy_bp.post("/packs/<pack_key>/activate")
@login_required
@limiter.limit("20 per minute")
def activate_pack(pack_key: str):
    if pack_key not in INDUSTRY_TAXONOMY_PACKS:
        flash("Unknown industry taxonomy pack.", "danger")
        return redirect(url_for("taxonomy.index"))

    max_skills = int(current_app.config.get("MAX_CUSTOM_SKILLS_PER_USER", 100))
    current_count = UserCustomSkill.query.filter_by(user_id=current_user.id).count()
    pack_size = len(INDUSTRY_TAXONOMY_PACKS[pack_key]["skills"])
    if current_count + pack_size > max_skills:
        flash(f"Activating this pack would exceed your limit of {max_skills} custom skills.", "danger")
        return redirect(url_for("taxonomy.index"))

    added = activate_industry_pack(current_user, pack_key)
    pack_title = INDUSTRY_TAXONOMY_PACKS[pack_key]["name"]
    flash(f"Activated '{pack_title}' pack ({added} skills added).", "success")
    return redirect(url_for("taxonomy.index"))


@taxonomy_bp.post("/packs/<pack_key>/remove")
@login_required
def deactivate_pack(pack_key: str):
    if pack_key not in INDUSTRY_TAXONOMY_PACKS:
        flash("Unknown industry taxonomy pack.", "danger")
        return redirect(url_for("taxonomy.index"))
    removed = remove_industry_pack(current_user, pack_key)
    pack_title = INDUSTRY_TAXONOMY_PACKS[pack_key]["name"]
    flash(f"Removed '{pack_title}' pack ({removed} skills removed).", "info")
    return redirect(url_for("taxonomy.index"))
