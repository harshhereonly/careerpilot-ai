from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

Kind = Literal["internship", "job"]
Sort = Literal["match", "newest", "deadline", "company"]
UserState = Literal["new", "saved", "interested", "dismissed"]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class MatchSummary(BaseModel):
    opportunity_id: UUID
    status: str
    score: float | None
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommended_resume_id: UUID | None = None
    has_application: bool = False


class ListingCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    company_name: str
    company_logo_url: str | None
    location: str | None
    work_mode: str | None
    employment_type: str
    experience_level: str | None
    skills: list[str]
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    salary_period: str | None
    duration_months: int | None
    apply_url: str
    source: str
    source_url: str | None
    attribution: str | None
    posted_at: datetime | None
    deadline: datetime | None
    status: str
    match: MatchSummary | None = None


class ListingDetail(ListingCard):
    description: str | None
    tags: list[str]
    classification: dict[str, Any]
    sources: list[dict[str, Any]]
    analysis: dict[str, Any] | None = None


class ListingPage(BaseModel):
    items: list[ListingCard]
    total: int
    page: int
    page_size: int


class StateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: UserState


class ManualOpportunityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Text200
    company_name: Text200
    url: HttpUrl | None = None
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    employment_type: Literal["internship", "full_time", "part_time", "contract", "other"] = "other"
    deadline: datetime | None = None
    description: Annotated[str, StringConstraints(max_length=20000)] | None = None
    notes: Annotated[str, StringConstraints(max_length=5000)] | None = None
    status: Literal["saved", "interested"] = "saved"


class OpportunityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["new", "saved", "interested", "dismissed"] | None = None
    notes: Annotated[str, StringConstraints(max_length=5000)] | None = None


class OpportunityOut(BaseModel):
    """A user's own opportunity: a saved listing or one added by hand."""

    id: UUID
    status: str
    notes: str | None
    match_score: float | None
    listing_id: UUID | None
    title: str
    company_name: str
    location: str | None
    employment_type: str | None
    url: str | None
    deadline: datetime | None
    source: str | None
    attribution: str | None
    application_id: UUID | None
    application_status: str | None
    created_at: datetime
    updated_at: datetime
