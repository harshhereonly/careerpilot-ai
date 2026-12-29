"""AI email drafts and the human review that must happen before any send."""

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.ai import AIProvider
from app.core.errors import ConflictError, InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import (
    Company,
    Contact,
    DraftReview,
    EmailDraft,
    JobListing,
    Opportunity,
)
from app.modules.contacts.service import suppression_for
from app.modules.writing import context, quality
from app.modules.writing.ai_json import generate_json, text_field
from app.modules.writing.schemas import DraftDetail, DraftOut, GenerateEmailIn, ReviewOut

PURPOSES = {
    "internship_inquiry": "ask whether they have, or know of, internship openings that fit",
    "job_application": (
        "say the candidate applied (or is applying) for the role and ask for a short chat"
    ),
    "referral_request": "politely ask whether they would be comfortable referring the candidate",
    "networking": "introduce the candidate and ask for a brief conversation about their work",
    "informational_interview": "ask for 15 minutes to learn about their team and career path",
}
TONES = {
    "friendly": "warm and natural, still professional",
    "professional": "polite, clear and professional",
    "concise": "very brief and direct",
}
SYSTEM = (
    "You write short cold emails for a student or early-career candidate. Rules: "
    "1) Use ONLY the facts listed under CANDIDATE FACTS, ROLE, RECIPIENT and COMPANY RESEARCH. "
    "Never invent experience, skills, numbers, awards, mutual connections or company details. "
    "2) If a useful fact is missing, write around it; do not add placeholders like [Name]. "
    "3) Plain text, no markdown, no fact ids inside the email. 4) 90-170 words for the main "
    "body, address the recipient by first name if given, one clear ask, sign off with the "
    "candidate's name if given. 5) No flattery, no pressure, no fake urgency. "
    'Return JSON: {"subject_lines": [3 strings under 70 characters], "body": "...", '
    '"short_version": "under 90 words", "formal_version": "...", "explanation": "2-3 sentences '
    'on why this is personalised", "facts_used": ["F1", "R2", ...]}'
)


def content_hash(subject: str, body: str) -> str:
    return hashlib.sha256(f"{subject}\n\n{body}".encode()).hexdigest()


def _review(db: Session, draft: EmailDraft, action: str, note: str | None = None) -> None:
    db.add(
        DraftReview(
            user_id=draft.user_id,
            draft_id=draft.id,
            action=action,
            version=draft.version,
            content_sha256=content_hash(draft.subject, draft.body),
            note=note,
        )
    )


def send_blockers(db: Session, user_id: UUID, contact: Contact) -> list[str]:
    """Reasons this contact must not be emailed right now. Empty means sending is allowed."""
    blockers = []
    if not contact.email:
        blockers.append("The contact has no email address.")
    elif contact.email_status == "invalid":
        blockers.append("The email address failed verification.")
    if contact.status == "do_not_contact" or suppression_for(db, user_id, contact.email):
        blockers.append("The contact is on your Do Not Contact list.")
    return blockers


def generate(db: Session, user_id: UUID, ai: AIProvider, body: GenerateEmailIn) -> EmailDraft:
    contact = get_owned_or_404(db, Contact, body.contact_id, user_id)
    if contact.status == "do_not_contact" or suppression_for(db, user_id, contact.email):
        raise ConflictError("This contact is on your Do Not Contact list.", code="do_not_contact")
    existing = db.scalars(
        owned_select(EmailDraft, user_id).where(
            EmailDraft.contact_id == contact.id,
            EmailDraft.kind == "initial",
            EmailDraft.status.not_in(("rejected", "cancelled")),
        )
    ).first()
    if existing is not None:
        raise ConflictError(
            "There is already a first email for this contact. Edit it, or cancel it first.",
            code="duplicate",
            details=[{"draft_id": str(existing.id)}],
        )
    g = context.build(
        db,
        user_id,
        contact_id=contact.id,
        opportunity_id=body.opportunity_id,
        resume_id=body.resume_id,
    )
    if "verified_facts" in g.missing and "profile" in g.missing:
        raise InvalidRequestError(
            "Add your profile or some verified facts first, so the email has something true "
            "to say.",
            code="no_grounding",
        )
    prompt = (
        f"Goal: {PURPOSES[body.purpose]}.\nTone: {TONES[body.tone]}.\n"
        f"Candidate name: {g.candidate_name or '(not given)'}\n\n{g.prompt_block()}"
        + (
            f"\n\nThe candidate also asked to mention (their own words): {body.extra_context}"
            if body.extra_context
            else ""
        )
    )
    data, model = generate_json(ai, db, user_id, SYSTEM, prompt, "email")
    main = text_field(data, "body", 6000)
    raw_subjects = data.get("subject_lines")
    subjects = (
        [s.strip()[:150] for s in raw_subjects if isinstance(s, str) and s.strip()][:3]
        if isinstance(raw_subjects, list)
        else []
    )
    if not main or not subjects:
        from app.core.ai import AIError

        raise AIError("The AI answer was missing the subject or body. Try again.")
    known = g.known_ids()
    cited = [str(i) for i in data.get("facts_used") or [] if isinstance(i, str)]
    facts_used = [
        {"id": i, "text": g.items.get(i) or g.research.get(i, {}).get("text", "")}
        for i in dict.fromkeys(cited)
        if i in known
    ]
    meta: dict[str, Any] = {
        "purpose": body.purpose,
        "tone": body.tone,
        "subject_options": subjects,
        "short_version": text_field(data, "short_version", 4000),
        "formal_version": text_field(data, "formal_version", 6000),
        "explanation": text_field(data, "explanation", 1000),
        "facts_used": facts_used,
        "unknown_references": [i for i in cited if i not in known],
        "grounding": g.prompt_block(),
        "missing": g.missing,
        "extra_context": body.extra_context,
    }
    draft = EmailDraft(
        user_id=user_id,
        contact_id=contact.id,
        opportunity_id=body.opportunity_id,
        resume_id=g.resume_id,
        kind="initial",
        status="draft",
        subject=subjects[0],
        body=main,
        template_key=f"{body.purpose}:{body.tone}",
        ai_provider=model.split(":")[0],
        ai_model=model,
        generation_meta=meta,
    )
    meta["quality"] = _quality(draft, g.recipient.get("first name"), g.recipient.get("company"))
    db.add(draft)
    try:
        db.commit()
    except IntegrityError as exc:  # a concurrent generation won the race
        db.rollback()
        raise ConflictError(
            "There is already a first email for this contact.", code="duplicate"
        ) from exc
    db.refresh(draft)
    return draft


def _quality(draft: EmailDraft, first_name: Any, company: Any) -> dict[str, Any]:
    meta = draft.generation_meta or {}
    result = quality.check_email(
        draft.subject,
        draft.body,
        recipient_first_name=first_name,
        company=company,
        grounding_text=f"{meta.get('grounding', '')}\n{meta.get('extra_context') or ''}",
    )
    if meta.get("unknown_references"):
        result["issues"].append(
            {
                "code": "unknown_reference",
                "severity": "warning",
                "message": "The AI cited facts that do not exist. Check the text.",
            }
        )
    return result


def _requality(db: Session, draft: EmailDraft) -> None:
    contact = db.get(Contact, draft.contact_id)
    company = db.get(Company, contact.company_id) if contact and contact.company_id else None
    meta = dict(draft.generation_meta or {})
    meta["quality"] = _quality(
        draft, contact.first_name if contact else None, company.name if company else None
    )
    draft.generation_meta = meta


def edit(db: Session, user_id: UUID, draft_id: UUID, subject: str | None, body: str | None) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status in ("sending", "sent"):
        raise ConflictError(
            "This email is being sent or was sent; it cannot change.", code="locked"
        )
    if draft.status in ("rejected", "cancelled"):
        draft.status = "draft"
    if subject is not None:
        draft.subject = subject
    if body is not None:
        draft.body = body
    _requality(db, draft)
    db.commit()


def choose_variant(
    db: Session, user_id: UUID, draft_id: UUID, subject_index: int | None, body_variant: str | None
) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    meta = draft.generation_meta or {}
    subject = None
    if subject_index is not None:
        options = meta.get("subject_options") or []
        if subject_index >= len(options):
            raise InvalidRequestError("No such subject line.", code="no_variant")
        subject = options[subject_index]
    body = None
    if body_variant in ("short", "formal"):
        body = meta.get(f"{body_variant}_version")
        if not body:
            raise InvalidRequestError("That version is not available.", code="no_variant")
    elif body_variant == "main":
        body = meta.get("original_body") or draft.body
    if body is not None and "original_body" not in meta:
        draft.generation_meta = {**meta, "original_body": draft.body}
    edit(db, user_id, draft_id, subject, body)


def submit(db: Session, user_id: UUID, draft_id: UUID) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status not in ("draft", "rejected", "failed"):
        raise ConflictError(
            f"A draft that is {draft.status} cannot be submitted.", code="bad_state"
        )
    draft.status = "pending_review"
    draft.approved_at = None
    draft.approved_version = None
    _review(db, draft, "submitted")
    db.commit()


def approve(db: Session, user_id: UUID, draft_id: UUID, version: int, note: str | None) -> None:
    """The human approval. It covers exactly the version the reviewer read."""
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status not in ("pending_review", "draft"):
        raise ConflictError(f"A draft that is {draft.status} cannot be approved.", code="bad_state")
    if version != draft.version:
        raise ConflictError(
            "The email changed since you read it. Review the new text.", code="version_changed"
        )
    contact = get_owned_or_404(db, Contact, draft.contact_id, user_id)
    blockers = send_blockers(db, user_id, contact)
    if blockers:
        raise ConflictError(" ".join(blockers), code="not_sendable")
    _requality(db, draft)
    errors = [
        i["message"] for i in draft.generation_meta["quality"]["issues"] if i["severity"] == "error"
    ]
    if errors:
        raise ConflictError("Fix these first: " + " ".join(errors), code="quality_errors")
    if draft.status == "draft":
        _review(db, draft, "submitted")
    draft.status = "approved"
    draft.approved_at = datetime.now(UTC)
    draft.approved_version = draft.version
    draft.rejected_reason = None
    _review(db, draft, "approved", note)
    db.commit()


def reject(db: Session, user_id: UUID, draft_id: UUID, reason: str | None) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status not in ("draft", "pending_review", "approved", "failed"):
        raise ConflictError(f"A draft that is {draft.status} cannot be rejected.", code="bad_state")
    draft.status = "rejected"
    draft.approved_at = None
    draft.approved_version = None
    draft.rejected_reason = reason
    _review(db, draft, "rejected", reason)
    db.commit()


def withdraw(db: Session, user_id: UUID, draft_id: UUID) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status != "approved":
        raise ConflictError("Only an approved email can be withdrawn.", code="bad_state")
    draft.status = "pending_review"
    draft.approved_at = None
    draft.approved_version = None
    _review(db, draft, "withdrawn")
    db.commit()


def cancel(db: Session, user_id: UUID, draft_id: UUID) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status in ("sending", "sent", "cancelled"):
        raise ConflictError(
            f"A draft that is {draft.status} cannot be cancelled.", code="bad_state"
        )
    draft.status = "cancelled"
    draft.approved_at = None
    draft.approved_version = None
    _review(db, draft, "cancelled")
    db.commit()


def delete(db: Session, user_id: UUID, draft_id: UUID) -> None:
    draft = get_owned_or_404(db, EmailDraft, draft_id, user_id)
    if draft.status in ("approved", "sending", "sent", "failed"):
        raise ConflictError("Cancel or withdraw this email before deleting it.", code="bad_state")
    db.delete(draft)
    db.commit()


# ---- reading ----


def _rows(db: Session, user_id: UUID, statuses: list[str], draft_id: UUID | None = None):  # type: ignore[no-untyped-def]
    query = (
        select(EmailDraft, Contact, Company, Opportunity, JobListing)
        .join(Contact, Contact.id == EmailDraft.contact_id)
        .outerjoin(Company, Company.id == Contact.company_id)
        .outerjoin(Opportunity, Opportunity.id == EmailDraft.opportunity_id)
        .outerjoin(JobListing, JobListing.id == Opportunity.listing_id)
        .where(EmailDraft.user_id == user_id)
    )
    if statuses:
        query = query.where(EmailDraft.status.in_(statuses))
    if draft_id is not None:
        query = query.where(EmailDraft.id == draft_id)
    return db.execute(query.order_by(EmailDraft.updated_at.desc()).limit(500)).all()


def _out(
    db: Session,
    user_id: UUID,
    draft: EmailDraft,
    contact: Contact,
    company: Company | None,
    opportunity: Opportunity | None,
    listing: JobListing | None,
) -> DraftOut:
    meta = draft.generation_meta or {}
    return DraftOut(
        id=draft.id,
        kind=draft.kind,
        status=draft.status,
        subject=draft.subject,
        body=draft.body,
        version=draft.version,
        approved_at=draft.approved_at,
        approved_version=draft.approved_version,
        rejected_reason=draft.rejected_reason,
        contact_id=contact.id,
        contact_name=contact.full_name,
        contact_email=contact.email,
        contact_email_status=contact.email_status,
        contact_do_not_contact=contact.status == "do_not_contact",
        company_name=company.name if company else None,
        opportunity_id=draft.opportunity_id,
        opportunity_title=_opportunity_title(opportunity, listing),
        resume_id=draft.resume_id,
        template_key=draft.template_key,
        ai_model=draft.ai_model,
        subject_options=list(meta.get("subject_options") or []),
        short_version=meta.get("short_version"),
        formal_version=meta.get("formal_version"),
        explanation=meta.get("explanation"),
        facts_used=list(meta.get("facts_used") or []),
        quality=meta.get("quality") or {},
        send_blockers=send_blockers(db, user_id, contact),
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def _opportunity_title(opportunity: Opportunity | None, listing: JobListing | None) -> str | None:
    if opportunity is None:
        return None
    return listing.title if listing else opportunity.title


def list_drafts(db: Session, user_id: UUID, statuses: list[str]) -> list[DraftOut]:
    return [_out(db, user_id, *row) for row in _rows(db, user_id, statuses)]


def one(db: Session, user_id: UUID, draft_id: UUID) -> DraftDetail:
    get_owned_or_404(db, EmailDraft, draft_id, user_id)
    [row] = _rows(db, user_id, [], draft_id)
    reviews = db.scalars(
        owned_select(DraftReview, user_id)
        .where(DraftReview.draft_id == draft_id)
        .order_by(DraftReview.created_at)
    ).all()
    return DraftDetail(
        **_out(db, user_id, *row).model_dump(),
        reviews=[ReviewOut.model_validate(r) for r in reviews],
    )
