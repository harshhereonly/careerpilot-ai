"""The five supported sources. Each uses an official, public or keyed API; nothing is scraped.

Terms checked before building (see docs/DISCOVERY.md): Remotive and Arbeitnow ask for a link back
and light use; Greenhouse and Lever boards are published by the companies themselves for job
seekers; Adzuna needs a key and visible "Jobs by Adzuna" attribution.
"""

import re
from collections.abc import Iterator
from typing import Any

from app.core.config import Settings
from app.modules.discovery.providers.base import (
    PoliteClient,
    Provider,
    ProviderError,
    ProviderNotConfigured,
    RawListing,
    parse_datetime,
)


def _str(value: Any) -> str:
    return str(value).strip() if value is not None else ""


class Remotive:
    name = "remotive"
    attribution = "Source: Remotive (remotive.com)"
    url = "https://remotive.com/api/remote-jobs"

    def fetch(self, http: PoliteClient, settings: Settings) -> Iterator[RawListing]:
        payload = http.get_json(self.url)
        jobs = payload.get("jobs") if isinstance(payload, dict) else None
        if not isinstance(jobs, list):
            raise ProviderError("Remotive returned an unexpected shape")
        for job in jobs:
            if not job.get("id") or not job.get("title") or not job.get("url"):
                continue
            yield RawListing(
                source=self.name,
                external_id=_str(job["id"]),
                title=_str(job["title"]),
                company_name=_str(job.get("company_name")) or "Unknown company",
                company_logo_url=job.get("company_logo") or None,
                apply_url=_str(job["url"]),
                source_url=_str(job["url"]),
                description=job.get("description"),
                location=_str(job.get("candidate_required_location")) or "Remote",
                posted_at=parse_datetime(job.get("publication_date")),
                type_hints=[_str(job.get("job_type"))],
                remote=True,
                tags=[_str(t) for t in job.get("tags") or [] if t][:20],
            )


class Arbeitnow:
    name = "arbeitnow"
    attribution = "Source: Arbeitnow (arbeitnow.com)"
    url = "https://www.arbeitnow.com/api/job-board-api"

    def fetch(self, http: PoliteClient, settings: Settings) -> Iterator[RawListing]:
        for page in range(1, settings.discovery_max_pages + 1):
            payload = http.get_json(self.url, params={"page": page})
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, list):
                raise ProviderError("Arbeitnow returned an unexpected shape")
            for job in data:
                if not job.get("slug") or not job.get("title") or not job.get("url"):
                    continue
                remote = bool(job.get("remote"))
                yield RawListing(
                    source=self.name,
                    external_id=_str(job["slug"]),
                    title=_str(job["title"]),
                    company_name=_str(job.get("company_name")) or "Unknown company",
                    apply_url=_str(job["url"]),
                    source_url=_str(job["url"]),
                    description=job.get("description"),
                    location=_str(job.get("location")) or None,
                    country="DE",
                    posted_at=parse_datetime(job.get("created_at")),
                    type_hints=[_str(t) for t in job.get("job_types") or []],
                    remote=remote,
                    tags=[_str(t) for t in job.get("tags") or [] if t][:20],
                )
            if not (payload.get("links") or {}).get("next"):
                break


class Greenhouse:
    name = "greenhouse"
    attribution = "Source: the company's Greenhouse job board"

    def fetch(self, http: PoliteClient, settings: Settings) -> Iterator[RawListing]:
        if not settings.greenhouse_boards:
            raise ProviderNotConfigured("Set GREENHOUSE_BOARDS to the companies' board tokens.")
        for board in settings.greenhouse_boards:
            base = f"https://boards-api.greenhouse.io/v1/boards/{board}"
            try:
                payload = http.get_json(f"{base}/jobs", params={"content": "true"})
            except ProviderError:
                continue  # one wrong board token must not fail the others
            company = board.replace("-", " ").title()
            for job in payload.get("jobs") or []:
                if not job.get("id") or not job.get("absolute_url"):
                    continue
                company = _str(job.get("company_name")) or company
                yield RawListing(
                    source=self.name,
                    external_id=f"{board}:{job['id']}",
                    title=_str(job.get("title")),
                    company_name=company,
                    apply_url=_str(job["absolute_url"]),
                    source_url=_str(job["absolute_url"]),
                    description=job.get("content"),
                    location=_str((job.get("location") or {}).get("name")) or None,
                    posted_at=parse_datetime(job.get("first_published") or job.get("updated_at")),
                    tags=[
                        _str(d.get("name")) for d in job.get("departments") or [] if d.get("name")
                    ],
                )


class Lever:
    name = "lever"
    attribution = "Source: the company's Lever job board"
    page_size = 100

    def fetch(self, http: PoliteClient, settings: Settings) -> Iterator[RawListing]:
        if not settings.lever_companies:
            raise ProviderNotConfigured("Set LEVER_COMPANIES to the companies' Lever site names.")
        for site in settings.lever_companies:
            for page in range(settings.discovery_max_pages):
                try:
                    postings = http.get_json(
                        f"https://api.lever.co/v0/postings/{site}",
                        params={"mode": "json", "skip": page * self.page_size,
                                "limit": self.page_size},
                    )  # fmt: skip
                except ProviderError:
                    break
                if not isinstance(postings, list) or not postings:
                    break
                for job in postings:
                    yield self._listing(site, job)
                if len(postings) < self.page_size:
                    break

    def _listing(self, site: str, job: dict[str, Any]) -> RawListing:
        categories = job.get("categories") or {}
        salary = job.get("salaryRange") or {}
        interval = _str(salary.get("interval")).lower()
        period = next((p for p in ("year", "month", "week", "day", "hour") if p in interval), None)
        parts = [_str(job.get("descriptionPlain"))]
        for block in job.get("lists") or []:
            parts.append(_str(block.get("text")))
            parts.append(re.sub(r"<[^>]+>", " ", _str(block.get("content"))))
        parts.append(_str(job.get("additionalPlain")))
        return RawListing(
            source=self.name,
            external_id=f"{site}:{job.get('id')}",
            title=_str(job.get("text")),
            company_name=site.replace("-", " ").title(),
            apply_url=_str(job.get("applyUrl") or job.get("hostedUrl")),
            source_url=_str(job.get("hostedUrl")) or None,
            description="\n".join(p for p in parts if p),
            location=_str(categories.get("location")) or None,
            posted_at=parse_datetime(job.get("createdAt")),
            type_hints=[_str(categories.get("commitment"))],
            work_mode_hint=_str(job.get("workplaceType")) or None,
            tags=[
                t for t in (_str(categories.get("team")), _str(categories.get("department"))) if t
            ],
            salary_min=int(salary["min"]) if salary.get("min") else None,
            salary_max=int(salary["max"]) if salary.get("max") else None,
            salary_currency=_str(salary.get("currency")) or None,
            salary_period=period,
        )


ADZUNA_CURRENCY = {"in": "INR", "gb": "GBP", "us": "USD", "de": "EUR", "fr": "EUR", "ca": "CAD",
                   "au": "AUD", "nl": "EUR", "sg": "SGD", "za": "ZAR"}  # fmt: skip


class Adzuna:
    name = "adzuna"
    attribution = "Jobs by Adzuna"

    def fetch(self, http: PoliteClient, settings: Settings) -> Iterator[RawListing]:
        key = settings.adzuna_app_key.get_secret_value()
        if not settings.adzuna_app_id or not key:
            raise ProviderNotConfigured("Set ADZUNA_APP_ID and ADZUNA_APP_KEY.")
        for country in settings.adzuna_countries:
            for what in settings.adzuna_queries:
                for page in range(1, settings.discovery_max_pages + 1):
                    payload = http.get_json(
                        f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
                        params={"app_id": settings.adzuna_app_id, "app_key": key,
                                "results_per_page": 50, "what": what,
                                "content-type": "application/json"},
                    )  # fmt: skip
                    results = payload.get("results") if isinstance(payload, dict) else None
                    if not results:
                        break
                    for job in results:
                        yield self._listing(country, job)

    def _listing(self, country: str, job: dict[str, Any]) -> RawListing:
        predicted = _str(job.get("salary_is_predicted")) == "1"
        hints = [_str(job.get("contract_time")), _str(job.get("contract_type"))]
        return RawListing(
            source=self.name,
            external_id=f"{country}:{job.get('id')}",
            title=_str(job.get("title")),
            company_name=_str((job.get("company") or {}).get("display_name")) or "Unknown company",
            apply_url=_str(job.get("redirect_url")),
            source_url=_str(job.get("redirect_url")),
            description=job.get("description"),
            location=_str((job.get("location") or {}).get("display_name")) or None,
            country=country.upper(),
            posted_at=parse_datetime(job.get("created")),
            type_hints=[h for h in hints if h],
            tags=[_str((job.get("category") or {}).get("label"))],
            # Adzuna estimates some salaries; only real, advertised figures are kept.
            salary_min=None if predicted or not job.get("salary_min") else int(job["salary_min"]),
            salary_max=None if predicted or not job.get("salary_max") else int(job["salary_max"]),
            salary_currency=ADZUNA_CURRENCY.get(country),
            salary_period="year" if job.get("salary_min") and not predicted else None,
        )


PROVIDERS: dict[str, Provider] = {
    provider.name: provider
    for provider in (Remotive(), Arbeitnow(), Greenhouse(), Lever(), Adzuna())
}
