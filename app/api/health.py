"""Проверка живости приложения и БД."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app import __version__

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz(request: Request) -> JSONResponse:
    database = request.app.state.db
    try:
        database.check_connection()
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "version": __version__},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ok", "version": __version__},
    )
