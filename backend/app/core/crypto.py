"""Fernet encryption for stored credentials (OAuth tokens). Keys come only from the environment.

SECRETS_ENCRYPTION_KEY may hold several comma-separated keys: the first encrypts, all decrypt,
so a key can be rotated without breaking stored tokens.
"""

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError


def _fernet() -> MultiFernet:
    raw = get_settings().secrets_encryption_key.get_secret_value()
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    if not keys:
        raise ServiceUnavailableError(
            "SECRETS_ENCRYPTION_KEY is not set on the server.", code="encryption_not_configured"
        )
    return MultiFernet([Fernet(k.encode()) for k in keys])


def encryption_configured() -> bool:
    return bool(get_settings().secrets_encryption_key.get_secret_value().strip())


def encrypt_json(value: dict[str, Any]) -> bytes:
    return _fernet().encrypt(json.dumps(value).encode())


def decrypt_json(token: bytes) -> dict[str, Any]:
    try:
        data = json.loads(_fernet().decrypt(token))
    except InvalidToken as exc:
        raise ServiceUnavailableError(
            "Stored credentials could not be decrypted (was the key changed?). Reconnect.",
            code="decryption_failed",
        ) from exc
    if not isinstance(data, dict):
        raise ServiceUnavailableError("Stored credentials are malformed.", code="decryption_failed")
    return data
