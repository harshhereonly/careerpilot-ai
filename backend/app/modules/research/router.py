from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict

from app.core.ai import AIProvider, ai_configured, get_optional_ai
from app.core.ownership import get_owned_or_404, owned_select
from app.core.rate_limit import limit
from app.models import Company, CompanyResearch
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.research import service
from app.modules.research.providers import SearchProvider, get_search, search_configured

router = APIRouter(tags=["company research"])


class ResearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    provider: str
    query: str | None
    summary: str | None
    sources: list[dict[str, Any]]
    raw: dict[str, Any]
    researched_at: Any


class ResearchStatus(BaseModel):
    configured: bool
    provider: str | None
    ai_summaries: bool


@router.get("/research/status", response_model=ResearchStatus)
def research_status(_user: CurrentUser) -> ResearchStatus:
    provider = search_configured()
    return ResearchStatus(configured=provider is not None, provider=provider,
                          ai_summaries=ai_configured())  # fmt: skip


@router.get("/companies/{company_id}/research", response_model=list[ResearchOut])
def list_research(company_id: UUID, user: CurrentUser, db: DbSession) -> list[CompanyResearch]:
    get_owned_or_404(db, Company, company_id, user.id)
    query = owned_select(CompanyResearch, user.id).where(CompanyResearch.company_id == company_id)
    return list(db.scalars(query.order_by(CompanyResearch.researched_at.desc()).limit(20)))


@router.post(
    "/companies/{company_id}/research",
    response_model=ResearchOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit("research", 5)],
)
def run_research(
    company_id: UUID,
    user: CurrentUser,
    db: DbSession,
    search: Annotated[SearchProvider, Depends(get_search)],
    ai: Annotated[AIProvider | None, Depends(get_optional_ai)],
) -> CompanyResearch:
    return service.research(db, user.id, company_id, search, ai)


@router.delete("/research/{research_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_research(research_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    db.delete(get_owned_or_404(db, CompanyResearch, research_id, user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
