"""Абстракция LLM-клиента."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMCompletion:
    content: str
    model: str
    duration_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    structured_mode: str = "json_schema"

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class LLMClient(Protocol):
    """Минимальный контракт: принять сообщения, вернуть текст и метаданные."""

    def complete(self, messages: Sequence[Mapping[str, str]]) -> LLMCompletion:
        ...
