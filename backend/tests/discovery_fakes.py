"""Canned API answers shaped like each source's real responses, served by httpx.MockTransport."""

from typing import Any

import httpx

from app.modules.discovery.providers.base import PoliteClient

REMOTIVE = {
    "jobs": [
        {
            "id": 101,
            "url": "https://remotive.com/remote-jobs/software-dev/backend-intern-101",
            "title": "Backend Engineering Intern",
            "company_name": "Acme Inc",
            "company_logo": "https://remotive.com/logo/acme.png",
            "category": "Software Development",
            "tags": ["python", "fastapi"],
            "job_type": "internship",
            "publication_date": "2026-12-20T10:00:00",
            "candidate_required_location": "Worldwide",
            "salary": "",
            "description": "<p>Join us for a <b>6 month</b> internship.</p><ul><li>Python</li>"
            "<li>FastAPI and PostgreSQL</li></ul>",
        },
        {
            "id": 102,
            "url": "https://remotive.com/remote-jobs/software-dev/senior-frontend-102",
            "title": "Senior Frontend Engineer",
            "company_name": "Globex",
            "job_type": "full_time",
            "publication_date": "2026-12-21T10:00:00",
            "candidate_required_location": "USA",
            "description": "<p>React, TypeScript. 6+ years of experience.</p>",
        },
    ]
}
ARBEITNOW_PAGE_1 = {
    "data": [
        {
            "slug": "backend-intern-acme-berlin",
            "company_name": "ACME",
            "title": "Backend Engineering Intern",
            "description": "<p>Python and Docker.</p>",
            "remote": True,
            "url": "https://www.arbeitnow.com/jobs/backend-intern-acme-berlin",
            "tags": ["Software"],
            "job_types": ["Internship"],
            "location": "Worldwide",
            "created_at": 1797936000,
        }
    ],
    "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
}
ARBEITNOW_PAGE_2: dict[str, Any] = {"data": [], "links": {"next": None}}
GREENHOUSE = {
    "jobs": [
        {
            "id": 555,
            "title": "Data Analyst Intern",
            "absolute_url": "https://boards.greenhouse.io/initech/jobs/555",
            "location": {"name": "Bengaluru, India"},
            "updated_at": "2026-12-22T09:00:00-05:00",
            "company_name": "Initech",
            "content": "&lt;p&gt;SQL, Excel and Tableau. Open to 2026 graduates with a "
            "Bachelor&amp;#39;s degree.&lt;/p&gt;",
            "departments": [{"name": "Analytics"}],
        }
    ]
}
LEVER = [
    {
        "id": "abc-123",
        "text": "Machine Learning Engineer",
        "hostedUrl": "https://jobs.lever.co/hooli/abc-123",
        "applyUrl": "https://jobs.lever.co/hooli/abc-123/apply",
        "createdAt": 1798036000000,
        "categories": {"commitment": "Full-time", "location": "Remote", "team": "AI"},
        "descriptionPlain": "Work on PyTorch models.",
        "lists": [{"text": "Requirements", "content": "<li>Python</li><li>PyTorch</li>"}],
        "workplaceType": "remote",
        "salaryRange": {
            "min": 90000,
            "max": 120000,
            "currency": "USD",
            "interval": "per-year-salary",
        },
    }
]
ADZUNA = {
    "results": [
        {
            "id": "4001",
            "title": "Software Developer Intern",
            "description": "Java and Spring internship in Pune...",
            "redirect_url": "https://www.adzuna.in/land/ad/4001",
            "created": "2026-12-23T08:00:00Z",
            "company": {"display_name": "Umbrella"},
            "location": {"display_name": "Pune, Maharashtra"},
            "contract_time": "full_time",
            "salary_min": 240000,
            "salary_max": 300000,
            "salary_is_predicted": "1",
            "category": {"label": "IT Jobs"},
        }
    ]
}


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    host = request.url.host
    if host == "remotive.com":
        return httpx.Response(200, json=REMOTIVE)
    if host == "www.arbeitnow.com":
        page = request.url.params.get("page")
        return httpx.Response(200, json=ARBEITNOW_PAGE_1 if page == "1" else ARBEITNOW_PAGE_2)
    if host == "boards-api.greenhouse.io":
        if "/boards/initech/" in url:
            return httpx.Response(200, json=GREENHOUSE)
        return httpx.Response(404, json={"error": "not found"})
    if host == "api.lever.co":
        return httpx.Response(200, json=LEVER if request.url.params.get("skip") == "0" else [])
    if host == "api.adzuna.com":
        return httpx.Response(200, json=ADZUNA if url.find("/search/1") > 0 else {"results": []})
    return httpx.Response(404)


def fake_http() -> PoliteClient:
    return PoliteClient(
        httpx.Client(transport=httpx.MockTransport(handler)), min_interval=0, sleep=lambda _: None
    )
