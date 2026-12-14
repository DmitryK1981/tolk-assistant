"""Валидация пользовательского ввода на уровне домена."""

from __future__ import annotations

from collections.abc import Collection

from app.domain.errors import InvalidInputError, UnknownUserError

USER_ID_MAX_LENGTH = 64


def validate_user_id(user_id: str, allowed_users: Collection[str]) -> str:
    value = user_id.strip()
    if not value or len(value) > USER_ID_MAX_LENGTH:
        raise InvalidInputError("user_id must be a non-empty string")
    if value not in allowed_users:
        raise UnknownUserError("unknown user_id")
    return value


def validate_text(text: str, *, max_length: int) -> str:
    """Очистить текст и проверить границы.

    Внутренние пробелы и переводы строк сохраняются: текст пользователя —
    данные, а не заголовок.
    """
    value = text.strip()
    if not value:
        raise InvalidInputError("text must not be empty")
    if len(value) > max_length:
        raise InvalidInputError(f"text is longer than {max_length} characters")
    return value


def clean_tags(
    values: list[str],
    *,
    max_tags: int = 10,
    max_length: int = 50,
) -> list[str]:
    """Убрать пустые/дублирующиеся теги и ограничить длину."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        tag = " ".join(str(raw).split())[:max_length]
        if not tag:
            continue
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(tag)
        if len(result) >= max_tags:
            break
    return result
