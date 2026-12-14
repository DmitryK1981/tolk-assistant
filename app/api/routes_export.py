"""Экспорт данных в JSON/CSV."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.api.deps import ExportDep
from app.services.export_service import ExportFormat, ExportKind

router = APIRouter(tags=["export"])


@router.get("/export")
def export(
    service: ExportDep,
    user_id: str = Query(min_length=1, max_length=64),
    kind: ExportKind = Query(default="tasks", alias="type"),  # noqa: B008
    export_format: ExportFormat = Query(default="json", alias="format"),  # noqa: B008
) -> Response:
    result = service.export(
        user_id=user_id, kind=kind, export_format=export_format
    )
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{result.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
