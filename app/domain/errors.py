"""Доменные исключения, не зависящие от HTTP."""

from __future__ import annotations


class DomainError(Exception):
    """Базовая ошибка домена."""


class InvalidInputError(DomainError):
    """Некорректный пользовательский ввод."""


class UnknownUserError(DomainError):
    """Пользователь отсутствует в allowlist демо-пользователей."""


class ItemNotFoundError(DomainError):
    """Элемент не найден или принадлежит другому пользователю."""
