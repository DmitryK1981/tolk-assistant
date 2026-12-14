"""Память команды: факты, которые подмешиваются в контекст LLM."""

from __future__ import annotations

from time import perf_counter

from app.config import Settings
from app.db.repositories import MemoryFactRepository
from app.domain.enums import AuditStatus
from app.domain.errors import ItemNotFoundError
from app.domain.schemas import MemoryFactCreate, MemoryFactOut
from app.domain.validation import validate_user_id
from app.services.audit_service import AuditService


class MemoryService:
    def __init__(
        self,
        *,
        settings: Settings,
        memory: MemoryFactRepository,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._memory = memory
        self._audit = audit

    def list(self, *, user_id: str) -> list[MemoryFactOut]:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        facts = [
            MemoryFactOut.model_validate(fact)
            for fact in self._memory.list(user_id=user, limit=200)
        ]
        self._audit.record(
            action="memory.list",
            input_payload={"user_id": user},
            output_payload=facts,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        return facts

    def create(self, payload: MemoryFactCreate) -> MemoryFactOut:
        started = perf_counter()
        user = validate_user_id(payload.user_id, self._settings.allowed_users)
        fact = self._memory.add(
            user_id=user,
            key=payload.key.strip(),
            value=payload.value.strip(),
        )
        result = MemoryFactOut.model_validate(fact)
        self._audit.record(
            action="memory.create",
            input_payload=payload,
            output_payload=result,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type="memory_fact",
            entity_id=fact.id,
        )
        return result

    def delete(self, *, fact_id: str, user_id: str) -> None:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        if not self._memory.delete(fact_id, user):
            raise ItemNotFoundError("memory fact not found")
        self._audit.record(
            action="memory.delete",
            input_payload={"fact_id": fact_id, "user_id": user},
            output_payload={"status": "ok"},
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type="memory_fact",
            entity_id=fact_id,
        )
