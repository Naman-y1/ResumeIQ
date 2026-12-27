"""Configurable skill taxonomy, alias resolution, case-insensitivity, and boundary tests."""

from __future__ import annotations

import json
from pathlib import Path

from app.services.skill_extractor import SkillExtractor


def test_alias_and_case_insensitive_skill_extraction():
    extractor = SkillExtractor()
    text = (
        "Built RESTful APIs using PYTHON 3, FLASK, and SQLAlchemy backed by postgres and REDIS. "
        "Automated CI/CD with github actions, deployed via k8s and Docker, and trained models in sklearn and JS."
    )
    detected = {s.name: s for s in extractor.extract(text)}

    assert "Python" in detected
    assert "Flask" in detected
    assert "SQLAlchemy" in detected
    assert "PostgreSQL" in detected
    assert "Redis" in detected
    assert "CI/CD" in detected
    assert "GitHub Actions" in detected
    assert "Kubernetes" in detected
    assert "Docker" in detected
    assert "scikit-learn" in detected
    assert "JavaScript" in detected
    assert "REST APIs" in detected


def test_boundary_safety_avoids_false_positives_for_short_tokens():
    extractor = SkillExtractor()
    prose = (
        "We go to market rapidly with React, CSS3, and Docker containers for cloud customers. "
        "Our team collaborates across cross-functional roadmaps."
    )
    detected_names = {s.name for s in extractor.extract(prose)}

    assert "React" in detected_names
    assert "CSS3" in detected_names
    assert "Docker" in detected_names
    assert "C" not in detected_names
    assert "R" not in detected_names
    assert "Go" not in detected_names


def test_short_tokens_match_when_explicitly_listed():
    extractor = SkillExtractor()
    skills_line = "Languages: C, C++, Go, R, Rust, Python"
    detected_names = {s.name for s in extractor.extract(skills_line)}

    assert {"C", "C++", "Go", "R", "Rust", "Python"}.issubset(detected_names)


def test_custom_taxonomy_extension_and_importance_tagging(tmp_path: Path):
    custom_file = tmp_path / "custom_skills.json"
    custom_file.write_text(
        json.dumps([
            {"name": "Temporal.io", "category": "Tools & DevOps", "aliases": ["temporal.io", "temporal workflow"]}
        ]),
        encoding="utf-8",
    )
    extractor = SkillExtractor(custom_taxonomy_path=str(custom_file))

    jd = (
        "Requirements:\n"
        "- Production Python and Temporal.io workflow engineering.\n"
        "Preferred:\n"
        "- Experience with Kubernetes.\n"
    )
    tagged = extractor.extract_with_importance(jd)
    assert tagged["Python"][1] == "required"
    assert tagged["Temporal.io"][1] == "required"
    assert tagged["Kubernetes"][1] == "preferred"
