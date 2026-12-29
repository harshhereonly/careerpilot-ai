"""Private file storage on Supabase Storage.

Every call carries the **caller's own access token**, so Supabase's storage policies (migration
0003) decide access: a user can only touch objects under a folder named after their user id.
The backend never holds a key that can read everyone's files.

``FileStorage`` is the interface; tests use ``MemoryStorage``.
"""

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Protocol
from urllib.parse import quote

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError

log = structlog.get_logger(__name__)


class StorageError(AppError):
    status_code = 502
    code = "storage_error"
    default_message = "File storage failed. Try again."


class FileStorage(Protocol):
    def upload(
        self, token: str, bucket: str, path: str, data: bytes, content_type: str
    ) -> None: ...

    def download(self, token: str, bucket: str, path: str) -> bytes: ...

    def signed_url(self, token: str, bucket: str, path: str, expires_in: int = 300) -> str: ...

    def delete(self, token: str, bucket: str, paths: list[str]) -> None: ...


def object_path(user_id: object, *parts: str) -> str:
    """Storage keys always start with the owner's id: the storage policies depend on it."""
    return "/".join([str(user_id), *parts])


class SupabaseStorage:
    def __init__(self, base_url: str, api_key: str, client: httpx.Client | None = None) -> None:
        self._base = f"{base_url.rstrip('/')}/storage/v1"
        self._key = api_key
        self._client = client or httpx.Client(timeout=30.0)

    def _headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "apikey": self._key}

    @staticmethod
    def _key_path(bucket: str, path: str) -> str:
        return f"{quote(bucket)}/{quote(path)}"

    def _check(self, response: httpx.Response, action: str) -> None:
        if response.is_success:
            return
        # Body text can echo paths but never tokens; log status and a short snippet.
        log.warning(
            "storage_failed", action=action, status=response.status_code, body=response.text[:200]
        )
        if response.status_code in (401, 403):
            raise StorageError("Storage refused the request.", code="storage_forbidden")
        if response.status_code == 404:
            raise StorageError("The file was not found.", code="storage_not_found")
        raise StorageError()

    def upload(self, token: str, bucket: str, path: str, data: bytes, content_type: str) -> None:
        try:
            response = self._client.post(
                f"{self._base}/object/{self._key_path(bucket, path)}",
                content=data,
                headers={**self._headers(token), "Content-Type": content_type, "x-upsert": "false"},
            )
        except httpx.HTTPError as exc:
            raise StorageError() from exc
        self._check(response, "upload")

    def download(self, token: str, bucket: str, path: str) -> bytes:
        try:
            response = self._client.get(
                f"{self._base}/object/authenticated/{self._key_path(bucket, path)}",
                headers=self._headers(token),
            )
        except httpx.HTTPError as exc:
            raise StorageError() from exc
        self._check(response, "download")
        return response.content

    def signed_url(self, token: str, bucket: str, path: str, expires_in: int = 300) -> str:
        try:
            response = self._client.post(
                f"{self._base}/object/sign/{self._key_path(bucket, path)}",
                json={"expiresIn": expires_in},
                headers=self._headers(token),
            )
        except httpx.HTTPError as exc:
            raise StorageError() from exc
        self._check(response, "sign")
        signed = str(response.json().get("signedURL") or response.json().get("signedUrl") or "")
        if not signed:
            raise StorageError()
        return signed if signed.startswith("http") else f"{self._base}{signed}"

    def delete(self, token: str, bucket: str, paths: list[str]) -> None:
        if not paths:
            return
        try:
            response = self._client.request(
                "DELETE",
                f"{self._base}/object/{quote(bucket)}",
                json={"prefixes": paths},
                headers=self._headers(token),
            )
        except httpx.HTTPError as exc:
            raise StorageError() from exc
        self._check(response, "delete")


@dataclass
class MemoryStorage:
    """In-memory stand-in with the same ownership rule as the real policies."""

    objects: dict[tuple[str, str], tuple[bytes, str]] = field(default_factory=dict)
    owner_of_token: dict[str, str] = field(default_factory=dict)

    def _allowed(self, token: str, path: str) -> None:
        owner = self.owner_of_token.get(token)
        if owner is None or not path.startswith(f"{owner}/"):
            raise StorageError("Storage refused the request.", code="storage_forbidden")

    def upload(self, token: str, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self._allowed(token, path)
        if (bucket, path) in self.objects:
            raise StorageError("The file already exists.", code="storage_conflict")
        self.objects[(bucket, path)] = (data, content_type)

    def download(self, token: str, bucket: str, path: str) -> bytes:
        self._allowed(token, path)
        if (bucket, path) not in self.objects:
            raise StorageError("The file was not found.", code="storage_not_found")
        return self.objects[(bucket, path)][0]

    def signed_url(self, token: str, bucket: str, path: str, expires_in: int = 300) -> str:
        self._allowed(token, path)
        if (bucket, path) not in self.objects:
            raise StorageError("The file was not found.", code="storage_not_found")
        return f"https://storage.test/{bucket}/{path}?expires={expires_in}"

    def delete(self, token: str, bucket: str, paths: list[str]) -> None:
        for path in paths:
            self._allowed(token, path)
            self.objects.pop((bucket, path), None)


@lru_cache
def _supabase_storage(base_url: str, api_key: str) -> SupabaseStorage:
    return SupabaseStorage(base_url, api_key)


def get_storage() -> FileStorage:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise ServiceUnavailableError(
            "File storage is not configured. Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.",
            code="storage_not_configured",
        )
    return _supabase_storage(settings.supabase_url, settings.supabase_publishable_key)
