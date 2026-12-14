"""Доменные перечисления. Хранятся в БД строками."""

from enum import StrEnum


class ItemType(StrEnum):
    TASK = "task"
    NOTE = "note"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewReason(StrEnum):
    """Причины ручной проверки. Пишутся в audit_runs.error."""

    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    INVALID_JSON = "INVALID_JSON"
    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
    VAGUE_INPUT = "VAGUE_INPUT"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    LLM_TIMEOUT = "LLM_TIMEOUT"


class AuditStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
