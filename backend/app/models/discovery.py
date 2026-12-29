"""Discovered listings: stored once, shared by every user, written only by the backend.

What a user does with a listing (its match score for them, saving, dismissing, applying) lives in
the user-owned ``opportunities`` table, which points here through ``listing_id``.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin, in_check, jsonb_default

LISTING_TYPES = ("internship", "full_time", "part_time", "contract", "other")
WORK_MODES = ("remote", "hybrid", "onsite")
EXPERIENCE_LEVELS = ("fresher", "entry", "mid", "senior")
LISTING_STATUSES = ("active", "expired")
SALARY_PERIODS = ("year", "month", "week", "day", "hour")
RUN_STATUSES = ("running", "succeeded", "partial", "failed")


def _text_array() -> Mapped[list[str]]:
    return mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]"), default=list
    )


class JobListing(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "job_listings"
    __table_args__ = (
        UniqueConstraint("fingerprint", name="uq_job_listings_fingerprint"),
        in_check("employment_type", LISTING_TYPES, "employment_type"),
        in_check("status", LISTING_STATUSES, "status"),
        CheckConstraint(
            "work_mode IS NULL OR work_mode IN ('remote', 'hybrid', 'onsite')", name="work_mode"
        ),
        CheckConstraint(
            "experience_level IS NULL OR experience_level IN ('fresher', 'entry', 'mid', 'senior')",
            name="experience_level",
        ),
        CheckConstraint(
            "salary_period IS NULL OR salary_period IN ('year', 'month', 'week', 'day', 'hour')",
            name="salary_period",
        ),
        CheckConstraint(
            "salary_min IS NULL OR salary_max IS NULL OR salary_min <= salary_max",
            name="salary_range",
        ),
        Index("ix_job_listings_status_type_posted", "status", "employment_type", "posted_at"),
        Index("ix_job_listings_skills", "skills", postgresql_using="gin"),
    )

    # Normalized company + title + location: the cross-source duplicate key.
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    company_domain: Mapped[str | None] = mapped_column(Text)
    company_logo_url: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    work_mode: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str] = mapped_column(Text, nullable=False, server_default="other")
    experience_level: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)  # plain text, HTML removed
    skills: Mapped[list[str]] = _text_array()
    tags: Mapped[list[str]] = _text_array()
    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_currency: Mapped[str | None] = mapped_column(Text)
    salary_period: Mapped[str | None] = mapped_column(Text)
    duration_months: Mapped[int | None] = mapped_column(SmallInteger)
    apply_url: Mapped[str] = mapped_column(Text, nullable=False)
    # The source shown to users, with the attribution its terms ask for.
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")
    classification: Mapped[dict[str, Any]] = mapped_column(
        server_default=jsonb_default(), default=dict
    )


class ListingSource(Base, UUIDPkMixin, TimestampMixin):
    """Each place a listing was found. Several sources can point at one listing."""

    __tablename__ = "listing_sources"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_listing_sources_source_external_id"),
    )

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class DiscoveryRun(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "discovery_runs"
    __table_args__ = (
        in_check("status", RUN_STATUSES, "status"),
        Index("ix_discovery_runs_source_started", "source", "started_at"),
    )

    source: Mapped[str] = mapped_column(Text, nullable=False)
    trigger: Mapped[str] = mapped_column(Text, nullable=False, server_default="schedule")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="running")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    updated: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    duplicates: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(server_default=jsonb_default(), default=dict)
    is_partial_retry: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
