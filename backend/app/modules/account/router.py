from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import InvalidRequestError
from app.core.rate_limit import limit
from app.core.storage import FileStorage, get_storage
from app.modules.account import service
from app.modules.auth.deps import AccessToken, CurrentUser, DbSession

router = APIRouter(prefix="/account", tags=["account"])
Storage = Annotated[FileStorage, Depends(get_storage)]


@router.get("/export", dependencies=[limit("export", 3)])
def export(user: CurrentUser, db: DbSession) -> JSONResponse:
    """Download everything CareerPilot stores about you, as JSON."""
    stamp = date.today().isoformat()
    return JSONResponse(
        service.export(db, user.id),
        headers={"Content-Disposition": f'attachment; filename="careerpilot-export-{stamp}.json"'},
    )


class DeleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE MY ACCOUNT"]
    email: str = Field(min_length=3, max_length=320)


@router.post("/delete", dependencies=[limit("account_delete", 3)])
def delete_account(
    body: DeleteIn, user: CurrentUser, db: DbSession, token: AccessToken, storage: Storage
) -> dict[str, Any]:
    """Permanently delete the account and all of its data. Cannot be undone."""
    if body.email.lower() != (user.email or "").lower():
        raise InvalidRequestError(
            "Type the email address you signed in with.", code="email_mismatch"
        )
    return service.delete_account(db, user.id, storage, token)
