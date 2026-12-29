"""Metered provider calls: an append-only record per call, and per-user daily caps."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import UsageRecord


class UsageLimitError(AppError):
    status_code = 429
    code = "usage_limit"
    default_message = "You reached today's limit for this action."


def _day_start() -> datetime:
    now = datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def used_today(db: Session, user_id: UUID, actions: tuple[str, ...]) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.units), 0)).where(
            UsageRecord.user_id == user_id,
            UsageRecord.action.in_(actions),
            UsageRecord.created_at >= _day_start(),
        )
    )
    return int(total or 0)


def check(db: Session, user_id: UUID, actions: tuple[str, ...], daily_limit: int) -> None:
    if used_today(db, user_id, actions) >= daily_limit:
        raise UsageLimitError(
            f"You reached today's limit of {daily_limit}. It resets at midnight UTC."
        )


def record(
    db: Session,
    user_id: UUID,
    provider: str,
    action: str,
    *,
    succeeded: bool = True,
    units: int = 1,
    meta: dict[str, Any] | None = None,
) -> None:
    """Add a usage row in its own commit, so a failed call is still counted."""
    db.add(UsageRecord(user_id=user_id, provider=provider, action=action, units=units,
                       succeeded=succeeded, meta=meta or {}))  # fmt: skip
    db.commit()


def summary(db: Session, user_id: UUID) -> dict[str, dict[str, int]]:
    """Units per action for today and the last 30 days."""
    since = datetime.now(UTC) - timedelta(days=30)
    rows = db.execute(
        select(
            UsageRecord.action,
            func.sum(UsageRecord.units).filter(UsageRecord.created_at >= _day_start()),
            func.sum(UsageRecord.units),
        )
        .where(UsageRecord.user_id == user_id, UsageRecord.created_at >= since)
        .group_by(UsageRecord.action)
    ).all()
    return {action: {"today": int(day or 0), "last_30_days": int(month or 0)}
            for action, day, month in rows}  # fmt: skip
