from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from app.config import Settings
from app.llm.errors import (
    LLMBadRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.proxyapi_client import ProxyAPIClient


def _response(content: str, *, model: str = "deepseek/deepseek-v4.1-flash") -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        model=model,
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=7),
    )


def _error(cls: type[Exception], status: int, message: str) -> Exception:
    request = httpx.Request("POST", "https://api.proxyapi.ru/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return cls(message, response=response, body=None)  # type: ignore[call-arg]


class FakeCompletions:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.requests: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeOpenAI:
    def __init__(self, outcomes: list[Any]) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)


def test_successful_completion(settings: Settings) -> None:
    fake = FakeOpenAI([_response('{"ok": true}')])
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    completion = client.complete([{"role": "user", "content": "hi"}])

    assert completion.content == '{"ok": true}'
    assert completion.prompt_tokens == 12
    assert completion.completion_tokens == 7
    request = fake.completions.requests[0]
    assert request["model"] == settings.llm_model
    assert request["response_format"]["type"] == "json_schema"
    assert request["reasoning_effort"] == settings.llm_reasoning_effort


def test_retries_retryable_error_then_succeeds(settings: Settings) -> None:
    delays: list[float] = []
    fake = FakeOpenAI(
        [
            _error(openai.InternalServerError, 500, "upstream error"),
            _response('{"ok": true}'),
        ]
    )
    client = ProxyAPIClient(settings, client=fake, sleeper=delays.append)

    completion = client.complete([{"role": "user", "content": "hi"}])

    assert completion.content == '{"ok": true}'
    assert len(fake.completions.requests) == 2
    assert delays and 0.9 <= delays[0] <= 1.3


def test_does_not_retry_non_schema_400(settings: Settings) -> None:
    fake = FakeOpenAI(
        [_error(openai.BadRequestError, 400, "Invalid value for temperature")]
    )
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    with pytest.raises(LLMBadRequestError):
        client.complete([{"role": "user", "content": "hi"}])

    assert len(fake.completions.requests) == 1


def test_switches_to_json_object_when_schema_rejected(settings: Settings) -> None:
    fake = FakeOpenAI(
        [
            _error(openai.BadRequestError, 400, "Invalid schema for response_format"),
            _response('{"ok": true}'),
        ]
    )
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    completion = client.complete([{"role": "user", "content": "hi"}])

    assert completion.structured_mode == "json_object"
    assert len(fake.completions.requests) == 2
    assert fake.completions.requests[0]["response_format"]["type"] == "json_schema"
    assert fake.completions.requests[1]["response_format"] == {"type": "json_object"}


def test_timeout_is_mapped_without_fallback(settings: Settings) -> None:
    settings = settings.model_copy(
        update={"llm_max_retries": 0, "llm_fallback_model": ""}
    )
    request = httpx.Request("POST", "https://api.proxyapi.ru/v1/chat/completions")
    fake = FakeOpenAI([openai.APITimeoutError(request=request)])
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    with pytest.raises(LLMTimeoutError):
        client.complete([{"role": "user", "content": "hi"}])


def test_fallback_model_is_used(settings: Settings) -> None:
    settings = settings.model_copy(update={"llm_max_retries": 0})
    fake = FakeOpenAI(
        [
            _error(openai.InternalServerError, 500, "upstream error"),
            _response('{"ok": true}', model=settings.llm_fallback_model),
        ]
    )
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    completion = client.complete([{"role": "user", "content": "hi"}])

    assert completion.model == settings.llm_fallback_model
    assert len(fake.completions.requests) == 2
    assert fake.completions.requests[1]["model"] == settings.llm_fallback_model


def test_circuit_breaker_opens_after_three_failures(settings: Settings) -> None:
    settings = settings.model_copy(
        update={"llm_max_retries": 0, "llm_fallback_model": ""}
    )
    request = httpx.Request("POST", "https://api.proxyapi.ru/v1/chat/completions")
    fake = FakeOpenAI(
        [
            openai.APITimeoutError(request=request),
            openai.APITimeoutError(request=request),
            openai.APITimeoutError(request=request),
        ]
    )
    client = ProxyAPIClient(settings, client=fake, sleeper=lambda _: None)

    for _ in range(3):
        with pytest.raises(LLMTimeoutError):
            client.complete([{"role": "user", "content": "hi"}])

    with pytest.raises(LLMUnavailableError):
        client.complete([{"role": "user", "content": "hi"}])
    assert len(fake.completions.requests) == 3
