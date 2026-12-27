"""Add application tracker fields, email verification fields, and user custom skills table.

Revision ID: 0002_workspace_upgrades
Revises: 0001_initial_schema
Create Date: 2026-12-27 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_workspace_upgrades"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(), nullable=True),
    )

    op.add_column(
        "analyses",
        sa.Column("application_status", sa.String(length=24), nullable=False, server_default="saved"),
    )
    op.add_column(
        "analyses",
        sa.Column("job_url", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "analyses",
        sa.Column("applied_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "analyses",
        sa.Column("follow_up_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "analyses",
        sa.Column("application_notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_analyses_application_status", "analyses", ["application_status"], unique=False)
    op.create_index("ix_analyses_user_status", "analyses", ["user_id", "application_status"], unique=False)

    op.create_table(
        "user_custom_skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("aliases_json", sa.JSON(), nullable=False),
        sa.Column("pack_name", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "skill_name", name="uq_user_custom_skills_user_skill"),
    )
    op.create_index("ix_user_custom_skills_user_id", "user_custom_skills", ["user_id"], unique=False)
    op.create_index("ix_user_custom_skills_category", "user_custom_skills", ["category"], unique=False)
    op.create_index("ix_user_custom_skills_pack_name", "user_custom_skills", ["pack_name"], unique=False)


def downgrade():
    op.drop_table("user_custom_skills")
    op.drop_index("ix_analyses_user_status", table_name="analyses")
    op.drop_index("ix_analyses_application_status", table_name="analyses")
    op.drop_column("analyses", "application_notes")
    op.drop_column("analyses", "follow_up_date")
    op.drop_column("analyses", "applied_at")
    op.drop_column("analyses", "job_url")
    op.drop_column("analyses", "application_status")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
