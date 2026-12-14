"""Pydantic-схемы API и строгого ответа LLM."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.enums import Confidence, ItemType, Priority, TaskStatus

MAX_TITLE_LENGTH = 300
MAX_TAGS = 10
MAX_TAG_LENGTH = 50


class StructuredItem(BaseModel):
    """Строгий результат ИИ-операции.

    Поля и типы совпадают с ТЗ. ``extra='forbid'`` не даёт модели
    протащить лишние поля.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    item_type: ItemType
    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    due_date: date | None = None
    priority: Priority = Priority.MEDIUM
    tags: list[str] = Field(default_factory=list)
    confidence: Confidence = Confidence.MEDIUM
    needs_review: bool = False

    @field_validator("due_date", mode="before")
    @classmethod
    def _empty_due_date_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip().lower() in {"", "null", "none"}:
            return None
        return value

    @field_validator("title")
    @classmethod
    def _normalize_title(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("title must not be empty")
        return normalized

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw in values:
            tag = " ".join(str(raw).split())[:MAX_TAG_LENGTH]
            if not tag:
                continue
            key = tag.casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(tag)
            if len(result) >= MAX_TAGS:
                break
        return result


AI_RESPONSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "item_type": {"type": "string", "enum": [item.value for item in ItemType]},
        "title": {"type": "string"},
        "due_date": {"type": ["string", "null"]},
        "priority": {"type": "string", "enum": [item.value for item in Priority]},
        "tags": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": [item.value for item in Confidence]},
        "needs_review": {"type": "boolean"},
    },
    "required": [
        "item_type",
        "title",
        "due_date",
        "priority",
        "tags",
        "confidence",
        "needs_review",
    ],
}


def build_response_format(mode: str) -> dict[str, Any]:
    if mode == "json_object":
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "structured_item",
            "strict": True,
            "schema": AI_RESPONSE_JSON_SCHEMA,
        },
    }


class CaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    user_id: str = Field(min_length=1, max_length=64)


class CaptureResponse(BaseModel):
    status: Literal["ok"] = "ok"
    item_id: str
    item_type: ItemType
    needs_review: bool


class StructureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class DoneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=MAX_TITLE_LENGTH)
    priority: Priority | None = None
    text: str | None = None
    tags: list[str] | None = None


class NoteUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)
    text: str | None = None
    tags: list[str] | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_id: str
    title: str
    due_date: date | None
    priority: Priority
    status: TaskStatus
    tags: list[str]
    needs_review: bool
    review_reason: str | None


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_id: str
    text: str
    tags: list[str]
    needs_review: bool
    review_reason: str | None


class ItemOut(BaseModel):
    """Элемент ленты «Входящие»: задача или заметка."""

    item_type: ItemType
    id: str
    created_at: datetime
    title: str
    due_date: date | None = None
    priority: Priority | None = None
    status: TaskStatus | None = None
    tags: list[str] = Field(default_factory=list)
    needs_review: bool
    review_reason: str | None = None
    text: str | None = None


class MemoryFactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)
    key: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=2000)


class MemoryFactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_id: str
    key: str
    value: str


class StatusResponse(BaseModel):
    status: Literal["ok"] = "ok"


class AuditOut(BaseModel):
    id: str
    created_at: datetime
    action: str
    input: str
    output: str | None
    status: str
    error: str | None
    duration_ms: int
    entity_type: str | None
    entity_id: str | None

    @classmethod
    def from_run(cls, run: Any) -> AuditOut:
        return cls(
            id=run.id,
            created_at=run.created_at,
            action=run.action,
            input=run.input_payload,
            output=run.output_payload,
            status=run.status,
            error=run.error,
            duration_ms=run.duration_ms,
            entity_type=run.entity_type,
            entity_id=run.entity_id,
        )


class ItemCardOut(BaseModel):
    item: ItemOut
    audit: list[AuditOut] = Field(default_factory=list)
