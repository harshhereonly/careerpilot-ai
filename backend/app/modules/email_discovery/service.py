"""Finding and verifying work emails, with every call metered and capped per user per day."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core import usage
from app.core.config import get_settings
from app.core.errors import ConflictError, InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import Company, Contact, EmailVerification
from app.modules.contacts import service as contacts
from app.modules.contacts.schemas import ContactIn
from app.modules.email_discovery.providers import Candidate, EmailFinder, finder_configured
from app.modules.email_discovery.schemas import (
    CandidateOut,
    DiscoveryStatus,
    DomainSearchIn,
    DomainSearchOut,
    FindIn,
    FindOut,
    SaveIn,
    SaveOut,
)

LOOKUP_ACTIONS = ("domain_search", "email_finder", "email_verify")
ALLOWED_STATUSES = {"verified", "likely_valid", "unverified", "invalid", "unknown"}


def status(db: Session, user_id: UUID) -> DiscoveryStatus:
    configured = finder_configured()
    return DiscoveryStatus(
        configured=configured,
        provider="hunter" if configured else None,
        daily_limit=get_settings().email_lookup_daily_limit,
        used_today=usage.used_today(db, user_id, LOOKUP_ACTIONS),
        usage=usage.summary(db, user_id),
    )


def _gate(db: Session, user_id: UUID) -> None:
    usage.check(db, user_id, LOOKUP_ACTIONS, get_settings().email_lookup_daily_limit)


def _out(db: Session, user_id: UUID, c: Candidate) -> CandidateOut:
    existing = db.scalars(owned_select(Contact, user_id).where(Contact.email == c.email)).first()
    return CandidateOut(
        email=c.email, first_name=c.first_name, last_name=c.last_name, position=c.position,
        confidence=c.confidence, status=c.status, source_count=c.source_count,
        existing_contact_id=existing.id if existing else None,
        suppressed=contacts.suppression_for(db, user_id, c.email) is not None,
    )  # fmt: skip


def domain_search(
    db: Session, user_id: UUID, finder: EmailFinder, body: DomainSearchIn
) -> DomainSearchOut:
    company = get_owned_or_404(db, Company, body.company_id, user_id) if body.company_id else None
    domain = body.domain or (company.domain if company else None)
    if not domain:
        raise InvalidRequestError(
            "Give a domain, or add one to the company first.", code="no_domain"
        )
    _gate(db, user_id)
    try:
        organization, found = finder.domain_search(domain, body.limit)
    except Exception:
        usage.record(db, user_id, finder.name, "domain_search", succeeded=False)
        raise
    meta = {"domain": domain, "results": len(found)}
    usage.record(db, user_id, finder.name, "domain_search", meta=meta)
    return DomainSearchOut(
        domain=domain, organization=organization, company_id=company.id if company else None,
        candidates=[_out(db, user_id, c) for c in found],
    )  # fmt: skip


def find(db: Session, user_id: UUID, finder: EmailFinder, body: FindIn) -> FindOut:
    contact = get_owned_or_404(db, Contact, body.contact_id, user_id) if body.contact_id else None
    first, last, domain = body.first_name, body.last_name, body.domain
    if contact is not None:
        first = first or contact.first_name
        last = last or contact.last_name
        if domain is None and contact.company_id:
            company = db.get(Company, contact.company_id)
            domain = company.domain if company else None
    if not (first and last and domain):
        raise InvalidRequestError(
            "Finding an email needs a first name, a last name and the company's domain.",
            code="missing_fields",
        )
    _gate(db, user_id)
    try:
        candidate = finder.find(first, last, domain)
    except Exception:
        usage.record(db, user_id, finder.name, "email_finder", succeeded=False)
        raise
    usage.record(db, user_id, finder.name, "email_finder", meta={"found": candidate is not None})
    saved = False
    if candidate is not None and contact is not None and not contact.email:
        clash = db.scalars(owned_select(Contact, user_id).where(Contact.email == candidate.email))
        if clash.first() is None:
            contact.email = candidate.email
            contact.email_status = candidate.status
            contact.email_source = finder.name
            blocked = contacts.suppression_for(db, user_id, candidate.email)
            if blocked is not None:
                contact.status, contact.do_not_contact_reason = "do_not_contact", blocked.reason
            db.commit()
            saved = True
    return FindOut(
        found=candidate is not None,
        candidate=_out(db, user_id, candidate) if candidate else None,
        contact_id=contact.id if contact else None,
        saved_to_contact=saved,
    )


def verify(db: Session, user_id: UUID, finder: EmailFinder, contact_id: UUID) -> EmailVerification:
    contact = get_owned_or_404(db, Contact, contact_id, user_id)
    if not contact.email:
        raise InvalidRequestError("This contact has no email address to verify.", code="no_email")
    _gate(db, user_id)
    try:
        result = finder.verify(contact.email)
    except Exception:
        usage.record(db, user_id, finder.name, "email_verify", succeeded=False)
        raise
    usage.record(db, user_id, finder.name, "email_verify", meta={"status": result.status})
    row = EmailVerification(user_id=user_id, contact_id=contact.id, email=contact.email,
                            provider=finder.name, status=result.status, score=result.score,
                            raw=result.raw)  # fmt: skip
    db.add(row)
    contact.email_status = result.status
    db.commit()
    db.refresh(row)
    return row


def save_candidates(db: Session, user_id: UUID, body: SaveIn) -> SaveOut:
    """Turn the candidates the user ticked into contacts. Nothing is saved without that choice."""
    company = get_owned_or_404(db, Company, body.company_id, user_id) if body.company_id else None
    created, skipped = [], []
    for c in body.candidates:
        email = str(c.email).lower()
        name = " ".join(p for p in (c.first_name, c.last_name) if p) or email.split("@")[0]
        try:
            out = contacts.create_contact(
                db, user_id,
                ContactIn(full_name=name, title=c.position, email=email,
                          company_id=company.id if company else None,
                          company_domain=None if company else body.domain,
                          company_name=None if company else body.domain),
                provider="authorized_api", email_source="hunter",
                raw={"confidence": c.confidence}, commit=False,
            )  # fmt: skip
        except ConflictError:
            skipped.append(email)
            continue
        row = db.get(Contact, out.id)
        if row is not None and c.status in ALLOWED_STATUSES:
            row.email_status = c.status
        created.append(out.id)
    db.commit()
    return SaveOut(created=created, skipped=skipped)
