"""Phases 9-11: contacts, CSV import, Do Not Contact, email discovery and company research."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.ai import ScriptedProvider, get_optional_ai
from app.core.config import get_settings
from app.modules.email_discovery.providers import Candidate, Verification, get_finder
from app.modules.research.providers import SearchHit, get_search
from tests.db.conftest import AuthHeaders, DbUser

V1 = "/api/v1"


def post(api: TestClient, headers: dict[str, str], path: str, body: Any) -> Any:
    return api.post(f"{V1}{path}", headers=headers, json=body)


def test_contacts_crud_duplicates_and_isolation(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser
) -> None:
    a = auth(alice)
    created = post(api, a, "/contacts", {"full_name": "Ana Diaz", "email": "Ana@Acme.io",
                                         "company_name": "Acme", "title": "Recruiter",
                                         "tags": ["warm", "warm", ""]})  # fmt: skip
    assert created.status_code == 201, created.text
    ana = created.json()
    assert ana["email"] == "ana@acme.io"
    assert ana["email_status"] == "unverified"
    assert ana["company_name"] == "Acme"
    assert ana["company_domain"] == "acme.io"
    assert ana["tags"] == ["warm"]
    assert ana["sources"] == ["manual"]

    dup = post(api, a, "/contacts", {"full_name": "Someone", "email": "ana@acme.io"})
    assert dup.status_code == 409
    assert dup.json()["error"]["details"] == [{"contact_id": ana["id"]}]
    same_name = post(api, a, "/contacts", {"full_name": "ana diaz", "company_name": "Acme"})
    assert same_name.json()["possible_duplicates"][0]["reason"] == "Same name at the same company"

    companies = api.get(f"{V1}/companies", headers=a).json()
    assert [(c["name"], c["contact_count"]) for c in companies] == [("Acme", 2)]
    assert api.get(f"{V1}/contacts", headers=auth(bob)).json() == []
    assert api.get(f"{V1}/contacts/{ana['id']}", headers=auth(bob)).status_code == 404
    assert api.patch(f"{V1}/contacts/{ana['id']}", headers=auth(bob), json={}).status_code == 404

    edited = api.patch(f"{V1}/contacts/{ana['id']}", headers=a,
                       json={"title": "Talent lead", "status": "contacted"}).json()  # fmt: skip
    assert (edited["title"], edited["status"]) == ("Talent lead", "contacted")
    assert len(api.get(f"{V1}/contacts", headers=a, params={"q": "talent"}).json()) == 1
    assert post(api, a, "/contacts", {"full_name": "X", "email": "nope"}).status_code == 422
    assert api.delete(f"{V1}/contacts/{ana['id']}", headers=a).status_code == 204


def test_do_not_contact_and_suppression(api: TestClient, auth: AuthHeaders, alice: DbUser) -> None:
    a = auth(alice)
    ana = post(api, a, "/contacts", {"full_name": "Ana", "email": "ana@acme.io"}).json()
    marked = api.put(f"{V1}/contacts/{ana['id']}/do-not-contact", headers=a,
                     json={"reason": "opt_out", "note": "Asked by reply"}).json()  # fmt: skip
    assert marked["do_not_contact"] is True
    blocked = api.patch(f"{V1}/contacts/{ana['id']}", headers=a, json={"status": "queued"})
    assert blocked.status_code == 409
    undo = api.delete(f"{V1}/contacts/{ana['id']}/do-not-contact", headers=a)
    assert undo.json()["error"]["code"] == "opted_out"
    entries = api.get(f"{V1}/suppression", headers=a).json()
    assert [(e["email"], e["reason"]) for e in entries] == [("ana@acme.io", "opt_out")]
    assert api.delete(f"{V1}/suppression/{entries[0]['id']}", headers=a).status_code == 409

    # A blocked domain marks existing and future contacts there.
    ben = post(api, a, "/contacts", {"full_name": "Ben", "email": "ben@globex.io"}).json()
    post(api, a, "/suppression", {"domain": "globex.io"})
    assert api.get(f"{V1}/contacts/{ben['id']}", headers=a).json()["do_not_contact"] is True
    cy = post(api, a, "/contacts", {"full_name": "Cy", "email": "cy@globex.io"}).json()
    assert cy["status"] == "do_not_contact"
    assert post(api, a, "/suppression", {}).status_code == 422

    # A manual block can be lifted.
    dee = post(api, a, "/contacts", {"full_name": "Dee", "email": "dee@initech.io"}).json()
    api.put(f"{V1}/contacts/{dee['id']}/do-not-contact", headers=a, json={})
    lifted = api.delete(f"{V1}/contacts/{dee['id']}/do-not-contact", headers=a).json()
    assert lifted["status"] == "new"


CSV = (
    "Name,E-mail,Company,Title,Notes\n"
    "Ana Diaz,ana@acme.io,Acme,Recruiter,met at fair\n"
    "Ben Ode,BEN@acme.io,Acme,,\n"
    "Ben Again,ben@acme.io,Acme,,\n"
    "Bad Email,not-an-email,Acme,,\n"
    ",,,,\n"
    "Opted Out,gone@acme.io,Acme,,\n"
)


def test_csv_import_preview_then_commit(api: TestClient, auth: AuthHeaders, alice: DbUser) -> None:
    a = auth(alice)
    post(api, a, "/suppression", {"email": "gone@acme.io", "reason": "opt_out"})
    files = {"file": ("people.csv", CSV.encode(), "text/csv")}
    refused = api.post(f"{V1}/contacts/import", headers=a, files=files)
    assert refused.json()["error"]["code"] == "permission_not_confirmed"

    form = {"confirm_permission": "true", "dry_run": "true"}
    preview = api.post(f"{V1}/contacts/import", headers=a, files=files, data=form).json()
    assert [r["outcome"] for r in preview["rows"]] == [
        "new", "new", "duplicate", "invalid", "suppressed"
    ]  # fmt: skip
    assert preview["created"] == 0
    assert api.get(f"{V1}/contacts", headers=a).json() == []

    form["dry_run"] = "false"
    done = api.post(f"{V1}/contacts/import", headers=a, files=files, data=form).json()
    assert (done["created"], done["duplicates"], done["invalid"]) == (2, 1, 1)
    contacts = api.get(f"{V1}/contacts", headers=a).json()
    assert sorted(c["email"] for c in contacts) == ["ana@acme.io", "ben@acme.io"]
    assert all(c["sources"] == ["csv"] for c in contacts)
    again = api.post(f"{V1}/contacts/import", headers=a, files=files, data=form).json()
    assert again["created"] == 0

    no_columns = {"file": ("x.csv", b"colour,size\nred,big\n", "text/csv")}
    bad = api.post(f"{V1}/contacts/import", headers=a, files=no_columns, data=form)
    assert bad.json()["error"]["code"] == "no_columns"


@dataclass
class FakeFinder:
    name: str = "hunter"
    calls: list[str] = field(default_factory=list)

    def domain_search(self, domain: str, limit: int) -> tuple[str | None, list[Candidate]]:
        self.calls.append(f"domain:{domain}")
        return "Acme", [
            Candidate(email="ana@acme.io", first_name="Ana", last_name="Diaz",
                      position="Recruiter", confidence=90, status="verified"),
            Candidate(email="gone@acme.io", first_name="Gone", confidence=40),
        ]  # fmt: skip

    def find(self, first_name: str, last_name: str, domain: str) -> Candidate | None:
        self.calls.append(f"find:{first_name} {last_name}@{domain}")
        return Candidate(email=f"{first_name.lower()}@{domain}", confidence=80)

    def verify(self, email: str) -> Verification:
        self.calls.append(f"verify:{email}")
        status = "invalid" if email.startswith("bad") else "likely_valid"
        return Verification(email=email, status=status, score=55, raw={"status": "accept_all"})


@pytest.fixture
def finder(app: FastAPI) -> Iterator[FakeFinder]:
    fake = FakeFinder()
    app.dependency_overrides[get_finder] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_finder, None)


def test_email_discovery_is_metered(
    api: TestClient, auth: AuthHeaders, alice: DbUser, finder: FakeFinder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    a = auth(alice)
    post(api, a, "/suppression", {"email": "gone@acme.io"})
    company = post(api, a, "/companies", {"name": "Acme", "domain": "acme.io"}).json()
    found = post(api, a, "/email-discovery/domain-search", {"company_id": company["id"]}).json()
    assert [(c["email"], c["suppressed"]) for c in found["candidates"]] == [
        ("ana@acme.io", False), ("gone@acme.io", True)
    ]  # fmt: skip
    assert api.get(f"{V1}/contacts", headers=a).json() == []  # nothing saved without a choice

    saved = post(api, a, "/email-discovery/save", {"company_id": company["id"], "candidates": [
        {"email": "ana@acme.io", "first_name": "Ana", "last_name": "Diaz",
         "position": "Recruiter", "status": "verified"}]}).json()  # fmt: skip
    assert len(saved["created"]) == 1
    ana = api.get(f"{V1}/contacts/{saved['created'][0]}", headers=a).json()
    assert (ana["email_status"], ana["email_source"], ana["sources"]) == (
        "verified", "hunter", ["authorized_api"]
    )  # fmt: skip

    ben = post(api, a, "/contacts", {"full_name": "Ben Ode", "company_id": company["id"]}).json()
    result = post(api, a, "/email-discovery/find", {"contact_id": ben["id"]}).json()
    assert result["saved_to_contact"] is True
    checked = post(api, a, "/email-discovery/verify", {"contact_id": ben["id"]}).json()
    assert checked["status"] == "likely_valid"
    assert api.get(f"{V1}/contacts/{ben['id']}", headers=a).json()["email_status"] == "likely_valid"
    history = api.get(f"{V1}/email-discovery/verifications/{ben['id']}", headers=a).json()
    assert len(history) == 1

    status = api.get(f"{V1}/email-discovery/status", headers=a).json()
    assert status["used_today"] == 3
    assert status["usage"]["email_verify"]["today"] == 1

    monkeypatch.setattr(get_settings(), "email_lookup_daily_limit", 3)
    capped = post(api, a, "/email-discovery/verify", {"contact_id": ben["id"]})
    assert capped.status_code == 429
    assert capped.json()["error"]["code"] == "usage_limit"
    assert len(finder.calls) == 3


def test_email_discovery_reports_missing_configuration(
    api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    response = post(api, auth(alice), "/email-discovery/domain-search", {"domain": "acme.io"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "lookup_not_configured"


@dataclass
class FakeSearch:
    name: str = "tavily"

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        return [
            SearchHit(title="About Acme", url="https://acme.io/about", snippet="Makes tools."),
            SearchHit(title="Acme news", url="https://news.test/acme", snippet="Acme opened Pune.",
                      published="2026-10-01"),
        ]  # fmt: skip


def test_research_stores_sources_and_only_cited_facts(
    app: FastAPI, api: TestClient, auth: AuthHeaders, alice: DbUser
) -> None:
    a = auth(alice)
    company = post(api, a, "/companies", {"name": "Acme", "domain": "acme.io"}).json()
    answer = {
        "facts": [
            {"text": "Acme makes tools.", "sources": [1]},
            {"text": "Acme has 10,000 staff.", "sources": []},
        ],
        "talking_points": [{"text": "Ask about the Pune office.", "sources": [2]}],
    }
    ai = ScriptedProvider([json.dumps(answer)])
    app.dependency_overrides[get_search] = FakeSearch
    app.dependency_overrides[get_optional_ai] = lambda: ai
    try:
        run = api.post(f"{V1}/companies/{company['id']}/research", headers=a)
    finally:
        app.dependency_overrides.pop(get_search, None)
        app.dependency_overrides.pop(get_optional_ai, None)
    assert run.status_code == 201, run.text
    body = run.json()
    assert [s["url"] for s in body["sources"]] == [
        "https://acme.io/about",
        "https://news.test/acme",
    ]
    assert body["sources"][1]["published"] == "2026-10-01"
    assert all(s["retrieved_at"] for s in body["sources"])
    assert body["summary"] == "- Acme makes tools. [1]"
    assert body["raw"]["talking_points"] == [{"text": "Ask about the Pune office.", "sources": [2]}]
    assert "ONLY the numbered sources" in ai.prompts[0][0]
    listed = api.get(f"{V1}/companies/{company['id']}/research", headers=a).json()
    assert len(listed) == 1
    assert api.get(f"{V1}/companies/{company['id']}", headers=a).json()["last_researched_at"]
    missing = api.post(f"{V1}/companies/{company['id']}/research", headers=a)
    assert missing.json()["error"]["code"] == "research_not_configured"
