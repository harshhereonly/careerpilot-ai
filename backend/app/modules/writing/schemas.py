from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Purpose = Literal[
    "internship_inquiry",
    "job_application",
    "referral_request",
    "networking",
    "informational_interview",
]
Tone = Literal["friendly", "professional", "concise"]
Extra = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class GenerateEmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact_id: UUID
    opportunity_id: UUID | None = None
    resume_id: UUID | None = None
    purpose: Purpose = "internship_inquiry"
    tone: Tone = "professional"
    extra_context: Extra | None = None  # things the user wants mentioned, in their own words


class DraftUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    body: Annotated[str, StringConstraints(min_length=1, max_length=10000)] | None = None


class VariantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_index: int | None = Field(default=None, ge=0, le=2)
    body: Literal["main", "short", "formal"] | None = None


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)  # the version the reviewer read; a newer edit makes this fail
    confirm: Literal[True]  # the reviewer ticked "I have read this email and want it sent"
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action: str
    version: int
    content_sha256: str
    note: str | None
    created_at: datetime


class DraftOut(BaseModel):
    id: UUID
    kind: str
    status: str
    subject: str
    body: str
    version: int
    approved_at: datetime | None
    approved_version: int | None
    rejected_reason: str | None
    contact_id: UUID
    contact_name: str
    contact_email: str | None
    contact_email_status: str
    contact_do_not_contact: bool
    company_name: str | None
    opportunity_id: UUID | None
    opportunity_title: str | None
    resume_id: UUID | None
    template_key: str | None
    ai_model: str | None
    subject_options: list[str]
    short_version: str | None
    formal_version: str | None
    explanation: str | None
    facts_used: list[dict[str, str]]
    quality: dict[str, Any]
    send_blockers: list[str]
    created_at: datetime
    updated_at: datetime


class DraftDetail(DraftOut):
    reviews: list[ReviewOut]


class GenerateLetterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opportunity_id: UUID | None = None
    company_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
    ) = None
    role_title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = (
        None
    )
    job_description: Annotated[str, StringConstraints(max_length=8000)] | None = None
    resume_id: UUID | None = None
    tone: Tone = "professional"
    extra_context: Extra | None = None


class LetterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    company_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
    ) = None
    role_title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = (
        None
    )
    opportunity_id: UUID | None = None
    resume_id: UUID | None = None
    body: Annotated[str, StringConstraints(min_length=1, max_length=20000)]


class LetterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    body: Annotated[str, StringConstraints(min_length=1, max_length=20000)] | None = None
    status: Literal["draft", "final"] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class LetterVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    body: str
    note: str | None
    has_pdf: bool = False
    created_at: datetime


class LetterOut(BaseModel):
    id: UUID
    title: str
    company_name: str | None
    role_title: str | None
    opportunity_id: UUID | None
    resume_id: UUID | None
    body: str
    status: str
    version: int
    ai_model: str | None
    explanation: str | None
    facts_used: list[dict[str, str]]
    quality: dict[str, Any]
    has_pdf: bool
    created_at: datetime
    updated_at: datetime


class LetterDetail(LetterOut):
    versions: list[LetterVersionOut]
