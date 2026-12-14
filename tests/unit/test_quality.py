from __future__ import annotations

from app.services.quality import is_vague_input


def test_vague_input_is_detected() -> None:
    assert is_vague_input("Сделай важное, а остальное потом. Разберись.")


def test_concrete_task_is_not_vague() -> None:
    assert not is_vague_input("Позвонить Ире и отправить договор до 18:00")
