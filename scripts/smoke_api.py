"""Живой end-to-end смоук API с реальным ProxyAPI.

Делает два платных запроса (capture + ai/structure) во временной БД.
Запуск: .venv/Scripts/python.exe scripts/smoke_api.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.llm.proxyapi_client import ProxyAPIClient  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        settings = get_settings().model_copy(
            update={"database_path": Path(tmp) / "smoke.db"}
        )
        app = create_app(settings)
        app.state.llm_client = ProxyAPIClient(settings)

        with TestClient(app) as client:
            captured = client.post(
                "/capture",
                json={
                    "text": "Завтра до обеда отправить Ире договор и уточнить реквизиты.",
                    "user_id": "u_1",
                },
            )
            print("capture:", captured.status_code, captured.json())

            structured = client.post(
                "/ai/structure",
                json={"text": "Сделай важное, а остальное потом. Разберись."},
            )
            print("ai/structure:", structured.status_code, structured.json())

            tasks = client.get("/tasks", params={"user_id": "u_1"}).json()
            print("tasks:", json.dumps(tasks, ensure_ascii=False, indent=2))

            audit = client.get("/audit", params={"limit": 10}).json()
            print(
                "audit:",
                json.dumps(
                    [
                        {
                            "action": run["action"],
                            "status": run["status"],
                            "error": run["error"],
                            "duration_ms": run["duration_ms"],
                        }
                        for run in audit
                    ],
                    ensure_ascii=False,
                    indent=2,
                ),
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
