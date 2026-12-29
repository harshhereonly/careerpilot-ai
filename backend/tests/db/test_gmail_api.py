"""Phase 15: Gmail connection, sending approved emails only, reply sync and follow-ups."""

import base64
import email
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from app.core.ai import ScriptedProvider, get_ai
from app.core.config import get_settings
from app.models import FollowUpTask, IntegrationSecret
from app.modules.gmail.client import TokenSet, get_gmail
from tests.db.conftest import AuthHeaders, DbUser
from tests.db.test_writing_api import EMAIL_ANSWER, setup_candidate

V1 = "/api/v1"


class FakeGmail:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.threads: dict[str, list[dict[str, Any]]] = {}
        self.revoked: list[str] = []
        self.refreshes = 0

    def authorization_url(self, state: str, code_challenge: str) -> str:
        return f"https://accounts.example/auth?state={state}&code_challenge={code_challenge}"

    def exchange(self, code: str, code_verifier: str) -> TokenSet:
        assert code == "good-code"
        assert len(code_verifier) > 40
        return TokenSet(
            "access-1",
            "refresh-1",
            3600,
            "openid email "
            "https://www.googleapis.com/auth/gmail.send "
            "https://www.googleapis.com/auth/gmail.readonly",
        )

    def refresh(self, refresh_token: str) -> TokenSet:
        self.refreshes += 1
        return TokenSet("access-2", None, 3600, "")

    def revoke(self, token: str) -> None:
        self.revoked.append(token)

    def profile_email(self, access_token: str) -> str:
        return "ravi@gmail.com"

    def send(self, access_token: str, raw: str, thread_id: str | None) -> tuple[str, str]:
        message = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        thread = thread_id or f"thread-{len(self.sent) + 1}"
        self.sent.append({"token": access_token, "thread": thread_id, "message": message})
        return f"msg-{len(self.sent)}", thread

    def message(self, access_token: str, message_id: str, fmt: str = "full") -> dict[str, Any]:
        raise AssertionError("not used")

    def thread(self, access_token: str, thread_id: str) -> list[dict[str, Any]]:
        return self.threads.get(thread_id, [])

    def search(self, access_token: str, query: str, limit: int = 20) -> list[str]:
        return []


def reply(gmail_id: str, sender: str, subject: str, body: str) -> dict[str, Any]:
    data = base64.urlsafe_b64encode(body.encode()).decode()
    return {
        "id": gmail_id,
        "labelIds": ["INBOX"],
        "internalDate": str(int(datetime.now(UTC).timestamp() * 1000)),
        "payload": {
            "mimeType": "text/plain",
            "body": {"data": data},
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
                {"name": "Message-ID", "value": f"<{gmail_id}@acme.io>"},
            ],
        },
    }


@pytest.fixture
def gmail(app: FastAPI, api: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGmail]:
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("CRON_SECRET", "cron-test-secret")
    get_settings.cache_clear()
    fake = FakeGmail()
    app.dependency_overrides[get_gmail] = lambda: fake
    provider = ScriptedProvider([])
    app.dependency_overrides[get_ai] = lambda: provider
    fake.ai = provider  # type: ignore[attr-defined]
    yield fake
    app.dependency_overrides.pop(get_gmail, None)
    app.dependency_overrides.pop(get_ai, None)


def connect(api: TestClient, headers: dict[str, str]) -> None:
    url = api.post(f"{V1}/gmail/connect", headers=headers).json()["authorization_url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    done = api.get(
        f"{V1}/gmail/callback", params={"code": "good-code", "state": state}, follow_redirects=False
    )
    assert done.status_code == 303
    assert done.headers["location"].endswith("/gmail?connected=1")


def approved_draft(api: TestClient, headers: dict[str, str], gmail: FakeGmail) -> dict[str, Any]:
    contact = setup_candidate(api, headers)
    gmail.ai.answers.append(json.dumps(EMAIL_ANSWER))  # type: ignore[attr-defined]
    draft = api.post(
        f"{V1}/email-drafts/generate", headers=headers, json={"contact_id": contact["id"]}
    ).json()
    api.post(f"{V1}/email-drafts/{draft['id']}/submit", headers=headers)
    approved = api.post(
        f"{V1}/email-drafts/{draft['id']}/approve",
        headers=headers,
        json={"version": draft["version"], "confirm": True},
    )
    assert approved.status_code == 200, approved.text
    return dict(approved.json())


def test_connect_stores_tokens_encrypted_and_states_are_single_use(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, gmail: FakeGmail, engine: Engine
) -> None:
    a = auth(alice)
    before = api.get(f"{V1}/gmail/status", headers=a).json()
    assert before["status"] == "disconnected"
    url = api.post(f"{V1}/gmail/connect", headers=a).json()["authorization_url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    assert (
        api.get(
            f"{V1}/gmail/callback",
            params={"code": "good-code", "state": "forged"},
            follow_redirects=False,
        )
        .headers["location"]
        .endswith("error=bad_state")
    )
    ok = api.get(
        f"{V1}/gmail/callback", params={"code": "good-code", "state": state}, follow_redirects=False
    )
    assert ok.headers["location"].endswith("connected=1")
    again = api.get(
        f"{V1}/gmail/callback", params={"code": "good-code", "state": state}, follow_redirects=False
    )
    assert again.headers["location"].endswith("error=bad_state")

    status = api.get(f"{V1}/gmail/status", headers=a).json()
    assert (status["status"], status["email"]) == ("connected", "ravi@gmail.com")
    assert api.get(f"{V1}/gmail/status", headers=auth(bob)).json()["status"] == "disconnected"
    with Session(engine) as db:
        payload = db.scalars(select(IntegrationSecret.encrypted_payload)).one()
        assert b"refresh-1" not in payload
        assert b"access-1" not in payload
    # The client-facing role cannot read the secrets table at all.
    with Session(engine) as db:
        privileges = db.execute(
            text("SELECT has_table_privilege('authenticated', 'integration_secrets', 'SELECT')")
        ).scalar()
        assert privileges is False

    api.post(f"{V1}/gmail/disconnect", headers=a)
    assert gmail.revoked == ["refresh-1"]
    with Session(engine) as db:
        assert db.scalars(select(IntegrationSecret)).all() == []


def test_only_approved_drafts_send_and_follow_ups_need_review(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, gmail: FakeGmail, engine: Engine
) -> None:
    a = auth(alice)
    contact = setup_candidate(api, a)
    gmail.ai.answers.append(json.dumps(EMAIL_ANSWER))  # type: ignore[attr-defined]
    draft = api.post(
        f"{V1}/email-drafts/generate", headers=a, json={"contact_id": contact["id"]}
    ).json()
    connect(api, a)

    not_approved = api.post(f"{V1}/email-drafts/{draft['id']}/send", headers=a, json={"version": 1})
    assert not_approved.json()["error"]["code"] == "not_approved"
    assert gmail.sent == []

    api.post(f"{V1}/email-drafts/{draft['id']}/submit", headers=a)
    approved = api.post(
        f"{V1}/email-drafts/{draft['id']}/approve",
        headers=a,
        json={"version": draft["version"], "confirm": True},
    ).json()
    other = api.post(
        f"{V1}/email-drafts/{draft['id']}/send",
        headers=auth(bob),
        json={"version": approved["version"]},
    )
    assert other.status_code == 404
    stale = api.post(
        f"{V1}/email-drafts/{draft['id']}/send",
        headers=a,
        json={"version": approved["version"] + 1},
    )
    assert stale.json()["error"]["code"] == "version_changed"

    sent = api.post(
        f"{V1}/email-drafts/{draft['id']}/send", headers=a, json={"version": approved["version"]}
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"
    assert len(gmail.sent) == 1
    message = gmail.sent[0]["message"]
    assert message["To"] == "ana@acme.io"
    assert message.get_content_type() == "text/plain"
    again = api.post(
        f"{V1}/email-drafts/{draft['id']}/send", headers=a, json={"version": approved["version"]}
    )
    assert again.json()["error"]["code"] == "not_approved"
    assert len(gmail.sent) == 1

    conversations = api.get(f"{V1}/conversations", headers=a).json()
    assert len(conversations) == 1
    convo = conversations[0]
    assert convo["message_count"] == 1
    due = datetime.fromisoformat(convo["next_follow_up_at"])
    assert due.weekday() < 5
    assert due - datetime.now(UTC) > timedelta(days=6)
    assert api.get(f"{V1}/conversations", headers=auth(bob)).json() == []

    # The follow-up comes due: it becomes a draft waiting for review. Nothing is sent.
    with Session(engine) as db:
        db.execute(update(FollowUpTask).values(due_at=datetime.now(UTC) - timedelta(hours=1)))
        db.commit()
    counts = api.post(f"{V1}/follow-ups/prepare", headers=a).json()
    assert counts == {"drafted": 1, "cancelled": 0}
    assert len(gmail.sent) == 1
    queue = api.get(f"{V1}/review-queue", headers=a).json()
    follow = next(d for d in queue if d["kind"] == "follow_up")
    assert follow["subject"].startswith("Re: ")
    assert follow["status"] == "pending_review"
    blocked = api.post(
        f"{V1}/email-drafts/{follow['id']}/send", headers=a, json={"version": follow["version"]}
    )
    assert blocked.json()["error"]["code"] == "not_approved"

    approve = api.post(
        f"{V1}/email-drafts/{follow['id']}/approve",
        headers=a,
        json={"version": follow["version"], "confirm": True},
    )
    assert approve.status_code == 200, approve.text
    api.post(
        f"{V1}/email-drafts/{follow['id']}/send", headers=a, json={"version": follow["version"]}
    )
    assert len(gmail.sent) == 2
    assert gmail.sent[1]["thread"] == "thread-1"  # threaded in the same conversation
    assert gmail.sent[1]["message"]["In-Reply-To"] == gmail.sent[0]["message"]["Message-ID"]
    detail = api.get(f"{V1}/conversations/{convo['id']}", headers=a).json()
    assert [f["status"] for f in detail["follow_ups"]] == ["done", "pending"]

    # A reply stops everything that is still scheduled.
    gmail.threads["thread-1"] = [
        reply(
            "in-1",
            "Ana <ana@acme.io>",
            "Re: Internship at Acme",
            "Happy to chat! Does Tuesday work?\n\nOn Mon Ravi wrote:\n> hi",
        )
    ]
    synced = api.post(f"{V1}/gmail/sync", headers=a).json()
    assert synced["new_replies"] == 1
    detail = api.get(f"{V1}/conversations/{convo['id']}", headers=a).json()
    assert detail["status"] == "replied"
    assert detail["last_classification"] == "positive"
    assert detail["follow_ups"][-1] | {"due_at": None} == {
        "sequence": 2,
        "due_at": None,
        "status": "cancelled",
        "cancel_reason": "reply",
        "draft_id": None,
    }
    assert api.post(f"{V1}/gmail/sync", headers=a).json()["new_replies"] == 0  # no duplicates


def test_unsubscribe_reply_suppresses_and_daily_limit(
    api: TestClient, auth: AuthHeaders, alice: DbUser, gmail: FakeGmail
) -> None:
    a = auth(alice)
    connect(api, a)
    draft = approved_draft(api, a, gmail)
    api.put(f"{V1}/gmail/settings", headers=a, json={"sending_paused": True})
    paused = api.post(
        f"{V1}/email-drafts/{draft['id']}/send", headers=a, json={"version": draft["version"]}
    )
    assert paused.json()["error"]["code"] == "sending_paused"
    api.put(
        f"{V1}/gmail/settings", headers=a, json={"sending_paused": False, "daily_send_limit": 1}
    )
    assert api.put(f"{V1}/gmail/settings", headers=a, json={"max_follow_ups": 3}).status_code == 422
    assert (
        api.post(
            f"{V1}/email-drafts/{draft['id']}/send", headers=a, json={"version": draft["version"]}
        ).status_code
        == 200
    )
    assert api.get(f"{V1}/gmail/status", headers=a).json()["sent_today"] == 1

    gmail.threads["thread-1"] = [
        reply("in-9", "ana@acme.io", "Re: hi", "Please remove me from your list.")
    ]
    api.post(f"{V1}/gmail/sync", headers=a)
    contact = api.get(f"{V1}/contacts/{draft['contact_id']}", headers=a).json()
    assert contact["status"] == "do_not_contact"
    suppression = api.get(f"{V1}/suppression", headers=a).json()
    assert any(s["email"] == "ana@acme.io" and s["reason"] == "opt_out" for s in suppression)
    assert api.get(f"{V1}/follow-ups", headers=a).json()[0]["cancel_reason"] == "unsubscribe"


def test_cron_sync_needs_the_secret(api: TestClient, gmail: FakeGmail) -> None:
    assert api.post(f"{V1}/gmail/sync-all").status_code == 401
    assert api.post(f"{V1}/gmail/sync-all", headers={"X-Cron-Secret": "wrong"}).status_code == 401
    assert (
        api.post(f"{V1}/gmail/sync-all", headers={"X-Cron-Secret": "cron-test-secret"}).status_code
        == 202
    )
