from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.modules.analytics.overview import overview
from app.modules.analytics.schemas import Summary
from app.modules.analytics.service import get_summary
from app.modules.auth.deps import CurrentUser, DbSession

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=Summary)
def read_summary(user: CurrentUser, db: DbSession) -> Summary:
    return get_summary(db, user.id)


@router.get("/overview")
def read_overview(
    user: CurrentUser, db: DbSession, weeks: Annotated[int, Query(ge=4, le=52)] = 12
) -> dict[str, Any]:
    """Funnel, weekly activity, outreach outcomes, follow-ups, sources and usage."""
    return overview(db, user.id, weeks)
