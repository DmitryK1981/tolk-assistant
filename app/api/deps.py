"""Зависимости FastAPI: сессии, репозитории, сервисы."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.database import Database
from app.db.repositories import (
    AuditRepository,
    MemoryFactRepository,
    NoteRepository,
    TaskRepository,
)
from app.llm.client import LLMClient
from app.llm.proxyapi_client import ProxyAPIClient
from app.services.audit_service import AuditService
from app.services.capture_service import CaptureService
from app.services.export_service import ExportService
from app.services.item_service import ItemService
from app.services.memory_service import MemoryService
from app.services.note_service import NoteService
from app.services.review_service import ReviewService
from app.services.structure_service import StructureService
from app.services.task_service import TaskService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_db_session(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    with database.session() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db_session)]


def get_llm_client(request: Request) -> LLMClient:
    client = getattr(request.app.state, "llm_client", None)
    if client is not None:
        return client

    settings: Settings = request.app.state.settings
    if not settings.proxyapi_api_key.get_secret_value():
        raise HTTPException(status_code=503, detail="LLM is not configured")
    client = ProxyAPIClient(settings)
    request.app.state.llm_client = client
    return client


LLMDep = Annotated[LLMClient, Depends(get_llm_client)]


def get_audit_service(session: SessionDep) -> AuditService:
    return AuditService(AuditRepository(session))


AuditDep = Annotated[AuditService, Depends(get_audit_service)]


def get_structure_service(
    settings: SettingsDep, llm: LLMDep
) -> StructureService:
    return StructureService(settings=settings, llm=llm)


StructureDep = Annotated[StructureService, Depends(get_structure_service)]


def get_capture_service(
    settings: SettingsDep,
    structure: StructureDep,
    session: SessionDep,
    audit: AuditDep,
) -> CaptureService:
    return CaptureService(
        settings=settings,
        structurer=structure,
        tasks=TaskRepository(session),
        notes=NoteRepository(session),
        memory=MemoryFactRepository(session),
        audit=audit,
    )


CaptureDep = Annotated[CaptureService, Depends(get_capture_service)]


def get_task_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> TaskService:
    return TaskService(
        settings=settings,
        tasks=TaskRepository(session),
        audit=audit,
    )


TaskDep = Annotated[TaskService, Depends(get_task_service)]


def get_item_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> ItemService:
    return ItemService(
        settings=settings,
        tasks=TaskRepository(session),
        notes=NoteRepository(session),
        audit=audit,
    )


ItemDep = Annotated[ItemService, Depends(get_item_service)]


def get_review_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> ReviewService:
    return ReviewService(
        settings=settings,
        tasks=TaskRepository(session),
        notes=NoteRepository(session),
        audit=audit,
    )


ReviewDep = Annotated[ReviewService, Depends(get_review_service)]


def get_note_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> NoteService:
    return NoteService(
        settings=settings,
        notes=NoteRepository(session),
        audit=audit,
    )


NoteDep = Annotated[NoteService, Depends(get_note_service)]


def get_memory_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> MemoryService:
    return MemoryService(
        settings=settings,
        memory=MemoryFactRepository(session),
        audit=audit,
    )


MemoryDep = Annotated[MemoryService, Depends(get_memory_service)]


def get_export_service(
    settings: SettingsDep, session: SessionDep, audit: AuditDep
) -> ExportService:
    return ExportService(
        settings=settings,
        tasks=TaskRepository(session),
        notes=NoteRepository(session),
        audit=audit,
    )


ExportDep = Annotated[ExportService, Depends(get_export_service)]
