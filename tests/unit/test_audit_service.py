from __future__ import annotations

from app.db.database import Database
from app.db.repositories import AuditRepository
from app.domain.enums import AuditStatus, ItemType
from app.domain.schemas import StructuredItem
from app.services.audit_service import MAX_PAYLOAD_CHARS, AuditService


def test_audit_service_serializes_models_and_dicts(db: Database) -> None:
    with db.session() as session:
        service = AuditService(AuditRepository(session))
        item = StructuredItem(
            item_type=ItemType.TASK,
            title="Купить кофе",
            due_date=None,
            priority="medium",
            tags=[],
            confidence="high",
            needs_review=False,
        )
        run = service.record(
            action="capture",
            input_payload={"text": "Купить кофе", "user_id": "u_1"},
            output_payload={"item": item},
            status=AuditStatus.OK,
            error="LOW_CONFIDENCE",
            duration_ms=12,
        )

        assert '"text": "Купить кофе"' in run.input_payload
        assert '"item_type": "task"' in run.output_payload
        assert run.error == "LOW_CONFIDENCE"
        assert run.duration_ms == 12


def test_audit_service_truncates_huge_payload(db: Database) -> None:
    with db.session() as session:
        service = AuditService(AuditRepository(session))
        run = service.record(action="capture", input_payload="x" * (MAX_PAYLOAD_CHARS + 100))

        assert len(run.input_payload) == MAX_PAYLOAD_CHARS + len("...[truncated]")
