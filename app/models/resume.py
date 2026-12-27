"""Resume storage and extracted skill models."""

from __future__ import annotations

from sqlalchemy.dialects import mysql

from app.extensions import db
from app.models.user import utcnow

LongText = db.Text().with_variant(mysql.LONGTEXT(), "mysql")


class Resume(db.Model):
    """Uploaded resume metadata, extracted text, and structured parse output."""

    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(128), nullable=False, unique=True)
    file_extension = db.Column(db.String(10), nullable=False)
    mime_type = db.Column(db.String(100), nullable=False)
    file_size_bytes = db.Column(db.Integer, nullable=False)
    file_sha256 = db.Column(db.String(64), nullable=False, index=True)
    page_count = db.Column(db.Integer, nullable=False, default=0)
    word_count = db.Column(db.Integer, nullable=False, default=0)
    parse_status = db.Column(db.String(32), nullable=False, default="parsed", index=True)
    parse_warning = db.Column(db.Text, nullable=True)
    extracted_text = db.Column(LongText, nullable=False, default="")
    parsed_metadata_json = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.Index("ix_resumes_user_created", "user_id", "created_at"),
    )

    user = db.relationship("User", back_populates="resumes")
    extracted_skills = db.relationship(
        "ExtractedSkill",
        back_populates="resume",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ExtractedSkill.category, ExtractedSkill.skill_name",
    )
    analyses = db.relationship(
        "Analysis",
        back_populates="resume",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="desc(Analysis.created_at)",
    )

    @property
    def file_size_kb(self) -> float:
        return round(self.file_size_bytes / 1024.0, 1)

    @property
    def skills_by_category(self) -> dict[str, list[ExtractedSkill]]:
        grouped: dict[str, list[ExtractedSkill]] = {}
        for item in self.extracted_skills:
            grouped.setdefault(item.category, []).append(item)
        return grouped

    def __repr__(self) -> str:
        return f"<Resume id={self.id} user_id={self.user_id} file={self.original_filename!r}>"


class ExtractedSkill(db.Model):
    """Normalized skill detected within an uploaded resume."""

    __tablename__ = "extracted_skills"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(64), nullable=False, index=True)
    matched_alias = db.Column(db.String(100), nullable=True)
    frequency = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint("resume_id", "skill_name", name="uq_extracted_skills_resume_skill"),
    )

    resume = db.relationship("Resume", back_populates="extracted_skills")

    def __repr__(self) -> str:
        return f"<ExtractedSkill resume_id={self.resume_id} skill={self.skill_name!r}>"
