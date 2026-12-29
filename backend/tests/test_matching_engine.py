from app.core.config import DEFAULT_MATCH_WEIGHTS
from app.modules.matching.engine import Candidate, Listing, match

STUDENT = Candidate(
    skills=["Python", "fastapi", "postgres", "Docker"],
    roles=["Backend Intern"],
    experience_level="fresher",
    degree="B.Tech",
    graduation_year=2026,
    work_modes=["remote"],
    employment_types=["internship"],
    evidence=["built a fastapi service on postgresql for 300 users"],
    resumes={"r1": ["Python", "FastAPI"], "r2": ["React"]},
    primary_resume="r2",
)
GOOD = Listing(
    title="Backend Engineering Intern",
    skills=["Python", "FastAPI", "PostgreSQL"],
    employment_type="internship",
    work_mode="remote",
    experience_level="fresher",
    description="Open to 2026 graduates pursuing a Bachelor's degree.",
)
POOR = Listing(
    title="Senior Frontend Engineer",
    skills=["React", "TypeScript", "GraphQL"],
    employment_type="full_time",
    work_mode="onsite",
    location="New York",
    experience_level="senior",
)


def test_good_fit_scores_high_with_reasons() -> None:
    result = match(STUDENT, GOOD, DEFAULT_MATCH_WEIGHTS)
    assert result["score"] >= 85
    assert result["breakdown"]["skills"]["score"] == 1.0
    assert any("FastAPI" in reason for reason in result["strengths"])
    assert result["recommended_resume_id"] == "r1"  # the resume with the matching skills
    assert "not a prediction" in result["disclaimer"]


def test_poor_fit_scores_low_and_explains_gaps() -> None:
    result = match(STUDENT, POOR, DEFAULT_MATCH_WEIGHTS)
    assert result["score"] < 30
    assert any("senior" in gap for gap in result["gaps"])
    assert any("remote" in gap.lower() for gap in result["gaps"])


def test_points_add_up_to_the_score_and_weights_are_configurable() -> None:
    result = match(STUDENT, GOOD, DEFAULT_MATCH_WEIGHTS)
    total = sum(part["points"] for part in result["breakdown"].values())
    assert abs(total - result["score"]) <= 1
    only_skills = match(STUDENT, POOR, {"skills": 100})
    assert only_skills["breakdown"]["role"]["points"] == 0


def test_empty_profile_is_neutral_not_flattering() -> None:
    result = match(Candidate(), GOOD, DEFAULT_MATCH_WEIGHTS)
    assert 20 <= result["score"] <= 60
    assert any("skills" in gap.lower() for gap in result["gaps"])
