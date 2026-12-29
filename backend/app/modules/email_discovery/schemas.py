from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.modules.contacts.schemas import Domain

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class DomainSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain: Domain | None = None
    company_id: UUID | None = None
    limit: int = Field(default=10, ge=1, le=25)


class CandidateOut(BaseModel):
    email: str
    first_name: str | None
    last_name: str | None
    position: str | None
    confidence: int | None
    status: str
    source_count: int
    existing_contact_id: UUID | None
    suppressed: bool


class DomainSearchOut(BaseModel):
    domain: str
    organization: str | None
    company_id: UUID | None
    candidates: list[CandidateOut]


class FindIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact_id: UUID | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    domain: Domain | None = None


class FindOut(BaseModel):
    found: bool
    candidate: CandidateOut | None
    contact_id: UUID | None
    saved_to_contact: bool


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact_id: UUID


class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contact_id: UUID
    email: str
    provider: str
    status: str
    score: float | None
    verified_at: datetime


class SaveCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    first_name: Name | None = None
    last_name: Name | None = None
    position: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    status: str = "unverified"
    confidence: int | None = None


class SaveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: UUID | None = None
    domain: Domain | None = None
    candidates: list[SaveCandidate] = Field(min_length=1, max_length=25)


class SaveOut(BaseModel):
    created: list[UUID]
    skipped: list[str]


class DiscoveryStatus(BaseModel):
    configured: bool
    provider: str | None
    daily_limit: int
    used_today: int
    usage: dict[str, dict[str, int]]
