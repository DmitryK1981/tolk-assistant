"""Память команды."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import MemoryDep
from app.domain.schemas import (
    MemoryFactCreate,
    MemoryFactOut,
    StatusResponse,
)

router = APIRouter(tags=["memory"])


@router.get("/memory", response_model=list[MemoryFactOut])
def list_memory(
    service: MemoryDep,
    user_id: str = Query(min_length=1, max_length=64),
) -> list[MemoryFactOut]:
    return service.list(user_id=user_id)


@router.post("/memory", response_model=MemoryFactOut)
def create_memory(payload: MemoryFactCreate, service: MemoryDep) -> MemoryFactOut:
    return service.create(payload)


@router.delete("/memory/{fact_id}", response_model=StatusResponse)
def delete_memory(
    fact_id: str,
    service: MemoryDep,
    user_id: str = Query(min_length=1, max_length=64),
) -> StatusResponse:
    service.delete(fact_id=fact_id, user_id=user_id)
    return StatusResponse()
