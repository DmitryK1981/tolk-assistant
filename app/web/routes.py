"""Маршруты веб-панели. Бизнес-логика — в сервисах."""

from __future__ import annotations

from datetime import date
from time import perf_counter
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.api.deps import (
    AuditDep,
    CaptureDep,
    ItemDep,
    MemoryDep,
    NoteDep,
    ReviewDep,
    SessionDep,
    SettingsDep,
    TaskDep,
)
from app.db.repositories import NoteRepository, TaskRepository
from app.domain.enums import AuditStatus, ItemType
from app.domain.errors import DomainError
from app.domain.schemas import MemoryFactCreate, NoteUpdateRequest, ReviewRequest
from app.web.templating import templates

router = APIRouter(include_in_schema=False)


def _current_user(request: Request) -> str:
    settings = request.app.state.settings
    user = request.session.get("user_id")
    if user not in settings.allowed_users:
        user = settings.default_user_id
        request.session["user_id"] = user
    return str(user)


def _review_count(request: Request, user: str) -> int:
    database = request.app.state.db
    with database.session() as session:
        tasks = TaskRepository(session).list(
            user_id=user, needs_review=True, limit=500
        )
        notes = NoteRepository(session).list(
            user_id=user, needs_review=True, limit=500
        )
        return len(tasks) + len(notes)


def _render(
    request: Request,
    name: str,
    *,
    status_code: int = 200,
    **context: Any,
):
    settings = request.app.state.settings
    user = _current_user(request)
    base_context: dict[str, Any] = {
        "request": request,
        "current_user": user,
        "users": sorted(settings.allowed_users),
        "review_count": _review_count(request, user),
        "today": date.today(),
    }
    base_context.update(context)
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=base_context,
        status_code=status_code,
    )


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(url=path, status_code=303)


@router.get("/")
def inbox(
    request: Request,
    service: ItemDep,
    review: bool = False,
) -> Any:
    user = _current_user(request)
    items = service.list(
        user_id=user,
        needs_review=True if review else None,
        limit=50,
    )
    return _render(
        request,
        "inbox.html",
        items=items,
        review=review,
        error=request.query_params.get("error"),
    )


@router.post("/ui/capture")
def capture(
    request: Request,
    service: CaptureDep,
    items_service: ItemDep,
    audit: AuditDep,
    session: SessionDep,
    text: Annotated[str, Form()],
) -> Any:
    started = perf_counter()
    user = _current_user(request)
    try:
        service.capture(text, user)
    except DomainError as exc:
        audit.record(
            action="capture",
            input_payload={"text": text, "user_id": user, "source": "web"},
            status=AuditStatus.ERROR,
            error=str(exc),
            duration_ms=max(0, int((perf_counter() - started) * 1000)),
        )
        session.commit()
        items = items_service.list(user_id=user, limit=50)
        return _render(
            request,
            "inbox.html",
            items=items,
            review=False,
            error=str(exc),
            status_code=422,
        )
    session.commit()
    return _redirect("/")


@router.get("/review")
def review_queue(request: Request, service: ItemDep) -> Any:
    user = _current_user(request)
    items = service.list(user_id=user, needs_review=True, limit=50)
    return _render(request, "review.html", items=items)


@router.post("/ui/items/{item_id}/review")
def review_item(
    request: Request,
    item_id: str,
    service: ReviewDep,
    items_service: ItemDep,
    session: SessionDep,
    title: Annotated[str | None, Form()] = None,
    priority: Annotated[str | None, Form()] = None,
    text: Annotated[str | None, Form()] = None,
    tags: Annotated[str | None, Form()] = None,
) -> Any:
    user = _current_user(request)
    tag_list = (
        [tag.strip() for tag in tags.split(",") if tag.strip()]
        if tags is not None
        else None
    )
    try:
        payload = ReviewRequest(
            user_id=user,
            title=title or None,
            priority=priority or None,
            text=text or None,
            tags=tag_list,
        )
        service.review(item_id=item_id, user_id=user, payload=payload)
    except (DomainError, ValidationError) as exc:
        items = items_service.list(user_id=user, needs_review=True, limit=50)
        return _render(
            request,
            "review.html",
            items=items,
            error=str(exc),
            status_code=422,
        )
    session.commit()
    return _redirect("/review")


@router.get("/ui/tasks")
def tasks_page(
    request: Request,
    service: TaskDep,
    status: Literal["open", "done"] | None = None,
    review: bool = False,
) -> Any:
    user = _current_user(request)
    tasks = service.list(
        user_id=user,
        status=status,
        needs_review=True if review else None,
    )
    return _render(
        request,
        "tasks.html",
        tasks=tasks,
        status_filter=status,
        review=review,
        error=request.query_params.get("error"),
    )


@router.post("/ui/tasks/{task_id}/done")
def mark_done(
    request: Request, task_id: str, service: TaskDep, session: SessionDep
) -> Any:
    user = _current_user(request)
    try:
        service.mark_done(task_id=task_id, user_id=user)
    except DomainError as exc:
        return _redirect(f"/ui/tasks?error={quote(str(exc))}")
    session.commit()
    return _redirect("/ui/tasks")


@router.get("/ui/notes")
def notes_page(request: Request, service: ItemDep, review: bool = False) -> Any:
    user = _current_user(request)
    notes = service.list(
        user_id=user,
        needs_review=True if review else None,
        item_type=ItemType.NOTE,
        limit=100,
    )
    return _render(
        request,
        "notes.html",
        notes=notes,
        notes_review_count=sum(1 for note in notes if note.needs_review),
        review=review,
        error=request.query_params.get("error"),
    )


@router.post("/ui/notes/{note_id}/edit")
def edit_note(
    request: Request,
    note_id: str,
    service: NoteDep,
    items_service: ItemDep,
    session: SessionDep,
    text: Annotated[str, Form()],
    tags: Annotated[str | None, Form()] = None,
) -> Any:
    user = _current_user(request)
    tag_list = (
        [tag.strip() for tag in tags.split(",") if tag.strip()]
        if tags is not None
        else []
    )
    try:
        payload = NoteUpdateRequest(user_id=user, text=text, tags=tag_list)
        service.update(note_id, payload)
    except (DomainError, ValidationError) as exc:
        try:
            card = items_service.card(item_id=note_id, user_id=user)
        except DomainError:
            return _render(
                request,
                "not_found.html",
                error=str(exc),
                status_code=404,
            )
        return _render(
            request,
            "item.html",
            item=card.item,
            audit=card.audit,
            error=str(exc),
            status_code=422,
        )
    session.commit()
    return _redirect(f"/ui/items/{note_id}")


@router.post("/ui/notes/{note_id}/delete")
def delete_note(
    request: Request, note_id: str, service: NoteDep, session: SessionDep
) -> Any:
    user = _current_user(request)
    try:
        service.delete(note_id, user)
    except DomainError as exc:
        return _redirect(f"/ui/notes?error={quote(str(exc))}")
    session.commit()
    return _redirect("/ui/notes")


@router.get("/ui/items/{item_id}")
def item_card(request: Request, item_id: str, service: ItemDep) -> Any:
    user = _current_user(request)
    try:
        card = service.card(item_id=item_id, user_id=user)
    except DomainError as exc:
        return _render(
            request,
            "not_found.html",
            error=str(exc),
            status_code=404,
        )
    return _render(
        request,
        "item.html",
        item=card.item,
        audit=card.audit,
    )


@router.get("/journal")
def journal(
    request: Request,
    service: AuditDep,
    errors: bool = False,
) -> Any:
    runs = service.list(limit=100, status="error" if errors else None)
    return _render(request, "journal.html", runs=runs, errors=errors)


@router.get("/ui/memory")
def memory_page(request: Request, service: MemoryDep) -> Any:
    user = _current_user(request)
    facts = service.list(user_id=user)
    return _render(
        request,
        "memory.html",
        facts=facts,
        error=request.query_params.get("error"),
    )


@router.post("/ui/memory")
def create_memory(
    request: Request,
    service: MemoryDep,
    session: SessionDep,
    key: Annotated[str, Form()],
    value: Annotated[str, Form()],
) -> Any:
    user = _current_user(request)
    try:
        payload = MemoryFactCreate(user_id=user, key=key, value=value)
        service.create(payload)
    except (DomainError, ValidationError) as exc:
        facts = service.list(user_id=user)
        return _render(
            request,
            "memory.html",
            facts=facts,
            error=str(exc),
            status_code=422,
        )
    session.commit()
    return _redirect("/ui/memory")


@router.post("/ui/memory/{fact_id}/delete")
def delete_memory(
    request: Request, fact_id: str, service: MemoryDep, session: SessionDep
) -> Any:
    user = _current_user(request)
    try:
        service.delete(fact_id=fact_id, user_id=user)
    except DomainError as exc:
        return _redirect(f"/ui/memory?error={quote(str(exc))}")
    session.commit()
    return _redirect("/ui/memory")


@router.post("/ui/user")
def switch_user(
    request: Request,
    settings: SettingsDep,
    user_id: Annotated[str, Form()],
) -> Any:
    if user_id in settings.allowed_users:
        request.session["user_id"] = user_id
    return _redirect("/")
