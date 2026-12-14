"""Реализация LLM-клиента через ProxyAPI (OpenAI-совместимый API).

Политика ретраев продиктована лимитами ProxyAPI: 20 ответов с любым 4xx
за минуту временно блокируют ключ. Поэтому 4xx не ретраятся, а 429/5xx/
таймауты повторяются с нарастающей паузой.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import openai
from openai import OpenAI

from app.config import Settings
from app.domain.schemas import build_response_format
from app.llm.client import LLMCompletion
from app.llm.errors import (
    LLMBadRequestError,
    LLMConfigurationError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

RETRYABLE_ERRORS = (
    openai.RateLimitError,
    openai.InternalServerError,
    openai.APITimeoutError,
    openai.APIConnectionError,
)
SCHEMA_ERROR_MARKERS = (
    "response_format",
    "json_schema",
    "json schema",
    "structured output",
    "schema",
)
CIRCUIT_FAILURE_THRESHOLD = 3
CIRCUIT_COOLDOWN_SECONDS = 60.0


class ProxyAPIClient:
    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._client = client or OpenAI(
            api_key=settings.require_proxyapi_key(),
            base_url=settings.proxyapi_base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,
        )
        self._sleeper = sleeper
        self._model = settings.llm_model
        self._structured_mode = settings.llm_structured_mode
        self._failures = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    def complete(self, messages: Sequence[Mapping[str, str]]) -> LLMCompletion:
        self._ensure_circuit_closed()
        try:
            completion = self._attempt(
                messages, model=self._model, mode=self._structured_mode
            )
        except openai.BadRequestError as exc:
            if self._structured_mode == "json_schema" and _schema_rejected(exc):
                # Один раз на процесс: провайдер не принял strict-схему.
                # Это 4xx, поэтому больше не повторяем такой запрос.
                self._structured_mode = "json_object"
                try:
                    completion = self._attempt(
                        messages, model=self._model, mode=self._structured_mode
                    )
                except Exception as second_error:
                    fallback = self._try_fallback(
                        messages, mode=self._structured_mode
                    )
                    if fallback is not None:
                        return fallback
                    raise self._translate(second_error) from second_error
            else:
                raise LLMBadRequestError("LLM rejected the request") from exc
        except openai.AuthenticationError as exc:
            raise LLMConfigurationError("LLM authentication failed") from exc
        except (openai.PermissionDeniedError, openai.NotFoundError) as exc:
            fallback = self._try_fallback(messages, mode=self._structured_mode)
            if fallback is not None:
                return fallback
            raise LLMConfigurationError("LLM model is unavailable") from exc
        except RETRYABLE_ERRORS as exc:
            self._record_failure()
            fallback = self._try_fallback(messages, mode=self._structured_mode)
            if fallback is not None:
                return fallback
            raise self._translate(exc) from exc
        except openai.APIStatusError as exc:
            raise LLMUnavailableError("LLM request failed") from exc

        self._record_success()
        return completion

    def _attempt(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        model: str,
        mode: str,
    ) -> LLMCompletion:
        attempts = max(0, self._settings.llm_max_retries) + 1
        for index in range(attempts):
            try:
                return self._request_once(messages, model=model, mode=mode)
            except RETRYABLE_ERRORS:
                if index == attempts - 1:
                    raise
                # Jitter не является секретом: S311 здесь не применим.
                delay = min(4.0, float(2**index)) + random.uniform(0.0, 0.25)  # noqa: S311
                self._sleeper(delay)
        raise AssertionError("unreachable")

    def _request_once(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        model: str,
        mode: str,
    ) -> LLMCompletion:
        started = time.perf_counter()
        response = self._client.chat.completions.create(
            model=model,
            messages=list(messages),
            temperature=self._settings.llm_temperature,
            max_tokens=self._settings.llm_max_output_tokens,
            reasoning_effort=self._settings.llm_reasoning_effort,
            response_format=build_response_format(mode),
        )
        duration_ms = max(0, int((time.perf_counter() - started) * 1000))

        choice = response.choices[0] if getattr(response, "choices", None) else None
        content = getattr(choice.message, "content", "") if choice else ""
        if content is None:
            content = ""
        if not isinstance(content, str):
            content = str(content)
        usage = getattr(response, "usage", None)
        return LLMCompletion(
            content=content,
            model=getattr(response, "model", model),
            duration_ms=duration_ms,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            structured_mode=mode,
        )

    def _try_fallback(
        self, messages: Sequence[Mapping[str, str]], *, mode: str
    ) -> LLMCompletion | None:
        fallback = self._settings.llm_fallback_model.strip()
        if not fallback or fallback == self._model:
            return None
        try:
            completion = self._attempt(messages, model=fallback, mode=mode)
        except Exception as exc:  # noqa: BLE001 - fallback не должен скрывать исходную ошибку
            logger.warning("Fallback LLM model failed: %s", type(exc).__name__)
            return None
        logger.warning("Switched to fallback LLM model %s", fallback)
        self._model = fallback
        self._record_success()
        return completion

    def _ensure_circuit_closed(self) -> None:
        with self._lock:
            if self._open_until > time.monotonic():
                raise LLMUnavailableError("LLM circuit breaker is open")

    def _record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= CIRCUIT_FAILURE_THRESHOLD:
                self._failures = 0
                self._open_until = time.monotonic() + CIRCUIT_COOLDOWN_SECONDS

    def _record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._open_until = 0.0

    @staticmethod
    def _translate(error: Exception) -> Exception:
        if isinstance(error, openai.APITimeoutError):
            return LLMTimeoutError("LLM request timed out")
        if isinstance(error, openai.RateLimitError):
            return LLMRateLimitError("LLM rate limit exceeded")
        if isinstance(error, (openai.AuthenticationError, openai.PermissionDeniedError)):
            return LLMConfigurationError("LLM access denied")
        if isinstance(error, openai.NotFoundError):
            return LLMConfigurationError("LLM model not found")
        if isinstance(error, openai.BadRequestError):
            return LLMBadRequestError("LLM rejected the request")
        return LLMUnavailableError("LLM is unavailable")


def _schema_rejected(error: openai.BadRequestError) -> bool:
    message = str(error).casefold()
    return any(marker in message for marker in SCHEMA_ERROR_MARKERS)
