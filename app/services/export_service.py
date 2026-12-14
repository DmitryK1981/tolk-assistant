"""Экспорт задач и элементов в JSON/CSV."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date
from time import perf_counter
from typing import Any, Literal

from app.config import Settings
from app.db.repositories import NoteRepository, TaskRepository
from app.domain.enums import AuditStatus
from app.domain.schemas import TaskOut
from app.domain.validation import validate_user_id
from app.services.audit_service import AuditService
from app.services.mappers import note_to_item, task_to_item

ExportKind = Literal["tasks", "items"]
ExportFormat = Literal["json", "csv"]

TASK_FIELDS = [
    "id",
    "created_at",
    "user_id",
    "title",
    "due_date",
    "priority",
    "status",
    "tags",
    "needs_review",
    "review_reason",
]
ITEM_FIELDS = [
    "item_type",
    "id",
    "created_at",
    "title",
    "due_date",
    "priority",
    "status",
    "tags",
    "needs_review",
    "review_reason",
    "text",
]


@dataclass(frozen=True)
class ExportResult:
    content: str
    media_type: str
    filename: str
    count: int


class ExportService:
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

    def export(
        self,
        *,
        user_id: str,
        kind: ExportKind,
        export_format: ExportFormat,
    ) -> ExportResult:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)

        if kind == "tasks":
            rows = [
                TaskOut.model_validate(task).model_dump(mode="json")
                for task in self._tasks.list(user_id=user, limit=500)
            ]
            fields = TASK_FIELDS
        else:
            items = [
                task_to_item(task)
                for task in self._tasks.list(user_id=user, limit=500)
            ]
            items.extend(
                note_to_item(note)
                for note in self._notes.list(user_id=user, limit=500)
            )
            items.sort(key=lambda item: (item.created_at, item.id), reverse=True)
            rows = [item.model_dump(mode="json") for item in items]
            fields = ITEM_FIELDS

        if export_format == "json":
            content = json.dumps(rows, ensure_ascii=False, indent=2)
            media_type = "application/json; charset=utf-8"
        else:
            content = self._to_csv(rows, fields)
            media_type = "text/csv; charset=utf-8"

        filename = f"tolk-{kind}-{date.today().isoformat()}.{export_format}"
        self._audit.record(
            action="export",
            input_payload={
                "user_id": user,
                "kind": kind,
                "format": export_format,
            },
            output_payload={
                "filename": filename,
                "count": len(rows),
                "format": export_format,
            },
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        return ExportResult(
            content=content,
            media_type=media_type,
            filename=filename,
            count=len(rows),
        )

    @staticmethod
    def _to_csv(rows: list[dict[str, Any]], fields: list[str]) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {field: _safe_cell(row.get(field)) for field in fields}
            )
        # BOM помогает Excel корректно открыть русский CSV.
        return "﻿" + buffer.getvalue()


def _safe_cell(value: Any) -> str:
    """Защита от CSV/Excel formula injection."""
    if value is None:
        return ""
    if isinstance(value, list):
        text = ", ".join(str(part) for part in value)
    elif isinstance(value, bool):
        text = "true" if value else "false"
    else:
        text = str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text
