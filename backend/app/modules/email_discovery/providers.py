"""Email finding and verification providers. Hunter.io first; others plug in behind EmailFinder."""

from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError

log = structlog.get_logger(__name__)


class EmailLookupError(AppError):
    status_code = 502
    code = "lookup_failed"
    default_message = "The email lookup provider did not answer. Try again later."


@dataclass
class Candidate:
    email: str
    first_name: str | None = None
    last_name: str | None = None
    position: str | None = None
    confidence: int | None = None
    status: str = "unverified"  # mapped to our statuses
    source_count: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Verification:
    email: str
    status: str
    score: float | None
    raw: dict[str, Any]


class EmailFinder(Protocol):
    name: str

    def domain_search(self, domain: str, limit: int) -> tuple[str | None, list[Candidate]]: ...
    def find(self, first_name: str, last_name: str, domain: str) -> Candidate | None: ...
    def verify(self, email: str) -> Verification: ...


def map_hunter_status(status: str | None, result: str | None = None) -> str:
    """Hunter's verifier states -> the plan's: verified, likely_valid, unverified, invalid, unknown.

    'accept_all' servers accept every address, so a pass there is only "likely valid".
    Disposable addresses are treated as invalid: they must never be emailed.
    """
    if status == "valid":
        return "verified"
    if status in ("invalid", "disposable"):
        return "invalid"
    if status == "accept_all":
        return "likely_valid"
    if status == "webmail":
        return "verified" if result == "deliverable" else "unverified"
    if result == "undeliverable":
        return "invalid"
    return "unknown"


class HunterProvider:
    name = "hunter"
    base_url = "https://api.hunter.io/v2"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.Client(timeout=30)

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.get(
                f"{self.base_url}/{path}", params=params, headers={"X-API-KEY": self._key}
            )
        except httpx.HTTPError as exc:
            raise EmailLookupError() from exc
        if response.status_code == 401:
            raise EmailLookupError("Hunter rejected the API key.", code="lookup_auth_failed")
        if response.status_code in (403, 429):
            raise EmailLookupError(
                "Hunter's rate limit or plan quota was reached.", code="lookup_quota"
            )
        if response.status_code == 202:
            return {"data": {"status": "unknown", "result": None, "pending": True}}
        if response.status_code == 404:
            return {"data": None}
        if response.status_code >= 400:
            log.warning("hunter_http_error", status=response.status_code)
            raise EmailLookupError()
        body: dict[str, Any] = response.json()
        return body

    @staticmethod
    def _candidate(item: dict[str, Any], email_key: str = "value") -> Candidate:
        verification = item.get("verification") or {}
        return Candidate(
            email=str(item.get(email_key) or "").lower(),
            first_name=item.get("first_name"),
            last_name=item.get("last_name"),
            position=item.get("position"),
            confidence=item.get("confidence") or item.get("score"),
            status=map_hunter_status(verification.get("status"))
            if verification.get("status") else "unverified",
            source_count=len(item.get("sources") or []),
            raw={k: item.get(k) for k in ("type", "department", "seniority", "linkedin")
                 if item.get(k)},
        )  # fmt: skip

    def domain_search(self, domain: str, limit: int) -> tuple[str | None, list[Candidate]]:
        data = self._get("domain-search", {"domain": domain, "limit": limit}).get("data") or {}
        emails = [self._candidate(e) for e in data.get("emails") or [] if e.get("value")]
        return data.get("organization"), emails

    def find(self, first_name: str, last_name: str, domain: str) -> Candidate | None:
        data = self._get("email-finder", {"domain": domain, "first_name": first_name,
                                          "last_name": last_name}).get("data")  # fmt: skip
        if not data or not data.get("email"):
            return None
        return self._candidate(data, email_key="email")

    def verify(self, email: str) -> Verification:
        data = self._get("email-verifier", {"email": email}).get("data") or {}
        return Verification(
            email=email,
            status=map_hunter_status(data.get("status"), data.get("result")),
            score=data.get("score"),
            raw={k: data.get(k) for k in ("status", "result", "score", "accept_all", "webmail",
                                          "disposable", "mx_records", "smtp_check", "pending")
                 if k in data},
        )  # fmt: skip


def finder_configured() -> bool:
    return bool(get_settings().hunter_api_key.get_secret_value())


def get_finder() -> EmailFinder:
    key = get_settings().hunter_api_key.get_secret_value()
    if not key:
        raise ServiceUnavailableError(
            "Email discovery is not configured. Set HUNTER_API_KEY on the server.",
            code="lookup_not_configured",
        )
    return HunterProvider(key)
