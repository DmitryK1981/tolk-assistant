"""Детерминированные LLM-клиенты для тестов и локальной разработки."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.llm.client import LLMCompletion


class MockLLMClient:
    """Возвращает заранее заданные ответы.

    Если ответы закончились, повторяется последний — удобно для интеграционных
    тестов, где важен только факт валидного JSON.
    """

    def __init__(
        self,
        responses: str | Sequence[str],
        *,
        model: str = "mock-model",
        structured_mode: str = "json_schema",
        duration_ms: int = 1,
    ) -> None:
        if isinstance(responses, str):
            self._responses = [responses]
        else:
            self._responses = list(responses)
        if not self._responses:
            raise ValueError("responses must not be empty")
        self._model = model
        self._structured_mode = structured_mode
        self._duration_ms = duration_ms
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: Sequence[Mapping[str, str]]) -> LLMCompletion:
        self.calls.append([dict(message) for message in messages])
        index = min(len(self.calls) - 1, len(self._responses) - 1)
        return LLMCompletion(
            content=self._responses[index],
            model=self._model,
            duration_ms=self._duration_ms,
            prompt_tokens=10,
            completion_tokens=10,
            structured_mode=self._structured_mode,
        )


class FailingLLMClient:
    """Всегда бросает заданное исключение."""

    def __init__(self, error: Exception) -> None:
        self._error = error
        self.calls = 0

    def complete(self, messages: Sequence[Mapping[str, str]]) -> LLMCompletion:
        self.calls += 1
        raise self._error
