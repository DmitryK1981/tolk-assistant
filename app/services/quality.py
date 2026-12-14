"""Эвристики контроля качества как страховка поверх LLM."""

from __future__ import annotations

VAGUE_MARKERS = (
    "сделай важное",
    "разберись",
    "потом разберусь",
    "что-нибудь",
    "как-нибудь",
    "что-то важное",
    "сделай что-то",
)


def is_vague_input(text: str) -> bool:
    """Явно общий/пустой по смыслу ввод должен уходить на проверку.

    Это не замена модели, а детерминированная страховка для теста №10:
    даже если модель ошибочно поставит confidence=high, элемент не будет
    молча принят.
    """
    normalized = " ".join(text.casefold().split())
    return any(marker in normalized for marker in VAGUE_MARKERS)
