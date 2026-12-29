"""Phase 2: profile and career preferences through the API, against real Postgres."""

from fastapi.testclient import TestClient

from tests.db.conftest import AuthHeaders, DbUser


def test_new_user_gets_an_empty_profile_and_a_list_of_what_is_missing(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    body = api.get("/api/v1/profile", headers=auth(alice)).json()
    assert body["onboarding_complete"] is False
    assert body["profile"]["skills"] == []
    assert "full_name" in body["missing"]
    assert "target_roles" in body["missing"]


def test_profile_round_trip_with_clean_lists(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    payload = {
        "full_name": "  Alice Doe ",
        "degree": "B.Tech",
        "specialization": "Computer Science",
        "graduation_year": 2027,
        "education": [{"institution": "IIT", "degree": "B.Tech", "start_year": 2023}],
        "skills": ["Python", "python ", "SQL", ""],
        "programming_languages": ["TypeScript"],
    }
    response = api.put("/api/v1/profile", json=payload, headers=auth(alice))
    assert response.status_code == 200, response.text
    profile = response.json()["profile"]
    assert profile["full_name"] == "Alice Doe"
    assert profile["skills"] == ["Python", "SQL"]
    assert profile["education"][0]["institution"] == "IIT"
    assert "full_name" not in response.json()["missing"]


def test_preferences_round_trip_and_validation(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    good = {
        "internship_roles": ["Backend intern"],
        "work_modes": ["remote", "hybrid"],
        "employment_types": ["internship"],
        "locations": ["Bengaluru"],
        "experience_level": "fresher",
        "internship_duration_min_months": 2,
        "internship_duration_max_months": 6,
        "expected_stipend_min": 20000,
        "currency": "inr",
    }
    response = api.put("/api/v1/profile/preferences", json=good, headers=auth(alice))
    assert response.status_code == 200, response.text
    prefs = response.json()["preferences"]
    assert prefs["work_modes"] == ["remote", "hybrid"]
    assert prefs["currency"] == "INR"

    bad_mode = {**good, "work_modes": ["moon"]}
    assert (
        api.put("/api/v1/profile/preferences", json=bad_mode, headers=auth(alice)).status_code
        == 422
    )
    backwards = {**good, "internship_duration_min_months": 9}
    response = api.put("/api/v1/profile/preferences", json=backwards, headers=auth(alice))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_range"


def test_unknown_fields_are_refused_so_nobody_can_set_an_owner(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser
) -> None:
    response = api.put(
        "/api/v1/profile", json={"full_name": "X", "user_id": str(bob.id)}, headers=auth(alice)
    )
    assert response.status_code == 422


def test_each_user_sees_only_their_own_profile(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser
) -> None:
    api.put("/api/v1/profile", json={"full_name": "Alice"}, headers=auth(alice))
    assert api.get("/api/v1/profile", headers=auth(bob)).json()["profile"]["full_name"] is None


def test_completing_onboarding_is_recorded_once(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    first = api.post("/api/v1/profile/onboarding/complete", headers=auth(alice)).json()
    second = api.post("/api/v1/profile/onboarding/complete", headers=auth(alice)).json()
    assert first["onboarding_complete"] is True
    assert (
        first["profile"]["onboarding_completed_at"] == second["profile"]["onboarding_completed_at"]
    )
