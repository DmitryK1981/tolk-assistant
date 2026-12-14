"""Редактирование и удаление заметок."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import NoteDep
from app.domain.schemas import NoteOut, NoteUpdateRequest, StatusResponse

router = APIRouter(tags=["notes"])


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(
    note_id: str,
    payload: NoteUpdateRequest,
    service: NoteDep,
) -> NoteOut:
    return service.update(note_id, payload)


@router.delete("/notes/{note_id}", response_model=StatusResponse)
def delete_note(
    note_id: str,
    service: NoteDep,
    user_id: str = Query(min_length=1, max_length=64),
) -> StatusResponse:
    service.delete(note_id, user_id)
    return StatusResponse()
