"""Ошибки LLM-слоя, не зависящие от SDK."""

from __future__ import annotations


class LLMError(Exception):
    """Базовая ошибка LLM."""


class LLMConfigurationError(LLMError):
    """Неверный ключ, недоступная модель или запрет провайдера."""


class LLMBadRequestError(LLMError):
    """Провайдер отклонил запрос (400)."""


class LLMTimeoutError(LLMError):
    """Провайдер не ответил вовремя."""


class LLMRateLimitError(LLMError):
    """Превышен лимит запросов."""


class LLMUnavailableError(LLMError):
    """Провайдер временно недоступен или circuit breaker открыт."""
