from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.llm.mock_client import MockLLMClient


def _item_json(**overrides: object) -> str:
    payload: dict[str, object] = {
        "item_type": "task",
        "title": "Отправить Ире договор",
        "due_date": "2026-12-13",
        "priority": "medium",
        "tags": ["договор", "Ира"],
        "confidence": "high",
        "needs_review": False,
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def _capture(client: TestClient, text: str, user_id: str = "u_1") -> dict[str, Any]:
    response = client.post("/capture", json={"text": text, "user_id": user_id})
    assert response.status_code == 200, response.text
    return response.json()


def test_capture_task_done_flow(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())

    captured = _capture(client, "Завтра отправить Ире договор")
    assert captured["item_type"] == "task"
    assert captured["needs_review"] is False
    task_id = captured["item_id"]

    tasks = client.get("/tasks", params={"user_id": "u_1"}).json()
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Отправить Ире договор"
    assert tasks[0]["status"] == "open"

    assert client.post(
        f"/tasks/{task_id}/done", json={"user_id": "u_1"}
    ).status_code == 200
    assert client.post(
        f"/tasks/{task_id}/done", json={"user_id": "u_1"}
    ).status_code == 200

    done = client.get("/tasks", params={"user_id": "u_1", "status": "done"}).json()
    assert len(done) == 1
    assert done[0]["status"] == "done"


def test_capture_note_and_card(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(
            item_type="note",
            title="Идея для поста",
            tags=["идея"],
            due_date=None,
        )
    )
    text = "Идея для поста: сравнить промпт и требования на одном примере."
    captured = _capture(client, text)
    assert captured["item_type"] == "note"

    items = client.get("/items", params={"user_id": "u_1"}).json()
    assert len(items) == 1
    assert items[0]["item_type"] == "note"
    assert items[0]["text"] == text

    card = client.get(
        f"/items/{captured['item_id']}", params={"user_id": "u_1"}
    ).json()
    actions = [run["action"] for run in card["audit"]]
    assert "ai.structure" in actions
    assert "capture" in actions


def test_vague_input_review_flow(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(title="Разобраться с важным", confidence="high", needs_review=False)
    )
    captured = _capture(client, "Сделай важное, а остальное потом. Разберись.")
    assert captured["needs_review"] is True

    items = client.get(
        "/items", params={"user_id": "u_1", "needs_review": "true"}
    ).json()
    assert len(items) == 1
    assert items[0]["review_reason"] == "VAGUE_INPUT"

    reviewed = client.patch(
        f"/items/{captured['item_id']}/review",
        json={
            "user_id": "u_1",
            "title": "Позвонить Ире и согласовать договор",
            "priority": "high",
        },
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["needs_review"] is False
    assert reviewed.json()["review_reason"] is None
    assert reviewed.json()["priority"] == "high"

    remaining = client.get(
        "/items", params={"user_id": "u_1", "needs_review": "true"}
    ).json()
    assert remaining == []


def test_structure_endpoint_returns_strict_json(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    response = client.post(
        "/ai/structure", json={"text": "Завтра отправить Ире договор"}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data) == {
        "item_type",
        "title",
        "due_date",
        "priority",
        "tags",
        "confidence",
        "needs_review",
    }
    assert data["item_type"] == "task"

    audit = client.get("/audit", params={"limit": 100}).json()
    ai_runs = [run for run in audit if run["action"] == "ai.structure"]
    assert ai_runs
    payload = json.loads(ai_runs[0]["output"])
    assert payload["item"]["title"] == "Отправить Ире договор"
    assert ai_runs[0]["status"] == "ok"


def test_validation_errors_are_audited(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())

    empty = client.post("/capture", json={"text": "   ", "user_id": "u_1"})
    assert empty.status_code == 422

    unknown = client.post("/capture", json={"text": "Купить кофе", "user_id": "u_x"})
    assert unknown.status_code == 422

    bad_structure = client.post("/ai/structure", json={"text": ""})
    assert bad_structure.status_code == 422

    audit = client.get("/audit", params={"status": "error"}).json()
    actions = [run["action"] for run in audit]
    assert actions.count("capture") >= 2
    assert "ai.structure" in actions


def test_task_isolation_and_not_found(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    captured = _capture(client, "Завтра отправить Ире договор")

    assert client.post(
        f"/tasks/{captured['item_id']}/done", json={"user_id": "u_2"}
    ).status_code == 404
    assert client.get(
        f"/items/{captured['item_id']}", params={"user_id": "u_2"}
    ).status_code == 404
    assert client.patch(
        f"/items/{captured['item_id']}/review",
        json={"user_id": "u_2", "title": "Чужая задача"},
    ).status_code == 404


def test_note_update_and_delete(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(item_type="note", title="Идея", due_date=None)
    )
    captured = _capture(client, "Идея для поста про доверие")
    note_id = captured["item_id"]

    updated = client.patch(
        f"/notes/{note_id}",
        json={
            "user_id": "u_1",
            "text": "Обновлённая идея для поста",
            "tags": ["идея", "пост"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["text"] == "Обновлённая идея для поста"
    assert updated.json()["tags"] == ["идея", "пост"]

    assert client.patch(
        f"/notes/{note_id}",
        json={"user_id": "u_2", "text": "Чужая правка"},
    ).status_code == 404
    assert client.delete(
        f"/notes/{note_id}", params={"user_id": "u_2"}
    ).status_code == 404

    deleted = client.delete(f"/notes/{note_id}", params={"user_id": "u_1"})
    assert deleted.status_code == 200
    assert client.get(
        f"/items/{note_id}", params={"user_id": "u_1"}
    ).status_code == 404

    audit = client.get("/audit", params={"limit": 100}).json()
    actions = [run["action"] for run in audit]
    assert "notes.update" in actions
    assert "notes.delete" in actions


def test_memory_crud(app: FastAPI, client: TestClient) -> None:
    created = client.post(
        "/memory",
        json={"user_id": "u_1", "key": "Ира", "value": "юрист, договоры"},
    )
    assert created.status_code == 200, created.text
    fact_id = created.json()["id"]

    facts = client.get("/memory", params={"user_id": "u_1"}).json()
    assert len(facts) == 1
    assert facts[0]["key"] == "Ира"

    deleted = client.delete(f"/memory/{fact_id}", params={"user_id": "u_1"})
    assert deleted.status_code == 200
    assert client.get("/memory", params={"user_id": "u_1"}).json() == []


def test_export_json_and_csv(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    _capture(client, "Завтра отправить Ире договор")

    json_export = client.get(
        "/export", params={"user_id": "u_1", "type": "tasks", "format": "json"}
    )
    assert json_export.status_code == 200
    assert "attachment" in json_export.headers["content-disposition"]
    assert json.loads(json_export.text)[0]["title"] == "Отправить Ире договор"

    csv_export = client.get(
        "/export", params={"user_id": "u_1", "type": "items", "format": "csv"}
    )
    assert csv_export.status_code == 200
    assert "item_type" in csv_export.text
    assert "task" in csv_export.text


def test_audit_filter_and_details(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    _capture(client, "Завтра отправить Ире договор")
    client.post("/capture", json={"text": "   ", "user_id": "u_1"})

    errors = client.get("/audit", params={"status": "error"}).json()
    assert errors
    assert all(run["status"] == "error" for run in errors)

    detail = client.get(f"/audit/{errors[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["action"] == "capture"
