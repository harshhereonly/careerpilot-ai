"""Analytics computed from the caller's own records only. No estimates, no sample data."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.core import usage
from app.models import (
    Application,
    ApplicationStatusChange,
    Conversation,
    EmailMessage,
    FollowUpTask,
    JobListing,
    Opportunity,
)


def _pairs(rows: Any) -> dict[str, int]:
    return {str(key): int(value) for key, value in rows}


INTERVIEW = ("assessment", "interview_scheduled", "offer_received")
NOT_A_REPLY = ("bounce", "out_of_office")


def _week(value: datetime | None) -> str:
    if value is None:
        return ""
    start = value.astimezone(UTC) - timedelta(days=value.astimezone(UTC).weekday())
    return start.date().isoformat()


def overview(db: Session, user_id: UUID, weeks: int = 12) -> dict[str, Any]:
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    first_week = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)

    by_status = _pairs(
        db.execute(
            select(Application.status, func.count())
            .where(Application.user_id == user_id)
            .group_by(Application.status)
        )
    )
    reached = _pairs(
        db.execute(
            select(
                ApplicationStatusChange.to_status,
                func.count(func.distinct(ApplicationStatusChange.application_id)),
            )
            .where(ApplicationStatusChange.user_id == user_id)
            .group_by(ApplicationStatusChange.to_status)
        )
    )
    saved = (
        db.scalar(
            select(func.count())
            .select_from(Opportunity)
            .where(Opportunity.user_id == user_id, Opportunity.status != "dismissed")
        )
        or 0
    )
    applied = (
        db.scalar(
            select(func.count())
            .select_from(Application)
            .where(Application.user_id == user_id, Application.applied_at.is_not(None))
        )
        or 0
    )
    interviews = (
        db.scalar(
            select(func.count(func.distinct(ApplicationStatusChange.application_id))).where(
                ApplicationStatusChange.user_id == user_id,
                ApplicationStatusChange.to_status.in_(INTERVIEW),
            )
        )
        or 0
    )
    offers = reached.get("offer_received", 0)

    weekly: dict[str, dict[str, Any]] = {}
    for i in range(weeks):
        key = (first_week + timedelta(weeks=i)).date().isoformat()
        weekly[key] = {"week": key, "applied": 0, "emails_sent": 0, "replies": 0}
    for (applied_at,) in db.execute(
        select(Application.applied_at).where(
            Application.user_id == user_id, Application.applied_at >= first_week
        )
    ):
        weekly.setdefault(
            _week(applied_at),
            {"week": _week(applied_at), "applied": 0, "emails_sent": 0, "replies": 0},
        )["applied"] += 1
    for direction, sent_at, label in db.execute(
        select(EmailMessage.direction, EmailMessage.sent_at, EmailMessage.classification).where(
            EmailMessage.user_id == user_id, EmailMessage.sent_at >= first_week
        )
    ):
        bucket = weekly.get(_week(sent_at))
        if bucket is None:
            continue
        if direction == "outbound":
            bucket["emails_sent"] += 1
        elif label not in NOT_A_REPLY:
            bucket["replies"] += 1

    classes = _pairs(
        db.execute(
            select(
                func.coalesce(EmailMessage.classification, literal_column("'other'")), func.count()
            )
            .where(EmailMessage.user_id == user_id, EmailMessage.direction == "inbound")
            .group_by(func.coalesce(EmailMessage.classification, literal_column("'other'")))
        )
    )
    conversations = (
        db.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
        )
        or 0
    )
    replied = (
        db.scalar(
            select(func.count(func.distinct(EmailMessage.conversation_id))).where(
                EmailMessage.user_id == user_id,
                EmailMessage.direction == "inbound",
                func.coalesce(EmailMessage.classification, literal_column("'other'")).not_in(
                    NOT_A_REPLY
                ),
            )
        )
        or 0
    )
    positive = (
        db.scalar(
            select(func.count(func.distinct(EmailMessage.conversation_id))).where(
                EmailMessage.user_id == user_id, EmailMessage.classification == "positive"
            )
        )
        or 0
    )
    bounced = (
        db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.user_id == user_id, Conversation.status == "bounced")
        )
        or 0
    )
    sent = (
        db.scalar(
            select(func.count())
            .select_from(EmailMessage)
            .where(EmailMessage.user_id == user_id, EmailMessage.direction == "outbound")
        )
        or 0
    )

    follow_ups = _pairs(
        db.execute(
            select(FollowUpTask.status, func.count())
            .where(FollowUpTask.user_id == user_id)
            .group_by(FollowUpTask.status)
        )
    )
    cancel_reasons = _pairs(
        db.execute(
            select(
                func.coalesce(FollowUpTask.cancel_reason, literal_column("'unknown'")), func.count()
            )
            .where(FollowUpTask.user_id == user_id, FollowUpTask.status == "cancelled")
            .group_by(func.coalesce(FollowUpTask.cancel_reason, literal_column("'unknown'")))
        )
    )

    source = func.coalesce(JobListing.source, literal_column("'added by you'"))
    sources = [
        {"source": name, "applications": total, "applied": done}
        for name, total, done in db.execute(
            select(source, func.count(), func.count(Application.applied_at))
            .select_from(Application)
            .join(Opportunity, Opportunity.id == Application.opportunity_id)
            .outerjoin(JobListing, JobListing.id == Opportunity.listing_id)
            .where(Application.user_id == user_id)
            .group_by(source)
            .order_by(func.count().desc())
        )
    ]

    def rate(part: int, whole: int) -> float | None:
        return round(part / whole, 3) if whole else None

    return {
        "funnel": [
            {"stage": "saved", "count": saved},
            {"stage": "applied", "count": applied},
            {"stage": "interview", "count": interviews},
            {"stage": "offer", "count": offers},
        ],
        "applications_by_status": by_status,
        "weekly": sorted(weekly.values(), key=lambda w: w["week"])[-weeks:],
        "outreach": {
            "emails_sent": sent,
            "conversations": conversations,
            "replied_conversations": replied,
            "positive_conversations": positive,
            "bounced_conversations": bounced,
            "reply_rate": rate(replied, conversations),
            "positive_rate": rate(positive, conversations),
            "bounce_rate": rate(bounced, conversations),
            "classifications": classes,
        },
        "follow_ups": {"by_status": follow_ups, "cancel_reasons": cancel_reasons},
        "sources": sources,
        "rates": {
            "application_to_interview": rate(interviews, applied),
            "interview_to_offer": rate(offers, interviews),
        },
        "usage": usage.summary(db, user_id),
    }
