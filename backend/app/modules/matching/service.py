"""Score shared listings for a user and keep their opportunities table in step."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    CandidateFact,
    CandidateProfile,
    JobListing,
    Opportunity,
    Resume,
    ResumeSkill,
    UserPreferences,
)
from app.modules.matching.engine import Candidate, Listing, match

MAX_NEW_MATCHES = 300


def build_candidate(db: Session, user_id: UUID) -> Candidate:
    profile = db.scalars(
        select(CandidateProfile).where(CandidateProfile.user_id == user_id)
    ).one_or_none()
    prefs = db.scalars(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    ).one_or_none()
    resumes = db.scalars(
        select(Resume).where(Resume.user_id == user_id, Resume.parse_status == "parsed")
    ).all()
    resume_skills: dict[str, list[str]] = {str(r.id): [] for r in resumes}
    for row in db.scalars(select(ResumeSkill).where(ResumeSkill.user_id == user_id)):
        resume_skills.setdefault(str(row.resume_id), []).append(row.skill)
    primary = next((str(r.id) for r in resumes if r.is_default), None)
    facts = db.scalars(
        select(CandidateFact.fact).where(
            CandidateFact.user_id == user_id,
            CandidateFact.verified.is_(True),
            CandidateFact.category.in_(("project", "experience")),
        )
    ).all()
    skills: list[str] = []
    if profile is not None:
        skills = [*profile.skills, *profile.programming_languages, *profile.frameworks,
                  *profile.tools]  # fmt: skip
    if primary:
        skills += resume_skills.get(primary, [])
    roles: list[str] = []
    if prefs is not None:
        roles = [*prefs.internship_roles, *prefs.job_roles]
    if profile is not None:
        roles += list(profile.target_roles or [])
    return Candidate(
        skills=skills,
        roles=roles,
        experience_level=prefs.experience_level if prefs else None,
        degree=profile.degree if profile else None,
        graduation_year=profile.graduation_year if profile else None,
        work_modes=list(prefs.work_modes) if prefs else [],
        locations=list(prefs.locations) if prefs else [],
        employment_types=list(prefs.employment_types) if prefs else [],
        companies=list(prefs.companies) if prefs else [],
        min_stipend=prefs.expected_stipend_min if prefs else None,
        min_salary=prefs.expected_salary_min if prefs else None,
        evidence=[f.lower() for f in facts],
        resumes=resume_skills,
        primary_resume=primary,
    )


def to_listing(row: JobListing) -> Listing:
    return Listing(
        title=row.title,
        skills=list(row.skills),
        employment_type=row.employment_type,
        work_mode=row.work_mode,
        location=row.location,
        experience_level=row.experience_level,
        description=row.description,
        company_name=row.company_name,
        salary_min=row.salary_min,
        salary_max=row.salary_max,
        salary_period=row.salary_period,
    )


@dataclass
class MatchCounts:
    scored: int = 0
    created: int = 0
    updated: int = 0
    removed: int = 0


def match_user(db: Session, user_id: UUID, settings: Settings | None = None) -> MatchCounts:
    settings = settings or get_settings()
    candidate = build_candidate(db, user_id)
    counts = MatchCounts()
    now = datetime.now(UTC)
    existing = {
        row.listing_id: row
        for row in db.scalars(
            select(Opportunity).where(
                Opportunity.user_id == user_id, Opportunity.listing_id.is_not(None)
            )
        )
    }
    valid_resumes = set(candidate.resumes)
    created = 0
    stale: list[UUID] = []
    listings = db.scalars(select(JobListing).where(JobListing.status == "active")).all()
    for row in listings:
        counts.scored += 1
        result = match(candidate, to_listing(row), settings.match_weights)
        wanted_type = (
            not candidate.employment_types or row.employment_type in candidate.employment_types
        )
        good = result["score"] >= settings.match_min_score and wanted_type
        resume = result["recommended_resume_id"]
        current = existing.get(row.id)
        if current is None:
            if not good or created >= MAX_NEW_MATCHES:
                continue
            db.add(
                Opportunity(
                    user_id=user_id,
                    listing_id=row.id,
                    status="new",
                    match_score=result["score"],
                    match_analysis=result,
                    matched_at=now,
                    recommended_resume_id=UUID(resume) if resume in valid_resumes else None,
                )
            )
            created += 1
            continue
        if current.status == "new" and not good:
            stale.append(current.id)
            continue
        current.match_score = result["score"]
        current.match_analysis = result
        current.matched_at = now
        current.recommended_resume_id = UUID(resume) if resume in valid_resumes else None
        counts.updated += 1
    if stale:
        db.execute(delete(Opportunity).where(Opportunity.id.in_(stale)))
    counts.created = created
    counts.removed = len(stale)
    db.commit()
    return counts


def users_to_match(db: Session) -> list[UUID]:
    profiles = select(CandidateProfile.user_id)
    preferences = select(UserPreferences.user_id)
    return list(db.scalars(profiles.union(preferences)))
