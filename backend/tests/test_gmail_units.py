import base64
import email
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.core import crypto
from app.core.config import get_settings
from app.modules.gmail import classify, mime
from app.modules.gmail.client import GmailAuthError, GoogleGmail, pkce_pair
from app.modules.gmail.service import add_business_days


@pytest.mark.parametrize(
    ("sender", "subject", "text", "expected"),
    [
        ("mailer-daemon@googlemail.com", "Delivery Status Notification (Failure)", "", "bounce"),
        ("ana@acme.io", "Re: Internship", "Please remove me from your list.", "unsubscribe"),
        ("ana@acme.io", "Automatic reply: Internship", "I am out of the office.", "out_of_office"),
        ("ana@acme.io", "Re: hi", "Unfortunately we have no openings right now.", "negative"),
        ("ana@acme.io", "Re: hi", "Please reach out to Ben, our recruiter.", "referral"),
        ("ana@acme.io", "Re: hi", "Happy to chat! Does Tuesday work?", "positive"),
        ("ana@acme.io", "Re: hi", "Thanks for your note.", "other"),
    ],
)
def test_classification(sender: str, subject: str, text: str, expected: str) -> None:
    assert classify.classify(sender, subject, text)[0] == expected


def test_mime_round_trip_is_plain_text_and_threads() -> None:
    raw, message_id = mime.build_raw(
        sender="me@gmail.com",
        sender_name="Ravi Kumar",
        to="ana@acme.io",
        subject="Re: Internship \u2014 hello",
        body="Hi Ana,\n\nThanks!",
        in_reply_to="<abc@acme.io>",
    )
    parsed = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    assert parsed["To"] == "ana@acme.io"
    assert parsed["In-Reply-To"] == "<abc@acme.io>"
    assert parsed["Message-ID"] == message_id
    assert parsed.get_content_type() == "text/plain"
    assert "<img" not in raw  # no tracking pixels: there is no HTML at all

    encoded = base64.urlsafe_b64encode(b"Sounds good.\n\nOn Mon, Ana wrote:\n> old text").decode()
    gmail_message = {
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "From", "value": "Ana <ANA@acme.io>"}],
            "parts": [{"mimeType": "text/plain", "body": {"data": encoded}}],
        }
    }
    assert mime.address(mime.header(gmail_message, "from")) == "ana@acme.io"
    assert mime.new_part_of_reply(mime.body_text(gmail_message)) == "Sounds good."


def test_business_days_skip_weekends() -> None:
    friday = datetime(2026, 12, 25, 10, tzinfo=UTC)
    assert add_business_days(friday, 5) == datetime(2027, 1, 1, 10, tzinfo=UTC)
    assert add_business_days(friday, 1).weekday() == 0


def test_encryption_round_trip_and_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    monkeypatch.setattr(get_settings(), "secrets_encryption_key", SecretStr(old))
    token = crypto.encrypt_json({"refresh_token": "r"})
    assert b"refresh_token" not in token
    monkeypatch.setattr(get_settings(), "secrets_encryption_key", SecretStr(f"{new},{old}"))
    assert crypto.decrypt_json(token) == {"refresh_token": "r"}


def test_google_client_uses_pkce_offline_access_and_minimal_scopes() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/token":
            body = parse_qs(request.content.decode())
            if body["grant_type"] == ["refresh_token"]:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={
                    "access_token": "at",
                    "refresh_token": "rt",
                    "expires_in": 3599,
                    "scope": "openid",
                },
            )
        return httpx.Response(200, json={"id": "m1", "threadId": "t1"})

    google = GoogleGmail(
        "cid", "secret", "https://api.test/cb", httpx.Client(transport=httpx.MockTransport(handler))
    )
    verifier, challenge = pkce_pair()
    query = parse_qs(urlsplit(google.authorization_url("st", challenge)).query)
    assert query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]
    assert "https://mail.google.com/" not in query["scope"][0]  # never full mailbox access
    assert "gmail.send" in query["scope"][0]
    tokens = google.exchange("code", verifier)
    assert (tokens.access_token, tokens.refresh_token) == ("at", "rt")
    assert parse_qs(seen[0].content.decode())["code_verifier"] == [verifier]
    assert google.send("at", "raw", "t0") == ("m1", "t1")
    assert seen[1].headers["Authorization"] == "Bearer at"
    with pytest.raises(GmailAuthError):
        google.refresh("bad")
