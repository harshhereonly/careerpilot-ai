"""Rate limiting: per address for the whole API, per user for expensive endpoints."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter, client_address
from app.main import create_app


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_the_limit_then_reports_the_wait() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(clock)
    assert [limiter.hit("k", 3) for _ in range(3)] == [None, None, None]
    wait = limiter.hit("k", 3)
    assert wait is not None
    assert 0 < wait <= 60


def test_window_slides() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(clock)
    for _ in range(2):
        limiter.hit("k", 2)
    assert limiter.hit("k", 2) is not None
    clock.now += 61
    assert limiter.hit("k", 2) is None


def test_keys_are_independent() -> None:
    limiter = SlidingWindowLimiter(FakeClock())
    assert limiter.hit("a", 1) is None
    assert limiter.hit("b", 1) is None
    assert limiter.hit("a", 1) is not None


def test_last_forwarded_address_is_used_because_earlier_ones_can_be_forged() -> None:
    scope = {"headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.9")], "client": ("10.0.0.1", 1)}
    assert client_address(scope) == "203.0.113.9"
    assert client_address({"headers": [], "client": ("10.0.0.1", 1)}) == "10.0.0.1"


def _client(per_minute: int) -> TestClient:
    return TestClient(
        create_app(Settings(_env_file=None, rate_limit_per_minute=per_minute)),
        raise_server_exceptions=False,
    )


def test_api_returns_429_with_retry_after_and_the_error_envelope() -> None:
    with _client(2) as client:
        statuses = [client.get("/api/v1/me").status_code for _ in range(3)]
        assert statuses[:2] == [401, 401]
        assert statuses[2] == 429
        response = client.get("/api/v1/me")
        assert response.headers["Retry-After"].isdigit()
        assert response.json()["error"]["code"] == "rate_limited"
        assert response.headers.get("X-Request-ID")


def test_health_checks_are_never_limited() -> None:
    with _client(1) as client:
        assert all(client.get("/api/v1/health").status_code == 200 for _ in range(5))


def test_zero_disables_the_limit() -> None:
    with _client(0) as client:
        assert all(client.get("/api/v1/me").status_code == 401 for _ in range(5))
