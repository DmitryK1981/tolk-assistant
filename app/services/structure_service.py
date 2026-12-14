"""ИИ-операция: текст → строгий JSON → контроль качества."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import ValidationError

from app.config import Settings
from app.domain.enums import AuditStatus, Confidence, ItemType, Priority, ReviewReason
from app.domain.schemas import StructuredItem
from app.domain.validation import validate_text
from app.llm.client import LLMClient, LLMCompletion
from app.llm.errors import LLMError, LLMTimeoutError
from app.llm.prompts import build_messages, build_repair_messages
from app.services.quality import is_vague_input


@dataclass(frozen=True)
class StructureResult:
    item: StructuredItem
    needs_review: bool
    review_reason: str | None
    raw_content: str | None
    status: AuditStatus
    model: str | None
    duration_ms: int
    prompt_tokens: int
    completion_tokens: int
    structured_mode: str | None
    repair_attempted: bool


class StructureService:
    """Оркестратор одной LLM-операции.

    Отвечает за промпт, вызов клиента, разбор, ремонт невалидного ответа и
    серверное решение о ручной проверке. HTTP-слой сюда не проникает.
    """

    def __init__(
        self,
        *,
        settings: Settings,
        llm: LLMClient,
        today_provider: Callable[[], date] | None = None,
    ) -> None:
        self._settings = settings
        self._llm = llm
        self._today = today_provider or date.today

    def structure(
        self,
        text: str,
        *,
        memory_facts: Sequence[str] = (),
    ) -> StructureResult:
        normalized_text = validate_text(text, max_length=self._settings.max_text_length)
        messages = build_messages(
            normalized_text,
            today=self._today(),
            memory_facts=memory_facts,
        )

        try:
            completion = self._llm.complete(messages)
        except LLMTimeoutError:
            return self._safe_result(
                normalized_text,
                ReviewReason.LLM_TIMEOUT,
                raw_content=None,
                completion=None,
                duration_ms=0,
                prompt_tokens=0,
                completion_tokens=0,
                repair_attempted=False,
            )
        except LLMError:
            return self._safe_result(
                normalized_text,
                ReviewReason.LLM_UNAVAILABLE,
                raw_content=None,
                completion=None,
                duration_ms=0,
                prompt_tokens=0,
                completion_tokens=0,
                repair_attempted=False,
            )

        duration_ms = completion.duration_ms
        prompt_tokens = completion.prompt_tokens
        completion_tokens = completion.completion_tokens
        last_completion = completion
        raw_content = completion.content
        repair_attempted = False

        try:
            item = self._parse(raw_content)
        except (json.JSONDecodeError, ValidationError) as first_error:
            reason = self._error_reason(first_error)
            repair_attempted = True
            repair_messages = build_repair_messages(
                messages,
                bad_content=raw_content,
                error=self._repair_hint(first_error),
            )
            try:
                repair_completion = self._llm.complete(repair_messages)
            except LLMError:
                return self._safe_result(
                    normalized_text,
                    reason,
                    raw_content=raw_content,
                    completion=last_completion,
                    duration_ms=duration_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    repair_attempted=True,
                )

            last_completion = repair_completion
            duration_ms += repair_completion.duration_ms
            prompt_tokens += repair_completion.prompt_tokens
            completion_tokens += repair_completion.completion_tokens
            raw_content = repair_completion.content
            try:
                item = self._parse(raw_content)
            except (json.JSONDecodeError, ValidationError):
                return self._safe_result(
                    normalized_text,
                    reason,
                    raw_content=raw_content,
                    completion=last_completion,
                    duration_ms=duration_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    repair_attempted=True,
                )

        needs_review, review_reason = self._review_decision(item, normalized_text)
        return StructureResult(
            item=item,
            needs_review=needs_review,
            review_reason=(review_reason.value if review_reason else None),
            raw_content=raw_content,
            status=AuditStatus.OK,
            model=last_completion.model,
            duration_ms=duration_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            structured_mode=last_completion.structured_mode,
            repair_attempted=repair_attempted,
        )

    @staticmethod
    def _parse(content: str) -> StructuredItem:
        payload = json.loads(content)
        return StructuredItem.model_validate(payload)

    @staticmethod
    def _error_reason(error: Exception) -> ReviewReason:
        if isinstance(error, json.JSONDecodeError):
            return ReviewReason.INVALID_JSON
        return ReviewReason.SCHEMA_MISMATCH

    @staticmethod
    def _repair_hint(error: Exception) -> str:
        if isinstance(error, json.JSONDecodeError):
            return "невалидный JSON"
        return "ответ не соответствует схеме"

    @staticmethod
    def _review_decision(
        item: StructuredItem, text: str
    ) -> tuple[bool, ReviewReason | None]:
        if is_vague_input(text):
            return True, ReviewReason.VAGUE_INPUT
        if item.confidence == Confidence.LOW:
            return True, ReviewReason.LOW_CONFIDENCE
        if item.needs_review:
            return True, ReviewReason.LOW_CONFIDENCE
        return False, None

    def _safe_result(
        self,
        text: str,
        reason: ReviewReason,
        *,
        raw_content: str | None,
        completion: LLMCompletion | None,
        duration_ms: int,
        prompt_tokens: int,
        completion_tokens: int,
        repair_attempted: bool,
    ) -> StructureResult:
        title = " ".join(text.split())[:120] or "Без названия"
        item = StructuredItem(
            item_type=ItemType.NOTE,
            title=title,
            due_date=None,
            priority=Priority.MEDIUM,
            tags=[],
            confidence=Confidence.LOW,
            needs_review=True,
        )
        return StructureResult(
            item=item,
            needs_review=True,
            review_reason=reason.value,
            raw_content=(raw_content[:8_000] if raw_content else None),
            status=AuditStatus.ERROR,
            model=completion.model if completion else None,
            duration_ms=duration_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            structured_mode=completion.structured_mode if completion else None,
            repair_attempted=repair_attempted,
        )
