import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.modules.discovery.normalize import normalize
from app.modules.discovery.providers.base import PoliteClient, ProviderError, ProviderNotConfigured
from app.modules.discovery.providers.sources import PROVIDERS
from tests.discovery_fakes import fake_http


def settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "greenhouse_boards": ["initech", "missing-board"],
        "lever_companies": ["hooli"],
        "adzuna_app_id": "id",
        "adzuna_app_key": SecretStr("key"),
        "adzuna_queries": ["intern"],
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("source", "count"), [("remotive", 2), ("arbeitnow", 1), ("greenhouse", 1), ("lever", 1),
                          ("adzuna", 1)]
)  # fmt: skip
def test_each_source_maps_its_api(source: str, count: int) -> None:
    listings = list(PROVIDERS[source].fetch(fake_http(), settings()))
    assert len(listings) == count
    for raw in listings:
        assert raw.source == source
        assert raw.title
        assert raw.company_name
        assert raw.external_id
        assert raw.apply_url.startswith("https://")


def test_normalized_values_from_real_shapes() -> None:
    remotive = list(PROVIDERS["remotive"].fetch(fake_http(), settings()))
    intern = normalize(remotive[0], "Source: Remotive", None).values
    assert intern["employment_type"] == "internship"
    assert intern["work_mode"] == "remote"
    assert intern["experience_level"] == "fresher"
    assert intern["duration_months"] == 6
    assert {"Python", "FastAPI", "PostgreSQL"} <= set(intern["skills"])
    assert "<" not in (intern["description"] or "")
    senior = normalize(remotive[1], "Source: Remotive", None).values
    assert senior["employment_type"] == "full_time"
    assert senior["experience_level"] == "senior"

    greenhouse = normalize(
        list(PROVIDERS["greenhouse"].fetch(fake_http(), settings()))[0], "", None
    )
    assert "Bachelor's degree" in (greenhouse.values["description"] or "")
    assert greenhouse.values["employment_type"] == "internship"

    lever = normalize(list(PROVIDERS["lever"].fetch(fake_http(), settings()))[0], "", None).values
    assert lever["salary_min"] == 90000
    assert lever["salary_period"] == "year"
    assert lever["work_mode"] == "remote"


def test_estimated_adzuna_salaries_are_not_shown_as_real() -> None:
    [raw] = list(PROVIDERS["adzuna"].fetch(fake_http(), settings()))
    assert raw.salary_min is None
    assert raw.salary_max is None


def test_sources_needing_settings_say_so() -> None:
    empty = settings(greenhouse_boards=[], lever_companies=[], adzuna_app_id="")
    for name in ("greenhouse", "lever", "adzuna"):
        with pytest.raises(ProviderNotConfigured):
            list(PROVIDERS[name].fetch(fake_http(), empty))


def test_polite_client_retries_then_gives_up() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"ok": True})

    client = PoliteClient(httpx.Client(transport=httpx.MockTransport(flaky)), min_interval=0,
                          sleep=sleeps.append)  # fmt: skip
    assert client.get_json("https://example.test/x") == {"ok": True}
    assert sleeps == [2.0, 2.0]

    always = PoliteClient(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))),
        min_interval=0, retries=2, sleep=lambda _: None,
    )  # fmt: skip
    with pytest.raises(ProviderError):
        always.get_json("https://example.test/x")
