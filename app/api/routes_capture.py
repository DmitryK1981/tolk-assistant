"""Точки доступа «захват» и отдельная ИИ-операция."""

from __future__ import annotations

from time import perf_counter

from fastapi import APIRouter

from app.api.deps import AuditDep, CaptureDep, SessionDep, StructureDep
from app.domain.enums import AuditStatus
from app.domain.errors import DomainError
from app.domain.schemas import (
    CaptureRequest,
    CaptureResponse,
    StructuredItem,
    StructureRequest,
)

router = APIRouter(tags=["capture"])


@router.post("/capture", response_model=CaptureResponse)
def capture(
    payload: CaptureRequest,
    service: CaptureDep,
    audit: AuditDep,
    session: SessionDep,
) -> CaptureResponse:
    started = perf_counter()
    try:
        result = service.capture(payload.text, payload.user_id)
    except DomainError as exc:
        audit.record(
            action="capture",
            input_payload=payload.model_dump(),
            status=AuditStatus.ERROR,
            error=str(exc),
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        session.commit()
        raise

    return CaptureResponse(
        item_id=result.item_id,
        item_type=result.item_type,
        needs_review=result.needs_review,
    )


@router.post("/ai/structure", response_model=StructuredItem)
def structure(
    payload: StructureRequest,
    service: StructureDep,
    audit: AuditDep,
    session: SessionDep,
) -> StructuredItem:
    started = perf_counter()
    try:
        result = service.structure(payload.text)
    except DomainError as exc:
        audit.record(
            action="ai.structure",
            input_payload={"text": payload.text},
            status=AuditStatus.ERROR,
            error=str(exc),
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        session.commit()
        raise

    total_duration_ms = max(0, int((perf_counter() - started) * 1000))
    audit.record(
        action="ai.structure",
        input_payload={"text": payload.text},
        output_payload={
            "item": result.item,
            "raw_content": result.raw_content,
            "model": result.model,
            "structured_mode": result.structured_mode,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "repair_attempted": result.repair_attempted,
        },
        status=result.status,
        error=result.review_reason,
        duration_ms=total_duration_ms,
    )
    return result.item
