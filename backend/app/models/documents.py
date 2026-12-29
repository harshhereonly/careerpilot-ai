import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, OwnedMixin, in_check, jsonb_default, owned_fk, owner_key

ATTACHMENT_KINDS = ("resume", "cover_letter", "other")
PARSE_STATUSES = ("pending", "parsed", "failed")


class Resume(Base, OwnedMixin):
    __tablename__ = "resumes"
    __table_args__ = (
        owner_key("resumes"),
        in_check("parse_status", PARSE_STATUSES, "parse_status"),
        # At most one default resume per user.
        Index(
            "uq_resumes_user_default", "user_id", unique=True, postgresql_where=text("is_default")
        ),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    storage_path: Mapped[str | None] = mapped_column(Text)  # Supabase Storage object path
    original_filename: Mapped[str | None] = mapped_column(Text)
    mime_type: Mapped[str | None] = mapped_column(Text)
    parsed_text: Mapped[str | None] = mapped_column(Text)
    parsed_data: Mapped[dict[str, Any]] = mapped_column(
        server_default=jsonb_default(), default=dict
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    # Added in migration 0005 (master plan Phase 3).
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]"), default=list
    )
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(Text)
    parse_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    parse_error: Mapped[str | None] = mapped_column(Text)
    analysis: Mapped[dict[str, Any]] = mapped_column(server_default=jsonb_default(), default=dict)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResumeVersion(Base, OwnedMixin):
    """Every uploaded file of a resume. Files are never modified; a replace adds a version."""

    __tablename__ = "resume_versions"
    __table_args__ = (
        UniqueConstraint("resume_id", "version", name="uq_resume_versions_resume_version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        *owned_fk("resume_versions", "resume_id", "resumes"),
    )

    resume_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_text: Mapped[str | None] = mapped_column(Text)
    parsed_data: Mapped[dict[str, Any]] = mapped_column(
        server_default=jsonb_default(), default=dict
    )


class ResumeSkill(Base, OwnedMixin):
    __tablename__ = "resume_skills"
    __table_args__ = (
        UniqueConstraint("resume_id", "skill", name="uq_resume_skills_resume_skill"),
        *owned_fk("resume_skills", "resume_id", "resumes"),
    )

    resume_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    skill: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text)


class Attachment(Base, OwnedMixin):
    """File metadata for anything attached to a draft (resume PDF, generated cover letter PDF)."""

    __tablename__ = "attachments"
    __table_args__ = (
        in_check("kind", ATTACHMENT_KINDS, "kind"),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="size_non_negative"),
        UniqueConstraint("user_id", "storage_path", name="uq_attachments_user_storage_path"),
        *owned_fk("attachments", "draft_id", "email_drafts"),
        *owned_fk("attachments", "resume_id", "resumes", "SET NULL"),
    )

    draft_id: Mapped[uuid.UUID | None] = mapped_column()
    resume_id: Mapped[uuid.UUID | None] = mapped_column()
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default="other")
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)


COVER_LETTER_STATUSES = ("draft", "final")


class CoverLetter(Base, OwnedMixin):
    """A cover letter for one opportunity. Each saved text is kept as a CoverLetterVersion."""

    __tablename__ = "cover_letters"
    __table_args__ = (
        owner_key("cover_letters"),
        in_check("status", COVER_LETTER_STATUSES, "status"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_cover_letters_user_updated", "user_id", "updated_at"),
        *owned_fk("cover_letters", "opportunity_id", "opportunities", "SET NULL"),
        *owned_fk("cover_letters", "resume_id", "resumes", "SET NULL"),
    )

    opportunity_id: Mapped[uuid.UUID | None] = mapped_column()
    resume_id: Mapped[uuid.UUID | None] = mapped_column()
    title: Mapped[str] = mapped_column(Text, nullable=False)
    company_name: Mapped[str | None] = mapped_column(Text)
    role_title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    ai_provider: Mapped[str | None] = mapped_column(Text)
    ai_model: Mapped[str | None] = mapped_column(Text)
    generation_meta: Mapped[dict[str, Any]] = mapped_column(
        server_default=jsonb_default(), default=dict
    )


class CoverLetterVersion(Base, OwnedMixin):
    __tablename__ = "cover_letter_versions"
    __table_args__ = (
        UniqueConstraint(
            "cover_letter_id", "version", name="uq_cover_letter_versions_letter_version"
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        *owned_fk("cover_letter_versions", "cover_letter_id", "cover_letters"),
    )

    cover_letter_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)  # "generated", "edited", "restored v2"
    storage_path: Mapped[str | None] = mapped_column(Text)  # the PDF, once exported
