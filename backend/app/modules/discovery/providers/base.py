"""The provider interface every opportunity source implements, plus a polite HTTP helper."""

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

import httpx
import structlog

from app.core.config import Settings

log = structlog.get_logger(__name__)
USER_AGENT = "CareerPilotAI/1.0 (job discovery; respects source terms)"


class ProviderError(Exception):
    """A source failed in a way that should mark its run as failed (not crash the whole run)."""


class ProviderNotConfigured(ProviderError):
    """The source needs settings (keys, board names) that are not set. The run is skipped."""


@dataclass
class RawListing:
    """A listing as a source describes it, before normalization."""

    source: str
    external_id: str
    title: str
    company_name: str
    apply_url: str
    description: str | None = None  # may be HTML
    location: str | None = None
    country: str | None = None
    company_domain: str | None = None
    company_logo_url: str | None = None
    source_url: str | None = None
    posted_at: datetime | None = None
    deadline: datetime | None = None
    type_hints: list[str] = field(default_factory=list)
    remote: bool | None = None
    work_mode_hint: str | None = None
    tags: list[str] = field(default_factory=list)
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_period: str | None = None


class Provider(Protocol):
    name: str
    attribution: str

    def fetch(self, http: "PoliteClient", settings: Settings) -> Iterator[RawListing]: ...


class PoliteClient:
    """GET JSON with a timeout, a minimum gap between requests, and retries on 429/5xx."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        min_interval: float = 1.0,
        retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client or httpx.Client(
            timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._min_interval = min_interval
        self._retries = retries
        self._sleep = sleep
        self._last = 0.0
        self.requests = 0

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        attempt = 0
        while True:
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            try:
                response = self._client.get(url, params=params)
            except httpx.HTTPError as exc:
                if attempt >= self._retries:
                    raise ProviderError(f"Could not reach {httpx.URL(url).host}") from exc
                attempt += 1
                self._sleep(2**attempt)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt >= self._retries:
                    raise ProviderError(f"{httpx.URL(url).host} answered {response.status_code}")
                attempt += 1
                retry_after = response.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.isdigit() else 2**attempt
                self._sleep(min(delay, 60))
                continue
            if response.status_code == 404:
                raise ProviderError(f"Not found: {url}")
            if response.status_code >= 400:
                raise ProviderError(f"{httpx.URL(url).host} answered {response.status_code}")
            try:
                return response.json()
            except ValueError as exc:
                raise ProviderError(f"{httpx.URL(url).host} sent invalid JSON") from exc


def parse_datetime(value: Any) -> datetime | None:
    from datetime import UTC

    if value in (None, ""):
        return None
    try:
        if isinstance(value, int | float):
            seconds = value / 1000 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(seconds, tz=UTC)
        text = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        return None
