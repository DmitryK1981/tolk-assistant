from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from app.domain.schemas import (
    AI_RESPONSE_JSON_SCHEMA,
    StructuredItem,
    build_response_format,
)


def test_ai_schema_is_strict() -> None:
    assert AI_RESPONSE_JSON_SCHEMA["additionalProperties"] is False
    assert set(AI_RESPONSE_JSON_SCHEMA["required"]) == set(
        AI_RESPONSE_JSON_SCHEMA["properties"]
    )


def test_json_schema_response_format() -> None:
    response_format = build_response_format("json_schema")
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True


def test_json_object_response_format() -> None:
    assert build_response_format("json_object") == {"type": "json_object"}


def test_structured_item_normalizes_fields() -> None:
    item = StructuredItem(
        item_type="task",
        title="  Купить   кофе  ",
        due_date="",
        priority="high",
        tags=[" покупки ", "Покупки", "", "дом"],
        confidence="high",
        needs_review=False,
    )
    assert item.title == "Купить кофе"
    assert item.due_date is None
    assert item.tags == ["покупки", "дом"]


def test_structured_item_parses_iso_date() -> None:
    item = StructuredItem(
        item_type="task",
        title="Отправить договор",
        due_date="2026-12-13",
        priority="medium",
        tags=[],
        confidence="high",
        needs_review=False,
    )
    assert item.due_date == date(2026, 12, 13)


def test_structured_item_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        StructuredItem(
            item_type="task",
            title="Купить кофе",
            due_date=None,
            priority="medium",
            tags=[],
            confidence="high",
            needs_review=False,
            invented_field="лишнее",
        )


def test_structured_item_rejects_empty_title() -> None:
    with pytest.raises(ValidationError):
        StructuredItem(
            item_type="note",
            title="   ",
            due_date=None,
            priority="medium",
            tags=[],
            confidence="high",
            needs_review=False,
        )
