from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.opportunities import service
from app.modules.opportunities.schemas import (
    Kind,
    ListingDetail,
    ListingPage,
    ManualOpportunityIn,
    OpportunityOut,
    OpportunityUpdate,
    Sort,
    StateIn,
)

router = APIRouter(tags=["opportunities"])
Many = Annotated[list[str], Query()]


@router.get("/listings", response_model=ListingPage)
def browse_listings(
    user: CurrentUser,
    db: DbSession,
    kind: Kind = "internship",
    q: Annotated[str | None, Query(max_length=100)] = None,
    work_mode: Many = [],  # noqa: B006 - FastAPI copies query defaults
    location: Annotated[str | None, Query(max_length=100)] = None,
    experience: Many = [],  # noqa: B006
    employment_type: Many = [],  # noqa: B006
    skill: Many = [],  # noqa: B006
    source: Many = [],  # noqa: B006
    posted_within_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    state: Many = [],  # noqa: B006
    include_dismissed: bool = False,
    sort: Sort = "match",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ListingPage:
    return service.browse(
        db, user.id, kind=kind, q=q, work_modes=work_mode, location=location,
        experience=experience, employment_types=employment_type, skills=skill, sources=source,
        posted_within_days=posted_within_days, min_score=min_score, states=state,
        include_dismissed=include_dismissed, sort=sort, page=page, page_size=page_size,
    )  # fmt: skip


@router.get("/listings/{listing_id}", response_model=ListingDetail)
def listing_detail(listing_id: UUID, user: CurrentUser, db: DbSession) -> ListingDetail:
    return service.detail(db, user.id, listing_id)


@router.put("/listings/{listing_id}/state", response_model=ListingDetail)
def set_listing_state(
    listing_id: UUID, body: StateIn, user: CurrentUser, db: DbSession
) -> ListingDetail:
    service.set_state(db, user.id, listing_id, body.status)
    return service.detail(db, user.id, listing_id)


@router.get("/opportunities", response_model=list[OpportunityOut])
def my_opportunities(
    user: CurrentUser,
    db: DbSession,
    status_: Annotated[list[str], Query(alias="status")] = [],  # noqa: B006
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[OpportunityOut]:
    return service.list_mine(db, user.id, status_, q)


@router.post("/opportunities", response_model=OpportunityOut, status_code=status.HTTP_201_CREATED)
def add_opportunity(body: ManualOpportunityIn, user: CurrentUser, db: DbSession) -> OpportunityOut:
    row = service.add_manual(db, user.id, body)
    return service.one_mine(db, user.id, row.id)


@router.patch("/opportunities/{opportunity_id}", response_model=OpportunityOut)
def update_opportunity(
    opportunity_id: UUID, body: OpportunityUpdate, user: CurrentUser, db: DbSession
) -> OpportunityOut:
    service.update_mine(db, user.id, opportunity_id, body)
    return service.one_mine(db, user.id, opportunity_id)


@router.delete("/opportunities/{opportunity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_opportunity(opportunity_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.delete_mine(db, user.id, opportunity_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
