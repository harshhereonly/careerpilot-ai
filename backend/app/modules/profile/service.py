from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import InvalidRequestError
from app.core.ownership import get_owned_or_404, owned_select
from app.models import CandidateFact, CandidateProfile, Resume, ResumeSkill, UserPreferences
from app.modules.profile.schemas import (
    FactIn,
    FactUpdate,
    PreferencesIn,
    PreferencesOut,
    ProfileBundle,
    ProfileIn,
    ProfileOut,
)


def get_profile_row(db: Session, user_id: UUID) -> CandidateProfile | None:
    return db.scalars(owned_select(CandidateProfile, user_id)).one_or_none()


def get_preferences_row(db: Session, user_id: UUID) -> UserPreferences | None:
    return db.scalars(owned_select(UserPreferences, user_id)).one_or_none()


def _missing(profile: ProfileOut, prefs: PreferencesOut) -> list[str]:
    checks: dict[str, Any] = {
        "full_name": profile.full_name,
        "degree": profile.degree or profile.education,
        "graduation_year": profile.graduation_year,
        "skills": profile.skills or profile.programming_languages,
        "target_roles": prefs.job_roles or prefs.internship_roles,
        "employment_types": prefs.employment_types,
        "work_modes": prefs.work_modes,
        "locations": prefs.locations or ("remote" in prefs.work_modes),
    }
    return [name for name, value in checks.items() if not value]


def bundle(db: Session, user_id: UUID) -> ProfileBundle:
    profile_row = get_profile_row(db, user_id)
    prefs_row = get_preferences_row(db, user_id)
    profile = ProfileOut.model_validate(profile_row) if profile_row else ProfileOut()
    prefs = PreferencesOut.model_validate(prefs_row) if prefs_row else PreferencesOut()
    return ProfileBundle(
        profile=profile,
        preferences=prefs,
        onboarding_complete=profile.onboarding_completed_at is not None,
        missing=_missing(profile, prefs),
    )


def save_profile(db: Session, user_id: UUID, data: ProfileIn) -> None:
    row = get_profile_row(db, user_id) or CandidateProfile(user_id=user_id)
    values = data.model_dump(mode="json")
    for name, value in values.items():
        setattr(row, name, value)
    db.add(row)
    db.commit()


def save_preferences(db: Session, user_id: UUID, data: PreferencesIn) -> None:
    if (
        data.internship_duration_min_months is not None
        and data.internship_duration_max_months is not None
        and data.internship_duration_min_months > data.internship_duration_max_months
    ):
        raise InvalidRequestError(
            "Minimum internship duration is longer than the maximum.", code="invalid_range"
        )
    row = get_preferences_row(db, user_id) or UserPreferences(user_id=user_id)
    for name, value in data.model_dump().items():
        setattr(row, name, value)
    db.add(row)
    db.commit()


def complete_onboarding(db: Session, user_id: UUID) -> None:
    row = get_profile_row(db, user_id) or CandidateProfile(user_id=user_id)
    if row.onboarding_completed_at is None:
        row.onboarding_completed_at = datetime.now(UTC)
    db.add(row)
    db.commit()


def _ensure_profile(db: Session, user_id: UUID) -> CandidateProfile:
    row = get_profile_row(db, user_id)
    if row is None:
        row = CandidateProfile(user_id=user_id)
        db.add(row)
        db.flush()
    return row


def list_facts(db: Session, user_id: UUID) -> list[CandidateFact]:
    return list(
        db.scalars(
            owned_select(CandidateFact, user_id).order_by(
                CandidateFact.verified, CandidateFact.category, CandidateFact.created_at
            )
        )
    )


def add_fact(db: Session, user_id: UUID, body: FactIn) -> CandidateFact:
    profile = _ensure_profile(db, user_id)
    fact = CandidateFact(
        user_id=user_id,
        profile_id=profile.id,
        category=body.category,
        fact=body.fact,
        verified=body.verified,
        source="typed by you",
    )
    db.add(fact)
    db.commit()
    db.refresh(fact)
    return fact


def edit_fact(db: Session, user_id: UUID, fact_id: UUID, body: FactUpdate) -> CandidateFact:
    fact = get_owned_or_404(db, CandidateFact, fact_id, user_id)
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(fact, name, value)
    db.commit()
    db.refresh(fact)
    return fact


def delete_fact(db: Session, user_id: UUID, fact_id: UUID) -> None:
    db.delete(get_owned_or_404(db, CandidateFact, fact_id, user_id))
    db.commit()


SKILL_LISTS = {
    "language": "programming_languages",
    "framework": "frameworks",
    "tool": "tools",
    "concept": "skills",
}


def import_resume_skills(db: Session, user_id: UUID, resume_id: UUID) -> None:
    resume = get_owned_or_404(db, Resume, resume_id, user_id)
    profile = _ensure_profile(db, user_id)
    for row in db.scalars(
        owned_select(ResumeSkill, user_id).where(ResumeSkill.resume_id == resume.id)
    ):
        attr = SKILL_LISTS.get(row.category or "concept", "skills")
        current: list[str] = list(getattr(profile, attr) or [])
        if row.skill.casefold() not in {item.casefold() for item in current}:
            current.append(row.skill)
            setattr(profile, attr, current)
    db.commit()
