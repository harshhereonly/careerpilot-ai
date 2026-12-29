"""Celery app for background work (needs REDIS_URL and an always-on worker; see D-22).

    celery -A app.worker worker --beat --loglevel=INFO

Beat runs discovery every DISCOVERY_INTERVAL_HOURS. Without a worker, the same cycle can be
started by a scheduler calling POST /api/v1/discovery/run (see .github/workflows/discovery.yml).
"""

from typing import Any

from celery import Celery  # type: ignore[import-untyped]

from app.core.config import get_settings

settings = get_settings()
broker = settings.redis_url.get_secret_value() or "memory://"
celery_app = Celery("careerpilot", broker=broker, backend=None)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 60,
    timezone="UTC",
    beat_schedule={
        "discover-opportunities": {
            "task": "careerpilot.discover",
            "schedule": settings.discovery_interval_hours * 3600.0,
        },
        "sync-gmail": {"task": "careerpilot.gmail_sync", "schedule": 30 * 60.0},
    },
)


@celery_app.task(name="careerpilot.discover")  # type: ignore[untyped-decorator]
def discover_task() -> dict[str, Any]:
    from app.core.db import system_session
    from app.modules.discovery.runner import run_discovery

    with system_session() as db:
        return run_discovery(db, trigger="schedule")


@celery_app.task(name="careerpilot.gmail_sync")  # type: ignore[untyped-decorator]
def gmail_sync_task() -> None:
    """Read replies for connected accounts and prepare due follow-ups (as drafts, never sent)."""
    from app.modules.gmail.router import sync_everyone

    sync_everyone()
