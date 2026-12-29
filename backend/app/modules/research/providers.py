"""Web search providers for company research (Tavily or Serper). Results keep their URLs."""

from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError

log = structlog.get_logger(__name__)


class SearchError(AppError):
    status_code = 502
    code = "search_failed"
    default_message = "The search provider did not answer. Try again later."


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str
    published: str | None = None


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, max_results: int) -> list[SearchHit]: ...


def _raise_for(provider: str, response: httpx.Response) -> None:
    if response.status_code in (401, 403):
        raise SearchError(f"{provider} rejected the API key.", code="search_auth_failed")
    if response.status_code in (429, 432, 433):
        raise SearchError(f"{provider}'s rate limit or quota was reached.", code="search_quota")
    if response.status_code >= 400:
        log.warning("search_http_error", provider=provider, status=response.status_code)
        raise SearchError()


class TavilyProvider:
    name = "tavily"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.Client(timeout=30)

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        try:
            response = self._client.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {self._key}"},
                json={"query": query, "max_results": max_results, "search_depth": "basic",
                      "include_answer": False},
            )  # fmt: skip
        except httpx.HTTPError as exc:
            raise SearchError() from exc
        _raise_for("Tavily", response)
        results: list[dict[str, Any]] = response.json().get("results") or []
        return [
            SearchHit(title=r.get("title") or r["url"], url=r["url"],
                      snippet=(r.get("content") or "")[:1200], published=r.get("published_date"))
            for r in results if r.get("url")
        ]  # fmt: skip


class SerperProvider:
    name = "serper"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.Client(timeout=30)

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        try:
            response = self._client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self._key},
                json={"q": query, "num": max_results},
            )
        except httpx.HTTPError as exc:
            raise SearchError() from exc
        _raise_for("Serper", response)
        organic: list[dict[str, Any]] = response.json().get("organic") or []
        return [
            SearchHit(title=r.get("title") or r["link"], url=r["link"],
                      snippet=(r.get("snippet") or "")[:1200], published=r.get("date"))
            for r in organic[:max_results] if r.get("link")
        ]  # fmt: skip


def search_configured() -> str | None:
    settings = get_settings()
    if settings.tavily_api_key.get_secret_value():
        return "tavily"
    if settings.serper_api_key.get_secret_value():
        return "serper"
    return None


def get_search() -> SearchProvider:
    settings = get_settings()
    if key := settings.tavily_api_key.get_secret_value():
        return TavilyProvider(key)
    if key := settings.serper_api_key.get_secret_value():
        return SerperProvider(key)
    raise ServiceUnavailableError(
        "Company research is not configured. Set TAVILY_API_KEY or SERPER_API_KEY on the server.",
        code="research_not_configured",
    )
