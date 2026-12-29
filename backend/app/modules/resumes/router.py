from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.core.ai import AIProvider, get_optional_ai
from app.core.config import get_settings
from app.core.rate_limit import limit
from app.core.storage import FileStorage, get_storage
from app.modules.auth.deps import AccessToken, CurrentUser, DbSession
from app.modules.resumes import service
from app.modules.resumes.schemas import (
    DownloadOut,
    FactOut,
    ResumeDetail,
    ResumeOut,
    ResumeUpdate,
    SuggestResult,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])
Storage = Annotated[FileStorage, Depends(get_storage)]
OptionalAI = Annotated[AIProvider | None, Depends(get_optional_ai)]
UploadLimit = limit("resume_upload", 20)
AILimit = limit("ai", 10)


async def _read(file: UploadFile) -> bytes:
    # Read one byte past the limit so oversized files are rejected without buffering them whole.
    return await file.read(get_settings().max_upload_bytes + 1)


@router.get("", response_model=list[ResumeOut])
def list_resumes(user: CurrentUser, db: DbSession) -> list[ResumeOut]:
    return service.list_resumes(db, user.id)


@router.post(
    "", response_model=ResumeDetail, status_code=status.HTTP_201_CREATED, dependencies=[UploadLimit]
)
async def upload_resume(
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    token: AccessToken,
    file: Annotated[UploadFile, File()],
    name: Annotated[str | None, Form(max_length=120)] = None,
) -> ResumeDetail:
    data = await _read(file)
    row = service.upload(db, storage, token, user.id, file.filename or "", data, name)
    return service.detail(db, user.id, row.id)


@router.get("/{resume_id}", response_model=ResumeDetail)
def read_resume(resume_id: UUID, user: CurrentUser, db: DbSession) -> ResumeDetail:
    return service.detail(db, user.id, resume_id)


@router.patch("/{resume_id}", response_model=ResumeDetail)
def update_resume(
    resume_id: UUID, body: ResumeUpdate, user: CurrentUser, db: DbSession
) -> ResumeDetail:
    service.update_resume(db, user.id, resume_id, body)
    return service.detail(db, user.id, resume_id)


@router.post("/{resume_id}/primary", response_model=ResumeDetail)
def make_primary(resume_id: UUID, user: CurrentUser, db: DbSession) -> ResumeDetail:
    service.set_primary(db, user.id, resume_id)
    return service.detail(db, user.id, resume_id)


@router.post("/{resume_id}/versions", response_model=ResumeDetail, dependencies=[UploadLimit])
async def replace_file(
    resume_id: UUID,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    token: AccessToken,
    file: Annotated[UploadFile, File()],
) -> ResumeDetail:
    data = await _read(file)
    service.replace(db, storage, token, user.id, resume_id, file.filename or "", data)
    return service.detail(db, user.id, resume_id)


@router.get("/{resume_id}/download", response_model=DownloadOut)
def download(
    resume_id: UUID,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    token: AccessToken,
    version: Annotated[int | None, Query(ge=1)] = None,
) -> DownloadOut:
    url, filename = service.download_url(db, storage, token, user.id, resume_id, version)
    return DownloadOut(url=url, expires_in=300, filename=filename)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: UUID, user: CurrentUser, db: DbSession, storage: Storage, token: AccessToken
) -> Response:
    service.remove(db, storage, token, user.id, resume_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{resume_id}/analyze", response_model=ResumeDetail, dependencies=[AILimit])
def analyze(
    resume_id: UUID,
    user: CurrentUser,
    db: DbSession,
    ai: OptionalAI,
) -> ResumeDetail:
    service.reanalyze(db, user.id, resume_id, ai)
    return service.detail(db, user.id, resume_id)


@router.post("/{resume_id}/facts", response_model=SuggestResult)
def suggest_facts(resume_id: UUID, user: CurrentUser, db: DbSession) -> SuggestResult:
    created = service.suggest_facts(db, user.id, resume_id)
    return SuggestResult(created=len(created), facts=[FactOut.model_validate(f) for f in created])
