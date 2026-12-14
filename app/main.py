"""Фабрика FastAPI-приложения «Толк»."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api import (
    routes_audit,
    routes_capture,
    routes_export,
    routes_items,
    routes_memory,
    routes_notes,
    routes_tasks,
)
from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.db.database import Database
from app.domain.errors import (
    DomainError,
    InvalidInputError,
    ItemNotFoundError,
    UnknownUserError,
)
from app.logging import configure_logging
from app.security import (
    InMemoryRateLimiter,
    OriginCheckMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.web.routes import router as web_router

logger = logging.getLogger(__name__)

RATE_LIMITED_PATHS = frozenset({"/capture", "/ai/structure", "/ui/capture"})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    database = Database(settings.database_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        database.init_schema()
        logger.info("Database schema initialized at %s", settings.database_path)
        try:
            yield
        finally:
            database.dispose()
            logger.info("Database connection disposed")

    app = FastAPI(
        title="Толк",
        description="Персональный помощник «от текста до действия».",
        version=__version__,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = database
    app.state.rate_limiter = InMemoryRateLimiter(
        limit=settings.rate_limit_per_minute, window_seconds=60.0
    )

    # Порядок: последний добавленный middleware — самый внешний.
    app.add_middleware(
        RateLimitMiddleware,
        limiter=app.state.rate_limiter,
        paths=RATE_LIMITED_PATHS,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key.get_secret_value(),
        session_cookie="tolk_session",
        same_site="lax",
        https_only=settings.is_production,
    )
    app.add_middleware(
        OriginCheckMiddleware,
        allow_local_aliases=not settings.is_production,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)
    app.add_middleware(
        SecurityHeadersMiddleware, enable_hsts=settings.is_production
    )

    static_dir = Path(__file__).parent / "web" / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    app.include_router(health_router)
    app.include_router(routes_capture.router)
    app.include_router(routes_tasks.router)
    app.include_router(routes_items.router)
    app.include_router(routes_notes.router)
    app.include_router(routes_audit.router)
    app.include_router(routes_memory.router)
    app.include_router(routes_export.router)
    app.include_router(web_router)

    @app.exception_handler(InvalidInputError)
    async def invalid_input_handler(
        _request: Request, exc: InvalidInputError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(UnknownUserError)
    async def unknown_user_handler(
        _request: Request, exc: UnknownUserError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ItemNotFoundError)
    async def not_found_handler(
        _request: Request, exc: ItemNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DomainError)
    async def domain_error_handler(
        _request: Request, exc: DomainError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(exc.errors())},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error on %s %s", request.method, request.url.path
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    return app
