from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.ownership import owned_select
from app.core.rate_limit import limit
from app.models import EmailVerification
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.email_discovery import service
from app.modules.email_discovery.providers import EmailFinder, get_finder
from app.modules.email_discovery.schemas import (
    DiscoveryStatus,
    DomainSearchIn,
    DomainSearchOut,
    FindIn,
    FindOut,
    SaveIn,
    SaveOut,
    VerificationOut,
    VerifyIn,
)

router = APIRouter(prefix="/email-discovery", tags=["email discovery"])
Finder = Annotated[EmailFinder, Depends(get_finder)]
Metered = [limit("email_lookup", 20)]


@router.get("/status", response_model=DiscoveryStatus)
def discovery_status(user: CurrentUser, db: DbSession) -> DiscoveryStatus:
    return service.status(db, user.id)


@router.post("/domain-search", response_model=DomainSearchOut, dependencies=Metered)
def domain_search(
    body: DomainSearchIn, user: CurrentUser, db: DbSession, finder: Finder
) -> DomainSearchOut:
    return service.domain_search(db, user.id, finder, body)


@router.post("/find", response_model=FindOut, dependencies=Metered)
def find_email(body: FindIn, user: CurrentUser, db: DbSession, finder: Finder) -> FindOut:
    return service.find(db, user.id, finder, body)


@router.post("/verify", response_model=VerificationOut, dependencies=Metered)
def verify_email(
    body: VerifyIn, user: CurrentUser, db: DbSession, finder: Finder
) -> EmailVerification:
    return service.verify(db, user.id, finder, body.contact_id)


@router.post("/save", response_model=SaveOut)
def save_candidates(body: SaveIn, user: CurrentUser, db: DbSession) -> SaveOut:
    return service.save_candidates(db, user.id, body)


@router.get("/verifications/{contact_id}", response_model=list[VerificationOut])
def verifications(contact_id: UUID, user: CurrentUser, db: DbSession) -> list[EmailVerification]:
    query = owned_select(EmailVerification, user.id).where(
        EmailVerification.contact_id == contact_id
    )
    return list(db.scalars(query.order_by(EmailVerification.verified_at.desc())))
