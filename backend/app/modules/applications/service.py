from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import Application, ApplicationStatusChange, JobListing, Opportunity, Resume
from app.modules.applications.schemas import (
    ApplicationDetail,
    ApplicationIn,
    ApplicationOut,
    ApplicationUpdate,
    StatusChangeOut,
)
from app.modules.opportunities.service import ensure_opportunity

# Statuses that mean the application was sent; reaching one sets applied_at if it is empty.
SUBMITTED = {"applied", "recruiter_contacted", "assessment", "interview_scheduled",
             "offer_received"}  # fmt: skip


def _record(db: Session, app: Application, old: str | None, new: str, note: str | None) -> None:
    now = datetime.now(UTC)
    db.add(ApplicationStatusChange(user_id=app.user_id, application_id=app.id, from_status=old,
                                   to_status=new, note=note))  # fmt: skip
    app.status_changed_at = now
    if new in SUBMITTED and app.applied_at is None:
        app.applied_at = now


def create(db: Session, user_id: UUID, body: ApplicationIn) -> Application:
    if body.listing_id is not None:
        opportunity = ensure_opportunity(db, user_id, body.listing_id)
    else:
        assert body.opportunity_id is not None
        opportunity = get_owned_or_404(db, Opportunity, body.opportunity_id, user_id)
    if body.resume_id is not None:
        get_owned_or_404(db, Resume, body.resume_id, user_id)
    resume_id = body.resume_id or opportunity.recommended_resume_id
    app = Application(user_id=user_id, opportunity_id=opportunity.id, status=body.status,
                      resume_id=resume_id, notes=body.notes)  # fmt: skip
    db.add(app)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "You already track an application for this opportunity.", code="duplicate"
        ) from exc
    _record(db, app, None, body.status, "created")
    if opportunity.status in ("new", "saved", "dismissed"):
        opportunity.status = "interested"
    db.commit()
    db.refresh(app)
    return app


def update(db: Session, user_id: UUID, application_id: UUID, body: ApplicationUpdate) -> None:
    app = get_owned_or_404(db, Application, application_id, user_id)
    if body.status is not None and body.status != app.status:
        old = app.status
        app.status = body.status
        _record(db, app, old, body.status, body.status_note)
    if body.outreach_status is not None:
        app.outreach_status = body.outreach_status
    if body.clear_resume:
        app.resume_id = None
    elif body.resume_id is not None:
        get_owned_or_404(db, Resume, body.resume_id, user_id)
        app.resume_id = body.resume_id
    for name in ("notes", "applied_at", "next_step", "next_step_at"):
        value = getattr(body, name)
        if value is not None:
            setattr(app, name, value)
    db.commit()


def remove(db: Session, user_id: UUID, application_id: UUID) -> None:
    db.delete(get_owned_or_404(db, Application, application_id, user_id))
    db.commit()


def _rows(db: Session, user_id: UUID, statuses: list[str], application_id: UUID | None = None):  # type: ignore[no-untyped-def]
    query = (
        select(Application, Opportunity, JobListing, Resume.name)
        .join(Opportunity, Opportunity.id == Application.opportunity_id)
        .outerjoin(JobListing, JobListing.id == Opportunity.listing_id)
        .outerjoin(Resume, Resume.id == Application.resume_id)
        .where(Application.user_id == user_id)
    )
    if statuses:
        query = query.where(Application.status.in_(statuses))
    if application_id is not None:
        query = query.where(Application.id == application_id)
    return db.execute(query.order_by(Application.updated_at.desc()).limit(1000)).all()


def _out(
    app: Application, o: Opportunity, listing: JobListing | None, resume: str | None
) -> ApplicationOut:
    return ApplicationOut(
        id=app.id,
        opportunity_id=o.id,
        listing_id=o.listing_id,
        title=listing.title if listing else (o.title or "Untitled"),
        company_name=listing.company_name if listing else (o.company_name or "Unknown company"),
        location=listing.location if listing else o.location,
        url=listing.apply_url if listing else o.url,
        source=listing.source if listing else None,
        status=app.status,
        outreach_status=app.outreach_status,
        resume_id=app.resume_id,
        resume_name=resume,
        notes=app.notes,
        applied_at=app.applied_at,
        next_step=app.next_step,
        next_step_at=app.next_step_at,
        status_changed_at=app.status_changed_at,
        match_score=o.match_score,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


def list_all(db: Session, user_id: UUID, statuses: list[str]) -> list[ApplicationOut]:
    return [_out(*row) for row in _rows(db, user_id, statuses)]


def one(db: Session, user_id: UUID, application_id: UUID) -> ApplicationDetail:
    get_owned_or_404(db, Application, application_id, user_id)
    [row] = _rows(db, user_id, [], application_id)
    history = db.scalars(
        owned_select(ApplicationStatusChange, user_id)
        .where(ApplicationStatusChange.application_id == application_id)
        .order_by(ApplicationStatusChange.created_at)
    ).all()
    return ApplicationDetail(
        **_out(*row).model_dump(),
        history=[StatusChangeOut.model_validate(h) for h in history],
    )
