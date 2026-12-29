"""Hunter, Tavily and Serper clients against canned HTTP answers, plus CSV column mapping."""

import json

import httpx
import pytest

from app.modules.contacts.service import map_columns, split_name
from app.modules.email_discovery.providers import (
    EmailLookupError,
    HunterProvider,
    map_hunter_status,
)
from app.modules.research.providers import SearchError, SerperProvider, TavilyProvider
from app.modules.research.service import _cited


def client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


@pytest.mark.parametrize(
    ("status", "result", "expected"),
    [
        ("valid", "deliverable", "verified"),
        ("accept_all", "risky", "likely_valid"),
        ("invalid", "undeliverable", "invalid"),
        ("disposable", "deliverable", "invalid"),
        ("webmail", "deliverable", "verified"),
        ("webmail", "risky", "unverified"),
        ("unknown", None, "unknown"),
        (None, "undeliverable", "invalid"),
    ],
)
def test_hunter_states_map_to_plan_states(status: str, result: str, expected: str) -> None:
    assert map_hunter_status(status, result) == expected


def test_hunter_sends_key_in_header_and_maps_results() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("domain-search"):
            return httpx.Response(200, json={"data": {"organization": "Acme", "emails": [
                {"value": "Ana@Acme.test", "first_name": "Ana", "last_name": "Diaz",
                 "position": "Recruiter", "confidence": 93, "sources": [{}, {}],
                 "verification": {"status": "valid"}},
                {"value": "info@acme.test", "confidence": 50},
            ]}})  # fmt: skip
        if request.url.path.endswith("email-finder"):
            return httpx.Response(200, json={"data": {"email": "ben@acme.test", "score": 71}})
        return httpx.Response(200, json={"data": {"status": "accept_all", "result": "risky",
                                                  "score": 60}})  # fmt: skip

    hunter = HunterProvider("key-123", client(httpx.MockTransport(handler)))
    organization, found = hunter.domain_search("acme.test", 10)
    assert organization == "Acme"
    assert [(c.email, c.status, c.source_count) for c in found] == [
        ("ana@acme.test", "verified", 2), ("info@acme.test", "unverified", 0)
    ]  # fmt: skip
    candidate = hunter.find("Ben", "Ode", "acme.test")
    assert candidate is not None
    assert candidate.email == "ben@acme.test"
    assert candidate.confidence == 71
    assert hunter.verify("ben@acme.test").status == "likely_valid"
    assert all(r.headers["X-API-KEY"] == "key-123" for r in seen)
    assert all("key-123" not in str(r.url) for r in seen)  # never in URLs or logs


def test_hunter_errors_are_explained() -> None:
    for code, expected in (
        (401, "lookup_auth_failed"),
        (429, "lookup_quota"),
        (500, "lookup_failed"),
    ):
        hunter = HunterProvider(
            "k", client(httpx.MockTransport(lambda _r, c=code: httpx.Response(c)))
        )
        with pytest.raises(EmailLookupError) as info:
            hunter.verify("a@b.test")
        assert info.value.code == expected
    missing = HunterProvider("k", client(httpx.MockTransport(lambda _r: httpx.Response(404))))
    assert missing.find("A", "B", "b.test") is None


def test_search_providers_keep_urls_and_dates() -> None:
    def tavily(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer tv"
        assert json.loads(request.content)["max_results"] == 3
        return httpx.Response(200, json={"results": [
            {"title": "Acme raises", "url": "https://news.test/a", "content": "Acme raised.",
             "published_date": "2026-11-02"},
        ]})  # fmt: skip

    hits = TavilyProvider("tv", client(httpx.MockTransport(tavily))).search("acme", 3)
    assert (hits[0].url, hits[0].published) == ("https://news.test/a", "2026-11-02")

    def serper(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-API-KEY"] == "sp"
        return httpx.Response(200, json={"organic": [
            {"title": "Acme", "link": "https://acme.test", "snippet": "We build."}]})  # fmt: skip

    assert SerperProvider("sp", client(httpx.MockTransport(serper))).search("a", 5)[0].url == (
        "https://acme.test"
    )
    broken = TavilyProvider("x", client(httpx.MockTransport(lambda _r: httpx.Response(401))))
    with pytest.raises(SearchError):
        broken.search("a", 1)


def test_summaries_drop_uncited_or_invented_references() -> None:
    items = [
        {"text": "Acme builds rockets.", "sources": [1]},
        {"text": "Acme is hiring 500 people.", "sources": []},
        {"text": "Acme won an award.", "sources": [9]},
        {"text": "  ", "sources": [1]},
        "not a dict",
        {"text": "Acme has an office in Pune.", "sources": [2, 2, 1, "x"]},
    ]
    assert _cited(items, 2) == [
        {"text": "Acme builds rockets.", "sources": [1]},
        {"text": "Acme has an office in Pune.", "sources": [1, 2]},
    ]
    assert _cited(None, 2) == []


def test_csv_columns_and_names() -> None:
    mapping = map_columns(
        ["Name", "E-mail", "Job Title", "Company", "LinkedIn", "Favourite colour"]
    )
    assert mapping == {"Name": "full_name", "E-mail": "email", "Job Title": "title",
                       "Company": "company_name", "LinkedIn": "profile_url"}  # fmt: skip
    assert split_name("Ana Maria Diaz") == ("Ana Maria", "Diaz")
    assert split_name("Prince") == ("Prince", None)
