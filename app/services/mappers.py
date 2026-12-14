"""Преобразование ORM-моделей в API-представления."""

from __future__ import annotations

from app.db.models import Note, Task
from app.domain.enums import ItemType, Priority, TaskStatus
from app.domain.schemas import ItemOut


def task_to_item(task: Task) -> ItemOut:
    return ItemOut(
        item_type=ItemType.TASK,
        id=task.id,
        created_at=task.created_at,
        title=task.title,
        due_date=task.due_date,
        priority=Priority(task.priority),
        status=TaskStatus(task.status),
        tags=list(task.tags or []),
        needs_review=task.needs_review,
        review_reason=task.review_reason,
    )


def note_to_item(note: Note) -> ItemOut:
    text = note.text.strip()
    first_line = text.splitlines()[0] if text else "Заметка"
    return ItemOut(
        item_type=ItemType.NOTE,
        id=note.id,
        created_at=note.created_at,
        title=first_line[:120] or "Заметка",
        tags=list(note.tags or []),
        needs_review=note.needs_review,
        review_reason=note.review_reason,
        text=note.text,
    )
