import hmac
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Header, status
from pydantic import BaseModel
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import system_session
from app.core.errors import AuthenticationError, ServiceUnavailableError
from app.core.rate_limit import limit
from app.models import DiscoveryRun
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.discovery.providers.sources import PROVIDERS
from app.modules.discovery.runner import due, run_discovery
from app.modules.matching.service import match_user

router = APIRouter(prefix="/discovery", tags=["discovery"])


class SourceStatus(BaseModel):
    source: str
    attribution: str
    enabled: bool
    last_status: str | None
    last_finished_at: str | None
    last_fetched: int | None
    last_error: str | None


class DiscoveryStatus(BaseModel):
    interval_hours: int
    sources: list[SourceStatus]


@router.get("/status", response_model=DiscoveryStatus)
def discovery_status(_user: CurrentUser, db: DbSession) -> DiscoveryStatus:
    settings = get_settings()
    sources = []
    for name, provider in PROVIDERS.items():
        last = db.scalars(
            select(DiscoveryRun)
            .where(DiscoveryRun.source == name)
            .order_by(DiscoveryRun.started_at.desc())
            .limit(1)
        ).one_or_none()
        sources.append(
            SourceStatus(
                source=name,
                attribution=provider.attribution,
                enabled=name in settings.discovery_sources,
                last_status=last.status if last else None,
                last_finished_at=last.finished_at.isoformat()
                if last and last.finished_at
                else None,
                last_fetched=last.fetched if last else None,
                last_error=last.error if last else None,
            )
        )
    return DiscoveryStatus(interval_hours=settings.discovery_interval_hours, sources=sources)


def _background_run(force: bool) -> None:
    with system_session() as db:
        if force or due(db, get_settings()):
            run_discovery(db, trigger="cron")


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
def trigger_run(
    background: BackgroundTasks,
    x_cron_secret: Annotated[str | None, Header()] = None,
    force: bool = False,
) -> dict[str, str]:
    """For a scheduler (no user token): starts a cycle in the background and returns at once."""
    if not x_cron_secret:
        raise AuthenticationError("Missing X-Cron-Secret.")
    secret = get_settings().cron_secret.get_secret_value()
    if not secret:
        raise ServiceUnavailableError("CRON_SECRET is not set on the server.", code="cron_disabled")
    if not hmac.compare_digest(x_cron_secret, secret):
        raise AuthenticationError("Wrong or missing X-Cron-Secret.")
    background.add_task(_background_run, force)
    return {"status": "accepted"}


@router.post("/rematch", dependencies=[limit("rematch", 6)])
def rematch(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Re-score the shared listings for the caller (after a profile or resume change)."""
    counts = match_user(db, user.id)
    return {"scored": counts.scored, "created": counts.created, "updated": counts.updated,
            "removed": counts.removed}  # fmt: skip
