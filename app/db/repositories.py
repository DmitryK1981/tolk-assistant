"""Репозитории: единственный слой, который знает про SQLAlchemy-запросы.

Сервисы работают с репозиториями через конструктор, а не с сессией напрямую.
Все методы проверяют ``user_id`` там, где это важно, чтобы исключить
чтение/изменение чужих записей.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditRun, MemoryFact, Note, Task
from app.domain.enums import AuditStatus, Priority, TaskStatus


def _dump(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


class TaskRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        user_id: str,
        title: str,
        due_date: date | None = None,
        priority: Priority | str = Priority.MEDIUM,
        tags: list[str] | None = None,
        needs_review: bool = False,
        review_reason: str | None = None,
        status: TaskStatus | str = TaskStatus.OPEN,
    ) -> Task:
        task = Task(
            user_id=user_id,
            title=title,
            due_date=due_date,
            priority=str(priority),
            tags=list(tags or []),
            needs_review=needs_review,
            review_reason=review_reason,
            status=str(status),
        )
        self._session.add(task)
        self._session.flush()
        return task

    def get(self, task_id: str, user_id: str | None = None) -> Task | None:
        task = self._session.get(Task, task_id)
        if task is None:
            return None
        if user_id is not None and task.user_id != user_id:
            return None
        return task

    def list(
        self,
        *,
        user_id: str,
        status: TaskStatus | str | None = None,
        needs_review: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Task]:
        stmt = select(Task).where(Task.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Task.status == str(status))
        if needs_review is not None:
            stmt = stmt.where(Task.needs_review.is_(needs_review))
        stmt = (
            stmt.order_by(Task.created_at.desc(), Task.id.desc())
            .limit(max(1, min(limit, 500)))
            .offset(max(0, offset))
        )
        return list(self._session.scalars(stmt))

    def mark_done(self, task_id: str, user_id: str) -> Task | None:
        task = self.get(task_id, user_id)
        if task is None:
            return None
        if task.status != TaskStatus.DONE:
            task.status = TaskStatus.DONE.value
            self._session.flush()
        return task

    def confirm_review(
        self,
        task_id: str,
        user_id: str,
        *,
        title: str,
        priority: Priority | str,
    ) -> Task | None:
        task = self.get(task_id, user_id)
        if task is None:
            return None
        task.title = title
        task.priority = str(priority)
        task.needs_review = False
        task.review_reason = None
        self._session.flush()
        return task


class NoteRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        user_id: str,
        text: str,
        tags: list[str] | None = None,
        needs_review: bool = False,
        review_reason: str | None = None,
    ) -> Note:
        note = Note(
            user_id=user_id,
            text=text,
            tags=list(tags or []),
            needs_review=needs_review,
            review_reason=review_reason,
        )
        self._session.add(note)
        self._session.flush()
        return note

    def get(self, note_id: str, user_id: str | None = None) -> Note | None:
        note = self._session.get(Note, note_id)
        if note is None:
            return None
        if user_id is not None and note.user_id != user_id:
            return None
        return note

    def list(
        self,
        *,
        user_id: str,
        needs_review: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Note]:
        stmt = select(Note).where(Note.user_id == user_id)
        if needs_review is not None:
            stmt = stmt.where(Note.needs_review.is_(needs_review))
        stmt = (
            stmt.order_by(Note.created_at.desc(), Note.id.desc())
            .limit(max(1, min(limit, 500)))
            .offset(max(0, offset))
        )
        return list(self._session.scalars(stmt))

    def confirm_review(
        self,
        note_id: str,
        user_id: str,
        *,
        text: str,
        tags: list[str] | None = None,
    ) -> Note | None:
        note = self.get(note_id, user_id)
        if note is None:
            return None
        note.text = text
        if tags is not None:
            note.tags = list(tags)
        note.needs_review = False
        note.review_reason = None
        self._session.flush()
        return note

    def update(
        self,
        note_id: str,
        user_id: str,
        *,
        text: str | None = None,
        tags: list[str] | None = None,
    ) -> Note | None:
        note = self.get(note_id, user_id)
        if note is None:
            return None
        if text is not None:
            note.text = text
        if tags is not None:
            note.tags = list(tags)
        self._session.flush()
        return note

    def delete(self, note_id: str, user_id: str) -> bool:
        note = self.get(note_id, user_id)
        if note is None:
            return False
        self._session.delete(note)
        self._session.flush()
        return True


class MemoryFactRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, *, user_id: str, key: str, value: str) -> MemoryFact:
        fact = MemoryFact(user_id=user_id, key=key.strip(), value=value.strip())
        self._session.add(fact)
        self._session.flush()
        return fact

    def list(self, *, user_id: str, limit: int = 100) -> list[MemoryFact]:
        stmt = (
            select(MemoryFact)
            .where(MemoryFact.user_id == user_id)
            .order_by(MemoryFact.created_at.desc(), MemoryFact.id.desc())
            .limit(max(1, min(limit, 500)))
        )
        return list(self._session.scalars(stmt))

    def delete(self, fact_id: str, user_id: str) -> bool:
        fact = self._session.get(MemoryFact, fact_id)
        if fact is None or fact.user_id != user_id:
            return False
        self._session.delete(fact)
        self._session.flush()
        return True


class AuditRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        action: str,
        input_payload: Any,
        output_payload: Any = None,
        status: AuditStatus | str = AuditStatus.OK,
        error: str | None = None,
        duration_ms: int = 0,
        entity_type: str | None = None,
        entity_id: str | None = None,
    ) -> AuditRun:
        run = AuditRun(
            action=action,
            input_payload=_dump(input_payload) or "",
            output_payload=_dump(output_payload),
            status=str(status),
            error=error,
            duration_ms=max(0, duration_ms),
            entity_type=entity_type,
            entity_id=entity_id,
        )
        self._session.add(run)
        self._session.flush()
        return run

    def get(self, run_id: str) -> AuditRun | None:
        return self._session.get(AuditRun, run_id)

    def list(
        self,
        *,
        limit: int = 100,
        status: AuditStatus | str | None = None,
    ) -> list[AuditRun]:
        stmt = select(AuditRun)
        if status is not None:
            stmt = stmt.where(AuditRun.status == str(status))
        stmt = stmt.order_by(AuditRun.created_at.desc(), AuditRun.id.desc()).limit(
            max(1, min(limit, 500))
        )
        return list(self._session.scalars(stmt))

    def list_for_entity(self, *, entity_type: str, entity_id: str) -> list[AuditRun]:
        stmt = (
            select(AuditRun)
            .where(AuditRun.entity_type == entity_type, AuditRun.entity_id == entity_id)
            .order_by(AuditRun.created_at.desc(), AuditRun.id.desc())
        )
        return list(self._session.scalars(stmt))
