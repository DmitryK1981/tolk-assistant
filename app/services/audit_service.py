"""Запись каждого запуска в audit_runs."""

from __future__ import annotations

import json
from typing import Any

from pydantic_core import to_jsonable_python

from app.db.models import AuditRun
from app.db.repositories import AuditRepository
from app.domain.enums import AuditStatus

MAX_PAYLOAD_CHARS = 262_144
MAX_ERROR_CHARS = 1_000


def _serialize(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    if isinstance(value, str):
        text = value
    else:
        text = json.dumps(
            to_jsonable_python(value, fallback=str),
            ensure_ascii=False,
        )
    if len(text) > MAX_PAYLOAD_CHARS:
        return text[:MAX_PAYLOAD_CHARS] + "...[truncated]"
    return text


class AuditService:
    def __init__(self, repository: AuditRepository) -> None:
        self._repository = repository

    def record(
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
        return self._repository.add(
            action=action,
            input_payload=_serialize(input_payload) or "",
            output_payload=_serialize(output_payload),
            status=status,
            error=(error[:MAX_ERROR_CHARS] if error else None),
            duration_ms=duration_ms,
            entity_type=entity_type,
            entity_id=entity_id,
        )

    def list(
        self, *, limit: int = 100, status: AuditStatus | str | None = None
    ) -> list[AuditRun]:
        return self._repository.list(limit=limit, status=status)

    def get(self, run_id: str) -> AuditRun | None:
        return self._repository.get(run_id)

    def list_for_entity(self, *, entity_type: str, entity_id: str) -> list[AuditRun]:
        return self._repository.list_for_entity(
            entity_type=entity_type, entity_id=entity_id
        )
