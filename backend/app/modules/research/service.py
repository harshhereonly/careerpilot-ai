"""Company research: search results stored with URLs and dates; summaries only cite them."""

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.core import usage
from app.core.ai import AIError, AIProvider
from app.core.config import get_settings
from app.core.ownership import get_owned_or_404
from app.models import Company, CompanyResearch
from app.modules.research.providers import SearchProvider

log = structlog.get_logger(__name__)
MAX_SOURCES = 10

SYSTEM = (
    "You summarise web search results about a company for a student writing to people who work "
    "there. Use ONLY the numbered sources given. Every fact must cite the source numbers it comes "
    "from. If the sources do not say something, do not say it. Do not guess dates, numbers, "
    "products, people or opinions. Return JSON: "
    '{"facts": [{"text": "...", "sources": [1, 2]}], "talking_points": [{"text": "...", '
    '"sources": [3]}]} with at most 8 facts and 4 talking points, each under 40 words.'
)


def queries(company: Company) -> list[str]:
    name = company.name
    site = f" {company.domain}" if company.domain else ""
    year = datetime.now(UTC).year
    return [
        f"{name}{site} company overview what they do",
        f"{name} engineering blog technology stack",
        f"{name} news {year}",
    ]


def _cited(items: Any, count: int) -> list[dict[str, Any]]:
    """Keep only statements that cite at least one real source number."""
    kept = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        refs = sorted(
            {n for n in item.get("sources") or [] if isinstance(n, int) and 1 <= n <= count}
        )
        text = item["text"].strip()
        if refs and text:
            kept.append({"text": text[:400], "sources": refs})
    return kept


def summarise(ai: AIProvider, company: Company, sources: list[dict[str, Any]]) -> dict[str, Any]:
    listing = "\n\n".join(
        f"[{s['n']}] {s['title']} ({s['url']}{', ' + s['published'] if s.get('published') else ''})"
        f"\n{s['snippet']}"
        for s in sources
    )
    prompt = f"Company: {company.name}\n\nSources:\n{listing}"
    result = ai.generate(SYSTEM, prompt, json_output=True, temperature=0.1)
    try:
        data = result.json()
    except (ValueError, json.JSONDecodeError) as exc:
        raise AIError("The AI answer was not valid JSON.") from exc
    return {
        "facts": _cited(data.get("facts") if isinstance(data, dict) else None, len(sources)),
        "talking_points": _cited(
            data.get("talking_points") if isinstance(data, dict) else None, len(sources)
        ),
        "model": f"{result.provider}:{result.model}",
    }


def research(
    db: Session, user_id: UUID, company_id: UUID, search: SearchProvider, ai: AIProvider | None
) -> CompanyResearch:
    company = get_owned_or_404(db, Company, company_id, user_id)
    usage.check(db, user_id, ("company_research",), get_settings().research_daily_limit)
    now = datetime.now(UTC).isoformat()
    seen: set[str] = set()
    sources: list[dict[str, Any]] = []
    asked = queries(company)
    try:
        for query in asked:
            for hit in search.search(query, 5):
                key = hit.url.split("#")[0].rstrip("/")
                if key in seen or len(sources) >= MAX_SOURCES:
                    continue
                seen.add(key)
                sources.append({
                    "n": len(sources) + 1, "title": hit.title[:300], "url": hit.url,
                    "domain": urlsplit(hit.url).netloc, "snippet": hit.snippet,
                    "published": hit.published, "retrieved_at": now, "query": query,
                })  # fmt: skip
    except Exception:
        usage.record(db, user_id, search.name, "company_research", succeeded=False)
        raise
    usage.record(db, user_id, search.name, "company_research", meta={"sources": len(sources)})

    raw: dict[str, Any] = {"facts": [], "talking_points": [], "model": None, "ai_error": None}
    if ai is not None and sources:
        try:
            usage.check(db, user_id, ("ai_generate",), get_settings().ai_daily_limit)
            raw = {**raw, **summarise(ai, company, sources)}
            usage.record(db, user_id, ai.name, "ai_generate", meta={"purpose": "research"})
        except AIError as exc:  # keep the sources even if the summary fails
            log.warning("research_summary_failed", code=exc.code)
            raw["ai_error"] = exc.message
        except usage.UsageLimitError as exc:
            raw["ai_error"] = exc.message
    summary = (
        "\n".join(
            f"- {f['text']} [{', '.join(str(n) for n in f['sources'])}]" for f in raw["facts"]
        )
        or None
    )
    row = CompanyResearch(
        user_id=user_id, company_id=company.id, provider=search.name, query=" | ".join(asked),
        summary=summary, sources=sources, raw=raw,
    )  # fmt: skip
    db.add(row)
    company.last_researched_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return row
