from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.modules.applications import service
from app.modules.applications.schemas import (
    ApplicationDetail,
    ApplicationIn,
    ApplicationOut,
    ApplicationUpdate,
)
from app.modules.auth.deps import CurrentUser, DbSession

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    user: CurrentUser,
    db: DbSession,
    status_: Annotated[list[str], Query(alias="status")] = [],  # noqa: B006
) -> list[ApplicationOut]:
    return service.list_all(db, user.id, status_)


@router.post("", response_model=ApplicationDetail, status_code=status.HTTP_201_CREATED)
def create_application(body: ApplicationIn, user: CurrentUser, db: DbSession) -> ApplicationDetail:
    app = service.create(db, user.id, body)
    return service.one(db, user.id, app.id)


@router.get("/{application_id}", response_model=ApplicationDetail)
def read_application(application_id: UUID, user: CurrentUser, db: DbSession) -> ApplicationDetail:
    return service.one(db, user.id, application_id)


@router.patch("/{application_id}", response_model=ApplicationDetail)
def update_application(
    application_id: UUID, body: ApplicationUpdate, user: CurrentUser, db: DbSession
) -> ApplicationDetail:
    service.update(db, user.id, application_id, body)
    return service.one(db, user.id, application_id)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(application_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.remove(db, user.id, application_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
