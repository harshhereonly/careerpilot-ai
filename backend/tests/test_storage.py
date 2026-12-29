"""Supabase Storage client: forwards the caller's token and maps failures to safe errors."""

import json

import httpx
import pytest

from app.core.storage import MemoryStorage, StorageError, SupabaseStorage, object_path


def _storage(handler: httpx.MockTransport) -> SupabaseStorage:
    return SupabaseStorage("https://proj.supabase.co", "pub-key", httpx.Client(transport=handler))


def test_upload_sends_the_callers_token_and_the_public_key() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"Key": "resumes/u/a.pdf"})

    _storage(httpx.MockTransport(handle)).upload(
        "user-token", "resumes", "u/a.pdf", b"%PDF", "application/pdf"
    )
    request = seen[0]
    assert request.url == "https://proj.supabase.co/storage/v1/object/resumes/u/a.pdf"
    assert request.headers["authorization"] == "Bearer user-token"
    assert request.headers["apikey"] == "pub-key"
    assert request.headers["x-upsert"] == "false"
    assert request.content == b"%PDF"


def test_signed_url_is_made_absolute() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content) == {"expiresIn": 60}
        return httpx.Response(200, json={"signedURL": "/object/sign/resumes/u/a.pdf?token=x"})

    url = _storage(httpx.MockTransport(handle)).signed_url("t", "resumes", "u/a.pdf", 60)
    assert url == "https://proj.supabase.co/storage/v1/object/sign/resumes/u/a.pdf?token=x"


@pytest.mark.parametrize(
    ("status", "code"),
    [(403, "storage_forbidden"), (404, "storage_not_found"), (500, "storage_error")],
)
def test_failures_become_safe_errors(status: int, code: str) -> None:
    storage = _storage(httpx.MockTransport(lambda _r: httpx.Response(status, text="nope")))
    with pytest.raises(StorageError) as caught:
        storage.download("t", "resumes", "u/a.pdf")
    assert caught.value.code == code


def test_network_errors_become_storage_errors() -> None:
    def handle(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(StorageError):
        _storage(httpx.MockTransport(handle)).delete("t", "resumes", ["u/a.pdf"])


def test_memory_storage_enforces_the_owner_folder_rule() -> None:
    storage = MemoryStorage(owner_of_token={"alice": "a1", "bob": "b2"})
    path = object_path("a1", "r", "v1.pdf")
    storage.upload("alice", "resumes", path, b"x", "application/pdf")
    assert storage.download("alice", "resumes", path) == b"x"
    with pytest.raises(StorageError):
        storage.download("bob", "resumes", path)
    with pytest.raises(StorageError):
        storage.upload("bob", "resumes", object_path("a1", "evil.pdf"), b"x", "application/pdf")
