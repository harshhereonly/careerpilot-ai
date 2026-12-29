from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status

from app.core.errors import InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.core.rate_limit import limit
from app.models import Company, Contact, SuppressionEntry
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.contacts import service
from app.modules.contacts.schemas import (
    CompanyIn,
    CompanyOut,
    CompanyUpdate,
    ContactCreated,
    ContactIn,
    ContactOut,
    ContactUpdate,
    DoNotContactIn,
    ImportResult,
    SuppressionIn,
    SuppressionOut,
)

router = APIRouter(tags=["contacts"])


@router.get("/companies", response_model=list[CompanyOut])
def list_companies(
    user: CurrentUser, db: DbSession, q: Annotated[str | None, Query(max_length=100)] = None
) -> list[CompanyOut]:
    return service.list_companies(db, user.id, q)


@router.post("/companies", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def create_company(body: CompanyIn, user: CurrentUser, db: DbSession) -> CompanyOut:
    return service.company_out(db, service.create_company(db, user.id, body))


@router.get("/companies/{company_id}", response_model=CompanyOut)
def read_company(company_id: UUID, user: CurrentUser, db: DbSession) -> CompanyOut:
    return service.company_out(db, get_owned_or_404(db, Company, company_id, user.id))


@router.patch("/companies/{company_id}", response_model=CompanyOut)
def update_company(
    company_id: UUID, body: CompanyUpdate, user: CurrentUser, db: DbSession
) -> CompanyOut:
    return service.company_out(db, service.update_company(db, user.id, company_id, body))


@router.delete("/companies/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.delete_company(db, user.id, company_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/contacts", response_model=list[ContactOut])
def list_contacts(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status_: Annotated[str | None, Query(alias="status")] = None,
    company_id: UUID | None = None,
    email_status: str | None = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
) -> list[ContactOut]:
    return service.list_contacts(db, user.id, q=q, status=status_, company_id=company_id,
                                 email_status=email_status, tag=tag)  # fmt: skip


@router.post("/contacts", response_model=ContactCreated, status_code=status.HTTP_201_CREATED)
def create_contact(body: ContactIn, user: CurrentUser, db: DbSession) -> ContactCreated:
    return service.create_contact(db, user.id, body)


@router.post(
    "/contacts/capture",
    response_model=ContactCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit("capture", 30)],
)
def capture_contact(body: ContactIn, user: CurrentUser, db: DbSession) -> ContactCreated:
    """Save one contact the user typed or confirmed in the browser extension (manual capture)."""
    return service.create_contact(db, user.id, body, provider="extension", email_source="extension")


@router.post("/contacts/import", response_model=ImportResult, dependencies=[limit("import", 10)])
async def import_contacts(
    user: CurrentUser,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    confirm_permission: Annotated[bool, Form()] = False,
    dry_run: Annotated[bool, Form()] = True,
) -> ImportResult:
    if not confirm_permission:
        raise InvalidRequestError(
            "Confirm that you collected these contacts yourself and may contact them. "
            "Purchased or scraped lists are not allowed.",
            code="permission_not_confirmed",
        )
    content = await file.read(service.MAX_CSV_BYTES + 1)
    return service.import_csv(db, user.id, content, file.filename or "contacts.csv",
                              dry_run=dry_run)  # fmt: skip


@router.get("/contacts/{contact_id}", response_model=ContactCreated)
def read_contact(contact_id: UUID, user: CurrentUser, db: DbSession) -> ContactCreated:
    contact = get_owned_or_404(db, Contact, contact_id, user.id)
    out = ContactCreated(**service.contact_out(db, contact).model_dump())
    out.possible_duplicates = service.duplicate_hints(
        db, user.id, contact.full_name, contact.company_id, contact.id
    )
    return out


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
def update_contact(
    contact_id: UUID, body: ContactUpdate, user: CurrentUser, db: DbSession
) -> ContactOut:
    return service.contact_out(db, service.update_contact(db, user.id, contact_id, body))


@router.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(contact_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.delete_contact(db, user.id, contact_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/contacts/{contact_id}/do-not-contact", response_model=ContactOut)
def do_not_contact(
    contact_id: UUID, body: DoNotContactIn, user: CurrentUser, db: DbSession
) -> ContactOut:
    contact = service.mark_do_not_contact(db, user.id, contact_id, body.reason, body.note)
    return service.contact_out(db, contact)


@router.delete("/contacts/{contact_id}/do-not-contact", response_model=ContactOut)
def allow_contact(contact_id: UUID, user: CurrentUser, db: DbSession) -> ContactOut:
    return service.contact_out(db, service.clear_do_not_contact(db, user.id, contact_id))


@router.get("/suppression", response_model=list[SuppressionOut])
def list_suppression(user: CurrentUser, db: DbSession) -> list[SuppressionEntry]:
    query = owned_select(SuppressionEntry, user.id).order_by(SuppressionEntry.created_at.desc())
    return list(db.scalars(query))


@router.post("/suppression", response_model=SuppressionOut, status_code=status.HTTP_201_CREATED)
def add_suppression(body: SuppressionIn, user: CurrentUser, db: DbSession) -> SuppressionEntry:
    return service.add_suppression(db, user.id, body)


@router.delete("/suppression/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_suppression(entry_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.remove_suppression(db, user.id, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
