"""In-process rate limiting.

Two layers:

* ``RateLimitMiddleware`` caps requests per client address across the whole API, before any
  authentication or database work happens.
* ``limit(...)`` is a dependency for expensive endpoints (AI, external providers), keyed by the
  authenticated user.

Counters live in this process. That is correct for one API instance (the current deployment);
with several instances each keeps its own count, so the effective limit multiplies. Moving the
store to Redis is the documented next step when the API scales out.
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from fastapi import Depends
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import AppError, error_response
from app.modules.auth.deps import CurrentUser

_EXEMPT_PREFIXES = ("/api/v1/health",)


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Too many requests. Slow down and try again shortly."


class SlidingWindowLimiter:
    """Counts hits per key over the last ``window`` seconds. Thread-safe."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._last_sweep = clock()

    def hit(self, key: str, limit: int, window: float = 60.0) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until the next hit is allowed."""
        now = self._clock()
        with self._lock:
            self._sweep(now, window)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return max(hits[0] + window - now, 0.0)
            hits.append(now)
            return None

    def _sweep(self, now: float, window: float) -> None:
        # Drop idle keys now and then so memory does not grow with every address ever seen.
        if now - self._last_sweep < window:
            return
        self._last_sweep = now
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= now - window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_address(scope: Scope) -> str:
    """The address the platform's proxy saw.

    Render (and most proxies) append the real client address to X-Forwarded-For, so the last
    entry is the trustworthy one; earlier entries can be forged by the caller.
    """
    for name, value in scope.get("headers", []):
        if name == b"x-forwarded-for":
            parts = [p.strip() for p in value.decode("latin-1").split(",") if p.strip()]
            if parts:
                return str(parts[-1])
    client = scope.get("client")
    return str(client[0]) if client else "unknown"


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, *, per_minute: int, limiter: SlidingWindowLimiter) -> None:
        self.app = app
        self.per_minute = per_minute
        self.limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or self.per_minute <= 0
            or scope["method"] == "OPTIONS"
            or scope["path"].startswith(_EXEMPT_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return
        retry_after = self.limiter.hit(f"ip:{client_address(scope)}", self.per_minute)
        if retry_after is None:
            await self.app(scope, receive, send)
            return
        response = error_response(
            429,
            "rate_limited",
            "Too many requests. Slow down and try again shortly.",
            headers={"Retry-After": str(max(1, round(retry_after)))},
        )
        await response(scope, receive, send)


# Shared by every per-user limit. Tests reset it between runs.
user_limiter = SlidingWindowLimiter()


def limit(bucket: str, per_minute: int) -> Any:
    """Route dependency: at most ``per_minute`` calls per user to endpoints sharing ``bucket``.

    Use as ``@router.post(..., dependencies=[limit("bucket", 10)])``.
    """

    def dependency(user: CurrentUser) -> None:
        retry_after = user_limiter.hit(f"{bucket}:{user.id}", per_minute)
        if retry_after is not None:
            raise RateLimitedError(headers={"Retry-After": str(max(1, round(retry_after)))})

    return Depends(dependency)
