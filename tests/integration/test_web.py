from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.repositories import MemoryFactRepository
from app.llm.mock_client import MockLLMClient


def _item_json(**overrides: object) -> str:
    payload: dict[str, object] = {
        "item_type": "task",
        "title": "Отправить Ире договор",
        "due_date": None,
        "priority": "medium",
        "tags": ["договор"],
        "confidence": "high",
        "needs_review": False,
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def _capture_html(
    client: TestClient, app: FastAPI, text: str, response: str
) -> Any:
    app.state.llm_client = MockLLMClient(response)
    return client.post("/ui/capture", data={"text": text})


def test_inbox_page_and_capture(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    page = client.get("/")
    assert page.status_code == 200
    assert "Сбрось текст" in page.text

    captured = client.post(
        "/ui/capture", data={"text": "Завтра отправить Ире договор"}
    )
    assert captured.status_code == 200
    assert "Отправить Ире договор" in captured.text

    tasks = client.get("/ui/tasks")
    assert "Отправить Ире договор" in tasks.text


def test_review_page_and_confirm(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(title="Разобраться с важным", confidence="high")
    )
    client.post(
        "/ui/capture", data={"text": "Сделай важное, а остальное потом. Разберись."}
    )

    review_page = client.get("/review")
    assert review_page.status_code == 200
    assert "Слишком общий" in review_page.text

    task_id = _first_task_id(client)
    confirmed = client.post(
        f"/ui/items/{task_id}/review",
        data={"title": "Позвонить Ире", "priority": "high"},
    )
    assert confirmed.status_code == 200
    assert "Позвонить Ире" in client.get("/ui/tasks").text


def _first_task_id(client: TestClient) -> str:
    tasks = client.get("/tasks", params={"user_id": "u_1"}).json()
    return str(tasks[0]["id"])


def test_tasks_done_button(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    client.post("/ui/capture", data={"text": "Завтра отправить Ире договор"})
    task_id = _first_task_id(client)

    done = client.post(f"/ui/tasks/{task_id}/done")
    assert done.status_code == 200
    assert "выполнена" in done.text


def test_notes_page_lists_only_notes(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        [
            _item_json(item_type="note", title="Идея для поста", due_date=None),
            _item_json(title="Отправить Ире договор"),
        ]
    )
    client.post("/ui/capture", data={"text": "Идея для поста про доверие"})
    client.post("/ui/capture", data={"text": "Завтра отправить Ире договор"})

    page = client.get("/ui/notes")
    assert page.status_code == 200
    assert "Идея для поста" in page.text
    assert "Отправить Ире договор" not in page.text
    assert 'href="/ui/notes"' in page.text

    notes = client.get(
        "/items", params={"user_id": "u_1", "item_type": "note"}
    ).json()
    assert len(notes) == 1
    assert notes[0]["item_type"] == "note"

    assert client.get("/ui/notes?review=1").status_code == 200


def test_note_edit_and_delete_web(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(item_type="note", title="Идея", due_date=None)
    )
    client.post("/ui/capture", data={"text": "Идея для поста про доверие"})
    note_id = client.get("/items", params={"user_id": "u_1"}).json()[0]["id"]

    card = client.get(f"/ui/items/{note_id}")
    assert card.status_code == 200
    assert "Редактировать заметку" in card.text
    assert "Удалить заметку" in card.text

    edited = client.post(
        f"/ui/notes/{note_id}/edit",
        data={"text": "Обновлённая идея для поста", "tags": "идея, пост"},
    )
    assert edited.status_code == 200
    assert "Обновлённая идея для поста" in edited.text

    notes_page = client.get("/ui/notes")
    assert "Обновлённая идея для поста" in notes_page.text

    deleted = client.post(f"/ui/notes/{note_id}/delete")
    assert deleted.status_code == 200
    assert "Заметок пока нет" in deleted.text


def test_tasks_filters_point_to_web_routes(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    client.post("/ui/capture", data={"text": "Завтра отправить Ире договор"})

    page = client.get("/ui/tasks")
    assert page.status_code == 200
    assert 'href="/tasks' not in page.text
    assert 'href="/items' not in page.text
    assert 'href="/memory' not in page.text
    assert 'href="/ui/tasks?status=open"' in page.text

    for path in (
        "/ui/tasks",
        "/ui/tasks?status=open",
        "/ui/tasks?status=done",
        "/ui/tasks?review=1",
    ):
        assert client.get(path).status_code == 200


def test_journal_page_and_error_filter(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    client.post("/ui/capture", data={"text": "Завтра отправить Ире договор"})
    client.post("/ui/capture", data={"text": "   "})

    journal = client.get("/journal")
    assert journal.status_code == 200
    assert "ai.structure" in journal.text

    errors = client.get("/journal?errors=1")
    assert errors.status_code == 200
    assert "capture" in errors.text


def test_item_card_shows_audit(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(item_type="note", title="Идея", due_date=None)
    )
    client.post("/ui/capture", data={"text": "Идея для поста про доверие"})
    note_id = client.get("/items", params={"user_id": "u_1"}).json()[0]["id"]

    card = client.get(f"/ui/items/{note_id}")
    assert card.status_code == 200
    assert "Идея для поста про доверие" in card.text
    assert "Аудит элемента" in card.text
    assert "ai.structure" in card.text


def test_memory_page_create_and_delete(app: FastAPI, client: TestClient) -> None:
    page = client.get("/ui/memory")
    assert page.status_code == 200
    assert "Память команды" in page.text

    created = client.post(
        "/ui/memory", data={"key": "Ира", "value": "юрист, договоры"}
    )
    assert created.status_code == 200
    assert "Ира" in created.text

    with app.state.db.session() as session:
        facts = MemoryFactRepository(session).list(user_id="u_1")
        fact_id = facts[0].id

    deleted = client.post(f"/ui/memory/{fact_id}/delete")
    assert deleted.status_code == 200
    assert "Пока нет фактов" in deleted.text


def test_user_switch_and_isolation(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(_item_json())
    client.post("/ui/capture", data={"text": "Завтра отправить Ире договор"})
    task_id = _first_task_id(client)

    switched = client.post("/ui/user", data={"user_id": "u_2"})
    assert switched.status_code == 200
    assert 'value="u_2" selected' in switched.text

    foreign = client.get(f"/ui/items/{task_id}")
    assert foreign.status_code == 404
    assert "Элемент не найден" in foreign.text


def test_capture_text_is_escaped(app: FastAPI, client: TestClient) -> None:
    app.state.llm_client = MockLLMClient(
        _item_json(item_type="note", title="Заметка", due_date=None)
    )
    payload = "<script>alert(1)</script>"
    response = client.post("/ui/capture", data={"text": payload})

    assert response.status_code == 200
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text
    assert "<script>alert(1)</script>" not in response.text


def test_static_and_security_headers(client: TestClient) -> None:
    css = client.get("/static/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    assert css.headers["X-Content-Type-Options"] == "nosniff"
