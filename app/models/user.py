"""User account and custom taxonomy skill models."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow() -> datetime:
    """Return a timezone-naive UTC datetime compatible with MySQL DATETIME."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    """Registered ResumeIQ user."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    target_role = db.Column(db.String(120), nullable=True)
    headline = db.Column(db.String(200), nullable=True)
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    email_verified_at = db.Column(db.DateTime, nullable=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    resumes = db.relationship(
        "Resume",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="desc(Resume.created_at)",
    )
    analyses = db.relationship(
        "Analysis",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="desc(Analysis.created_at)",
    )
    custom_skills = db.relationship(
        "UserCustomSkill",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="UserCustomSkill.category, UserCustomSkill.skill_name",
    )

    @property
    def is_active(self) -> bool:
        return bool(self.is_active_account)

    def session_fingerprint(self) -> str:
        """Stable per-password-hash token so password changes invalidate all prior sessions."""
        return hashlib.sha256((self.password_hash or "").encode("utf-8")).hexdigest()[:16]

    def get_id(self) -> str:
        """Bind Flask-Login session & remember cookies to the current password hash fingerprint."""
        return f"{self.id}:{self.session_fingerprint()}"

    def set_password(self, raw_password: str) -> None:
        """Hash and store a password securely (never plain text)."""
        self.password_hash = generate_password_hash(raw_password, method="scrypt")

    def check_password(self, raw_password: str) -> bool:
        """Verify a candidate password against the stored hash."""
        if not self.password_hash or not raw_password:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def get_initials(self) -> str:
        """Compute clean 1-2 character initials for UI avatars."""
        parts = [p for p in (self.full_name or "").strip().split() if p]
        if not parts:
            return "U"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return f"{parts[0][0]}{parts[-1][0]}".upper()

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"


class UserCustomSkill(db.Model):
    """User-defined or industry-pack skill extending the built-in taxonomy."""

    __tablename__ = "user_custom_skills"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(64), nullable=False, index=True)
    aliases_json = db.Column(db.JSON, nullable=False, default=list)
    pack_name = db.Column(db.String(64), nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint("user_id", "skill_name", name="uq_user_custom_skills_user_skill"),
    )

    user = db.relationship("User", back_populates="custom_skills")

    def to_taxonomy_entry(self) -> dict:
        aliases = [str(a).strip() for a in (self.aliases_json or []) if str(a).strip()]
        if self.skill_name.lower() not in {a.lower() for a in aliases}:
            aliases.insert(0, self.skill_name.lower())
        return {
            "name": self.skill_name,
            "category": self.category,
            "aliases": aliases,
            "case_sensitive_aliases": [],
        }

    def __repr__(self) -> str:
        return f"<UserCustomSkill user_id={self.user_id} skill={self.skill_name!r}>"


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    """Reload authenticated user and verify session fingerprint matches current password hash."""
    if not user_id or ":" not in str(user_id):
        return None
    raw_id, _, token_fp = str(user_id).partition(":")
    try:
        uid = int(raw_id)
    except (TypeError, ValueError):
        return None
    user = db.session.get(User, uid)
    if user is None or not user.is_active:
        return None
    if not hmac.compare_digest(token_fp, user.session_fingerprint()):
        return None
    return user
