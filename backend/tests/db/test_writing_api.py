"""Phases 12-14: grounded AI emails, cover letters with versions and PDFs, and human review."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.ai import ScriptedProvider, get_ai
from app.core.config import get_settings
from tests.db.conftest import AuthHeaders, DbUser, TokenAwareMemoryStorage

V1 = "/api/v1"
BODY = (
    "Hi Ana,\n\nI am a computer science student who built a FastAPI service for course "
    "registration at my college, used by my whole year. I saw that Acme builds developer "
    "tools, and I would love to learn how your platform team works. I use Python and "
    "PostgreSQL daily and I enjoy writing tests.\n\nWould you be open to a short call next week "
    "about internship openings on your team?\n\nThank you,\nRavi Kumar"
)
EMAIL_ANSWER = {
    "subject_lines": ["Internship at Acme", "Student who builds with FastAPI", "Quick question"],
    "body": BODY,
    "short_version": "Hi Ana, I build FastAPI services. Would you be open to a short call?",
    "formal_version": BODY.replace("Hi Ana", "Dear Ana"),
    "explanation": "Mentions the FastAPI project and the platform team.",
    "facts_used": ["F1", "F9"],
}


@pytest.fixture
def ai(app: FastAPI) -> Iterator[ScriptedProvider]:
    provider = ScriptedProvider([])
    app.dependency_overrides[get_ai] = lambda: provider
    yield provider
    app.dependency_overrides.pop(get_ai, None)


def post(api: TestClient, headers: dict[str, str], path: str, body: Any = None) -> Any:
    return api.post(f"{V1}{path}", headers=headers, json=body)


def setup_candidate(api: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    api.put(f"{V1}/profile", headers=headers, json={"full_name": "Ravi Kumar"})
    post(
        api,
        headers,
        "/profile/facts",
        {
            "category": "project",
            "fact": "Built a FastAPI course-registration service used by my whole year.",
        },
    )
    post(
        api,
        headers,
        "/profile/facts",
        {"category": "award", "fact": "SECRET unverified claim", "verified": False},
    )
    contact = post(
        api,
        headers,
        "/contacts",
        {"full_name": "Ana Diaz", "email": "ana@acme.io", "company_name": "Acme"},
    ).json()
    return dict(contact)


def test_generate_review_and_approve(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, ai: ScriptedProvider
) -> None:
    a = auth(alice)
    contact = setup_candidate(api, a)
    ai.answers.append(json.dumps(EMAIL_ANSWER))
    created = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
    assert created.status_code == 201, created.text
    draft = created.json()
    assert (draft["status"], draft["version"], draft["subject"]) == (
        "draft",
        1,
        "Internship at Acme",
    )
    assert len(draft["subject_options"]) == 3
    assert [f["id"] for f in draft["facts_used"]] == ["F1"]  # F9 does not exist
    assert "unknown_reference" in {i["code"] for i in draft["quality"]["issues"]}
    assert draft["send_blockers"] == []
    system, prompt = ai.prompts[0]
    assert "Never invent" in system
    assert "FastAPI course-registration" in prompt
    assert "SECRET" not in prompt  # unverified facts are never offered to the AI

    again = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
    assert again.json()["error"]["code"] == "duplicate"

    did = draft["id"]
    assert api.get(f"{V1}/email-drafts/{did}", headers=auth(bob)).status_code == 404
    assert (
        post(
            api, auth(bob), f"/email-drafts/{did}/approve", {"version": 1, "confirm": True}
        ).status_code
        == 404
    )
    short = post(api, a, f"/email-drafts/{did}/variant", {"body": "short", "subject_index": 1})
    assert short.json()["version"] == 2
    assert short.json()["subject"] == "Student who builds with FastAPI"
    back = post(api, a, f"/email-drafts/{did}/variant", {"body": "main"}).json()
    assert back["body"] == BODY

    submitted = post(api, a, f"/email-drafts/{did}/submit").json()
    assert submitted["status"] == "pending_review"
    queue = api.get(f"{V1}/review-queue", headers=a).json()
    assert [d["id"] for d in queue] == [did]

    stale = post(api, a, f"/email-drafts/{did}/approve", {"version": 1, "confirm": True})
    assert stale.json()["error"]["code"] == "version_changed"
    unconfirmed = post(api, a, f"/email-drafts/{did}/approve", {"version": back["version"]})
    assert unconfirmed.status_code == 422
    approved = post(
        api,
        a,
        f"/email-drafts/{did}/approve",
        {"version": back["version"], "confirm": True, "note": "Looks right"},
    ).json()
    assert approved["status"] == "approved"
    assert approved["approved_version"] == approved["version"]
    assert [r["action"] for r in approved["reviews"]] == ["submitted", "approved"]
    assert approved["reviews"][1]["note"] == "Looks right"
    assert len(approved["reviews"][1]["content_sha256"]) == 64

    # Any edit withdraws the approval (database trigger) and needs a fresh review.
    edited = api.patch(f"{V1}/email-drafts/{did}", headers=a, json={"subject": "Hello Ana"}).json()
    assert (edited["status"], edited["approved_at"]) == ("pending_review", None)
    assert edited["version"] == approved["version"] + 1

    placeholder = api.patch(
        f"{V1}/email-drafts/{did}", headers=a, json={"body": BODY + "\n[Your phone number]"}
    ).json()
    blocked = post(
        api, a, f"/email-drafts/{did}/approve", {"version": placeholder["version"], "confirm": True}
    )
    assert blocked.json()["error"]["code"] == "quality_errors"

    rejected = post(api, a, f"/email-drafts/{did}/reject", {"reason": "Too long"}).json()
    assert (rejected["status"], rejected["rejected_reason"]) == ("rejected", "Too long")
    assert api.delete(f"{V1}/email-drafts/{did}", headers=a).status_code == 204


def test_drafts_respect_do_not_contact_and_missing_email(
    api: TestClient, auth: AuthHeaders, alice: DbUser, ai: ScriptedProvider
) -> None:
    a = auth(alice)
    contact = setup_candidate(api, a)
    api.put(f"{V1}/contacts/{contact['id']}/do-not-contact", headers=a, json={})
    refused = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
    assert refused.json()["error"]["code"] == "do_not_contact"
    assert ai.prompts == []  # no AI call, nothing metered

    ben = post(api, a, "/contacts", {"full_name": "Ben Ode", "company_name": "Acme"}).json()
    ai.answers.append(json.dumps({**EMAIL_ANSWER, "body": BODY.replace("Ana", "Ben")}))
    draft = post(api, a, "/email-drafts/generate", {"contact_id": ben["id"]}).json()
    assert draft["send_blockers"] == ["The contact has no email address."]
    blocked = post(api, a, f"/email-drafts/{draft['id']}/approve", {"version": 1, "confirm": True})
    assert blocked.json()["error"]["code"] == "not_sendable"
    cancelled = post(api, a, f"/email-drafts/{draft['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    assert [r["action"] for r in cancelled["reviews"]] == ["cancelled"]


def test_generation_needs_configuration_grounding_and_quota(
    app: FastAPI,
    api: TestClient,
    auth: AuthHeaders,
    alice: DbUser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = auth(alice)
    contact = post(api, a, "/contacts", {"full_name": "Ana", "email": "ana@acme.io"}).json()
    missing = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
    assert missing.json()["error"]["code"] == "ai_not_configured"
    provider = ScriptedProvider([json.dumps(EMAIL_ANSWER)])
    app.dependency_overrides[get_ai] = lambda: provider
    try:
        empty = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
        assert empty.json()["error"]["code"] == "no_grounding"
        api.put(f"{V1}/profile", headers=a, json={"full_name": "Ravi"})
        monkeypatch.setattr(get_settings(), "ai_daily_limit", 0)
        capped = post(api, a, "/email-drafts/generate", {"contact_id": contact["id"]})
        assert capped.json()["error"]["code"] == "usage_limit"
    finally:
        app.dependency_overrides.pop(get_ai, None)


LETTER = (
    "Dear Hiring Manager,\n\n"
    + "I am applying for the Backend Intern role at Acme. " * 12
    + "\n\nI built a FastAPI course-registration service used by my whole year.\n\n"
    + "I would welcome the chance to discuss how I can help Acme. " * 6
    + "\n\nSincerely,\nRavi Kumar"
)


def test_cover_letters_versions_and_private_pdfs(
    api: TestClient,
    auth: AuthHeaders,
    alice: DbUser,
    bob: DbUser,
    ai: ScriptedProvider,
    storage: TokenAwareMemoryStorage,
) -> None:
    a = auth(alice)
    setup_candidate(api, a)
    opportunity = post(
        api,
        a,
        "/opportunities",
        {"title": "Backend Intern", "company_name": "Acme", "employment_type": "internship"},
    ).json()
    ai.answers.append(
        json.dumps(
            {
                "title": "Backend Intern at Acme",
                "body": LETTER,
                "explanation": "Matches FastAPI.",
                "facts_used": ["F1"],
            }
        )
    )
    created = post(api, a, "/cover-letters/generate", {"opportunity_id": opportunity["id"]})
    assert created.status_code == 201, created.text
    letter = created.json()
    assert (letter["version"], letter["company_name"], letter["role_title"]) == (
        1,
        "Acme",
        "Backend Intern",
    )
    assert "Backend Intern" in ai.prompts[0][1]
    lid = letter["id"]

    edited = api.patch(
        f"{V1}/cover-letters/{lid}",
        headers=a,
        json={"body": LETTER.replace("Ravi Kumar", "Ravi K.")},
    ).json()
    assert edited["version"] == 2
    restored = post(api, a, f"/cover-letters/{lid}/restore/1").json()
    assert restored["version"] == 3
    assert restored["body"] == LETTER
    assert [v["note"] for v in restored["versions"]] == ["restored v1", "edited", "generated"]

    assert api.get(f"{V1}/cover-letters/{lid}/download", headers=a).status_code == 404
    exported = post(api, a, f"/cover-letters/{lid}/pdf").json()
    assert exported["has_pdf"] is True
    [(bucket, path)] = list(storage.objects)
    assert bucket == "documents"
    assert path == f"{alice.id}/cover-letters/{lid}/v3.pdf"
    assert storage.objects[(bucket, path)][0].startswith(b"%PDF")
    url = api.get(f"{V1}/cover-letters/{lid}/download", headers=a).json()["url"]
    assert path in url
    assert api.get(f"{V1}/cover-letters/{lid}", headers=auth(bob)).status_code == 404
    assert api.get(f"{V1}/cover-letters", headers=auth(bob)).json() == []

    manual = post(api, a, "/cover-letters", {"title": "My own", "body": "Dear team, ..."}).json()
    assert (manual["version"], manual["ai_model"]) == (1, None)
    assert api.delete(f"{V1}/cover-letters/{lid}", headers=a).status_code == 204
    assert storage.objects == {}
