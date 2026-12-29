from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.ownership import owned_select
from app.models import CandidateProfile, UserPreferences
from app.modules.profile.schemas import (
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
        raise ConflictError(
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
