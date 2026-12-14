"""Базовый класс декларативных ORM-моделей."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Общая база всех ORM-моделей проекта."""
