"""Rule-based resume review. Every finding points at something checkable in the document."""

import re
from typing import Any

from app.modules.resumes.parsing import YEAR_RE, Extraction

ACTION_VERBS = {
    "built", "developed", "designed", "implemented", "led", "created", "improved", "reduced",
    "increased", "automated", "launched", "analyzed", "analysed", "optimized", "optimised",
    "deployed", "managed", "researched", "wrote", "migrated", "integrated", "trained", "tested",
    "delivered", "organized", "organised", "collaborated", "mentored", "architected",
}  # fmt: skip
QUANTIFIED_RE = re.compile(r"\d+(\.\d+)?\s*(%|x\b|k\b|\+|users|ms|hours|days|percent)", re.I)


def analyze(text: str, data: Extraction) -> dict[str, Any]:
    strengths: list[str] = []
    suggestions: list[str] = []
    checks: list[tuple[str, bool]] = []

    def check(label: str, ok: bool, good: str, fix: str) -> None:
        checks.append((label, ok))
        (strengths if ok else suggestions).append(good if ok else fix)

    sections = data.sections
    check(
        "contact_email", bool(data.emails), "Has a contact email.", "Add a contact email address."
    )
    check(
        "education",
        "education" in sections,
        "Has an Education section.",
        "Add an Education section with your degree, institution and graduation year.",
    )
    check(
        "skills",
        "skills" in sections,
        "Has a Skills section.",
        "Add a Skills section listing the languages, frameworks and tools you actually use.",
    )
    check(
        "projects_or_experience",
        "projects" in sections or "experience" in sections,
        "Describes projects or experience.",
        "Add Projects or Experience with what you built and the tools you used.",
    )
    lowered_words = {w.strip(".,;:()").casefold() for w in text.split()}
    verbs = sorted(lowered_words & ACTION_VERBS)
    check(
        "action_verbs",
        len(verbs) >= 4,
        f"Uses action verbs ({', '.join(verbs[:6])}).",
        "Start bullet points with action verbs such as built, designed, improved or led.",
    )
    quantified = [line for line in text.splitlines() if QUANTIFIED_RE.search(line)]
    check(
        "quantified_results",
        len(quantified) >= 2,
        f"Quantifies results in {len(quantified)} lines.",
        "Where true, add numbers to results (users served, time saved, accuracy reached).",
    )
    has_code_link = any(
        ("github" in link.lower() or "gitlab" in link.lower()) for link in data.links
    )
    check(
        "code_link",
        has_code_link,
        "Links to a code profile.",
        "Add a link to your GitHub or portfolio so reviewers can see your work.",
    )
    too_long = data.word_count > 900
    check(
        "length",
        150 <= data.word_count <= 900,
        "Length suits a one or two page resume.",
        "The resume is long; reviewers skim. Aim for one page if you are a student."
        if too_long
        else "The resume looks short. Add detail on projects, coursework or experience.",
    )
    check(
        "dates",
        bool(YEAR_RE.search(text)),
        "Includes dates.",
        "Add dates (at least years) to education and experience.",
    )
    skill_count = sum(len(v) for v in data.skills.values())
    passed = sum(1 for _, ok in checks if ok)
    return {
        "method": "rules",
        "completeness": round(100 * passed / len(checks)),
        "checks": dict(checks),
        "strengths": strengths,
        "suggestions": suggestions,
        "skills_found": skill_count,
        "sections_found": sorted(sections),
        "word_count": data.word_count,
        "note": "Completeness counts which of these checks pass. It is not a hiring prediction.",
    }
