from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
WorkMode = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal["internship", "full_time", "part_time", "contract"]
ExperienceLevel = Literal["fresher", "entry", "mid", "senior"]


def dedupe(values: list[str]) -> list[str]:
    """Keep the first spelling of each value, ignoring case; drop empties."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = value.strip().casefold()
        if key and key not in seen:
            seen.add(key)
            result.append(value.strip())
    return result


TagList = Annotated[list[Tag], Field(max_length=50), AfterValidator(dedupe)]


class EducationEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: ShortText
    degree: ShortText | None = None
    field: ShortText | None = None
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)
    grade: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = None


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: ShortText | None = None
    headline: ShortText | None = None
    summary: LongText | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    location: ShortText | None = None
    school: ShortText | None = None
    degree: ShortText | None = None
    specialization: ShortText | None = None
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    education: list[EducationEntry] = Field(default_factory=list, max_length=10)
    skills: TagList = []
    programming_languages: TagList = []
    frameworks: TagList = []
    tools: TagList = []
    links: dict[Tag, Annotated[str, StringConstraints(max_length=500)]] = Field(
        default_factory=dict, max_length=10
    )


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    onboarding_completed_at: datetime | None = None
    updated_at: datetime | None = None


class PreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_roles: TagList = []
    internship_roles: TagList = []
    industries: TagList = []
    companies: TagList = []
    locations: TagList = []
    work_modes: list[WorkMode] = Field(default_factory=list)
    employment_types: list[EmploymentType] = Field(default_factory=list)
    experience_level: ExperienceLevel | None = None
    internship_duration_min_months: int | None = Field(default=None, ge=0, le=36)
    internship_duration_max_months: int | None = Field(default=None, ge=0, le=36)
    expected_stipend_min: int | None = Field(default=None, ge=0, le=100_000_000)
    expected_salary_min: int | None = Field(default=None, ge=0, le=1_000_000_000)
    currency: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")
        ]
        | None
    ) = None


class PreferencesOut(PreferencesIn):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    updated_at: datetime | None = None


class ProfileBundle(BaseModel):
    profile: ProfileOut
    preferences: PreferencesOut
    onboarding_complete: bool
    missing: list[str] = Field(description="Fields still worth filling in, for the onboarding UI")


FactCategory = Literal[
    "education", "experience", "project", "skill", "award", "certification", "activity", "other"
]
FactText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class FactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: FactCategory = "other"
    fact: FactText
    verified: bool = True


class FactUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: FactCategory | None = None
    fact: FactText | None = None
    verified: bool | None = None
