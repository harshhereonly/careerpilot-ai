"""Data export and account deletion (Phase 17). Both act only on the verified caller."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import structlog
from fastapi.encoders import jsonable_encoder
from sqlalchemy import Table, delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import system_session
from app.core.storage import FileStorage
from app.models import Base, CoverLetterVersion, Resume, ResumeVersion, User
from app.modules.auth.service import forget_user
from app.modules.gmail import tokens as gmail_tokens
from app.modules.gmail.client import get_gmail, gmail_configured

log = structlog.get_logger(__name__)

# Never exported: encrypted credentials. Shared tables have no user_id and are skipped anyway.
NOT_EXPORTED = {"integration_secrets"}
SCRUBBED_KEYS = {"oauth"}  # one-time OAuth state inside user_integrations.config


def owned_tables() -> list[Table]:
    return [
        table
        for table in Base.metadata.sorted_tables
        if "user_id" in table.c and table.name not in NOT_EXPORTED
    ]


def _clean(table: str, row: dict[str, Any]) -> dict[str, Any]:
    if table == "user_integrations" and isinstance(row.get("config"), dict):
        row["config"] = {k: v for k, v in row["config"].items() if k not in SCRUBBED_KEYS}
    return {k: (None if isinstance(v, bytes) else v) for k, v in row.items()}


def export(db: Session, user_id: UUID) -> dict[str, Any]:
    """Everything stored for the caller, read through row-level security."""
    user = db.get(User, user_id)
    tables: dict[str, list[dict[str, Any]]] = {}
    for table in owned_tables():
        rows = db.execute(select(table).where(table.c.user_id == user_id)).mappings().all()
        if rows:
            tables[table.name] = [_clean(table.name, dict(r)) for r in rows]
    data: dict[str, Any] = jsonable_encoder(
        {
            "format": "careerpilot-export/1",
            "exported_at": datetime.now(UTC),
            "user": {"id": user_id, "email": user.email if user else None},
            "note": "Uploaded files are listed by storage path; download them in the app.",
            "tables": tables,
        }
    )
    return data


def _files(db: Session, user_id: UUID) -> dict[str, list[str]]:
    settings = get_settings()
    resumes = [
        *db.scalars(select(Resume.storage_path).where(Resume.user_id == user_id)),
        *db.scalars(select(ResumeVersion.storage_path).where(ResumeVersion.user_id == user_id)),
    ]
    documents = list(
        db.scalars(
            select(CoverLetterVersion.storage_path).where(CoverLetterVersion.user_id == user_id)
        )
    )
    return {
        settings.storage_resumes_bucket: sorted({p for p in resumes if p}),
        settings.storage_documents_bucket: sorted({p for p in documents if p}),
    }


def _delete_auth_user(user_id: UUID) -> bool:
    settings = get_settings()
    key = settings.supabase_secret_key.get_secret_value()
    if not (settings.supabase_url and key):
        return False
    try:
        response = httpx.delete(
            f"{settings.supabase_url}/auth/v1/admin/users/{user_id}",
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            timeout=20,
        )
    except httpx.HTTPError:
        log.warning("auth_user_delete_failed", reason="network")
        return False
    if response.status_code >= 400 and response.status_code != 404:
        log.warning("auth_user_delete_failed", status=response.status_code)
        return False
    return True


def delete_account(db: Session, user_id: UUID, storage: FileStorage, token: str) -> dict[str, Any]:
    """Delete files, revoke Gmail, then every row (one cascade from users), then the sign-in."""
    files = _files(db, user_id)
    db.commit()
    removed = 0
    for bucket, paths in files.items():
        for start in range(0, len(paths), 100):
            storage.delete(token, bucket, paths[start : start + 100])
            removed += len(paths[start : start + 100])
    payload = gmail_tokens.delete(user_id)
    if payload and gmail_configured():
        try:
            get_gmail().revoke(str(payload.get("refresh_token") or payload.get("access_token")))
        except Exception:  # revocation is best effort; the tokens are already gone
            log.warning("gmail_revoke_failed_on_delete")
    with system_session() as sysdb:
        sysdb.execute(delete(User).where(User.id == user_id))
        sysdb.commit()
    forget_user(user_id)
    auth_deleted = _delete_auth_user(user_id)
    log.info("account_deleted", files=removed, auth_user_deleted=auth_deleted)
    return {"deleted": True, "files_deleted": removed, "sign_in_deleted": auth_deleted}
