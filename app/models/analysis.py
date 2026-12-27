"""Job match analysis, application tracking, and per-analysis skill comparison models."""

from __future__ import annotations

from sqlalchemy.dialects import mysql

from app.extensions import db
from app.models.user import utcnow

LongText = db.Text().with_variant(mysql.LONGTEXT(), "mysql")

APPLICATION_STATUSES = (
    ("saved", "Saved"),
    ("applied", "Applied"),
    ("interview", "Interview"),
    ("offer", "Offer"),
    ("rejected", "Rejected"),
    ("archived", "Archived"),
)
VALID_APPLICATION_STATUS_KEYS = {key for key, _ in APPLICATION_STATUSES}


class Analysis(db.Model):
    """Persisted resume-to-job-description comparison report with application tracker fields."""

    __tablename__ = "analyses"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_title = db.Column(db.String(150), nullable=True)
    company_name = db.Column(db.String(150), nullable=True)
    job_description = db.Column(LongText, nullable=False)

    # Job Application Tracker fields
    application_status = db.Column(db.String(24), nullable=False, default="saved", index=True)
    job_url = db.Column(db.String(500), nullable=True)
    applied_at = db.Column(db.DateTime, nullable=True)
    follow_up_date = db.Column(db.Date, nullable=True)
    application_notes = db.Column(db.Text, nullable=True)

    overall_score = db.Column(db.Float, nullable=False, default=0.0)
    skill_match_score = db.Column(db.Float, nullable=False, default=0.0)
    keyword_coverage_score = db.Column(db.Float, nullable=False, default=0.0)
    text_similarity_score = db.Column(db.Float, nullable=False, default=0.0)
    section_completeness_score = db.Column(db.Float, nullable=False, default=0.0)

    matched_skill_count = db.Column(db.Integer, nullable=False, default=0)
    missing_skill_count = db.Column(db.Integer, nullable=False, default=0)
    jd_skill_count = db.Column(db.Integer, nullable=False, default=0)

    score_explanation_json = db.Column(db.JSON, nullable=False, default=dict)
    keyword_analysis_json = db.Column(db.JSON, nullable=False, default=dict)
    section_feedback_json = db.Column(db.JSON, nullable=False, default=list)
    suggestions_json = db.Column(db.JSON, nullable=False, default=list)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    __table_args__ = (
        db.Index("ix_analyses_user_created", "user_id", "created_at"),
        db.Index("ix_analyses_user_status", "user_id", "application_status"),
    )

    user = db.relationship("User", back_populates="analyses")
    resume = db.relationship("Resume", back_populates="analyses")
    analysis_skills = db.relationship(
        "AnalysisSkill",
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AnalysisSkill.status, AnalysisSkill.category, AnalysisSkill.skill_name",
    )

    @property
    def display_title(self) -> str:
        title = (self.job_title or "").strip()
        company = (self.company_name or "").strip()
        if title and company:
            return f"{title} at {company}"
        if title:
            return title
        if company:
            return f"Role at {company}"
        return "Untitled role analysis"

    @property
    def score_band(self) -> str:
        if self.overall_score >= 75:
            return "strong"
        if self.overall_score >= 50:
            return "moderate"
        return "developing"

    @property
    def score_band_label(self) -> str:
        if self.overall_score >= 75:
            return "Strong alignment"
        if self.overall_score >= 50:
            return "Moderate alignment"
        return "Needs alignment"

    @property
    def status_label(self) -> str:
        lookup = dict(APPLICATION_STATUSES)
        return lookup.get(self.application_status or "saved", "Saved")

    @property
    def matched_skills(self) -> list[AnalysisSkill]:
        return [s for s in self.analysis_skills if s.status == "matched"]

    @property
    def missing_skills(self) -> list[AnalysisSkill]:
        return [s for s in self.analysis_skills if s.status == "missing"]

    @property
    def extra_resume_skills(self) -> list[AnalysisSkill]:
        return [s for s in self.analysis_skills if s.status == "extra_resume"]

    def __repr__(self) -> str:
        return f"<Analysis id={self.id} user_id={self.user_id} score={self.overall_score:.1f}>"


class AnalysisSkill(db.Model):
    """Normalized skill comparison row for an analysis report."""

    __tablename__ = "analysis_skills"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    analysis_id = db.Column(
        db.Integer,
        db.ForeignKey("analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(64), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, index=True)  # matched | missing | extra_resume
    in_resume = db.Column(db.Boolean, nullable=False, default=False)
    in_job_description = db.Column(db.Boolean, nullable=False, default=False)
    importance = db.Column(db.String(20), nullable=False, default="standard")  # required | preferred | standard

    __table_args__ = (
        db.UniqueConstraint("analysis_id", "skill_name", name="uq_analysis_skills_analysis_skill"),
    )

    analysis = db.relationship("Analysis", back_populates="analysis_skills")

    def __repr__(self) -> str:
        return f"<AnalysisSkill analysis_id={self.analysis_id} skill={self.skill_name!r} status={self.status!r}>"
