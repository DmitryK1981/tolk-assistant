from __future__ import annotations

import json
from datetime import date

import pytest

from app.config import Settings
from app.domain.enums import AuditStatus, ItemType, ReviewReason
from app.domain.errors import InvalidInputError
from app.domain.schemas import StructuredItem
from app.llm.errors import LLMTimeoutError, LLMUnavailableError
from app.llm.mock_client import FailingLLMClient, MockLLMClient
from app.services.structure_service import StructureService

TODAY = date(2026, 12, 12)


def _json_item(**overrides: object) -> str:
    payload: dict[str, object] = {
        "item_type": "task",
        "title": "Купить кофе",
        "due_date": None,
        "priority": "medium",
        "tags": ["покупки"],
        "confidence": "high",
        "needs_review": False,
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def _service(settings: Settings, responses: str | list[str]) -> StructureService:
    return StructureService(
        settings=settings,
        llm=MockLLMClient(responses),
        today_provider=lambda: TODAY,
    )


def test_valid_task_is_accepted(settings: Settings) -> None:
    service = _service(settings, _json_item(due_date="2026-12-13"))
    result = service.structure("Завтра отправить Ире договор")

    assert result.item.item_type == ItemType.TASK
    assert result.item.due_date == date(2026, 12, 13)
    assert result.needs_review is False
    assert result.review_reason is None
    assert result.status == AuditStatus.OK
    assert result.repair_attempted is False


def test_low_confidence_forces_review(settings: Settings) -> None:
    service = _service(settings, _json_item(confidence="low", needs_review=False))
    result = service.structure("Отправить договор")

    assert result.needs_review is True
    assert result.review_reason == ReviewReason.LOW_CONFIDENCE.value
    assert result.status == AuditStatus.OK


def test_model_requested_review_is_honored(settings: Settings) -> None:
    service = _service(settings, _json_item(needs_review=True, confidence="high"))
    result = service.structure("Созвон с Сергеем: подготовить вопросы и повестку")

    assert result.needs_review is True
    assert result.review_reason == ReviewReason.LOW_CONFIDENCE.value


def test_vague_input_forces_review_even_if_model_is_confident(settings: Settings) -> None:
    service = _service(settings, _json_item(confidence="high", needs_review=False))
    result = service.structure("Сделай важное, а остальное потом. Разберись.")

    assert result.needs_review is True
    assert result.review_reason == ReviewReason.VAGUE_INPUT.value


def test_invalid_json_is_repaired(settings: Settings) -> None:
    service = _service(settings, ["это не json", _json_item()])
    result = service.structure("Купить кофе")

    assert result.item.title == "Купить кофе"
    assert result.repair_attempted is True
    assert result.needs_review is False
    assert result.status == AuditStatus.OK


def test_invalid_json_after_repair_becomes_safe_note(settings: Settings) -> None:
    service = _service(settings, ["не json", "снова не json"])
    result = service.structure("Купить кофе")

    assert result.item.item_type == ItemType.NOTE
    assert result.item.title == "Купить кофе"
    assert result.needs_review is True
    assert result.review_reason == ReviewReason.INVALID_JSON.value
    assert result.status == AuditStatus.ERROR


def test_schema_mismatch_becomes_safe_note(settings: Settings) -> None:
    bad = _json_item(item_type="event")
    service = _service(settings, [bad, bad])
    result = service.structure("Купить кофе")

    assert result.item.item_type == ItemType.NOTE
    assert result.review_reason == ReviewReason.SCHEMA_MISMATCH.value
    assert result.status == AuditStatus.ERROR


def test_timeout_becomes_safe_note(settings: Settings) -> None:
    service = StructureService(
        settings=settings,
        llm=FailingLLMClient(LLMTimeoutError("timeout")),
        today_provider=lambda: TODAY,
    )
    result = service.structure("Купить кофе")

    assert result.needs_review is True
    assert result.review_reason == ReviewReason.LLM_TIMEOUT.value
    assert result.status == AuditStatus.ERROR


def test_llm_unavailable_becomes_safe_note(settings: Settings) -> None:
    service = StructureService(
        settings=settings,
        llm=FailingLLMClient(LLMUnavailableError("down")),
        today_provider=lambda: TODAY,
    )
    result = service.structure("Купить кофе")

    assert result.review_reason == ReviewReason.LLM_UNAVAILABLE.value
    assert result.item.item_type == ItemType.NOTE


def test_empty_and_too_long_text_are_rejected(settings: Settings) -> None:
    service = _service(settings, _json_item())

    with pytest.raises(InvalidInputError):
        service.structure("   ")

    with pytest.raises(InvalidInputError):
        service.structure("x" * (settings.max_text_length + 1))


def test_memory_facts_are_passed_to_llm(settings: Settings) -> None:
    mock = MockLLMClient(_json_item())
    service = StructureService(settings=settings, llm=mock, today_provider=lambda: TODAY)
    service.structure("Позвонить Ире", memory_facts=["Ира — юрист"])

    user_payload = json.loads(mock.calls[0][1]["content"])
    assert user_payload["memory_facts"] == ["Ира — юрист"]


def test_safe_note_title_is_truncated(settings: Settings) -> None:
    long_text = "очень длинный текст " * 100
    service = _service(settings, ["не json", "не json"])
    result = service.structure(long_text)

    assert isinstance(result.item, StructuredItem)
    assert len(result.item.title) <= 120
