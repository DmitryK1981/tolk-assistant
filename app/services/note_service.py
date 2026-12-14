"""Редактирование и удаление заметок."""

from __future__ import annotations

from time import perf_counter

from app.config import Settings
from app.db.repositories import NoteRepository
from app.domain.enums import AuditStatus
from app.domain.errors import ItemNotFoundError
from app.domain.schemas import NoteOut, NoteUpdateRequest
from app.domain.validation import clean_tags, validate_text, validate_user_id
from app.services.audit_service import AuditService


class NoteService:
    def __init__(
        self,
        *,
        settings: Settings,
        notes: NoteRepository,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._notes = notes
        self._audit = audit

    def update(self, note_id: str, payload: NoteUpdateRequest) -> NoteOut:
        started = perf_counter()
        user = validate_user_id(payload.user_id, self._settings.allowed_users)
        text = (
            validate_text(payload.text, max_length=self._settings.max_text_length)
            if payload.text is not None
            else None
        )
        tags = clean_tags(payload.tags) if payload.tags is not None else None

        note = self._notes.update(note_id, user, text=text, tags=tags)
        if note is None:
            raise ItemNotFoundError("note not found")
        result = NoteOut.model_validate(note)

        self._audit.record(
            action="notes.update",
            input_payload={
                "note_id": note_id,
                "user_id": user,
                "changes": payload.model_dump(exclude_none=True),
            },
            output_payload=result,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type="note",
            entity_id=note_id,
        )
        return result

    def delete(self, note_id: str, user_id: str) -> None:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        if not self._notes.delete(note_id, user):
            raise ItemNotFoundError("note not found")

        self._audit.record(
            action="notes.delete",
            input_payload={"note_id": note_id, "user_id": user},
            output_payload={"status": "ok", "note_id": note_id},
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type="note",
            entity_id=note_id,
        )
