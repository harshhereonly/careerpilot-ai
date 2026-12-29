from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel

from app.core.ai import AIProvider, ai_configured, get_ai
from app.core.rate_limit import limit
from app.core.storage import FileStorage, get_storage
from app.modules.auth.deps import AccessToken, CurrentUser, DbSession
from app.modules.writing import emails, letters
from app.modules.writing.schemas import (
    ApproveIn,
    DraftDetail,
    DraftOut,
    DraftUpdate,
    GenerateEmailIn,
    GenerateLetterIn,
    LetterDetail,
    LetterIn,
    LetterOut,
    LetterUpdate,
    RejectIn,
    VariantIn,
)

router = APIRouter(tags=["writing"])
AI = Annotated[AIProvider, Depends(get_ai)]
Storage = Annotated[FileStorage, Depends(get_storage)]
Generating = [limit("generate", 10)]


class WritingStatus(BaseModel):
    ai_configured: bool


@router.get("/writing/status", response_model=WritingStatus)
def writing_status(_user: CurrentUser) -> WritingStatus:
    return WritingStatus(ai_configured=ai_configured())


# ---- email drafts ----


@router.get("/email-drafts", response_model=list[DraftOut])
def list_drafts(
    user: CurrentUser,
    db: DbSession,
    status_: Annotated[list[str], Query(alias="status")] = [],  # noqa: B006
) -> list[DraftOut]:
    return emails.list_drafts(db, user.id, status_)


@router.get("/review-queue", response_model=list[DraftOut])
def review_queue(user: CurrentUser, db: DbSession) -> list[DraftOut]:
    """Everything waiting for a human decision, plus approved emails not yet sent."""
    return emails.list_drafts(db, user.id, ["pending_review", "approved", "failed"])


@router.post(
    "/email-drafts/generate",
    response_model=DraftDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=Generating,
)
def generate_email(body: GenerateEmailIn, user: CurrentUser, db: DbSession, ai: AI) -> DraftDetail:
    draft = emails.generate(db, user.id, ai, body)
    return emails.one(db, user.id, draft.id)


@router.get("/email-drafts/{draft_id}", response_model=DraftDetail)
def read_draft(draft_id: UUID, user: CurrentUser, db: DbSession) -> DraftDetail:
    return emails.one(db, user.id, draft_id)


@router.patch("/email-drafts/{draft_id}", response_model=DraftDetail)
def edit_draft(draft_id: UUID, body: DraftUpdate, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.edit(db, user.id, draft_id, body.subject, body.body)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/variant", response_model=DraftDetail)
def use_variant(draft_id: UUID, body: VariantIn, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.choose_variant(db, user.id, draft_id, body.subject_index, body.body)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/submit", response_model=DraftDetail)
def submit_draft(draft_id: UUID, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.submit(db, user.id, draft_id)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/approve", response_model=DraftDetail)
def approve_draft(draft_id: UUID, body: ApproveIn, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.approve(db, user.id, draft_id, body.version, body.note)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/reject", response_model=DraftDetail)
def reject_draft(draft_id: UUID, body: RejectIn, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.reject(db, user.id, draft_id, body.reason)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/withdraw", response_model=DraftDetail)
def withdraw_draft(draft_id: UUID, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.withdraw(db, user.id, draft_id)
    return emails.one(db, user.id, draft_id)


@router.post("/email-drafts/{draft_id}/cancel", response_model=DraftDetail)
def cancel_draft(draft_id: UUID, user: CurrentUser, db: DbSession) -> DraftDetail:
    emails.cancel(db, user.id, draft_id)
    return emails.one(db, user.id, draft_id)


@router.delete("/email-drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(draft_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    emails.delete(db, user.id, draft_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- cover letters ----


@router.get("/cover-letters", response_model=list[LetterOut])
def list_letters(user: CurrentUser, db: DbSession) -> list[LetterOut]:
    return letters.list_letters(db, user.id)


@router.post(
    "/cover-letters/generate",
    response_model=LetterDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=Generating,
)
def generate_letter(
    body: GenerateLetterIn, user: CurrentUser, db: DbSession, ai: AI
) -> LetterDetail:
    letter = letters.generate(db, user.id, ai, body)
    return letters.one(db, user.id, letter.id)


@router.post("/cover-letters", response_model=LetterDetail, status_code=status.HTTP_201_CREATED)
def create_letter(body: LetterIn, user: CurrentUser, db: DbSession) -> LetterDetail:
    return letters.one(db, user.id, letters.create(db, user.id, body).id)


@router.get("/cover-letters/{letter_id}", response_model=LetterDetail)
def read_letter(letter_id: UUID, user: CurrentUser, db: DbSession) -> LetterDetail:
    return letters.one(db, user.id, letter_id)


@router.patch("/cover-letters/{letter_id}", response_model=LetterDetail)
def update_letter(
    letter_id: UUID, body: LetterUpdate, user: CurrentUser, db: DbSession
) -> LetterDetail:
    letters.update(db, user.id, letter_id, body)
    return letters.one(db, user.id, letter_id)


@router.post("/cover-letters/{letter_id}/restore/{version}", response_model=LetterDetail)
def restore_letter(letter_id: UUID, version: int, user: CurrentUser, db: DbSession) -> LetterDetail:
    letters.restore(db, user.id, letter_id, version)
    return letters.one(db, user.id, letter_id)


@router.post("/cover-letters/{letter_id}/pdf", response_model=LetterDetail)
def export_letter(
    letter_id: UUID, user: CurrentUser, db: DbSession, storage: Storage, token: AccessToken
) -> LetterDetail:
    letters.export_pdf(db, user.id, letter_id, storage, token)
    return letters.one(db, user.id, letter_id)


class DownloadOut(BaseModel):
    url: str


@router.get("/cover-letters/{letter_id}/download", response_model=DownloadOut)
def download_letter(
    letter_id: UUID,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    token: AccessToken,
    version: Annotated[int | None, Query(ge=1)] = None,
) -> DownloadOut:
    return DownloadOut(url=letters.download_url(db, user.id, letter_id, version, storage, token))


@router.delete("/cover-letters/{letter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_letter(
    letter_id: UUID, user: CurrentUser, db: DbSession, storage: Storage, token: AccessToken
) -> Response:
    letters.remove(db, user.id, letter_id, storage, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
