"""Прогон 10 обязательных входов через живой API.

Делает реальные запросы к ProxyAPI во временной БД.
Запуск: .venv/Scripts/python.exe scripts/run_inputs.py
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

INPUTS_PATH = Path(__file__).resolve().parents[1] / "tests_data" / "inputs.jsonl"


def main() -> int:
    lines = INPUTS_PATH.read_text(encoding="utf-8").splitlines()
    inputs = [json.loads(line) for line in lines if line.strip()]

    with tempfile.TemporaryDirectory() as tmp:
        settings = get_settings().model_copy(
            update={"database_path": Path(tmp) / "run-inputs.db"}
        )
        app = create_app(settings)
        app.state.llm_client = ProxyAPIClient(settings)

        print(f"{'#':>2} | {'type':<4} | {'review':<6} | {'reason':<15} | title")
        print("-" * 100)
        with TestClient(app) as client:
            for index, item in enumerate(inputs, start=1):
                response = client.post(
                    "/capture",
                    json={"text": item["text"], "user_id": item["user_id"]},
                )
                if response.status_code != 200:
                    print(f"{index:>2} | ERROR {response.status_code}: {response.text}")
                    continue
                captured = response.json()
                card = client.get(
                    f"/items/{captured['item_id']}",
                    params={"user_id": item["user_id"]},
                ).json()
                entity = card["item"]
                reason = entity.get("review_reason") or "—"
                print(
                    f"{index:>2} | {entity['item_type']:<4} | "
                    f"{str(entity['needs_review']):<6} | {reason:<15} | "
                    f"{entity['title']}"
                )

            audit = client.get("/audit", params={"limit": 200}).json()
            review_items = client.get(
                "/items", params={"user_id": "u_1", "needs_review": "true"}
            ).json()
            print("-" * 100)
            print(f"Всего запусков в аудите: {len(audit)}")
            print(f"Элементов на проверке: {len(review_items)}")
            for item in review_items:
                print(
                    f"  - #{item['item_type']}: {item['title']} "
                    f"({item.get('review_reason')})"
                )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
