"""Companies, contacts, duplicate detection, the Do Not Contact list and CSV import."""

import csv
import io
import uuid
from typing import Any
from uuid import UUID

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, InvalidRequestError, PayloadTooLargeError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import Company, Contact, ContactSource, SuppressionEntry
from app.modules.contacts.schemas import (
    CompanyIn,
    CompanyOut,
    CompanyUpdate,
    ContactCreated,
    ContactIn,
    ContactOut,
    ContactUpdate,
    DuplicateHint,
    ImportResult,
    ImportRow,
    SuppressionIn,
)

MAX_CSV_BYTES = 1_000_000
MAX_CSV_ROWS = 2000
_EMAIL = TypeAdapter(EmailStr)


def _email_ok(value: str) -> str | None:
    try:
        return str(_EMAIL.validate_python(value)).lower()
    except ValidationError:
        return None


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower()


def split_name(full: str) -> tuple[str | None, str | None]:
    parts = full.split()
    if len(parts) < 2:
        return (parts[0] if parts else None), None
    return " ".join(parts[:-1]), parts[-1]


# ---- suppression ----


def suppression_for(db: Session, user_id: UUID, email: str | None) -> SuppressionEntry | None:
    """The entry that forbids emailing this address, if any (exact address or its domain)."""
    if not email:
        return None
    email = email.lower()
    return db.scalars(
        owned_select(SuppressionEntry, user_id).where(
            or_(SuppressionEntry.email == email, SuppressionEntry.domain == domain_of(email))
        )
    ).first()


def add_suppression(db: Session, user_id: UUID, body: SuppressionIn) -> SuppressionEntry:
    if (body.email is None) == (body.domain is None):
        raise InvalidRequestError("Give an email address or a domain.", code="email_or_domain")
    email = str(body.email).lower() if body.email else None
    column = SuppressionEntry.email if email else SuppressionEntry.domain
    existing = db.scalars(
        owned_select(SuppressionEntry, user_id).where(column == (email or body.domain))
    ).one_or_none()
    if existing is not None:
        return existing
    entry = SuppressionEntry(user_id=user_id, email=email, domain=body.domain,
                             reason=body.reason, note=body.note)  # fmt: skip
    db.add(entry)
    # Contacts at that address or domain become Do Not Contact straight away.
    contacts = db.scalars(
        owned_select(Contact, user_id).where(
            Contact.email == email if email else Contact.email.ilike(f"%@{body.domain}")
        )
    )
    for contact in contacts:
        contact.status = "do_not_contact"
        contact.do_not_contact_reason = body.reason
    db.commit()
    db.refresh(entry)
    return entry


def remove_suppression(db: Session, user_id: UUID, entry_id: UUID) -> None:
    entry = get_owned_or_404(db, SuppressionEntry, entry_id, user_id)
    if entry.reason in ("opt_out", "complaint"):
        raise ConflictError(
            "This person asked not to be contacted. That entry cannot be removed.",
            code="opted_out",
        )
    db.delete(entry)
    db.commit()


# ---- companies ----


def company_out(db: Session, company: Company) -> CompanyOut:
    count = db.scalar(select(func.count()).where(Contact.company_id == company.id)) or 0
    out = CompanyOut.model_validate(company)
    out.contact_count = count
    return out


def list_companies(db: Session, user_id: UUID, q: str | None) -> list[CompanyOut]:
    counts = (
        select(Contact.company_id, func.count().label("n"))
        .where(Contact.user_id == user_id)
        .group_by(Contact.company_id)
        .subquery()
    )
    query = (
        select(Company, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.company_id == Company.id)
        .where(Company.user_id == user_id)
    )
    if q:
        like = f"%{q.strip()[:100]}%"
        query = query.where(or_(Company.name.ilike(like), Company.domain.ilike(like)))
    out = []
    for company, n in db.execute(query.order_by(func.lower(Company.name)).limit(1000)):
        item = CompanyOut.model_validate(company)
        item.contact_count = n
        out.append(item)
    return out


def _find_company(
    db: Session, user_id: UUID, name: str | None, domain: str | None
) -> Company | None:
    if domain:
        found = db.scalars(owned_select(Company, user_id).where(Company.domain == domain)).first()
        if found:
            return found
    if name:
        return db.scalars(
            owned_select(Company, user_id).where(func.lower(Company.name) == name.lower())
        ).first()
    return None


def create_company(db: Session, user_id: UUID, body: CompanyIn) -> Company:
    existing = _find_company(db, user_id, body.name, body.domain)
    if existing is not None:
        raise ConflictError(
            f"You already have {existing.name}.",
            code="duplicate",
            details=[{"company_id": str(existing.id)}],
        )
    data = body.model_dump()
    data["website"] = str(body.website) if body.website else None
    company = Company(user_id=user_id, **data)
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


def update_company(db: Session, user_id: UUID, company_id: UUID, body: CompanyUpdate) -> Company:
    company = get_owned_or_404(db, Company, company_id, user_id)
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(company, name, str(value) if name == "website" and value else value)
    if body.domain:
        clash = db.scalars(
            owned_select(Company, user_id).where(Company.domain == body.domain,
                                                 Company.id != company.id)
        ).first()  # fmt: skip
        if clash:
            raise ConflictError(f"{clash.name} already uses that domain.", code="duplicate")
    db.commit()
    db.refresh(company)
    return company


def delete_company(db: Session, user_id: UUID, company_id: UUID) -> None:
    db.delete(get_owned_or_404(db, Company, company_id, user_id))
    db.commit()


def resolve_company(
    db: Session, user_id: UUID, company_id: UUID | None, name: str | None, domain: str | None
) -> Company | None:
    if company_id is not None:
        return get_owned_or_404(db, Company, company_id, user_id)
    if not name and not domain:
        return None
    found = _find_company(db, user_id, name, domain)
    if found is None:
        found = Company(user_id=user_id, name=name or domain or "Unknown", domain=domain)
        db.add(found)
        db.flush()
    elif domain and not found.domain:
        found.domain = domain
    return found


# ---- contacts ----


def contact_out(db: Session, contact: Contact, company: Company | None = None) -> ContactOut:
    if company is None and contact.company_id:
        company = db.get(Company, contact.company_id)
    sources = db.scalars(
        select(ContactSource.provider).where(ContactSource.contact_id == contact.id).distinct()
    ).all()
    return contact_out_fast(contact, company, sorted(sources))


def list_contacts(
    db: Session,
    user_id: UUID,
    *,
    q: str | None,
    status: str | None,
    company_id: UUID | None,
    email_status: str | None,
    tag: str | None,
) -> list[ContactOut]:
    query = (
        select(Contact, Company)
        .outerjoin(Company, Company.id == Contact.company_id)
        .where(Contact.user_id == user_id)
    )
    if q:
        like = f"%{q.strip()[:100]}%"
        query = query.where(
            or_(Contact.full_name.ilike(like), Contact.email.ilike(like),
                Contact.title.ilike(like), Company.name.ilike(like))
        )  # fmt: skip
    if status:
        query = query.where(Contact.status == status)
    if company_id:
        query = query.where(Contact.company_id == company_id)
    if email_status:
        query = query.where(Contact.email_status == email_status)
    if tag:
        query = query.where(Contact.tags.any(tag))  # type: ignore[arg-type]
    rows = db.execute(query.order_by(Contact.updated_at.desc()).limit(2000)).all()
    providers: dict[UUID, set[str]] = {}
    ids = [c.id for c, _ in rows]
    if ids:
        for cid, provider in db.execute(
            select(ContactSource.contact_id, ContactSource.provider).where(
                ContactSource.contact_id.in_(ids)
            )
        ):
            providers.setdefault(cid, set()).add(provider)
    out = []
    for contact, company in rows:
        item = contact_out_fast(contact, company, sorted(providers.get(contact.id, set())))
        out.append(item)
    return out


def contact_out_fast(contact: Contact, company: Company | None, sources: list[str]) -> ContactOut:
    return ContactOut(
        id=contact.id, full_name=contact.full_name, first_name=contact.first_name,
        last_name=contact.last_name, title=contact.title, email=contact.email,
        email_status=contact.email_status, email_source=contact.email_source,
        company_id=contact.company_id, company_name=company.name if company else None,
        company_domain=company.domain if company else None, profile_url=contact.profile_url,
        phone=contact.phone, notes=contact.notes, tags=list(contact.tags or []),
        status=contact.status, do_not_contact=contact.status == "do_not_contact",
        do_not_contact_reason=contact.do_not_contact_reason,
        last_contacted_at=contact.last_contacted_at, sources=sources,
        created_at=contact.created_at, updated_at=contact.updated_at,
    )  # fmt: skip


def _by_email(db: Session, user_id: UUID, email: str) -> Contact | None:
    return db.scalars(owned_select(Contact, user_id).where(Contact.email == email)).one_or_none()


def duplicate_hints(
    db: Session, user_id: UUID, full_name: str, company_id: UUID | None, exclude: UUID | None
) -> list[DuplicateHint]:
    query = (
        select(Contact, Company)
        .outerjoin(Company, Company.id == Contact.company_id)
        .where(Contact.user_id == user_id, func.lower(Contact.full_name) == full_name.lower())
    )
    if exclude:
        query = query.where(Contact.id != exclude)
    hints = []
    for contact, company in db.execute(query.limit(5)):
        same_company = company_id is not None and contact.company_id == company_id
        hints.append(
            DuplicateHint(
                id=contact.id, full_name=contact.full_name, email=contact.email,
                company_name=company.name if company else None,
                reason="Same name at the same company" if same_company else "Same name",
            )
        )  # fmt: skip
    return hints


def create_contact(
    db: Session,
    user_id: UUID,
    body: ContactIn,
    *,
    provider: str = "manual",
    source_ref: str | None = None,
    email_source: str | None = None,
    batch_id: UUID | None = None,
    raw: dict[str, Any] | None = None,
    commit: bool = True,
) -> ContactCreated:
    email = str(body.email).lower() if body.email else None
    if email:
        existing = _by_email(db, user_id, email)
        if existing is not None:
            raise ConflictError(
                f"{existing.full_name} already has this email address.",
                code="duplicate",
                details=[{"contact_id": str(existing.id)}],
            )
    company = resolve_company(
        db, user_id, body.company_id, body.company_name,
        body.company_domain or (domain_of(email) if email and body.company_name else None),
    )  # fmt: skip
    first, last = split_name(body.full_name)
    contact = Contact(
        user_id=user_id,
        full_name=body.full_name,
        first_name=first,
        last_name=last,
        title=body.title,
        email=email,
        email_status="unverified" if email else "unknown",
        email_source=(email_source or provider) if email else None,
        company_id=company.id if company else None,
        profile_url=str(body.profile_url) if body.profile_url else None,
        phone=body.phone,
        notes=body.notes,
        tags=sorted({t for t in body.tags if t}),
    )
    blocked = suppression_for(db, user_id, email)
    if blocked is not None:
        contact.status = "do_not_contact"
        contact.do_not_contact_reason = blocked.reason
    db.add(contact)
    db.flush()
    hints = duplicate_hints(db, user_id, body.full_name, contact.company_id, contact.id)
    db.add(ContactSource(user_id=user_id, contact_id=contact.id, provider=provider,
                         batch_id=batch_id, source_ref=source_ref, raw=raw or {}))  # fmt: skip
    if commit:
        db.commit()
        db.refresh(contact)
    out = ContactCreated(**contact_out(db, contact, company).model_dump())
    out.possible_duplicates = hints
    return out


def update_contact(db: Session, user_id: UUID, contact_id: UUID, body: ContactUpdate) -> Contact:
    contact = get_owned_or_404(db, Contact, contact_id, user_id)
    if body.status is not None:
        if contact.status == "do_not_contact":
            raise ConflictError(
                "This contact is on your Do Not Contact list. Remove them from it first.",
                code="do_not_contact",
            )
        contact.status = body.status
    if body.full_name is not None:
        contact.full_name = body.full_name
        contact.first_name, contact.last_name = split_name(body.full_name)
    if body.clear_email:
        contact.email, contact.email_status, contact.email_source = None, "unknown", None
    elif body.email is not None:
        email = str(body.email).lower()
        if email != contact.email:
            clash = _by_email(db, user_id, email)
            if clash is not None:
                raise ConflictError(f"{clash.full_name} already has this email address.",
                                    code="duplicate",
                                    details=[{"contact_id": str(clash.id)}])  # fmt: skip
            contact.email, contact.email_status, contact.email_source = (
                email,
                "unverified",
                "manual",
            )
            blocked = suppression_for(db, user_id, email)
            if blocked is not None:
                contact.status = "do_not_contact"
                contact.do_not_contact_reason = blocked.reason
    if body.clear_company:
        contact.company_id = None
    elif body.company_id is not None or body.company_name:
        company = resolve_company(db, user_id, body.company_id, body.company_name, None)
        contact.company_id = company.id if company else None
    for name in ("title", "phone", "notes"):
        value = getattr(body, name)
        if value is not None:
            setattr(contact, name, value)
    if body.profile_url is not None:
        contact.profile_url = str(body.profile_url)
    if body.tags is not None:
        contact.tags = sorted({t for t in body.tags if t})
    db.commit()
    db.refresh(contact)
    return contact


def delete_contact(db: Session, user_id: UUID, contact_id: UUID) -> None:
    db.delete(get_owned_or_404(db, Contact, contact_id, user_id))
    db.commit()


def mark_do_not_contact(
    db: Session, user_id: UUID, contact_id: UUID, reason: str, note: str | None
) -> Contact:
    contact = get_owned_or_404(db, Contact, contact_id, user_id)
    contact.status = "do_not_contact"
    contact.do_not_contact_reason = reason
    if contact.email and suppression_for(db, user_id, contact.email) is None:
        db.add(SuppressionEntry(user_id=user_id, email=contact.email, reason=reason, note=note))
    db.commit()
    db.refresh(contact)
    return contact


def clear_do_not_contact(db: Session, user_id: UUID, contact_id: UUID) -> Contact:
    contact = get_owned_or_404(db, Contact, contact_id, user_id)
    if contact.status != "do_not_contact":
        return contact
    if contact.do_not_contact_reason in ("opt_out", "complaint"):
        raise ConflictError(
            "This person asked not to be contacted, so they stay on the list.", code="opted_out"
        )
    entry = suppression_for(db, user_id, contact.email)
    if entry is not None and entry.domain:
        raise ConflictError(
            f"The whole domain {entry.domain} is blocked. Remove that entry first.",
            code="domain_blocked",
        )
    if entry is not None:
        db.delete(entry)
    contact.status = "new"
    contact.do_not_contact_reason = None
    db.commit()
    db.refresh(contact)
    return contact


# ---- CSV import ----

COLUMN_ALIASES = {
    "full_name": ("full name", "name", "full_name", "contact", "contact name"),
    "first_name": ("first name", "first_name", "firstname", "given name"),
    "last_name": ("last name", "last_name", "lastname", "surname", "family name"),
    "email": ("email", "email address", "e-mail", "mail", "work email"),
    "title": ("title", "job title", "position", "role", "designation"),
    "company_name": ("company", "company name", "organization", "organisation", "employer"),
    "company_domain": ("domain", "company domain", "website domain"),
    "profile_url": ("profile", "profile url", "linkedin", "linkedin url", "url"),
    "phone": ("phone", "phone number", "mobile"),
    "notes": ("notes", "note", "comments"),
    "tags": ("tags", "labels"),
}


def map_columns(headers: list[str]) -> dict[str, str]:
    """CSV header -> contact field, by common names. Unknown columns are ignored."""
    mapping: dict[str, str] = {}
    for header in headers:
        key = header.strip().lower().replace("_", " ")
        for field_name, aliases in COLUMN_ALIASES.items():
            if field_name not in mapping.values() and key in {a.replace("_", " ") for a in aliases}:
                mapping[header] = field_name
                break
    return mapping


def import_csv(
    db: Session, user_id: UUID, content: bytes, filename: str, *, dry_run: bool
) -> ImportResult:
    if len(content) > MAX_CSV_BYTES:
        raise PayloadTooLargeError("CSV files can be at most 1 MB.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidRequestError(
            "Save the CSV as UTF-8 and try again.", code="bad_encoding"
        ) from exc
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    mapping = map_columns(list(headers))
    fields = set(mapping.values())
    if "email" not in fields and "full_name" not in fields and "first_name" not in fields:
        raise InvalidRequestError(
            "The CSV needs a name or email column (for example 'Name' and 'Email').",
            code="no_columns",
        )
    batch_id = None if dry_run else uuid.uuid4()
    rows: list[ImportRow] = []
    seen: set[str] = set()
    counts = {"new": 0, "duplicate": 0, "invalid": 0, "suppressed": 0}
    for index, raw_row in enumerate(reader, start=2):
        if index - 1 > MAX_CSV_ROWS:
            raise PayloadTooLargeError(f"Import at most {MAX_CSV_ROWS} rows at a time.")
        values = {mapping[h]: (raw_row.get(h) or "").strip() for h in mapping if raw_row.get(h)}
        if not any(values.values()):
            continue
        name = values.get("full_name") or " ".join(
            v for v in (values.get("first_name"), values.get("last_name")) if v
        )
        email_raw = values.get("email")
        email = _email_ok(email_raw) if email_raw else None
        company_name = values.get("company_name") or None
        row = ImportRow(row=index, outcome="new", full_name=name or None, email=email or email_raw,
                        company_name=company_name)  # fmt: skip
        if email_raw and email is None:
            row.outcome, row.message = "invalid", "Not a valid email address"
        elif not name and not email:
            row.outcome, row.message = "invalid", "No name or email"
        elif email and (email in seen or _by_email(db, user_id, email) is not None):
            row.outcome, row.message = "duplicate", "Already in your contacts"
        elif email and suppression_for(db, user_id, email) is not None:
            row.outcome, row.message = "suppressed", "On your Do Not Contact list"
        if row.outcome == "new":
            if email:
                seen.add(email)
            if not dry_run:
                try:
                    body = ContactIn(
                        full_name=name or (email.split("@")[0] if email else ""),
                        title=values.get("title") or None,
                        email=email,
                        company_name=company_name,
                        company_domain=values.get("company_domain") or None,
                        profile_url=values.get("profile_url") or None,
                        phone=values.get("phone") or None,
                        notes=values.get("notes") or None,
                        tags=[t.strip() for t in values.get("tags", "").split(",") if t.strip()],
                    )
                except ValidationError as exc:
                    first = exc.errors()[0]
                    row.outcome = "invalid"
                    row.message = f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}"
                else:
                    created = create_contact(
                        db, user_id, body, provider="csv", source_ref=f"{filename}:{index}",
                        email_source="csv", batch_id=batch_id, raw=values, commit=False,
                    )  # fmt: skip
                    row.contact_id = created.id
        counts[row.outcome] += 1
        rows.append(row)
    if not dry_run:
        db.commit()
    return ImportResult(
        dry_run=dry_run, batch_id=batch_id, columns=mapping, total=len(rows),
        created=counts["new"] if not dry_run else 0, duplicates=counts["duplicate"],
        invalid=counts["invalid"], suppressed=counts["suppressed"], rows=rows,
    )  # fmt: skip
