"""Сценарий «захват»: текст → структурирование → задача/заметка → аудит."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from app.config import Settings
from app.db.repositories import (
    MemoryFactRepository,
    NoteRepository,
    TaskRepository,
)
from app.domain.enums import AuditStatus, ItemType
from app.domain.validation import validate_text, validate_user_id
from app.services.audit_service import AuditService
from app.services.structure_service import StructureService


@dataclass(frozen=True)
class CaptureResult:
    item_id: str
    item_type: ItemType
    needs_review: bool
    review_reason: str | None
    audit_status: AuditStatus

    def response_payload(self) -> dict[str, object]:
        return {
            "status": "ok",
            "item_id": self.item_id,
            "item_type": self.item_type.value,
            "needs_review": self.needs_review,
        }


class CaptureService:
    def __init__(
        self,
        *,
        settings: Settings,
        structurer: StructureService,
        tasks: TaskRepository,
        notes: NoteRepository,
        memory: MemoryFactRepository,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._structurer = structurer
        self._tasks = tasks
        self._notes = notes
        self._memory = memory
        self._audit = audit

    def capture(self, text: str, user_id: str) -> CaptureResult:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        normalized_text = validate_text(text, max_length=self._settings.max_text_length)

        facts = [
            f"{fact.key}: {fact.value}"
            for fact in self._memory.list(user_id=user, limit=20)
        ]
        outcome = self._structurer.structure(normalized_text, memory_facts=facts)

        if outcome.item.item_type == ItemType.TASK:
            task = self._tasks.add(
                user_id=user,
                title=outcome.item.title,
                due_date=outcome.item.due_date,
                priority=outcome.item.priority,
                tags=outcome.item.tags,
                needs_review=outcome.needs_review,
                review_reason=outcome.review_reason,
            )
            item_id = task.id
            item_type = ItemType.TASK
        else:
            note = self._notes.add(
                user_id=user,
                text=normalized_text,
                tags=outcome.item.tags,
                needs_review=outcome.needs_review,
                review_reason=outcome.review_reason,
            )
            item_id = note.id
            item_type = ItemType.NOTE

        response_payload = {
            "status": "ok",
            "item_id": item_id,
            "item_type": item_type.value,
            "needs_review": outcome.needs_review,
        }
        total_duration_ms = max(0, int((perf_counter() - started) * 1000))

        # Отдельный запуск ИИ-операции: в нём виден «сырой» структурированный
        # ответ и метаданные модели, по которым можно объяснить решение.
        self._audit.record(
            action="ai.structure",
            input_payload={
                "text": normalized_text,
                "user_id": user,
                "memory_facts": facts,
                "source": "capture",
            },
            output_payload={
                "item": outcome.item,
                "raw_content": outcome.raw_content,
                "model": outcome.model,
                "structured_mode": outcome.structured_mode,
                "prompt_tokens": outcome.prompt_tokens,
                "completion_tokens": outcome.completion_tokens,
                "repair_attempted": outcome.repair_attempted,
            },
            status=outcome.status,
            error=outcome.review_reason,
            duration_ms=outcome.duration_ms,
            entity_type=item_type.value,
            entity_id=item_id,
        )
        self._audit.record(
            action="capture",
            input_payload={"text": normalized_text, "user_id": user},
            output_payload=response_payload,
            status=outcome.status,
            error=outcome.review_reason,
            duration_ms=total_duration_ms,
            entity_type=item_type.value,
            entity_id=item_id,
        )

        return CaptureResult(
            item_id=item_id,
            item_type=item_type,
            needs_review=outcome.needs_review,
            review_reason=outcome.review_reason,
            audit_status=outcome.status,
        )
