"""Initial normalized ResumeIQ database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26 00:00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

LongText = sa.Text().with_variant(mysql.LONGTEXT(), "mysql")


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("target_role", sa.String(length=120), nullable=True),
        sa.Column("headline", sa.String(length=200), nullable=True),
        sa.Column("is_active_account", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_created_at", "users", ["created_at"], unique=False)

    op.create_table(
        "resumes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=128), nullable=False),
        sa.Column("file_extension", sa.String(length=10), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parse_status", sa.String(length=32), nullable=False, server_default="parsed"),
        sa.Column("parse_warning", sa.Text(), nullable=True),
        sa.Column("extracted_text", LongText, nullable=False),
        sa.Column("parsed_metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"], unique=False)
    op.create_index("ix_resumes_file_sha256", "resumes", ["file_sha256"], unique=False)
    op.create_index("ix_resumes_parse_status", "resumes", ["parse_status"], unique=False)
    op.create_index("ix_resumes_created_at", "resumes", ["created_at"], unique=False)
    op.create_index("ix_resumes_user_created", "resumes", ["user_id", "created_at"], unique=False)

    op.create_table(
        "extracted_skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("matched_alias", sa.String(length=100), nullable=True),
        sa.Column("frequency", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("resume_id", "skill_name", name="uq_extracted_skills_resume_skill"),
    )
    op.create_index("ix_extracted_skills_resume_id", "extracted_skills", ["resume_id"], unique=False)
    op.create_index("ix_extracted_skills_category", "extracted_skills", ["category"], unique=False)

    op.create_table(
        "analyses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=False),
        sa.Column("job_title", sa.String(length=150), nullable=True),
        sa.Column("company_name", sa.String(length=150), nullable=True),
        sa.Column("job_description", LongText, nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("skill_match_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("keyword_coverage_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("text_similarity_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("section_completeness_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("matched_skill_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_skill_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jd_skill_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score_explanation_json", sa.JSON(), nullable=False),
        sa.Column("keyword_analysis_json", sa.JSON(), nullable=False),
        sa.Column("section_feedback_json", sa.JSON(), nullable=False),
        sa.Column("suggestions_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analyses_user_id", "analyses", ["user_id"], unique=False)
    op.create_index("ix_analyses_resume_id", "analyses", ["resume_id"], unique=False)
    op.create_index("ix_analyses_created_at", "analyses", ["created_at"], unique=False)
    op.create_index("ix_analyses_user_created", "analyses", ["user_id", "created_at"], unique=False)

    op.create_table(
        "analysis_skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("in_resume", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("in_job_description", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("importance", sa.String(length=20), nullable=False, server_default="standard"),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id", "skill_name", name="uq_analysis_skills_analysis_skill"),
    )
    op.create_index("ix_analysis_skills_analysis_id", "analysis_skills", ["analysis_id"], unique=False)
    op.create_index("ix_analysis_skills_category", "analysis_skills", ["category"], unique=False)
    op.create_index("ix_analysis_skills_status", "analysis_skills", ["status"], unique=False)


def downgrade():
    op.drop_table("analysis_skills")
    op.drop_table("analyses")
    op.drop_table("extracted_skills")
    op.drop_table("resumes")
    op.drop_table("users")
