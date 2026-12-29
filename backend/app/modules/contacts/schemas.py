from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(max_length=5000)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Domain = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=253,
        pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$",
    ),
]  # fmt: skip
ContactStatus = Literal["new", "queued", "contacted", "replied", "bounced", "archived"]


class CompanyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    domain: Domain | None = None
    website: HttpUrl | None = None
    industry: Short | None = None
    size: Short | None = None
    location: Short | None = None
    description: LongText | None = None
    notes: LongText | None = None


class CompanyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    domain: Domain | None = None
    website: HttpUrl | None = None
    industry: Short | None = None
    size: Short | None = None
    location: Short | None = None
    description: LongText | None = None
    notes: LongText | None = None


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    domain: str | None
    website: str | None
    industry: str | None
    size: str | None
    location: str | None
    description: str | None
    notes: str | None
    last_researched_at: datetime | None
    contact_count: int = 0
    created_at: datetime
    updated_at: datetime


class ContactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Name
    title: Short | None = None
    email: EmailStr | None = None
    company_id: UUID | None = None
    company_name: Short | None = None  # find or create the company by name
    company_domain: Domain | None = None
    profile_url: HttpUrl | None = None  # a reference you typed; never fetched
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    notes: LongText | None = None
    tags: list[Tag] = Field(default_factory=list, max_length=20)


class ContactUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Name | None = None
    title: Short | None = None
    email: EmailStr | None = None
    clear_email: bool = False
    company_id: UUID | None = None
    company_name: Short | None = None
    clear_company: bool = False
    profile_url: HttpUrl | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    notes: LongText | None = None
    tags: list[Tag] | None = Field(default=None, max_length=20)
    status: ContactStatus | None = None


class DuplicateHint(BaseModel):
    id: UUID
    full_name: str
    email: str | None
    company_name: str | None
    reason: str


class ContactOut(BaseModel):
    id: UUID
    full_name: str
    first_name: str | None
    last_name: str | None
    title: str | None
    email: str | None
    email_status: str
    email_source: str | None
    company_id: UUID | None
    company_name: str | None
    company_domain: str | None
    profile_url: str | None
    phone: str | None
    notes: str | None
    tags: list[str]
    status: str
    do_not_contact: bool
    do_not_contact_reason: str | None
    last_contacted_at: datetime | None
    sources: list[str]
    created_at: datetime
    updated_at: datetime


class ContactCreated(ContactOut):
    possible_duplicates: list[DuplicateHint] = Field(default_factory=list)


class DoNotContactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["opt_out", "manual", "complaint", "bounce"] = "manual"
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class ImportRow(BaseModel):
    row: int
    outcome: Literal["new", "duplicate", "invalid", "suppressed"]
    full_name: str | None
    email: str | None
    company_name: str | None
    message: str | None = None
    contact_id: UUID | None = None


class ImportResult(BaseModel):
    dry_run: bool
    batch_id: UUID | None
    columns: dict[str, str]
    total: int
    created: int
    duplicates: int
    invalid: int
    suppressed: int
    rows: list[ImportRow]


class SuppressionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    domain: Domain | None = None
    reason: Literal["opt_out", "manual", "complaint", "bounce"] = "manual"
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class SuppressionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str | None
    domain: str | None
    reason: str
    note: str | None
    created_at: datetime
