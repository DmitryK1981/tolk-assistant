"""Лента «Входящие», карточка и ручная проверка."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import ItemDep, ReviewDep
from app.domain.enums import ItemType
from app.domain.schemas import ItemCardOut, ItemOut, ReviewRequest

router = APIRouter(tags=["items"])


@router.get("/items", response_model=list[ItemOut])
def list_items(
    service: ItemDep,
    user_id: str = Query(min_length=1, max_length=64),
    needs_review: bool | None = Query(default=None),
    item_type: ItemType | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=50, ge=1, le=500),
) -> list[ItemOut]:
    return service.list(
        user_id=user_id,
        needs_review=needs_review,
        item_type=item_type,
        limit=limit,
    )


@router.get("/items/{item_id}", response_model=ItemCardOut)
def get_item(
    item_id: str,
    service: ItemDep,
    user_id: str = Query(min_length=1, max_length=64),
) -> ItemCardOut:
    return service.card(item_id=item_id, user_id=user_id)


@router.patch("/items/{item_id}/review", response_model=ItemOut)
def review_item(
    item_id: str,
    payload: ReviewRequest,
    service: ReviewDep,
) -> ItemOut:
    return service.review(item_id=item_id, user_id=payload.user_id, payload=payload)
