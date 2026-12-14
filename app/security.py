"""Безопасность HTTP-слоя: заголовки, Origin-check, rate limit."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Final
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger(__name__)

UNSAFE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
LOCAL_HOSTS: Final = frozenset({"localhost", "127.0.0.1", "::1", "testserver"})
DEFAULT_PORTS: Final = {"http": 80, "https": 443}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Добавляет защитные заголовки ко всем ответам."""

    def __init__(self, app: object, *, enable_hsts: bool = False) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._enable_hsts = enable_hsts

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "no-referrer")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'self'; object-src 'none'; "
            "frame-ancestors 'none'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'",
        )
        if self._enable_hsts:
            headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        if not request.url.path.startswith("/static/"):
            headers.setdefault("Cache-Control", "no-store")
        return response


class OriginCheckMiddleware(BaseHTTPMiddleware):
    """Мягкая CSRF-защита для изменяющих запросов.

    Браузерный ``Sec-Fetch-Site: same-origin`` считается достаточным сигналом.
    Иначе Origin/Referer сравнивается с Host; локальные алиасы
    ``localhost``/``127.0.0.1``/``::1`` считаются одним хостом в dev/test,
    чтобы форма не ломалась при переходе между ними.
    """

    def __init__(self, app: object, *, allow_local_aliases: bool = True) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._allow_local_aliases = allow_local_aliases

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method in UNSAFE_METHODS:
            sec_fetch_site = request.headers.get("sec-fetch-site")
            if sec_fetch_site == "same-origin":
                return await call_next(request)

            source = request.headers.get("origin") or request.headers.get("referer")
            if source and not _is_same_origin(
                source=source,
                host_header=request.headers.get("host", ""),
                scheme=request.url.scheme,
                allow_local_aliases=self._allow_local_aliases,
            ):
                logger.warning(
                    "Origin check rejected: origin=%r host=%r sec_fetch=%r",
                    source,
                    request.headers.get("host"),
                    sec_fetch_site,
                )
                return _forbidden("Cross-origin request rejected")
        return await call_next(request)


def _split_host_header(value: str) -> tuple[str, int | None]:
    try:
        parsed = urlsplit(f"//{value}")
        return (parsed.hostname or "").lower(), parsed.port
    except ValueError:
        return "", None


def _is_same_origin(
    *,
    source: str,
    host_header: str,
    scheme: str,
    allow_local_aliases: bool,
) -> bool:
    if source == "null":
        return False
    try:
        origin = urlsplit(source)
    except ValueError:
        return False
    if origin.scheme not in DEFAULT_PORTS or not origin.hostname:
        return False

    origin_host = origin.hostname.lower()
    origin_port = origin.port or DEFAULT_PORTS[origin.scheme]
    host, host_port = _split_host_header(host_header)
    if not host:
        return False
    host_port = host_port or DEFAULT_PORTS.get(scheme, 80)

    if origin_host == host and origin_port == host_port:
        return True
    return bool(
        allow_local_aliases
        and origin_host in LOCAL_HOSTS
        and host in LOCAL_HOSTS
    )


def _forbidden(detail: str) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": detail})


class InMemoryRateLimiter:
    """Потокобезопасный скользящий limiter для одного процесса.

    Для нескольких воркеров нужен внешний store (Redis); в MVP запускаем
    один процесс Uvicorn, поэтому этого достаточно.
    """

    def __init__(self, *, limit: int, window_seconds: float = 60.0) -> None:
        self._limit = max(0, limit)
        self._window = float(window_seconds)
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int]:
        """Вернуть (разрешено, retry_after_seconds)."""
        if self._limit == 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()

            if len(events) >= self._limit:
                retry_after = max(1, int(self._window - (now - events[0])) + 1)
                return False, retry_after

            events.append(now)
            if len(self._events) > 10_000:
                self._purge_empty(cutoff)
            return True, 0

    def _purge_empty(self, cutoff: float) -> None:
        empty_keys = [
            key
            for key, events in self._events.items()
            if not events or events[-1] <= cutoff
        ]
        for key in empty_keys:
            self._events.pop(key, None)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: object,
        *,
        limiter: InMemoryRateLimiter,
        paths: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._limiter = limiter
        self._paths = paths

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if any(request.url.path.startswith(path) for path in self._paths):
            client_ip = request.client.host if request.client else "unknown"
            allowed, retry_after = self._limiter.check(client_ip)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests"},
                    headers={"Retry-After": str(retry_after)},
                )
        return await call_next(request)
