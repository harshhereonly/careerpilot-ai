"""Phases 7-8: browsing listings, saving and dismissing, own opportunities, applications."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from app.models import Application, JobListing, ListingSource, Opportunity
from tests.db.conftest import AuthHeaders, DbUser


def _listing(title: str, kind: str, **extra: Any) -> JobListing:
    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "fingerprint": f"fp-{title}-{kind}",
        "title": title,
        "company_name": extra.pop("company", "Acme"),
        "employment_type": kind,
        "apply_url": f"https://jobs.example.test/{title.replace(' ', '-')}",
        "source": "arbeitnow",
        "attribution": "Source: Arbeitnow (arbeitnow.com)",
        "posted_at": now - timedelta(days=extra.pop("age_days", 1)),
        "skills": extra.pop("skills", []),
        "description": extra.pop("description", "A role."),
    }
    values.update(extra)
    return JobListing(**values)


@pytest.fixture
def listings(engine: Engine) -> Iterator[dict[str, str]]:
    rows = {
        "intern": _listing("Backend Intern", "internship", skills=["Python", "FastAPI"],
                           work_mode="remote"),
        "intern_old": _listing("Data Intern", "internship", age_days=40, location="Berlin",
                               work_mode="onsite"),
        "job": _listing("Backend Engineer", "full_time", skills=["Python"], work_mode="hybrid"),
        "contract": _listing("Freelance Designer", "contract", company="Globex"),
    }  # fmt: skip
    with Session(engine) as session:
        session.add_all(rows.values())
        session.commit()
        ids = {key: str(row.id) for key, row in rows.items()}
    yield ids
    with Session(engine) as session:
        session.execute(delete(Application))
        session.execute(delete(Opportunity))
        session.execute(delete(ListingSource))
        session.execute(delete(JobListing))
        session.commit()


def browse(api: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    response = api.get("/api/v1/listings", headers=headers, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_internships_and_jobs_are_separate_pages(
    api: TestClient, auth: AuthHeaders, alice: DbUser, listings: dict[str, str]
) -> None:
    internships = browse(api, auth(alice), kind="internship")
    assert {i["title"] for i in internships["items"]} == {"Backend Intern", "Data Intern"}
    jobs = browse(api, auth(alice), kind="job")
    assert {i["title"] for i in jobs["items"]} == {"Backend Engineer", "Freelance Designer"}
    only_contract = browse(api, auth(alice), kind="job", employment_type="contract")
    assert [i["title"] for i in only_contract["items"]] == ["Freelance Designer"]
    assert internships["items"][0]["attribution"].startswith("Source:")


def test_filters_search_sort_and_pagination(
    api: TestClient, auth: AuthHeaders, alice: DbUser, listings: dict[str, str]
) -> None:
    headers = auth(alice)
    assert browse(api, headers, kind="internship", work_mode="remote")["total"] == 1
    assert browse(api, headers, kind="internship", location="berlin")["total"] == 1
    assert browse(api, headers, kind="internship", posted_within_days=7)["total"] == 1
    assert browse(api, headers, kind="job", skill="Python")["total"] == 1
    assert browse(api, headers, kind="job", q="globex")["total"] == 1
    newest = browse(api, headers, kind="internship", sort="newest")
    assert newest["items"][0]["title"] == "Backend Intern"
    page = browse(api, headers, kind="internship", page_size=1, page=2)
    assert page["total"] == 2
    assert len(page["items"]) == 1


def test_save_dismiss_and_detail_with_explanation(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, listings: dict[str, str]
) -> None:
    headers = auth(alice)
    intern = listings["intern"]
    detail = api.get(f"/api/v1/listings/{intern}", headers=headers).json()
    assert detail["match"] is None  # nothing stored yet...
    assert "breakdown" in detail["analysis"]  # ...but the fit is still explained
    assert detail["sources"] == []

    saved = api.put(f"/api/v1/listings/{intern}/state", headers=headers, json={"status": "saved"})
    assert saved.json()["match"]["status"] == "saved"
    api.put(f"/api/v1/listings/{listings['intern_old']}/state", headers=headers,
            json={"status": "dismissed"})  # fmt: skip
    visible = browse(api, headers, kind="internship")
    assert [i["title"] for i in visible["items"]] == ["Backend Intern"]
    assert browse(api, headers, kind="internship", include_dismissed=True)["total"] == 2
    assert browse(api, headers, kind="internship", state="saved")["total"] == 1
    # Bob's view is untouched by Alice's choices.
    assert browse(api, auth(bob), kind="internship")["total"] == 2
    mine = api.get("/api/v1/opportunities", headers=headers).json()
    assert [o["title"] for o in mine] == ["Backend Intern"]
    bad = api.put(f"/api/v1/listings/{intern}/state", headers=headers, json={"status": "applied"})
    assert bad.status_code == 422


def test_hand_added_opportunities_stay_private(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, listings: dict[str, str]
) -> None:
    body = {"title": "Research assistant", "company_name": "Uni Lab",
            "url": "https://lab.example.test/ra", "employment_type": "part_time"}  # fmt: skip
    created = api.post("/api/v1/opportunities", headers=auth(alice), json=body)
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "added by you"
    again = api.post("/api/v1/opportunities", headers=auth(alice), json=body)
    assert again.status_code == 409
    assert api.get("/api/v1/opportunities", headers=auth(bob)).json() == []
    oid = created.json()["id"]
    assert api.patch(f"/api/v1/opportunities/{oid}", headers=auth(bob), json={}).status_code == 404
    edited = api.patch(f"/api/v1/opportunities/{oid}", headers=auth(alice),
                       json={"notes": "Ask about funding", "status": "interested"})  # fmt: skip
    assert edited.json()["notes"] == "Ask about funding"
    assert api.delete(f"/api/v1/opportunities/{oid}", headers=auth(alice)).status_code == 204


def test_applications_track_status_history_and_outreach_separately(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, listings: dict[str, str]
) -> None:
    headers = auth(alice)
    created = api.post("/api/v1/applications", headers=headers,
                       json={"listing_id": listings["intern"]})  # fmt: skip
    assert created.status_code == 201, created.text
    app = created.json()
    assert app["status"] == "interested"
    assert app["title"] == "Backend Intern"
    assert [h["to_status"] for h in app["history"]] == ["interested"]

    dup = api.post("/api/v1/applications", headers=headers, json={"listing_id": listings["intern"]})
    assert dup.status_code == 409

    aid = app["id"]
    for step in ("researching", "applied", "interview_scheduled"):
        api.patch(f"/api/v1/applications/{aid}", headers=headers,
                  json={"status": step, "status_note": f"moved to {step}"})  # fmt: skip
    outreach = api.patch(f"/api/v1/applications/{aid}", headers=headers,
                         json={"outreach_status": "sent"}).json()  # fmt: skip
    assert outreach["status"] == "interview_scheduled"  # unchanged by outreach
    assert outreach["outreach_status"] == "sent"
    assert outreach["applied_at"] is not None
    assert [h["to_status"] for h in outreach["history"]] == [
        "interested", "researching", "applied", "interview_scheduled"
    ]  # fmt: skip
    assert outreach["history"][2]["from_status"] == "researching"

    bad = api.patch(f"/api/v1/applications/{aid}", headers=headers, json={"status": "hired"})
    assert bad.status_code == 422
    assert api.get(f"/api/v1/applications/{aid}", headers=auth(bob)).status_code == 404
    assert api.get("/api/v1/applications", headers=auth(bob)).json() == []
    filtered = api.get("/api/v1/applications", headers=headers,
                       params={"status": "interview_scheduled"}).json()  # fmt: skip
    assert len(filtered) == 1

    opportunity_id = app["opportunity_id"]
    blocked = api.delete(f"/api/v1/opportunities/{opportunity_id}", headers=headers)
    assert blocked.status_code == 409
    assert api.delete(f"/api/v1/applications/{aid}", headers=headers).status_code == 204


def test_application_needs_exactly_one_target(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    assert api.post("/api/v1/applications", headers=auth(alice), json={}).status_code == 422
