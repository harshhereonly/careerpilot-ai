"""Connecting Gmail, sending approved emails, syncing replies and preparing follow-ups."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import usage
from app.core.config import get_settings
from app.core.crypto import decrypt_json, encrypt_json
from app.core.db import system_session
from app.core.errors import ConflictError, InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import (
    Application,
    CandidateProfile,
    Contact,
    Conversation,
    DraftReview,
    EmailDraft,
    EmailMessage,
    FollowUpTask,
    SuppressionEntry,
    UserIntegration,
    UserSettings,
)
from app.modules.contacts.service import suppression_for
from app.modules.gmail import classify, mime, tokens
from app.modules.gmail.client import SCOPES, GmailError, GmailGateway, pkce_pair
from app.modules.writing.emails import content_hash, send_blockers

log = structlog.get_logger(__name__)
STATE_TTL = timedelta(minutes=15)
SYNC_WINDOW = timedelta(days=60)
STOP_FOLLOW_UPS = {"positive", "negative", "referral", "unsubscribe", "bounce", "other"}


def add_business_days(start: datetime, days: int) -> datetime:
    current = start
    while days > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def settings_for(db: Session, user_id: UUID) -> UserSettings:
    row = db.scalars(owned_select(UserSettings, user_id)).one_or_none()
    if row is None:
        row = UserSettings(user_id=user_id)
        db.add(row)
        db.flush()
    return row


def _integration(db: Session, user_id: UUID) -> UserIntegration | None:
    return db.scalars(
        owned_select(UserIntegration, user_id).where(UserIntegration.provider == tokens.PROVIDER)
    ).one_or_none()


def sent_today(db: Session, user_id: UUID) -> int:
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.scalar(
            select(func.count()).where(
                EmailMessage.user_id == user_id,
                EmailMessage.direction == "outbound",
                EmailMessage.sent_at >= start,
            )
        )
        or 0
    )


def daily_limit(db: Session, user_id: UUID) -> int:
    return min(settings_for(db, user_id).daily_send_limit, get_settings().gmail_daily_send_cap)


# ---- connecting ----


def start_connect(db: Session, user_id: UUID, gmail: GmailGateway) -> str:
    state = secrets.token_urlsafe(32)
    verifier, challenge = pkce_pair()
    integration = _integration(db, user_id)
    if integration is None:
        integration = UserIntegration(
            user_id=user_id, provider=tokens.PROVIDER, kind="email_delivery", status="disconnected"
        )
        db.add(integration)
    integration.config = {
        **(integration.config or {}),
        "oauth": {
            "state_sha256": hashlib.sha256(state.encode()).hexdigest(),
            "verifier": encrypt_json({"v": verifier}).decode(),
            "expires_at": (datetime.now(UTC) + STATE_TTL).isoformat(),
        },
    }
    db.commit()
    return gmail.authorization_url(state, challenge)


def finish_connect(gmail: GmailGateway, code: str, state: str) -> UUID:
    """OAuth callback. There is no user token on a redirect, so the state proves who it is."""
    digest = hashlib.sha256(state.encode()).hexdigest()
    with system_session() as db:
        integration = db.scalars(
            select(UserIntegration).where(
                UserIntegration.provider == tokens.PROVIDER,
                UserIntegration.config["oauth"]["state_sha256"].astext == digest,
            )
        ).one_or_none()
        if integration is None:
            raise InvalidRequestError(
                "This sign-in link is invalid or was already used.", code="bad_state"
            )
        oauth = (integration.config or {}).get("oauth") or {}
        integration.config = {k: v for k, v in (integration.config or {}).items() if k != "oauth"}
        db.commit()  # the state is single-use, whatever happens next
        if datetime.fromisoformat(oauth["expires_at"]) < datetime.now(UTC):
            raise InvalidRequestError(
                "The Gmail sign-in took too long. Try again.", code="state_expired"
            )
        verifier = decrypt_json(oauth["verifier"].encode())["v"]
        user_id, integration_id = integration.user_id, integration.id
    token_set = gmail.exchange(code, verifier)
    granted = set(token_set.scope.split())
    if "https://www.googleapis.com/auth/gmail.send" not in granted:
        raise InvalidRequestError("Gmail sending permission was not granted.", code="scope_missing")
    email = gmail.profile_email(token_set.access_token)
    tokens.save(user_id, integration_id, token_set)
    with system_session() as db:
        row = db.get(UserIntegration, integration_id)
        assert row is not None
        row.status = "connected"
        row.account_identifier = email
        row.scopes = sorted(granted & set(SCOPES)) or sorted(granted)
        row.last_synced_at = None
        db.commit()
    return user_id


def disconnect(user_id: UUID, gmail: GmailGateway) -> None:
    payload = tokens.delete(user_id)
    if payload:
        gmail.revoke(str(payload.get("refresh_token") or payload.get("access_token")))


def status(db: Session, user_id: UUID) -> dict[str, Any]:
    from app.modules.gmail.client import gmail_configured

    integration = _integration(db, user_id)
    prefs = settings_for(db, user_id)
    db.commit()
    return {
        "configured": gmail_configured(),
        "status": integration.status if integration else "disconnected",
        "email": integration.account_identifier if integration else None,
        "scopes": list(integration.scopes or []) if integration else [],
        "last_synced_at": integration.last_synced_at if integration else None,
        "sent_today": sent_today(db, user_id),
        "daily_limit": daily_limit(db, user_id),
        "hard_cap": get_settings().gmail_daily_send_cap,
        "sending_paused": prefs.sending_paused,
        "follow_up_delay_days": prefs.follow_up_delay_days,
        "max_follow_ups": min(prefs.max_follow_ups, 2),
    }


def update_settings(db: Session, user_id: UUID, values: dict[str, Any]) -> None:
    row = settings_for(db, user_id)
    for key, value in values.items():
        setattr(row, key, value)
    db.commit()


# ---- sending ----


def send_draft(
    db: Session, user_id: UUID, gmail: GmailGateway, draft_id: UUID, version: int
) -> EmailDraft:
    """Send one approved draft. Only ever called by the user pressing Send on that draft."""
    get_owned_or_404(db, EmailDraft, draft_id, user_id)  # someone else's draft is a plain 404
    db.commit()  # release the connection: the token is read on its own one, before any locks
    token, sender = tokens.access_token(user_id, gmail)
    draft = db.scalars(
        owned_select(EmailDraft, user_id).where(EmailDraft.id == draft_id).with_for_update()
    ).one_or_none()
    if draft is None:
        raise ConflictError("This email no longer exists.", code="not_found")
    if (
        draft.status != "approved"
        or draft.approved_version != draft.version
        or not draft.approved_at
    ):
        raise ConflictError("Only an approved email can be sent.", code="not_approved")
    if version != draft.version:
        raise ConflictError("The email changed since you approved it.", code="version_changed")
    contact = get_owned_or_404(db, Contact, draft.contact_id, user_id)
    blockers = send_blockers(db, user_id, contact)
    if blockers:
        raise ConflictError(" ".join(blockers), code="not_sendable")
    prefs = settings_for(db, user_id)
    if prefs.sending_paused:
        raise ConflictError("Sending is paused in your Gmail settings.", code="sending_paused")
    limit = daily_limit(db, user_id)
    if sent_today(db, user_id) >= limit:
        raise ConflictError(f"You reached today's limit of {limit} emails.", code="daily_limit")

    conversation = db.get(Conversation, draft.conversation_id) if draft.conversation_id else None
    in_reply_to = None
    if conversation is not None:
        last = db.scalars(
            select(EmailMessage)
            .where(
                EmailMessage.conversation_id == conversation.id,
                EmailMessage.rfc_message_id.is_not(None),
            )
            .order_by(EmailMessage.sent_at.desc())
        ).first()
        in_reply_to = last.rfc_message_id if last else None
    profile = db.scalars(owned_select(CandidateProfile, user_id)).one_or_none()
    raw, message_id = mime.build_raw(
        sender=sender,
        sender_name=profile.full_name if profile else None,
        to=str(contact.email),
        subject=draft.subject,
        body=draft.body,
        in_reply_to=in_reply_to,
    )
    draft.status = "sending"
    db.commit()
    try:
        gmail_id, thread_id = gmail.send(
            token, raw, conversation.gmail_thread_id if conversation else None
        )
    except GmailError as exc:
        draft.status = "failed"
        draft.generation_meta = {**(draft.generation_meta or {}), "send_error": exc.message}
        db.commit()
        usage.record(db, user_id, "gmail", "gmail_send", succeeded=False)
        raise
    now = datetime.now(UTC)
    if conversation is None:
        conversation = Conversation(
            user_id=user_id,
            contact_id=contact.id,
            subject=draft.subject,
            gmail_thread_id=thread_id,
            status="open",
        )
        db.add(conversation)
        db.flush()
        draft.conversation_id = conversation.id
    conversation.last_message_at = now
    draft.status = "sent"
    db.flush()
    db.add(
        EmailMessage(
            user_id=user_id,
            conversation_id=conversation.id,
            draft_id=draft.id,
            direction="outbound",
            gmail_message_id=gmail_id,
            from_address=sender,
            to_addresses=[str(contact.email)],
            subject=draft.subject,
            body_text=draft.body,
            sent_at=now,
            rfc_message_id=message_id,
        )
    )
    contact.status = "contacted"
    contact.last_contacted_at = now
    if draft.opportunity_id:
        application = db.scalars(
            owned_select(Application, user_id).where(
                Application.opportunity_id == draft.opportunity_id
            )
        ).one_or_none()
        if application is not None and application.outreach_status != "replied":
            application.outreach_status = "sent"
    _schedule_follow_up(db, user_id, draft, conversation, contact, prefs, now)
    db.commit()
    usage.record(db, user_id, "gmail", "gmail_send", meta={"kind": draft.kind})
    db.refresh(draft)
    return draft


def _schedule_follow_up(
    db: Session,
    user_id: UUID,
    draft: EmailDraft,
    conversation: Conversation,
    contact: Contact,
    prefs: UserSettings,
    now: datetime,
) -> None:
    allowed = min(prefs.max_follow_ups, 2)
    sequence = 1
    if draft.kind == "follow_up":
        task = db.scalars(select(FollowUpTask).where(FollowUpTask.draft_id == draft.id)).first()
        if task is not None:
            task.status = "done"
            sequence = task.sequence_number + 1
    if sequence > allowed:
        return
    db.add(
        FollowUpTask(
            user_id=user_id,
            conversation_id=conversation.id,
            contact_id=contact.id,
            due_at=add_business_days(now, prefs.follow_up_delay_days),
            sequence_number=sequence,
            status="pending",
        )
    )


# ---- replies ----


def cancel_follow_ups(db: Session, conversation_id: UUID, reason: str) -> int:
    tasks = db.scalars(
        select(FollowUpTask).where(
            FollowUpTask.conversation_id == conversation_id,
            FollowUpTask.status.in_(("pending", "drafted")),
        )
    ).all()
    for task in tasks:
        task.status = "cancelled"
        task.cancel_reason = reason
        if task.draft_id:
            draft = db.get(EmailDraft, task.draft_id)
            if draft is not None and draft.status in ("draft", "pending_review", "approved"):
                draft.status = "cancelled"
                draft.approved_at = None
                draft.approved_version = None
    return len(tasks)


def apply_reply(
    db: Session, user_id: UUID, conversation: Conversation, contact: Contact, label: str
) -> None:
    if label == "out_of_office":
        return  # an auto-reply is not an answer; follow-ups stay scheduled
    if label == "bounce":
        conversation.status = "bounced"
        contact.status = "bounced"
        contact.email_status = "invalid"
        _suppress(db, user_id, contact, "bounce")
        cancel_follow_ups(db, conversation.id, "bounce")
        return
    conversation.status = "replied"
    if label == "unsubscribe":
        contact.status = "do_not_contact"
        contact.do_not_contact_reason = "opt_out"
        _suppress(db, user_id, contact, "opt_out")
    elif contact.status != "do_not_contact":
        contact.status = "replied"
    cancel_follow_ups(
        db,
        conversation.id,
        "unsubscribe"
        if label == "unsubscribe"
        else "rejection"
        if label == "negative"
        else "reply",
    )
    drafts = db.scalars(
        select(EmailDraft.opportunity_id).where(
            EmailDraft.conversation_id == conversation.id, EmailDraft.opportunity_id.is_not(None)
        )
    )
    for opportunity_id in set(drafts):
        application = db.scalars(
            select(Application).where(
                Application.user_id == user_id, Application.opportunity_id == opportunity_id
            )
        ).one_or_none()
        if application is not None:
            application.outreach_status = "do_not_contact" if label == "unsubscribe" else "replied"


def _suppress(db: Session, user_id: UUID, contact: Contact, reason: str) -> None:
    if contact.email and suppression_for(db, user_id, contact.email) is None:
        db.add(
            SuppressionEntry(
                user_id=user_id, email=contact.email, reason=reason, note="Detected from a reply"
            )
        )


def _store_inbound(
    db: Session, user_id: UUID, conversation: Conversation, message: dict[str, Any], account: str
) -> str | None:
    gmail_id = str(message.get("id"))
    exists = db.scalar(
        select(EmailMessage.id).where(
            EmailMessage.user_id == user_id, EmailMessage.gmail_message_id == gmail_id
        )
    )
    if exists:
        return None
    sender = mime.address(mime.header(message, "From"))
    if sender == account or "SENT" in (message.get("labelIds") or []):
        return None
    subject = mime.header(message, "Subject") or ""
    text = mime.body_text(message)
    label, confidence = classify.classify(
        sender, subject, mime.new_part_of_reply(text), mime.header(message, "Auto-Submitted")
    )
    sent_at = datetime.fromtimestamp(int(message.get("internalDate", 0)) / 1000, UTC)
    db.add(
        EmailMessage(
            user_id=user_id,
            conversation_id=conversation.id,
            direction="inbound",
            gmail_message_id=gmail_id,
            from_address=sender or "unknown",
            to_addresses=[account],
            subject=subject,
            body_text=text[:20000],
            sent_at=sent_at,
            classification=label,
            classification_confidence=confidence,
            rfc_message_id=mime.header(message, "Message-ID"),
        )
    )
    if conversation.last_message_at is None or sent_at > conversation.last_message_at:
        conversation.last_message_at = sent_at
    return label


def sync_user(db: Session, user_id: UUID, gmail: GmailGateway) -> dict[str, int]:
    token, account = tokens.access_token(user_id, gmail)
    since = datetime.now(UTC) - SYNC_WINDOW
    conversations = db.scalars(
        select(Conversation)
        .where(
            Conversation.user_id == user_id,
            Conversation.gmail_thread_id.is_not(None),
            Conversation.status.in_(("open", "replied")),
            Conversation.last_message_at >= since,
        )
        .limit(200)
    ).all()
    counts = {"threads": 0, "new_replies": 0, "bounces": 0}
    for conversation in conversations:
        counts["threads"] += 1
        contact = db.get(Contact, conversation.contact_id)
        assert contact is not None
        for message in gmail.thread(token, str(conversation.gmail_thread_id)):
            label = _store_inbound(db, user_id, conversation, message, account)
            if label is not None:
                counts["new_replies"] += 1
                counts["bounces"] += label == "bounce"
                apply_reply(db, user_id, conversation, contact, label)
        db.commit()
    counts["bounces"] += _sync_bounces(db, user_id, gmail, token, account)
    with system_session() as sysdb:
        row = sysdb.scalars(
            select(UserIntegration).where(
                UserIntegration.user_id == user_id, UserIntegration.provider == tokens.PROVIDER
            )
        ).one()
        row.last_synced_at = datetime.now(UTC)
        sysdb.commit()
    return counts


def _sync_bounces(db: Session, user_id: UUID, gmail: GmailGateway, token: str, account: str) -> int:
    """Bounce notices often arrive in a new thread: match them to addresses we emailed."""
    recipients: dict[str, Conversation] = {}
    for message, conversation in db.execute(
        select(EmailMessage, Conversation)
        .join(Conversation, Conversation.id == EmailMessage.conversation_id)
        .where(
            EmailMessage.user_id == user_id,
            EmailMessage.direction == "outbound",
            EmailMessage.sent_at >= datetime.now(UTC) - timedelta(days=14),
        )
    ):
        for to in message.to_addresses:
            recipients[to.lower()] = conversation
    if not recipients:
        return 0
    found = 0
    for message_id in gmail.search(token, "from:(mailer-daemon OR postmaster) newer_than:14d"):
        notice = gmail.message(token, message_id)
        failed = (mime.header(notice, "X-Failed-Recipients") or "").lower()
        text = mime.body_text(notice).lower()
        for address, conversation in recipients.items():
            if address in failed or address in text:
                if _store_inbound(db, user_id, conversation, notice, account) is not None:
                    contact = db.get(Contact, conversation.contact_id)
                    assert contact is not None
                    apply_reply(db, user_id, conversation, contact, "bounce")
                    found += 1
                break
    db.commit()
    return found


# ---- follow-ups ----

FOLLOW_UP_TEMPLATE = (
    "Hi {first},\n\nI wanted to follow up on my note below in case it got buried. I would still "
    "be glad to hear your thoughts, and if someone else is better placed to help, a pointer would "
    "mean a lot.\n\nThank you for your time,\n{name}"
)


def prepare_follow_ups(db: Session, user_id: UUID) -> dict[str, int]:
    """Turn due follow-up tasks into drafts that wait in the Review Queue. Nothing is sent."""
    now = datetime.now(UTC)
    prefs = settings_for(db, user_id)
    profile = db.scalars(owned_select(CandidateProfile, user_id)).one_or_none()
    counts = {"drafted": 0, "cancelled": 0}
    tasks = db.scalars(
        select(FollowUpTask)
        .where(
            FollowUpTask.user_id == user_id,
            FollowUpTask.status == "pending",
            FollowUpTask.due_at <= now,
        )
        .order_by(FollowUpTask.due_at)
        .limit(50)
    ).all()
    for task in tasks:
        conversation = db.get(Conversation, task.conversation_id)
        contact = db.get(Contact, task.contact_id)
        assert conversation is not None
        assert contact is not None
        reason = None
        if conversation.status != "open":
            reason = "bounce" if conversation.status == "bounced" else "reply"
        elif contact.status == "do_not_contact" or suppression_for(db, user_id, contact.email):
            reason = "do_not_contact"
        elif task.sequence_number > min(prefs.max_follow_ups, 2):
            reason = "limit"
        elif db.scalar(
            select(EmailMessage.id).where(
                EmailMessage.conversation_id == conversation.id,
                EmailMessage.direction == "inbound",
                EmailMessage.classification.in_(STOP_FOLLOW_UPS),
            )
        ):
            reason = "reply"
        if reason:
            task.status, task.cancel_reason = "cancelled", reason
            counts["cancelled"] += 1
            continue
        subject = conversation.subject or "Following up"
        draft = EmailDraft(
            user_id=user_id,
            contact_id=contact.id,
            conversation_id=conversation.id,
            kind="follow_up",
            status="pending_review",
            subject=subject if subject.lower().startswith("re:") else f"Re: {subject}",
            body=FOLLOW_UP_TEMPLATE.format(
                first=contact.first_name or contact.full_name,
                name=(profile.full_name if profile else None) or "",
            ).rstrip(),
            template_key=f"follow_up:{task.sequence_number}",
            generation_meta={
                "follow_up_of": str(conversation.id),
                "sequence": task.sequence_number,
                "quality": {"score": None, "words": 0, "issues": []},
            },
        )
        original = db.scalars(
            select(EmailDraft).where(
                EmailDraft.conversation_id == conversation.id, EmailDraft.kind == "initial"
            )
        ).first()
        if original is not None:
            draft.opportunity_id = original.opportunity_id
        db.add(draft)
        db.flush()
        db.add(
            DraftReview(
                user_id=user_id,
                draft_id=draft.id,
                action="submitted",
                version=1,
                content_sha256=content_hash(draft.subject, draft.body),
                note=f"follow-up {task.sequence_number} prepared",
            )
        )
        task.status, task.draft_id = "drafted", draft.id
        counts["drafted"] += 1
    db.commit()
    return counts


def connected_users() -> list[UUID]:
    with system_session() as db:
        return list(
            db.scalars(
                select(UserIntegration.user_id).where(
                    UserIntegration.provider == tokens.PROVIDER,
                    UserIntegration.status == "connected",
                )
            )
        )


def users_with_due_follow_ups() -> list[UUID]:
    with system_session() as db:
        return list(
            db.scalars(
                select(FollowUpTask.user_id)
                .where(FollowUpTask.status == "pending", FollowUpTask.due_at <= datetime.now(UTC))
                .distinct()
            )
        )
