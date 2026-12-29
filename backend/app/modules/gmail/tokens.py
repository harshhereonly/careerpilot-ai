"""OAuth tokens live encrypted in integration_secrets, which no client-facing role can read.

So every read and write here goes through the privileged system session, always filtered by the
authenticated user's id.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.crypto import decrypt_json, encrypt_json
from app.core.db import system_session
from app.core.errors import AppError, ConflictError
from app.models import IntegrationSecret, UserIntegration
from app.modules.gmail.client import GmailGateway, TokenSet

PROVIDER = "gmail"


def save(
    user_id: UUID, integration_id: UUID, tokens: TokenSet, previous: dict[str, Any] | None = None
) -> None:
    payload = {
        "access_token": tokens.access_token,
        # Google only returns a refresh token on the first consent; keep the old one otherwise.
        "refresh_token": tokens.refresh_token or (previous or {}).get("refresh_token"),
        "expires_at": datetime.now(UTC).timestamp() + tokens.expires_in,
        "scope": tokens.scope,
    }
    with system_session() as db:
        row = db.scalars(
            select(IntegrationSecret).where(
                IntegrationSecret.user_id == user_id,
                IntegrationSecret.integration_id == integration_id,
            )
        ).one_or_none()
        if row is None:
            db.add(
                IntegrationSecret(
                    user_id=user_id,
                    integration_id=integration_id,
                    encrypted_payload=encrypt_json(payload),
                )
            )
        else:
            row.encrypted_payload = encrypt_json(payload)
        db.commit()


def load(user_id: UUID) -> tuple[UserIntegration, dict[str, Any]] | None:
    with system_session() as db:
        integration = db.scalars(
            select(UserIntegration).where(
                UserIntegration.user_id == user_id, UserIntegration.provider == PROVIDER
            )
        ).one_or_none()
        if integration is None or integration.status != "connected":
            return None
        secret = db.scalars(
            select(IntegrationSecret).where(IntegrationSecret.integration_id == integration.id)
        ).one_or_none()
        if secret is None:
            return None
        return integration, decrypt_json(secret.encrypted_payload)


def access_token(user_id: UUID, gmail: GmailGateway) -> tuple[str, str]:
    """A valid access token and the connected address, refreshing it when needed."""
    found = load(user_id)
    if found is None:
        raise ConflictError("Connect Gmail first.", code="gmail_not_connected")
    integration, payload = found
    if payload.get("expires_at", 0) - datetime.now(UTC).timestamp() < 90:
        refresh = payload.get("refresh_token")
        if not refresh:
            mark(user_id, "expired")
            raise ConflictError("Gmail access expired. Reconnect Gmail.", code="gmail_expired")
        try:
            fresh = gmail.refresh(refresh)
        except Exception:
            mark(user_id, "expired")
            raise
        save(user_id, integration.id, fresh, payload)
        payload["access_token"] = fresh.access_token
    return str(payload["access_token"]), str(integration.account_identifier or "")


def mark(user_id: UUID, status: str) -> None:
    with system_session() as db:
        integration = db.scalars(
            select(UserIntegration).where(
                UserIntegration.user_id == user_id, UserIntegration.provider == PROVIDER
            )
        ).one_or_none()
        if integration is not None:
            integration.status = status
            db.commit()


def delete(user_id: UUID) -> dict[str, Any] | None:
    with system_session() as db:
        integration = db.scalars(
            select(UserIntegration).where(
                UserIntegration.user_id == user_id, UserIntegration.provider == PROVIDER
            )
        ).one_or_none()
        if integration is None:
            return None
        secret = db.scalars(
            select(IntegrationSecret).where(IntegrationSecret.integration_id == integration.id)
        ).one_or_none()
        payload = None
        if secret is not None:
            try:
                payload = decrypt_json(secret.encrypted_payload)
            except AppError:  # unreadable (key changed or unset): delete it without revoking
                payload = None
        if secret is not None:
            db.delete(secret)
        integration.status = "disconnected"
        integration.config = {}
        db.commit()
        return payload
