"""What the AI may say about the candidate, the role and the recipient, and nothing else.

Only facts the user verified are offered. Each item gets a short id (P1, F3, R2...) so the model
can cite it and the quality checker can confirm every citation points at something real.
"""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ownership import get_owned_or_404
from app.models import (
    CandidateFact,
    CandidateProfile,
    Company,
    CompanyResearch,
    Contact,
    JobListing,
    Opportunity,
    Resume,
    ResumeSkill,
)

MAX_FACTS = 25
MAX_DESCRIPTION = 3000


@dataclass
class Grounding:
    candidate_name: str | None
    items: dict[str, str] = field(default_factory=dict)  # id -> statement
    role: dict[str, Any] = field(default_factory=dict)
    recipient: dict[str, Any] = field(default_factory=dict)
    research: dict[str, dict[str, str]] = field(default_factory=dict)  # id -> {text, url}
    resume_id: UUID | None = None
    missing: list[str] = field(default_factory=list)

    def add(self, prefix: str, text: str) -> None:
        text = " ".join(text.split())
        if text and text not in self.items.values():
            self.items[f"{prefix}{sum(k.startswith(prefix) for k in self.items) + 1}"] = text

    def prompt_block(self) -> str:
        lines = ["CANDIDATE FACTS (verified by the candidate; cite by id):"]
        lines += [f"[{k}] {v}" for k, v in self.items.items()] or ["(none)"]
        if self.role:
            lines.append("\nROLE:")
            lines += [f"{k}: {v}" for k, v in self.role.items() if v]
        if self.recipient:
            lines.append("\nRECIPIENT:")
            lines += [f"{k}: {v}" for k, v in self.recipient.items() if v]
        if self.research:
            lines.append("\nCOMPANY RESEARCH (from cited web sources; cite by id):")
            lines += [f"[{k}] {v['text']} ({v['url']})" for k, v in self.research.items()]
        return "\n".join(lines)

    def known_ids(self) -> set[str]:
        return set(self.items) | set(self.research)


def build(
    db: Session,
    user_id: UUID,
    *,
    contact_id: UUID | None = None,
    opportunity_id: UUID | None = None,
    resume_id: UUID | None = None,
    role_override: dict[str, Any] | None = None,
) -> Grounding:
    profile = db.scalars(
        select(CandidateProfile).where(CandidateProfile.user_id == user_id)
    ).one_or_none()
    g = Grounding(candidate_name=profile.full_name if profile else None)
    if profile is not None:
        if profile.degree or profile.school:
            degree = " ".join(p for p in (profile.degree, profile.specialization) if p)
            school = f" at {profile.school}" if profile.school else ""
            year = f", graduating {profile.graduation_year}" if profile.graduation_year else ""
            g.add("P", f"Studies {degree or 'a degree'}{school}{year}.")
        for entry in profile.education or []:
            if isinstance(entry, dict) and entry.get("institution"):
                parts = [entry.get("degree"), entry.get("field"), entry.get("institution")]
                g.add("P", "Education: " + ", ".join(str(p) for p in parts if p))
        skills = [
            *profile.programming_languages,
            *profile.frameworks,
            *profile.tools,
            *profile.skills,
        ]
        if skills:
            g.add("P", "Skills: " + ", ".join(dict.fromkeys(skills)) + ".")
        if profile.headline:
            g.add("P", f"Headline: {profile.headline}")
    else:
        g.missing.append("profile")

    facts = db.scalars(
        select(CandidateFact)
        .where(CandidateFact.user_id == user_id, CandidateFact.verified.is_(True))
        .order_by(CandidateFact.category, CandidateFact.created_at)
        .limit(MAX_FACTS)
    ).all()
    for fact in facts:
        g.add("F", f"({fact.category}) {fact.fact}")
    if not facts:
        g.missing.append("verified_facts")

    opportunity = None
    if opportunity_id is not None:
        opportunity = get_owned_or_404(db, Opportunity, opportunity_id, user_id)
        listing = db.get(JobListing, opportunity.listing_id) if opportunity.listing_id else None
        g.role = {
            "title": listing.title if listing else opportunity.title,
            "company": listing.company_name if listing else opportunity.company_name,
            "type": listing.employment_type if listing else opportunity.employment_type,
            "location": listing.location if listing else opportunity.location,
            "skills wanted": ", ".join(listing.skills) if listing and listing.skills else None,
            "description": ((listing.description if listing else opportunity.description) or "")[
                :MAX_DESCRIPTION
            ]
            or None,
        }
        resume_id = resume_id or opportunity.recommended_resume_id
    if role_override:
        g.role = {**g.role, **{k: v for k, v in role_override.items() if v}}

    if resume_id is not None:
        resume = get_owned_or_404(db, Resume, resume_id, user_id)
        g.resume_id = resume.id
        resume_skills = db.scalars(
            select(ResumeSkill.skill).where(ResumeSkill.resume_id == resume.id).limit(40)
        ).all()
        if resume_skills:
            g.add("P", f"Resume '{resume.name}' lists: " + ", ".join(resume_skills) + ".")

    company: Company | None = None
    if contact_id is not None:
        contact = get_owned_or_404(db, Contact, contact_id, user_id)
        company = db.get(Company, contact.company_id) if contact.company_id else None
        g.recipient = {
            "name": contact.full_name,
            "first name": contact.first_name,
            "title": contact.title,
            "company": company.name if company else None,
        }
    if company is None and opportunity is not None and opportunity.company_id:
        company = db.get(Company, opportunity.company_id)
    if company is not None:
        latest = db.scalars(
            select(CompanyResearch)
            .where(CompanyResearch.company_id == company.id, CompanyResearch.user_id == user_id)
            .order_by(CompanyResearch.researched_at.desc())
            .limit(1)
        ).first()
        if latest is not None:
            urls = {s.get("n"): s.get("url") for s in latest.sources if isinstance(s, dict)}
            facts_raw = (latest.raw or {}).get("facts") or []
            for i, item in enumerate(facts_raw[:8], start=1):
                refs = item.get("sources") or []
                g.research[f"R{i}"] = {
                    "text": item.get("text", ""),
                    "url": str(urls.get(refs[0], "")) if refs else "",
                }
    return g
