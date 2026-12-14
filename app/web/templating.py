"""Jinja2-шаблоны и фильтры представления."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates

from app.domain.enums import ReviewReason

REASON_LABELS: dict[str, str] = {
    ReviewReason.LOW_CONFIDENCE.value: "Модель не уверена",
    ReviewReason.INVALID_JSON.value: "Модель вернула невалидный JSON",
    ReviewReason.SCHEMA_MISMATCH.value: "Ответ не совпал со схемой",
    ReviewReason.VAGUE_INPUT.value: "Слишком общий или противоречивый ввод",
    ReviewReason.LLM_UNAVAILABLE.value: "Модель недоступна",
    ReviewReason.LLM_TIMEOUT.value: "Модель не ответила вовремя",
}
PRIORITY_LABELS = {"low": "низкий", "medium": "средний", "high": "высокий"}
STATUS_LABELS = {"open": "в работе", "done": "выполнена"}
TYPE_LABELS = {"task": "Задача", "note": "Заметка"}


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def reason_label(code: str | None) -> str:
    if not code:
        return "Требует проверки"
    return REASON_LABELS.get(code, code)


def priority_label(value: Any) -> str:
    key = _enum_value(value)
    return PRIORITY_LABELS.get(key, key)


def status_label(value: Any) -> str:
    key = _enum_value(value)
    return STATUS_LABELS.get(key, key)


def type_label(value: Any) -> str:
    key = _enum_value(value)
    return TYPE_LABELS.get(key, key)


def pretty_json(value: str | None) -> str:
    if not value:
        return "—"
    try:
        parsed: Any = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value
    return json.dumps(parsed, ensure_ascii=False, indent=2)


def short_dt(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return value.strftime("%d.%m.%Y %H:%M")
    except AttributeError:
        return str(value)


def short_date(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return value.strftime("%d.%m.%Y")
    except AttributeError:
        return str(value)


templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.filters["pretty_json"] = pretty_json
templates.env.filters["short_dt"] = short_dt
templates.env.filters["short_date"] = short_date
templates.env.globals["reason_label"] = reason_label
templates.env.globals["priority_label"] = priority_label
templates.env.globals["status_label"] = status_label
templates.env.globals["type_label"] = type_label
