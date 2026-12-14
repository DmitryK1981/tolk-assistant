"""Журнал запусков."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import AuditDep
from app.domain.schemas import AuditOut

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditOut])
def list_audit(
    service: AuditDep,
    limit: int = Query(default=100, ge=1, le=500),
    status: Literal["ok", "error"] | None = Query(default=None),
) -> list[AuditOut]:
    runs = service.list(limit=limit, status=status)
    return [AuditOut.from_run(run) for run in runs]


@router.get("/audit/{run_id}", response_model=AuditOut)
def get_audit(run_id: str, service: AuditDep) -> AuditOut:
    run = service.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="audit run not found")
    return AuditOut.from_run(run)
