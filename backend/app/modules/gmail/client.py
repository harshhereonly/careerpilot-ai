"""Google OAuth and the few Gmail API calls CareerPilot needs, behind a small interface."""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError

log = structlog.get_logger(__name__)

SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",  # to read replies in threads you started
)
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL, not a password
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://gmail.googleapis.com/gmail/v1/users/me"


class GmailError(AppError):
    status_code = 502
    code = "gmail_failed"
    default_message = "Gmail did not accept the request. Try again later."


class GmailAuthError(GmailError):
    code = "gmail_auth_failed"
    default_message = "Gmail access was revoked or expired. Reconnect Gmail."


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_in: int
    scope: str


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


class GmailGateway(Protocol):
    def authorization_url(self, state: str, code_challenge: str) -> str: ...
    def exchange(self, code: str, code_verifier: str) -> TokenSet: ...
    def refresh(self, refresh_token: str) -> TokenSet: ...
    def revoke(self, token: str) -> None: ...
    def profile_email(self, access_token: str) -> str: ...
    def send(self, access_token: str, raw: str, thread_id: str | None) -> tuple[str, str]: ...
    def message(self, access_token: str, message_id: str, fmt: str = "full") -> dict[str, Any]: ...
    def thread(self, access_token: str, thread_id: str) -> list[dict[str, Any]]: ...
    def search(self, access_token: str, query: str, limit: int = 20) -> list[str]: ...


class GoogleGmail:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        client: httpx.Client | None = None,
    ) -> None:
        self.client_id, self._secret, self.redirect_uri = client_id, client_secret, redirect_uri
        self._http = client or httpx.Client(timeout=30)

    def authorization_url(self, state: str, code_challenge: str) -> str:
        return (
            AUTH_URL
            + "?"
            + urlencode(
                {
                    "client_id": self.client_id,
                    "redirect_uri": self.redirect_uri,
                    "response_type": "code",
                    "scope": " ".join(SCOPES),
                    "access_type": "offline",
                    "prompt": "consent",
                    "include_granted_scopes": "true",
                    "state": state,
                    "code_challenge": code_challenge,
                    "code_challenge_method": "S256",
                }
            )
        )

    def _token(self, data: dict[str, str]) -> TokenSet:
        try:
            response = self._http.post(
                TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self._secret,
                    **data,
                },
            )
        except httpx.HTTPError as exc:
            raise GmailError("Could not reach Google.") from exc
        if response.status_code in (400, 401):
            raise GmailAuthError()
        if response.status_code >= 400:
            raise GmailError()
        body = response.json()
        return TokenSet(
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token"),
            expires_in=int(body.get("expires_in", 3600)),
            scope=body.get("scope", ""),
        )

    def exchange(self, code: str, code_verifier: str) -> TokenSet:
        return self._token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": self.redirect_uri,
            }
        )

    def refresh(self, refresh_token: str) -> TokenSet:
        return self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def revoke(self, token: str) -> None:
        try:
            self._http.post(REVOKE_URL, data={"token": token})
        except httpx.HTTPError:
            log.warning("gmail_revoke_failed")  # the token is deleted locally either way

    def _call(self, method: str, url: str, token: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._http.request(
                method, url, headers={"Authorization": f"Bearer {token}"}, **kwargs
            )
        except httpx.HTTPError as exc:
            raise GmailError("Could not reach Gmail.") from exc
        if response.status_code == 401:
            raise GmailAuthError()
        if response.status_code == 429:
            raise GmailError(
                "Gmail's sending limit was reached. Try again later.", code="gmail_rate_limited"
            )
        if response.status_code >= 400:
            log.warning("gmail_http_error", status=response.status_code)
            raise GmailError()
        body: dict[str, Any] = response.json()
        return body

    def profile_email(self, access_token: str) -> str:
        return str(self._call("GET", f"{API}/profile", access_token)["emailAddress"]).lower()

    def send(self, access_token: str, raw: str, thread_id: str | None) -> tuple[str, str]:
        payload: dict[str, Any] = {"raw": raw}
        if thread_id:
            payload["threadId"] = thread_id
        body = self._call("POST", f"{API}/messages/send", access_token, json=payload)
        return str(body["id"]), str(body["threadId"])

    def message(self, access_token: str, message_id: str, fmt: str = "full") -> dict[str, Any]:
        return self._call(
            "GET", f"{API}/messages/{message_id}", access_token, params={"format": fmt}
        )

    def thread(self, access_token: str, thread_id: str) -> list[dict[str, Any]]:
        body = self._call(
            "GET", f"{API}/threads/{thread_id}", access_token, params={"format": "full"}
        )
        return list(body.get("messages") or [])

    def search(self, access_token: str, query: str, limit: int = 20) -> list[str]:
        body = self._call(
            "GET", f"{API}/messages", access_token, params={"q": query, "maxResults": limit}
        )
        return [str(m["id"]) for m in body.get("messages") or []]


def gmail_configured() -> bool:
    s = get_settings()
    return bool(
        s.google_oauth_client_id
        and s.google_oauth_client_secret.get_secret_value()
        and s.google_oauth_redirect_uri
    )


def get_gmail() -> GmailGateway:
    s = get_settings()
    if not gmail_configured():
        raise ServiceUnavailableError(
            "Gmail is not configured. Set GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET and "
            "GOOGLE_OAUTH_REDIRECT_URI on the server.",
            code="gmail_not_configured",
        )
    return GoogleGmail(
        s.google_oauth_client_id,
        s.google_oauth_client_secret.get_secret_value(),
        s.google_oauth_redirect_uri,
    )
