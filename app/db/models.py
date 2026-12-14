"""ORM-модели «Толка».

Требования ТЗ к таблицам сохранены 1:1. Дополнительно добавлены
``review_reason`` у элементов и ``entity_type``/``entity_id`` у аудита —
это делает причину проверки и связанные запуски видимыми в UI.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_status_created", "user_id", "status", "created_at"),
        Index("ix_tasks_user_review", "user_id", "needs_review"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(String(8), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open", index=True)
    tags: Mapped[list[str]] = mapped_column("tags_json", JSON, nullable=False, default=list)
    needs_review: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    review_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - защита от утечки текста в логи
        return f"Task(id={self.id!r}, status={self.status!r})"


class Note(TimestampMixin, Base):
    __tablename__ = "notes"
    __table_args__ = (Index("ix_notes_user_review", "user_id", "needs_review"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[str]] = mapped_column("tags_json", JSON, nullable=False, default=list)
    needs_review: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    review_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"Note(id={self.id!r})"


class MemoryFact(TimestampMixin, Base):
    __tablename__ = "memory_facts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"MemoryFact(id={self.id!r}, key={self.key!r})"


class AuditRun(TimestampMixin, Base):
    __tablename__ = "audit_runs"
    __table_args__ = (
        Index("ix_audit_action_created", "action", "created_at"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    input_payload: Mapped[str] = mapped_column("input", Text, nullable=False)
    output_payload: Mapped[str | None] = mapped_column("output", Text, nullable=True)
    status: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entity_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"AuditRun(id={self.id!r}, action={self.action!r}, status={self.status!r})"


__all__ = ["AuditRun", "Base", "MemoryFact", "Note", "Task", "new_id", "utc_now"]
