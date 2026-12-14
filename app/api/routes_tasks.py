"""Витрина задач и идемпотентное выполнение."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import TaskDep
from app.domain.schemas import DoneRequest, StatusResponse, TaskOut

router = APIRouter(tags=["tasks"])


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    service: TaskDep,
    user_id: str = Query(min_length=1, max_length=64),
    status: Literal["open", "done"] | None = Query(default=None),
    needs_review: bool | None = Query(default=None),
) -> list[TaskOut]:
    return service.list(
        user_id=user_id, status=status, needs_review=needs_review
    )


@router.post("/tasks/{task_id}/done", response_model=StatusResponse)
def done(
    task_id: str,
    payload: DoneRequest,
    service: TaskDep,
) -> StatusResponse:
    service.mark_done(task_id=task_id, user_id=payload.user_id)
    return StatusResponse()
