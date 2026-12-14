from __future__ import annotations

from fastapi.testclient import TestClient


def test_healthz_ok(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_docs_available_in_test_environment(client: TestClient) -> None:
    response = client.get("/docs")
    assert response.status_code == 200
