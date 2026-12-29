from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.modules.profile.schemas import dedupe

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    original_filename: str
    mime_type: str
    size_bytes: int
    created_at: datetime


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    tags: list[str]
    is_default: bool
    version: int
    original_filename: str | None
    mime_type: str | None
    size_bytes: int | None
    parse_status: str
    parse_error: str | None
    skills: list[str] = Field(default_factory=list)
    completeness: int | None = None
    created_at: datetime
    updated_at: datetime


class ResumeDetail(ResumeOut):
    parsed_text: str | None
    parsed_data: dict[str, Any]
    analysis: dict[str, Any]
    analyzed_at: datetime | None
    versions: list[VersionOut]


class ResumeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    tags: Annotated[list[Tag], Field(max_length=10), AfterValidator(dedupe)] | None = None


class DownloadOut(BaseModel):
    url: str
    expires_in: int
    filename: str


class FactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: str
    fact: str
    source: str | None
    verified: bool
    resume_id: UUID | None
    created_at: datetime


class SuggestResult(BaseModel):
    created: int
    facts: list[FactOut]
