"""Живая проверка ProxyAPI. Делает один платный запрос.

Запуск: .venv/Scripts/python.exe scripts/smoke_llm.py
Ключ берётся из .env и не печатается.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Позволяет запускать файл напрямую из корня проекта.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.llm.proxyapi_client import ProxyAPIClient  # noqa: E402
from app.services.structure_service import StructureService  # noqa: E402


def main() -> int:
    settings = get_settings()
    client = ProxyAPIClient(settings)
    service = StructureService(settings=settings, llm=client)

    text = "Завтра до обеда отправить Ире договор и уточнить реквизиты."
    result = service.structure(text)

    print(
        json.dumps(
            {
                "item": result.item.model_dump(mode="json"),
                "needs_review": result.needs_review,
                "review_reason": result.review_reason,
                "status": result.status.value,
                "model": result.model,
                "structured_mode": result.structured_mode,
                "duration_ms": result.duration_ms,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "repair_attempted": result.repair_attempted,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.status.value == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
