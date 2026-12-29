"""Explainable matching between one user and shared listings (Phase 6).

Every point awarded comes with a reason a person can check. The score compares a profile with a
listing; it is not a probability of being hired, and the UI says so.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.skills import canonical_skill, normalize_skills

DISCLAIMER = (
    "This score compares your profile with the listing's text. It is not a prediction of being "
    "shortlisted or hired."
)
STOPWORDS = {
    "and", "or", "the", "a", "an", "of", "for", "to", "in", "at", "with", "m", "w", "d", "f",
    "intern", "internship", "junior", "senior", "sr", "jr", "lead", "trainee", "ii", "iii", "i",
    "remote", "hybrid", "student", "working", "summer", "winter", "2025", "2026", "2027",
}  # fmt: skip
SYNONYMS = {
    "developer": "engineer", "dev": "engineer", "programmer": "engineer", "swe": "engineer",
    "sde": "engineer", "frontend": "front", "backend": "back", "fullstack": "full",
    "ml": "machine", "ai": "machine", "analytics": "analyst", "analysis": "analyst",
    "scientist": "science", "devops": "operations", "sre": "operations",
}  # fmt: skip
LEVEL_RANK = {"fresher": 0, "entry": 1, "mid": 2, "senior": 3}
DEGREE_RE = re.compile(
    r"\b(bachelor'?s?|b\.?tech|b\.?e\.?|b\.?sc|master'?s?|m\.?tech|m\.?sc|mca|bca|phd|degree)\b",
    re.I,
)
GRAD_YEAR_RE = re.compile(r"\b(20[2-3]\d)\s*(?:graduates?|batch|pass[- ]?outs?|grads?)\b", re.I)


@dataclass
class Candidate:
    """Everything matching may use about a user. Built from their own records only."""

    skills: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    experience_level: str | None = None
    degree: str | None = None
    graduation_year: int | None = None
    work_modes: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    employment_types: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    min_stipend: int | None = None
    min_salary: int | None = None
    evidence: list[str] = field(default_factory=list)  # confirmed project/experience facts
    resumes: dict[str, list[str]] = field(default_factory=dict)  # resume id -> skills
    primary_resume: str | None = None


@dataclass
class Listing:
    title: str
    skills: list[str]
    employment_type: str
    work_mode: str | None = None
    location: str | None = None
    experience_level: str | None = None
    description: str | None = None
    company_name: str = ""
    salary_min: int | None = None
    salary_max: int | None = None
    salary_period: str | None = None


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9+#]+", text.lower())
    return {SYNONYMS.get(w, w) for w in words if w not in STOPWORDS and len(w) > 1}


def _component(score: float, reasons: list[str], gaps: list[str] | None = None) -> dict[str, Any]:
    return {"score": round(max(0.0, min(1.0, score)), 3), "reasons": reasons, "gaps": gaps or []}


def score_skills(c: Candidate, listing: Listing) -> dict[str, Any]:
    mine = normalize_skills(c.skills)
    wanted = [canonical_skill(s) for s in listing.skills]
    if not wanted:
        return _component(0.5, ["The listing names no skills we recognize, so this is neutral."])
    if not mine:
        return _component(0.0, [], ["Add your skills to your profile to be matched on them."])
    matched = [s for s in wanted if s.casefold() in mine]
    missing = [s for s in wanted if s.casefold() not in mine]
    # Listings name many "nice to have" skills; covering ~60% already counts as a full match.
    score = min(1.0, len(matched) / max(1.0, len(wanted) * 0.6))
    reasons = [f"You list {', '.join(matched[:8])}."] if matched else []
    gaps = [f"Not in your profile: {', '.join(missing[:8])}."] if missing else []
    return _component(score, reasons, gaps)


def score_role(c: Candidate, listing: Listing) -> dict[str, Any]:
    if not c.roles:
        return _component(0.5, ["No target roles set, so this is neutral."])
    title_tokens = _tokens(listing.title)
    best, best_role = 0.0, ""
    for role in c.roles:
        role_tokens = _tokens(role)
        if not role_tokens:
            continue
        overlap = len(role_tokens & title_tokens) / len(role_tokens)
        if overlap > best:
            best, best_role = overlap, role
    if best == 0:
        return _component(
            0.0, [], [f'The title "{listing.title}" does not match your target roles.']
        )
    return _component(best, [f'The title is close to your target role "{best_role}".'])


def score_experience(c: Candidate, listing: Listing) -> dict[str, Any]:
    reasons: list[str] = []
    gaps: list[str] = []
    wanted = listing.experience_level
    mine = c.experience_level
    if wanted is None or mine is None:
        level = 0.6
        reasons.append("Experience level is not stated on one side.")
    else:
        diff = LEVEL_RANK[wanted] - LEVEL_RANK[mine]
        level = 1.0 if diff <= 0 else 0.4 if diff == 1 else 0.0
        (reasons if diff <= 0 else gaps).append(
            f"The listing looks {wanted}-level and you are {mine}-level."
        )
    wanted_skills = {s.casefold() for s in listing.skills}
    proof = [fact for fact in c.evidence if any(skill in fact.lower() for skill in wanted_skills)]
    evidence = min(1.0, len(proof) / 2)
    if proof:
        reasons.append(f"{len(proof)} of your confirmed projects or experiences use these skills.")
    elif wanted_skills:
        gaps.append("None of your confirmed projects mention the listed skills yet.")
    return _component(0.7 * level + 0.3 * evidence, reasons, gaps)


def score_education(c: Candidate, listing: Listing) -> dict[str, Any]:
    text = listing.description or ""
    reasons: list[str] = []
    gaps: list[str] = []
    parts: list[float] = []
    if DEGREE_RE.search(text):
        if c.degree:
            parts.append(1.0)
            reasons.append(f"The listing asks for a degree; you have {c.degree}.")
        else:
            parts.append(0.3)
            gaps.append("The listing asks for a degree; add yours to your profile.")
    years = [int(y) for y in GRAD_YEAR_RE.findall(text)]
    if years:
        if c.graduation_year in years:
            parts.append(1.0)
            reasons.append(f"It is open to {c.graduation_year} graduates.")
        elif c.graduation_year:
            parts.append(0.0)
            gaps.append(f"It mentions {', '.join(map(str, years))} graduates.")
        else:
            parts.append(0.5)
    if not parts:
        return _component(0.7, ["No education requirement was found in the listing."])
    return _component(sum(parts) / len(parts), reasons, gaps)


def score_location(c: Candidate, listing: Listing) -> dict[str, Any]:
    if not c.work_modes and not c.locations:
        return _component(0.6, ["No location preferences set, so this is mostly neutral."])
    location = (listing.location or "").lower()
    if listing.work_mode == "remote":
        if "remote" in c.work_modes or not c.work_modes:
            return _component(1.0, ["It is remote, which you accept."])
        return _component(0.3, [], ["It is remote; you did not pick remote work."])
    for place in c.locations:
        if place.strip() and place.strip().lower() in location:
            mode_ok = not c.work_modes or (listing.work_mode or "onsite") in c.work_modes
            return _component(
                1.0 if mode_ok else 0.6, [f"It is in {place}, one of your locations."]
            )
    if c.work_modes == ["remote"]:
        return _component(0.0, [], ["You only want remote work and this is not remote."])
    return _component(0.3, [], [f"{listing.location or 'Its location'} is not in your list."])


def score_other(c: Candidate, listing: Listing) -> dict[str, Any]:
    parts: list[float] = []
    reasons: list[str] = []
    gaps: list[str] = []
    if c.employment_types:
        fits = listing.employment_type in c.employment_types
        parts.append(1.0 if fits else 0.0)
        label = listing.employment_type.replace("_", " ")
        (reasons if fits else gaps).append(
            f"It is {label}, which you {'want' if fits else 'did not pick'}."
        )
    if c.companies and any(
        name.lower() in listing.company_name.lower() for name in c.companies if name
    ):
        parts.append(1.0)
        reasons.append(f"{listing.company_name} is on your list of companies.")
    floor = c.min_stipend if listing.employment_type == "internship" else c.min_salary
    if floor and listing.salary_max:
        ok = listing.salary_max >= floor
        parts.append(1.0 if ok else 0.0)
        (reasons if ok else gaps).append(
            "Pay meets your minimum." if ok else "Advertised pay is below your minimum."
        )
    if not parts:
        return _component(0.5, ["Nothing else to compare."])
    return _component(sum(parts) / len(parts), reasons, gaps)


SCORERS = {
    "skills": score_skills,
    "role": score_role,
    "experience": score_experience,
    "education": score_education,
    "location": score_location,
    "other": score_other,
}


def recommend_resume(c: Candidate, listing: Listing) -> str | None:
    wanted = {canonical_skill(s).casefold() for s in listing.skills}
    best, best_hits = c.primary_resume, -1
    for resume_id, skills in c.resumes.items():
        hits = len(wanted & normalize_skills(skills))
        if hits > best_hits or (hits == best_hits and resume_id == c.primary_resume):
            best, best_hits = resume_id, hits
    return best


def match(c: Candidate, listing: Listing, weights: dict[str, float]) -> dict[str, Any]:
    total_weight = sum(weights.get(name, 0) for name in SCORERS) or 1.0
    breakdown: dict[str, Any] = {}
    score = 0.0
    for name, scorer in SCORERS.items():
        weight = weights.get(name, 0)
        part = scorer(c, listing)
        points = 100 * part["score"] * weight / total_weight
        part.update(weight=weight, points=round(points, 1))
        breakdown[name] = part
        score += points
    strengths = [r for part in breakdown.values() if part["score"] >= 0.6 for r in part["reasons"]]
    gaps = [g for part in breakdown.values() for g in part["gaps"]]
    return {
        "score": round(score),
        "breakdown": breakdown,
        "strengths": strengths[:6],
        "gaps": gaps[:6],
        "recommended_resume_id": recommend_resume(c, listing),
        "disclaimer": DISCLAIMER,
        "version": 1,
    }
