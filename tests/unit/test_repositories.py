from __future__ import annotations

from datetime import date

from app.db.database import Database
from app.db.repositories import (
    AuditRepository,
    MemoryFactRepository,
    NoteRepository,
    TaskRepository,
)
from app.domain.enums import AuditStatus, Priority, TaskStatus


def test_task_lifecycle_and_idempotent_done(db: Database) -> None:
    with db.session() as session:
        repo = TaskRepository(session)
        task = repo.add(
            user_id="u_1",
            title="Купить кофе",
            due_date=date(2026, 12, 13),
            priority=Priority.HIGH,
            tags=["покупки"],
        )
        task_id = task.id

        assert task.status == TaskStatus.OPEN
        assert task.priority == Priority.HIGH
        assert repo.get(task_id, "u_1") is not None
        assert repo.get(task_id, "u_2") is None

        first = repo.mark_done(task_id, "u_1")
        second = repo.mark_done(task_id, "u_1")
        assert first is not None and first.status == TaskStatus.DONE
        assert second is not None and second.status == TaskStatus.DONE


def test_task_filters(db: Database) -> None:
    with db.session() as session:
        repo = TaskRepository(session)
        repo.add(user_id="u_1", title="Open task")
        done = repo.add(user_id="u_1", title="Done task")
        repo.add(
            user_id="u_1",
            title="Review task",
            needs_review=True,
            review_reason="LOW_CONFIDENCE",
        )
        repo.add(user_id="u_2", title="Alien task")
        repo.mark_done(done.id, "u_1")

        assert len(repo.list(user_id="u_1")) == 3
        assert len(repo.list(user_id="u_1", status="open")) == 2
        assert len(repo.list(user_id="u_1", status="done")) == 1
        assert len(repo.list(user_id="u_1", needs_review=True)) == 1


def test_task_confirm_review(db: Database) -> None:
    with db.session() as session:
        repo = TaskRepository(session)
        task = repo.add(
            user_id="u_1",
            title="Потом",
            needs_review=True,
            review_reason="VAGUE_INPUT",
        )
        updated = repo.confirm_review(
            task.id, "u_1", title="Позвонить Ире", priority=Priority.HIGH
        )
        assert updated is not None
        assert updated.needs_review is False
        assert updated.review_reason is None
        assert updated.title == "Позвонить Ире"
        assert updated.priority == Priority.HIGH


def test_notes_and_isolation(db: Database) -> None:
    with db.session() as session:
        repo = NoteRepository(session)
        note = repo.add(user_id="u_1", text="Идея для поста", tags=["идея"])
        assert note.tags == ["идея"]
        assert repo.get(note.id, "u_1") is not None
        assert repo.get(note.id, "u_2") is None
        assert repo.list(user_id="u_1") == [note]
        assert repo.list(user_id="u_2") == []

        updated = repo.confirm_review(
            note.id, "u_1", text="Идея для поста: сравнить промпт и требования"
        )
        assert updated is not None
        assert updated.needs_review is False


def test_memory_facts(db: Database) -> None:
    with db.session() as session:
        repo = MemoryFactRepository(session)
        fact = repo.add(user_id="u_1", key="Ира", value="юрист")
        assert repo.list(user_id="u_1") == [fact]
        assert repo.delete(fact.id, "u_2") is False
        assert repo.delete(fact.id, "u_1") is True
        assert repo.list(user_id="u_1") == []


def test_audit_runs(db: Database) -> None:
    with db.session() as session:
        repo = AuditRepository(session)
        run = repo.add(
            action="ai.structure",
            input_payload={"text": "Купить кофе"},
            output_payload={"item_type": "task"},
            entity_type="task",
            entity_id="task-1",
            duration_ms=42,
        )
        repo.add(
            action="capture",
            input_payload={"text": "?"},
            status=AuditStatus.ERROR,
            error="VAGUE_INPUT",
        )
        assert run.duration_ms == 42
        assert len(repo.list()) == 2
        assert len(repo.list(status="error")) == 1
        assert repo.list_for_entity(entity_type="task", entity_id="task-1") == [run]
