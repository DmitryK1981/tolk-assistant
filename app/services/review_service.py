"""Сценарий «ручная проверка»: правка и подтверждение элемента."""

from __future__ import annotations

from time import perf_counter

from app.config import Settings
from app.db.repositories import NoteRepository, TaskRepository
from app.domain.enums import AuditStatus, ItemType, Priority
from app.domain.errors import InvalidInputError, ItemNotFoundError
from app.domain.schemas import ItemOut, ReviewRequest
from app.domain.validation import validate_text, validate_user_id
from app.services.audit_service import AuditService
from app.services.mappers import note_to_item, task_to_item


class ReviewService:
    def __init__(
        self,
        *,
        settings: Settings,
        tasks: TaskRepository,
        notes: NoteRepository,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._tasks = tasks
        self._notes = notes
        self._audit = audit

    def review(
        self, *, item_id: str, user_id: str, payload: ReviewRequest
    ) -> ItemOut:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)

        task = self._tasks.get(item_id, user)
        if task is not None:
            title = payload.title if payload.title is not None else task.title
            normalized_title = " ".join(title.split())
            if not normalized_title:
                raise InvalidInputError("title must not be empty")
            priority = payload.priority or Priority(task.priority)
            updated = self._tasks.confirm_review(
                item_id, user, title=normalized_title, priority=priority
            )
            if updated is None:
                raise ItemNotFoundError("task not found")
            item = task_to_item(updated)
            entity_type = ItemType.TASK.value
        else:
            note = self._notes.get(item_id, user)
            if note is None:
                raise ItemNotFoundError("item not found")
            text = payload.text if payload.text is not None else note.text
            normalized_text = validate_text(
                text, max_length=self._settings.max_text_length
            )
            tags = payload.tags if payload.tags is not None else list(note.tags or [])
            updated_note = self._notes.confirm_review(
                item_id, user, text=normalized_text, tags=tags
            )
            if updated_note is None:
                raise ItemNotFoundError("note not found")
            item = note_to_item(updated_note)
            entity_type = ItemType.NOTE.value

        self._audit.record(
            action="items.review",
            input_payload={
                "item_id": item_id,
                "user_id": user,
                "changes": payload.model_dump(exclude_none=True),
            },
            output_payload=item,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type=entity_type,
            entity_id=item_id,
        )
        return item
