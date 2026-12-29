from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.core.cron import CronOnly
from app.core.db import system_session
from app.core.errors import AppError, InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.core.rate_limit import limit
from app.models import Contact, Conversation, EmailMessage, FollowUpTask
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.gmail import service
from app.modules.gmail.client import GmailGateway, get_gmail
from app.modules.writing import emails
from app.modules.writing.schemas import DraftDetail

log = structlog.get_logger(__name__)
router = APIRouter(tags=["gmail"])
Gmail = Annotated[GmailGateway, Depends(get_gmail)]


class GmailStatus(BaseModel):
    configured: bool
    status: str
    email: str | None
    scopes: list[str]
    last_synced_at: datetime | None
    sent_today: int
    daily_limit: int
    hard_cap: int
    sending_paused: bool
    follow_up_delay_days: int
    max_follow_ups: int


class SendingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_send_limit: int | None = Field(default=None, ge=1, le=100)
    sending_paused: bool | None = None
    follow_up_delay_days: int | None = Field(default=None, ge=5, le=7)  # business days
    max_follow_ups: int | None = Field(default=None, ge=0, le=2)


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)


@router.get("/gmail/status", response_model=GmailStatus)
def gmail_status(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    return service.status(db, user.id)


@router.put("/gmail/settings", response_model=GmailStatus)
def gmail_settings(body: SendingSettings, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    service.update_settings(db, user.id, body.model_dump(exclude_none=True))
    return service.status(db, user.id)


class ConnectOut(BaseModel):
    authorization_url: str


@router.post("/gmail/connect", response_model=ConnectOut, dependencies=[limit("gmail_connect", 5)])
def connect(user: CurrentUser, db: DbSession, gmail: Gmail) -> ConnectOut:
    return ConnectOut(authorization_url=service.start_connect(db, user.id, gmail))


@router.get("/gmail/callback", include_in_schema=False)
def callback(
    gmail: Gmail,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Google redirects the browser here. We finish the exchange, then send the user back."""
    settings = get_settings()
    base = (settings.frontend_url or next(iter(settings.cors_origins), "")).rstrip("/")
    if error or not code or not state:
        return RedirectResponse(f"{base}/gmail?error={'denied' if error else 'missing'}", 303)
    try:
        service.finish_connect(gmail, code, state)
    except AppError as exc:
        log.warning("gmail_connect_failed", code=exc.code)
        return RedirectResponse(f"{base}/gmail?error={exc.code}", 303)
    return RedirectResponse(f"{base}/gmail?connected=1", 303)


@router.post("/gmail/disconnect", response_model=GmailStatus)
def disconnect(user: CurrentUser, db: DbSession, gmail: Gmail) -> dict[str, Any]:
    service.disconnect(user.id, gmail)
    return service.status(db, user.id)


@router.post(
    "/email-drafts/{draft_id}/send", response_model=DraftDetail, dependencies=[limit("send", 6)]
)
def send(
    draft_id: UUID, body: SendIn, user: CurrentUser, db: DbSession, gmail: Gmail
) -> DraftDetail:
    service.send_draft(db, user.id, gmail, draft_id, body.version)
    return emails.one(db, user.id, draft_id)


@router.post("/gmail/sync", dependencies=[limit("gmail_sync", 4)])
def sync(user: CurrentUser, db: DbSession, gmail: Gmail) -> dict[str, int]:
    counts = service.sync_user(db, user.id, gmail)
    return {**counts, **service.prepare_follow_ups(db, user.id)}


def sync_everyone() -> None:
    try:
        gmail = get_gmail()
    except AppError:
        return
    for user_id in service.connected_users():
        try:
            with system_session() as db:
                service.sync_user(db, user_id, gmail)
        except Exception:  # one broken account must not stop the others
            log.exception("gmail_sync_failed", user_id=str(user_id))
    for user_id in service.users_with_due_follow_ups():
        with system_session() as db:
            service.prepare_follow_ups(db, user_id)


@router.post("/gmail/sync-all", status_code=status.HTTP_202_ACCEPTED, dependencies=CronOnly)
def sync_all(background: BackgroundTasks) -> dict[str, str]:
    """For a scheduler: sync replies for every connected account and prepare due follow-ups."""
    background.add_task(sync_everyone)
    return {"status": "accepted"}


# ---- conversations and follow-ups (read) ----


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    direction: str
    from_address: str
    to_addresses: list[str]
    subject: str | None
    body_text: str | None
    sent_at: datetime | None
    classification: str | None
    classification_confidence: float | None


class ConversationOut(BaseModel):
    id: UUID
    contact_id: UUID
    contact_name: str
    contact_email: str | None
    subject: str | None
    status: str
    last_message_at: datetime | None
    message_count: int
    last_classification: str | None
    next_follow_up_at: datetime | None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
    follow_ups: list[dict[str, Any]]


def _conversation_out(
    db: DbSession, conversation: Conversation, contact: Contact
) -> ConversationOut:
    messages = db.scalars(
        select(EmailMessage)
        .where(EmailMessage.conversation_id == conversation.id)
        .order_by(EmailMessage.sent_at)
    ).all()
    inbound = [m for m in messages if m.direction == "inbound"]
    pending = db.scalars(
        select(FollowUpTask.due_at)
        .where(FollowUpTask.conversation_id == conversation.id, FollowUpTask.status == "pending")
        .order_by(FollowUpTask.due_at)
    ).first()
    return ConversationOut(
        id=conversation.id,
        contact_id=contact.id,
        contact_name=contact.full_name,
        contact_email=contact.email,
        subject=conversation.subject,
        status=conversation.status,
        last_message_at=conversation.last_message_at,
        message_count=len(messages),
        last_classification=inbound[-1].classification if inbound else None,
        next_follow_up_at=pending,
    )


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(
    user: CurrentUser, db: DbSession, status_: Annotated[str | None, Query(alias="status")] = None
) -> list[ConversationOut]:
    query = (
        select(Conversation, Contact)
        .join(Contact, Contact.id == Conversation.contact_id)
        .where(Conversation.user_id == user.id)
    )
    if status_:
        query = query.where(Conversation.status == status_)
    rows = db.execute(query.order_by(Conversation.last_message_at.desc().nulls_last()).limit(300))
    return [_conversation_out(db, c, contact) for c, contact in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation(conversation_id: UUID, user: CurrentUser, db: DbSession) -> ConversationDetail:
    row = get_owned_or_404(db, Conversation, conversation_id, user.id)
    contact = get_owned_or_404(db, Contact, row.contact_id, user.id)
    messages = db.scalars(
        select(EmailMessage)
        .where(EmailMessage.conversation_id == row.id)
        .order_by(EmailMessage.sent_at)
    ).all()
    tasks = db.scalars(
        owned_select(FollowUpTask, user.id)
        .where(FollowUpTask.conversation_id == row.id)
        .order_by(FollowUpTask.sequence_number)
    ).all()
    return ConversationDetail(
        **_conversation_out(db, row, contact).model_dump(),
        messages=[MessageOut.model_validate(m) for m in messages],
        follow_ups=[
            {
                "sequence": t.sequence_number,
                "due_at": t.due_at,
                "status": t.status,
                "cancel_reason": t.cancel_reason,
                "draft_id": str(t.draft_id) if t.draft_id else None,
            }
            for t in tasks
        ],
    )


class ReclassifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    classification: str = Field(
        pattern="^(positive|negative|out_of_office|referral|unsubscribe|bounce|other)$"
    )


@router.put("/messages/{message_id}/classification", response_model=MessageOut)
def reclassify(
    message_id: UUID, body: ReclassifyIn, user: CurrentUser, db: DbSession
) -> EmailMessage:
    """Correct a classification. Marking unsubscribe or bounce applies its effects at once."""
    message = get_owned_or_404(db, EmailMessage, message_id, user.id)
    if message.direction != "inbound":
        raise InvalidRequestError("Only received messages have a classification.", code="outbound")
    message.classification = body.classification
    message.classification_confidence = 1.0
    conversation = get_owned_or_404(db, Conversation, message.conversation_id, user.id)
    contact = get_owned_or_404(db, Contact, conversation.contact_id, user.id)
    service.apply_reply(db, user.id, conversation, contact, body.classification)
    db.commit()
    db.refresh(message)
    return message


@router.get("/follow-ups")
def follow_ups(user: CurrentUser, db: DbSession) -> list[dict[str, Any]]:
    rows = db.execute(
        select(FollowUpTask, Contact)
        .join(Contact, Contact.id == FollowUpTask.contact_id)
        .where(FollowUpTask.user_id == user.id)
        .order_by(FollowUpTask.due_at.desc())
        .limit(300)
    )
    return [
        {
            "id": str(t.id),
            "conversation_id": str(t.conversation_id),
            "contact_name": c.full_name,
            "sequence": t.sequence_number,
            "due_at": t.due_at,
            "status": t.status,
            "cancel_reason": t.cancel_reason,
            "draft_id": str(t.draft_id) if t.draft_id else None,
        }
        for t, c in rows
    ]


@router.post("/follow-ups/prepare")
def prepare(user: CurrentUser, db: DbSession) -> dict[str, int]:
    return service.prepare_follow_ups(db, user.id)
