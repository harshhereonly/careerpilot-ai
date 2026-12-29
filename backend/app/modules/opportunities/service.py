"""Browsing shared listings with the caller's own match state, and the caller's opportunities."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, case, func, nulls_last, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.ownership import get_owned_or_404
from app.models import Application, JobListing, ListingSource, Opportunity
from app.modules.matching.engine import match
from app.modules.matching.service import build_candidate, to_listing
from app.modules.opportunities.schemas import (
    ListingCard,
    ListingDetail,
    ListingPage,
    ManualOpportunityIn,
    MatchSummary,
    OpportunityOut,
    OpportunityUpdate,
)

JOB_TYPES = ("full_time", "part_time", "contract", "other")


def _summary(opportunity: Opportunity | None, has_application: bool) -> MatchSummary | None:
    if opportunity is None:
        return None
    analysis = opportunity.match_analysis or {}
    resume = opportunity.recommended_resume_id
    return MatchSummary(
        opportunity_id=opportunity.id,
        status=opportunity.status,
        score=opportunity.match_score,
        strengths=list(analysis.get("strengths") or [])[:3],
        gaps=list(analysis.get("gaps") or [])[:3],
        recommended_resume_id=resume,
        has_application=has_application,
    )


def browse(
    db: Session,
    user_id: UUID,
    *,
    kind: str,
    q: str | None,
    work_modes: list[str],
    location: str | None,
    experience: list[str],
    employment_types: list[str],
    skills: list[str],
    sources: list[str],
    posted_within_days: int | None,
    min_score: int | None,
    states: list[str],
    include_dismissed: bool,
    sort: str,
    page: int,
    page_size: int,
) -> ListingPage:
    mine = and_(Opportunity.listing_id == JobListing.id, Opportunity.user_id == user_id)
    query: Select[JobListing, Opportunity] = (
        select(JobListing, Opportunity)
        .outerjoin(Opportunity, mine)
        .where(JobListing.status == "active")
    )
    if kind == "internship":
        query = query.where(JobListing.employment_type == "internship")
    else:
        types = [t for t in employment_types if t in JOB_TYPES] or list(JOB_TYPES)
        query = query.where(JobListing.employment_type.in_(types))
    if q:
        like = f"%{q.strip()[:100]}%"
        query = query.where(
            or_(JobListing.title.ilike(like), JobListing.company_name.ilike(like),
                JobListing.description.ilike(like))
        )  # fmt: skip
    if work_modes:
        query = query.where(JobListing.work_mode.in_(work_modes))
    if location:
        query = query.where(JobListing.location.ilike(f"%{location.strip()[:100]}%"))
    if experience:
        query = query.where(JobListing.experience_level.in_(experience))
    if skills:
        query = query.where(JobListing.skills.overlap(skills))
    if sources:
        query = query.where(JobListing.source.in_(sources))
    if posted_within_days:
        query = query.where(
            JobListing.posted_at >= datetime.now(UTC) - timedelta(days=posted_within_days)
        )
    if min_score is not None:
        query = query.where(Opportunity.match_score >= min_score)
    if states:
        query = query.where(Opportunity.status.in_(states))
    elif not include_dismissed:
        query = query.where(or_(Opportunity.id.is_(None), Opportunity.status != "dismissed"))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    orders: dict[str, list[Any]] = {
        "match": [
            nulls_last(Opportunity.match_score.desc()),
            nulls_last(JobListing.posted_at.desc()),
        ],
        "newest": [nulls_last(JobListing.posted_at.desc())],
        "deadline": [
            nulls_last(JobListing.deadline.asc()),
            nulls_last(JobListing.posted_at.desc()),
        ],
        "company": [JobListing.company_name.asc()],
    }
    order = orders[sort]
    rows = db.execute(
        query.order_by(*order, JobListing.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    applied = _applied(db, user_id, [o.id for _, o in rows if o is not None])
    items = []
    for listing, opportunity in rows:
        card = ListingCard.model_validate(listing)
        card.match = _summary(opportunity, opportunity is not None and opportunity.id in applied)
        items.append(card)
    return ListingPage(items=items, total=total, page=page, page_size=page_size)


def _applied(db: Session, user_id: UUID, opportunity_ids: list[UUID]) -> set[UUID]:
    if not opportunity_ids:
        return set()
    return set(
        db.scalars(
            select(Application.opportunity_id).where(
                Application.user_id == user_id, Application.opportunity_id.in_(opportunity_ids)
            )
        )
    )


def _own_for_listing(db: Session, user_id: UUID, listing_id: UUID) -> Opportunity | None:
    return db.scalars(
        select(Opportunity).where(
            Opportunity.user_id == user_id, Opportunity.listing_id == listing_id
        )
    ).one_or_none()


def detail(db: Session, user_id: UUID, listing_id: UUID) -> ListingDetail:
    listing = db.get(JobListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.")
    opportunity = _own_for_listing(db, user_id, listing.id)
    if opportunity is not None:
        analysis = opportunity.match_analysis
    else:
        # Not matched yet (or below the threshold): explain it now, without storing anything.
        analysis = match(build_candidate(db, user_id), to_listing(listing),
                         get_settings().match_weights)  # fmt: skip
    sources = [
        {"source": s.source, "url": s.url, "last_seen_at": s.last_seen_at.isoformat()}
        for s in db.scalars(select(ListingSource).where(ListingSource.listing_id == listing.id))
    ]
    out = ListingDetail.model_validate({**_attrs(listing), "sources": sources})
    out.match = _summary(opportunity, bool(opportunity and _applied(db, user_id, [opportunity.id])))
    out.analysis = analysis
    return out


def _attrs(listing: JobListing) -> dict[str, Any]:
    return {c.key: getattr(listing, c.key) for c in JobListing.__table__.columns}


def set_state(db: Session, user_id: UUID, listing_id: UUID, status: str) -> Opportunity:
    listing = db.get(JobListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.")
    opportunity = _own_for_listing(db, user_id, listing.id)
    if opportunity is None:
        result = match(build_candidate(db, user_id), to_listing(listing),
                       get_settings().match_weights)  # fmt: skip
        opportunity = Opportunity(
            user_id=user_id,
            listing_id=listing.id,
            match_score=result["score"],
            match_analysis=result,
            matched_at=datetime.now(UTC),
        )
        db.add(opportunity)
    opportunity.status = status
    db.commit()
    db.refresh(opportunity)
    return opportunity


def ensure_opportunity(db: Session, user_id: UUID, listing_id: UUID) -> Opportunity:
    opportunity = _own_for_listing(db, user_id, listing_id)
    if opportunity is None or opportunity.status in ("new", "dismissed"):
        return set_state(db, user_id, listing_id, "saved")
    return opportunity


# ---- the user's own list (Saved page) ----


def _out(o: Opportunity, listing: JobListing | None, app: Application | None) -> OpportunityOut:
    return OpportunityOut(
        id=o.id,
        status=o.status,
        notes=o.notes,
        match_score=o.match_score,
        listing_id=o.listing_id,
        title=listing.title if listing else (o.title or "Untitled"),
        company_name=listing.company_name if listing else (o.company_name or "Unknown company"),
        location=listing.location if listing else o.location,
        employment_type=listing.employment_type if listing else o.employment_type,
        url=listing.apply_url if listing else o.url,
        deadline=listing.deadline if listing else o.deadline,
        source=listing.source if listing else "added by you",
        attribution=listing.attribution if listing else None,
        application_id=app.id if app else None,
        application_status=app.status if app else None,
        created_at=o.created_at,
        updated_at=o.updated_at,
    )


def list_mine(
    db: Session, user_id: UUID, statuses: list[str], q: str | None
) -> list[OpportunityOut]:
    query = (
        select(Opportunity, JobListing, Application)
        .outerjoin(JobListing, JobListing.id == Opportunity.listing_id)
        .outerjoin(
            Application,
            and_(Application.opportunity_id == Opportunity.id, Application.user_id == user_id),
        )
        .where(Opportunity.user_id == user_id)
        .where(Opportunity.status.in_(statuses or ["saved", "interested"]))
    )
    if q:
        like = f"%{q.strip()[:100]}%"
        query = query.where(
            or_(Opportunity.title.ilike(like), Opportunity.company_name.ilike(like),
                JobListing.title.ilike(like), JobListing.company_name.ilike(like))
        )  # fmt: skip
    rank = case((Opportunity.status == "interested", 0), else_=1)
    rows = db.execute(query.order_by(rank, Opportunity.updated_at.desc()).limit(500)).all()
    return [_out(o, listing, app) for o, listing, app in rows]


def one_mine(db: Session, user_id: UUID, opportunity_id: UUID) -> OpportunityOut:
    o = get_owned_or_404(db, Opportunity, opportunity_id, user_id)
    listing = db.get(JobListing, o.listing_id) if o.listing_id else None
    app = db.scalars(
        select(Application).where(Application.user_id == user_id,
                                  Application.opportunity_id == o.id)
    ).one_or_none()  # fmt: skip
    return _out(o, listing, app)


def add_manual(db: Session, user_id: UUID, body: ManualOpportunityIn) -> Opportunity:
    url = str(body.url) if body.url else None
    if url:
        exists = db.scalar(
            select(Opportunity.id).where(
                Opportunity.user_id == user_id, func.lower(Opportunity.url) == url.lower()
            )
        )
        if exists:
            raise ConflictError(
                "You already saved an opportunity with this link.", code="duplicate"
            )
    row = Opportunity(
        user_id=user_id,
        title=body.title,
        company_name=body.company_name,
        url=url,
        location=body.location,
        employment_type=body.employment_type,
        deadline=body.deadline,
        description=body.description,
        notes=body.notes,
        status=body.status,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_mine(db: Session, user_id: UUID, opportunity_id: UUID, body: OpportunityUpdate) -> None:
    row = get_owned_or_404(db, Opportunity, opportunity_id, user_id)
    if body.status is not None:
        row.status = body.status
    if body.notes is not None:
        row.notes = body.notes
    db.commit()


def delete_mine(db: Session, user_id: UUID, opportunity_id: UUID) -> None:
    row = get_owned_or_404(db, Opportunity, opportunity_id, user_id)
    if db.scalar(select(Application.id).where(Application.opportunity_id == row.id)):
        raise ConflictError(
            "This opportunity has an application. Delete the application first.",
            code="has_application",
        )
    db.delete(row)
    db.commit()
