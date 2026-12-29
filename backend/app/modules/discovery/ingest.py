"""Store normalized listings once, merging duplicates across sources (Phase 5)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import DiscoveryRun, JobListing, ListingSource
from app.modules.discovery.normalize import Normalized, content_hash

Outcome = Literal["created", "updated", "duplicate", "unchanged"]

# Fields a duplicate from another source may fill in when the stored listing lacks them.
MERGEABLE = (
    "company_domain", "company_logo_url", "location", "country", "work_mode", "experience_level",
    "description", "salary_min", "salary_max", "salary_currency", "salary_period",
    "duration_months", "deadline", "posted_at",
)  # fmt: skip


@dataclass
class IngestCounts:
    created: int = 0
    updated: int = 0
    duplicates: int = 0
    unchanged: int = 0

    def add(self, outcome: Outcome) -> None:
        setattr(self, outcome if outcome != "duplicate" else "duplicates",
                getattr(self, outcome if outcome != "duplicate" else "duplicates") + 1)  # fmt: skip


@dataclass
class IngestCache:
    """Lookups loaded once per run, so each listing costs one write instead of several reads."""

    sources: dict[str, ListingSource] = field(default_factory=dict)
    fingerprints: dict[str, UUID] = field(default_factory=dict)

    @classmethod
    def load(cls, db: Session, source: str) -> "IngestCache":
        cache = cls()
        for row in db.scalars(select(ListingSource).where(ListingSource.source == source)):
            cache.sources[row.external_id] = row
        for fingerprint, listing_id in db.execute(select(JobListing.fingerprint, JobListing.id)):
            cache.fingerprints[fingerprint] = listing_id
        return cache


def ingest(
    db: Session, external_id: str, item: Normalized, now: datetime,
    cache: IngestCache | None = None,
) -> Outcome:  # fmt: skip
    values = item.values
    digest = content_hash(values)
    if cache is not None:
        seen = cache.sources.get(external_id)
    else:
        seen = db.scalars(
            select(ListingSource).where(
                ListingSource.source == values["source"], ListingSource.external_id == external_id
            )
        ).one_or_none()
    if seen is not None:
        listing = db.get(JobListing, seen.listing_id)
        seen.last_seen_at = now
        if listing is None:
            return "unchanged"
        listing.last_seen_at = now
        listing.status = "active"
        if seen.content_hash == digest:
            return "unchanged"
        seen.content_hash = digest
        if listing.source == values["source"]:
            for name, value in values.items():
                if name not in {"source", "attribution"}:
                    setattr(listing, name, value)
            listing.fingerprint = _free_fingerprint(db, listing, item.fingerprint)
        return "updated"

    if cache is not None:
        known = cache.fingerprints.get(item.fingerprint)
        listing = db.get(JobListing, known) if known else None
    else:
        listing = db.scalars(
            select(JobListing).where(JobListing.fingerprint == item.fingerprint)
        ).one_or_none()
    outcome: Outcome
    if listing is not None:
        # The same job from another source: keep one listing, remember both places.
        for name in MERGEABLE:
            if getattr(listing, name) in (None, "") and values.get(name) not in (None, ""):
                setattr(listing, name, values[name])
        listing.skills = sorted(set(listing.skills) | set(values["skills"]))
        listing.last_seen_at = now
        listing.status = "active"
        outcome = "duplicate"
    else:
        listing = JobListing(fingerprint=item.fingerprint, first_seen_at=now, last_seen_at=now,
                             status="active", **values)  # fmt: skip
        listing.id = uuid4()
        db.add(listing)
        outcome = "created"
        if cache is not None:
            cache.fingerprints[item.fingerprint] = listing.id
    record = ListingSource(
        listing_id=listing.id,
        source=values["source"],
        external_id=external_id,
        url=values.get("source_url") or values.get("apply_url"),
        content_hash=digest,
        last_seen_at=now,
    )
    db.add(record)
    if cache is not None:
        cache.sources[external_id] = record
    return outcome


def _free_fingerprint(db: Session, listing: JobListing, wanted: str) -> str:
    if wanted == listing.fingerprint:
        return wanted
    taken = db.scalar(select(JobListing.id).where(JobListing.fingerprint == wanted))
    return listing.fingerprint if taken is not None else wanted


def expire(db: Session, now: datetime, expiry_days: int, stale_hours: int = 72) -> int:
    """Mark listings expired when past their deadline, too old, or gone from a healthy source."""
    count = 0
    result = db.execute(
        update(JobListing)
        .where(JobListing.status == "active")
        .where(
            (JobListing.deadline < now)
            | (JobListing.expires_at < now)
            | (JobListing.posted_at < now - timedelta(days=expiry_days))
        )
        .values(status="expired")
    )
    count += result.rowcount or 0  # type: ignore[attr-defined]
    stale_before = now - timedelta(hours=stale_hours)
    healthy = select(DiscoveryRun.source).where(
        DiscoveryRun.status == "succeeded", DiscoveryRun.finished_at > stale_before
    )
    result = db.execute(
        update(JobListing)
        .where(JobListing.status == "active", JobListing.last_seen_at < stale_before)
        .where(JobListing.source.in_(healthy))
        .values(status="expired")
    )
    count += result.rowcount or 0  # type: ignore[attr-defined]
    return count


def utcnow() -> datetime:
    return datetime.now(UTC)
