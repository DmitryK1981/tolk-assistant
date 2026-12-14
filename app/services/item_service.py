"""Лента «Входящие» и карточка элемента."""

from __future__ import annotations

from time import perf_counter

from app.config import Settings
from app.db.repositories import NoteRepository, TaskRepository
from app.domain.enums import AuditStatus, ItemType
from app.domain.errors import ItemNotFoundError
from app.domain.schemas import AuditOut, ItemCardOut, ItemOut
from app.domain.validation import validate_user_id
from app.services.audit_service import AuditService
from app.services.mappers import note_to_item, task_to_item


class ItemService:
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

    def list(
        self,
        *,
        user_id: str,
        needs_review: bool | None = None,
        item_type: ItemType | None = None,
        limit: int = 50,
    ) -> list[ItemOut]:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        safe_limit = max(1, min(limit, 500))

        tasks = (
            []
            if item_type == ItemType.NOTE
            else self._tasks.list(
                user_id=user, needs_review=needs_review, limit=safe_limit
            )
        )
        notes = (
            []
            if item_type == ItemType.TASK
            else self._notes.list(
                user_id=user, needs_review=needs_review, limit=safe_limit
            )
        )
        items = [task_to_item(task) for task in tasks]
        items.extend(note_to_item(note) for note in notes)
        items.sort(key=lambda item: (item.created_at, item.id), reverse=True)
        items = items[:safe_limit]

        self._audit.record(
            action="items.list",
            input_payload={
                "user_id": user,
                "needs_review": needs_review,
                "item_type": item_type.value if item_type else None,
                "limit": safe_limit,
            },
            output_payload=items,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        return items

    def card(self, *, item_id: str, user_id: str) -> ItemCardOut:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)

        task = self._tasks.get(item_id, user)
        if task is not None:
            item = task_to_item(task)
            entity_type = ItemType.TASK.value
        else:
            note = self._notes.get(item_id, user)
            if note is None:
                raise ItemNotFoundError("item not found")
            item = note_to_item(note)
            entity_type = ItemType.NOTE.value

        runs = self._audit.list_for_entity(entity_type=entity_type, entity_id=item_id)
        card = ItemCardOut(
            item=item,
            audit=[AuditOut.from_run(run) for run in runs],
        )
        self._audit.record(
            action="items.get",
            input_payload={"item_id": item_id, "user_id": user},
            output_payload={"item_id": item_id, "item_type": entity_type},
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type=entity_type,
            entity_id=item_id,
        )
        return card
