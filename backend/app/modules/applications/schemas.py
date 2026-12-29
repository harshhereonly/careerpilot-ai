from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Status = Literal[
    "interested", "researching", "ready_to_apply", "applied", "recruiter_contacted", "assessment",
    "interview_scheduled", "offer_received", "rejected", "withdrawn",
]  # fmt: skip
Outreach = Literal["not_started", "drafting", "sent", "replied", "no_reply", "do_not_contact"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class ApplicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opportunity_id: UUID | None = None
    listing_id: UUID | None = None
    status: Status = "interested"
    resume_id: UUID | None = None
    notes: Note | None = None

    @model_validator(mode="after")
    def _one_target(self) -> "ApplicationIn":
        if (self.opportunity_id is None) == (self.listing_id is None):
            raise ValueError("Give exactly one of opportunity_id or listing_id.")
        return self


class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status | None = None
    status_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = (
        None
    )
    outreach_status: Outreach | None = None
    resume_id: UUID | None = None
    clear_resume: bool = False
    notes: Note | None = None
    applied_at: datetime | None = None
    next_step: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = (
        None
    )
    next_step_at: datetime | None = None


class StatusChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: str | None
    to_status: str
    note: str | None
    created_at: datetime


class ApplicationOut(BaseModel):
    id: UUID
    opportunity_id: UUID
    listing_id: UUID | None
    title: str
    company_name: str
    location: str | None
    url: str | None
    source: str | None
    status: str
    outreach_status: str
    resume_id: UUID | None
    resume_name: str | None
    notes: str | None
    applied_at: datetime | None
    next_step: str | None
    next_step_at: datetime | None
    status_changed_at: datetime | None
    match_score: float | None
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(ApplicationOut):
    history: list[StatusChangeOut]
