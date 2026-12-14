from __future__ import annotations

from fastapi.testclient import TestClient

from app.security import InMemoryRateLimiter


def test_rate_limiter_allows_then_blocks() -> None:
    limiter = InMemoryRateLimiter(limit=2, window_seconds=60)
    assert limiter.check("ip") == (True, 0)
    assert limiter.check("ip") == (True, 0)
    allowed, retry_after = limiter.check("ip")
    assert allowed is False
    assert retry_after >= 1


def test_rate_limiter_zero_means_disabled() -> None:
    limiter = InMemoryRateLimiter(limit=0)
    assert limiter.check("ip") == (True, 0)
    assert limiter.check("ip") == (True, 0)


def test_security_headers_are_present(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_cross_origin_mutation_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/healthz",
        headers={"Origin": "http://evil.example"},
    )
    assert response.status_code == 403


def test_same_origin_mutation_passes_middleware(client: TestClient) -> None:
    response = client.post(
        "/healthz",
        headers={"Origin": "http://testserver"},
    )
    assert response.status_code == 405


def test_local_alias_origin_passes_middleware(client: TestClient) -> None:
    response = client.post(
        "/healthz",
        headers={"Origin": "http://127.0.0.1:8001"},
    )
    assert response.status_code == 405


def test_sec_fetch_same_origin_is_trusted(client: TestClient) -> None:
    response = client.post(
        "/healthz",
        headers={
            "Origin": "http://evil.example",
            "Sec-Fetch-Site": "same-origin",
        },
    )
    assert response.status_code == 405


def test_null_origin_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/healthz",
        headers={"Origin": "null"},
    )
    assert response.status_code == 403
