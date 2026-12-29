"""Phase 3: resume upload, versions, parsing, analysis and facts through the API."""

import json
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.ai import ScriptedProvider, get_optional_ai
from tests.db.conftest import AuthHeaders, DbUser, TokenAwareMemoryStorage
from tests.resume_files import docx_bytes, pdf_bytes

PDF = "application/pdf"


def upload(
    api: TestClient, headers: dict[str, str], data: bytes, name: str = "cv.pdf"
) -> dict[str, Any]:
    response = api.post("/api/v1/resumes", headers=headers, files={"file": (name, data, PDF)})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_upload_parses_stores_privately_and_becomes_primary(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    body = upload(api, auth(alice), pdf_bytes())
    assert body["parse_status"] == "parsed"
    assert body["is_default"] is True
    assert body["version"] == 1
    assert "Python" in body["skills"]
    assert body["analysis"]["method"] == "rules"
    assert body["parsed_data"]["emails"] == ["asha.verma@example.test"]
    [(bucket, path)] = storage.objects
    assert bucket == "resumes"
    assert path == f"{alice.id}/{body['id']}/v1.pdf"

    second = upload(api, auth(alice), docx_bytes(), "other.docx")
    assert second["is_default"] is False
    assert second["mime_type"].endswith("wordprocessingml.document")


def test_wrong_types_and_oversize_files_are_refused(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    fake = api.post(
        "/api/v1/resumes",
        headers=auth(alice),
        files={"file": ("cv.pdf", b"MZ not really a pdf at all", PDF)},
    )
    assert fake.status_code == 422
    assert fake.json()["error"]["code"] == "unsupported_file_type"
    big = b"%PDF-1.4" + b"0" * (5 * 1024 * 1024)
    response = api.post(
        "/api/v1/resumes", headers=auth(alice), files={"file": ("big.pdf", big, PDF)}
    )
    assert response.status_code == 413
    assert storage.objects == {}


def test_unreadable_pdf_is_kept_with_a_clear_status(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    body = upload(api, auth(alice), b"%PDF-1.4 this is not really a pdf body")
    assert body["parse_status"] == "failed"
    assert body["parse_error"]
    assert body["skills"] == []
    assert len(storage.objects) == 1


def test_replace_keeps_old_versions_and_files(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    resume = upload(api, auth(alice), pdf_bytes())
    response = api.post(
        f"/api/v1/resumes/{resume['id']}/versions",
        headers=auth(alice),
        files={"file": ("v2.docx", docx_bytes(), PDF)},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["version"] == 2
    assert [v["version"] for v in body["versions"]] == [2, 1]
    assert len(storage.objects) == 2

    old = api.get(f"/api/v1/resumes/{resume['id']}/download?version=1", headers=auth(alice))
    assert old.status_code == 200
    assert old.json()["url"].endswith("v1.pdf?expires=300")
    assert old.json()["filename"] == "cv.pdf"
    missing = api.get(f"/api/v1/resumes/{resume['id']}/download?version=9", headers=auth(alice))
    assert missing.status_code == 404


def test_rename_tag_primary_and_delete(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    first = upload(api, auth(alice), pdf_bytes())
    second = upload(api, auth(alice), pdf_bytes())
    patched = api.patch(
        f"/api/v1/resumes/{second['id']}",
        headers=auth(alice),
        json={"name": "Backend roles", "tags": ["backend", "Backend", "2026"]},
    ).json()
    assert patched["name"] == "Backend roles"
    assert patched["tags"] == ["backend", "2026"]

    api.post(f"/api/v1/resumes/{second['id']}/primary", headers=auth(alice))
    listed = api.get("/api/v1/resumes", headers=auth(alice)).json()
    assert [r["id"] for r in listed if r["is_default"]] == [second["id"]]

    deleted = api.delete(f"/api/v1/resumes/{second['id']}", headers=auth(alice))
    assert deleted.status_code == 204
    listed = api.get("/api/v1/resumes", headers=auth(alice)).json()
    assert [r["id"] for r in listed] == [first["id"]]
    assert listed[0]["is_default"] is True  # the remaining resume takes over
    assert all(second["id"] not in path for _, path in storage.objects)


def test_other_users_cannot_see_or_touch_a_resume(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser,
    storage: TokenAwareMemoryStorage,
) -> None:  # fmt: skip
    resume = upload(api, auth(alice), pdf_bytes())
    rid = resume["id"]
    assert api.get(f"/api/v1/resumes/{rid}", headers=auth(bob)).status_code == 404
    assert api.get(f"/api/v1/resumes/{rid}/download", headers=auth(bob)).status_code == 404
    assert api.delete(f"/api/v1/resumes/{rid}", headers=auth(bob)).status_code == 404
    assert (
        api.patch(f"/api/v1/resumes/{rid}", headers=auth(bob), json={"name": "x"}).status_code
        == 404
    )
    assert api.get("/api/v1/resumes", headers=auth(bob)).json() == []
    assert len(storage.objects) == 1


def test_facts_are_suggested_unverified_then_confirmed(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    resume = upload(api, auth(alice), pdf_bytes())
    suggested = api.post(f"/api/v1/resumes/{resume['id']}/facts", headers=auth(alice)).json()
    assert suggested["created"] >= 4
    assert all(f["verified"] is False for f in suggested["facts"])
    again = api.post(f"/api/v1/resumes/{resume['id']}/facts", headers=auth(alice)).json()
    assert again["created"] == 0  # no duplicates

    fact = suggested["facts"][0]
    confirmed = api.patch(
        f"/api/v1/profile/facts/{fact['id']}", headers=auth(alice), json={"verified": True}
    ).json()
    assert confirmed["verified"] is True
    typed = api.post(
        "/api/v1/profile/facts",
        headers=auth(alice),
        json={"category": "certification", "fact": "AWS Cloud Practitioner, 2025"},
    )
    assert typed.status_code == 201
    facts = api.get("/api/v1/profile/facts", headers=auth(alice)).json()
    assert len(facts) == suggested["created"] + 1
    assert api.delete(f"/api/v1/profile/facts/{fact['id']}", headers=auth(alice)).status_code == 204


def test_import_skills_into_profile(
    api: TestClient, auth: AuthHeaders, alice: DbUser, storage: TokenAwareMemoryStorage
) -> None:
    resume = upload(api, auth(alice), pdf_bytes())
    api.put("/api/v1/profile", headers=auth(alice), json={"programming_languages": ["python"]})
    bundle = api.post(f"/api/v1/profile/skills/import/{resume['id']}", headers=auth(alice)).json()
    profile = bundle["profile"]
    assert profile["programming_languages"] == ["python"]  # existing spelling kept, no duplicate
    assert {"FastAPI", "React"} <= set(profile["frameworks"])
    assert "PostgreSQL" in profile["tools"]


def test_analysis_without_ai_says_so_and_with_ai_stores_it(
    app: FastAPI, api: TestClient, auth: AuthHeaders, alice: DbUser,
    storage: TokenAwareMemoryStorage,
) -> None:  # fmt: skip
    resume = upload(api, auth(alice), pdf_bytes())
    app.dependency_overrides[get_optional_ai] = lambda: None
    plain = api.post(f"/api/v1/resumes/{resume['id']}/analyze", headers=auth(alice)).json()
    assert plain["analysis"]["ai_status"] == "not_configured"

    answer = {
        "summary": "CS student.",
        "strengths": ["Projects"],
        "improvements": ["Add dates"],
        "suitable_roles": ["Backend intern"],
        "keywords_to_consider": ["Kubernetes"],
    }
    provider = ScriptedProvider(answers=[json.dumps(answer)])
    app.dependency_overrides[get_optional_ai] = lambda: provider
    try:
        body = api.post(f"/api/v1/resumes/{resume['id']}/analyze", headers=auth(alice)).json()
    finally:
        app.dependency_overrides.pop(get_optional_ai, None)
    assert body["analysis"]["ai_status"] == "ok"
    assert body["analysis"]["ai"]["suitable_roles"] == ["Backend intern"]
    assert "Asha Verma" in provider.prompts[0][1]  # the resume text was the grounding
