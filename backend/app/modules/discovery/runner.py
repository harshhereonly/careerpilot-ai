"""One discovery cycle: fetch every enabled source, store, expire old listings, re-match users.

Runs from Celery beat (every DISCOVERY_INTERVAL_HOURS), from ``python -m app.cli.discover``, or
from a scheduler hitting ``POST /api/v1/discovery/run``. The web app never waits on it.
"""

from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import DiscoveryRun
from app.modules.discovery.ingest import IngestCache, IngestCounts, expire, ingest
from app.modules.discovery.normalize import normalize
from app.modules.discovery.providers.base import (
    PoliteClient,
    Provider,
    ProviderError,
    ProviderNotConfigured,
)
from app.modules.discovery.providers.sources import PROVIDERS
from app.modules.matching.service import match_user, users_to_match

log = structlog.get_logger(__name__)
COMMIT_EVERY = 100


def run_source(
    db: Session, provider: Provider, http: PoliteClient, settings: Settings, trigger: str
) -> DiscoveryRun:
    run = DiscoveryRun(source=provider.name, trigger=trigger, status="running")
    db.add(run)
    db.commit()
    counts = IngestCounts()
    fetched = 0
    skipped = 0
    expiry = datetime.now(UTC) + timedelta(days=settings.opportunity_expiry_days)
    cache = IngestCache.load(db, provider.name)
    try:
        for raw in provider.fetch(http, settings):
            fetched += 1
            if not raw.title or not raw.apply_url.startswith(("http://", "https://")):
                skipped += 1
                continue
            item = normalize(raw, provider.attribution, expiry)
            counts.add(ingest(db, raw.external_id, item, datetime.now(UTC), cache))
            if fetched % COMMIT_EVERY == 0:
                db.commit()
        db.commit()
        run.status = "succeeded"
    except ProviderNotConfigured as exc:
        db.rollback()
        run.status = "failed"
        run.error = f"Not configured: {exc}"
        run.details = {"not_configured": True}
    except ProviderError as exc:
        db.commit()  # keep what was stored before the failure
        run.status = "partial" if fetched else "failed"
        run.error = str(exc)
    except Exception as exc:  # unexpected: record it and keep the other sources running
        db.rollback()
        run.status = "failed"
        run.error = f"Unexpected error: {type(exc).__name__}"
        log.exception("discovery_source_crashed", source=provider.name)
    run.fetched = fetched
    run.created = counts.created
    run.updated = counts.updated
    run.duplicates = counts.duplicates
    run.skipped = skipped
    run.finished_at = datetime.now(UTC)
    run.details = {**(run.details or {}), "requests": http.requests, "unchanged": counts.unchanged}
    db.commit()
    log.info("discovery_source_done", source=provider.name, status=run.status, fetched=fetched,
             created=counts.created, duplicates=counts.duplicates)  # fmt: skip
    return run


def run_discovery(
    db: Session,
    trigger: str = "schedule",
    settings: Settings | None = None,
    sources: list[str] | None = None,
    http_factory: Callable[[], PoliteClient] = PoliteClient,
) -> dict[str, Any]:
    settings = settings or get_settings()
    names = sources or settings.discovery_sources
    runs = []
    for name in names:
        provider = PROVIDERS.get(name)
        if provider is None:
            continue
        runs.append(run_source(db, provider, http_factory(), settings, trigger))
    expired = expire(db, datetime.now(UTC), settings.opportunity_expiry_days)
    db.commit()
    matched = {}
    for user_id in users_to_match(db):
        try:
            matched[str(user_id)] = asdict(match_user(db, user_id, settings))
        except Exception:
            db.rollback()
            log.exception("matching_failed", user_id=str(user_id))
    return {
        "runs": [
            {
                "source": r.source,
                "status": r.status,
                "fetched": r.fetched,
                "created": r.created,
                "duplicates": r.duplicates,
                "error": r.error,
            }
            for r in runs
        ],  # fmt: skip
        "expired": expired,
        "users_matched": len(matched),
    }


def due(db: Session, settings: Settings) -> bool:
    """True when no run started within the configured interval (guards duplicate triggers)."""
    last = db.scalar(select(DiscoveryRun.started_at).order_by(DiscoveryRun.started_at.desc()))
    if last is None:
        return True
    return datetime.now(UTC) - last >= timedelta(hours=settings.discovery_interval_hours) * 0.9
