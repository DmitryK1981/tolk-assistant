"""Сценарий «работа с задачами»."""

from __future__ import annotations

from time import perf_counter

from app.config import Settings
from app.db.repositories import TaskRepository
from app.domain.enums import AuditStatus, TaskStatus
from app.domain.errors import InvalidInputError, ItemNotFoundError
from app.domain.schemas import TaskOut
from app.domain.validation import validate_user_id
from app.services.audit_service import AuditService


class TaskService:
    def __init__(
        self,
        *,
        settings: Settings,
        tasks: TaskRepository,
        audit: AuditService,
    ) -> None:
        self._settings = settings
        self._tasks = tasks
        self._audit = audit

    def list(
        self,
        *,
        user_id: str,
        status: str | None = None,
        needs_review: bool | None = None,
    ) -> list[TaskOut]:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        status_filter: TaskStatus | None = None
        if status is not None:
            try:
                status_filter = TaskStatus(status)
            except ValueError as exc:
                raise InvalidInputError("status must be open or done") from exc

        tasks = self._tasks.list(
            user_id=user,
            status=status_filter,
            needs_review=needs_review,
            limit=500,
        )
        result = [TaskOut.model_validate(task) for task in tasks]
        self._audit.record(
            action="tasks.list",
            input_payload={
                "user_id": user,
                "status": status,
                "needs_review": needs_review,
            },
            output_payload=result,
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        return result

    def mark_done(self, *, task_id: str, user_id: str) -> None:
        started = perf_counter()
        user = validate_user_id(user_id, self._settings.allowed_users)
        task = self._tasks.mark_done(task_id, user)
        if task is None:
            raise ItemNotFoundError("task not found")

        self._audit.record(
            action="tasks.done",
            input_payload={"task_id": task_id, "user_id": user},
            output_payload={"status": "ok", "task_id": task_id},
            status=AuditStatus.OK,
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
            entity_type="task",
            entity_id=task_id,
        )
