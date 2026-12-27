from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.schemas.pdm import TrashImpactIn, TrashRestoreIn
from app.services.trash_service import (
    EntityType,
    TrashConflictError,
    TrashNotFoundError,
    TrashValidationError,
    empty_trash as svc_empty_trash,
    estimate_delete_impact,
    hard_delete_entity,
    list_trash_summary,
    purge_expired_trash,  # noqa: F401 — реэкспорт для app/main.py
    restore_entity,
)
from app.services.registry_sync_service import sync_registries_for_document

router = APIRouter()


def _handle_trash_err(exc: Exception) -> HTTPException:
    if isinstance(exc, TrashNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, TrashConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, TrashValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.get("")
def api_list_trash(
    entity_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Плоский список всех элементов корзины (обратно совместим с текущим фронтендом)."""
    try:
        return list_trash_summary(db, entity_type_raw=entity_type)["items"]
    except Exception as exc:
        raise _handle_trash_err(exc)


@router.get("/summary")
def api_trash_summary(
    entity_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Полная сводка корзины: {items, counts} по всем типам сущностей."""
    try:
        return list_trash_summary(db, entity_type_raw=entity_type)
    except Exception as exc:
        raise _handle_trash_err(exc)


@router.post("/impact")
def api_delete_impact(payload: TrashImpactIn, db: Session = Depends(get_db)):
    """Оценка связанных сущностей перед удалением (для диалога каскада)."""
    try:
        return estimate_delete_impact(db, payload.entity_type, payload.ids)
    except Exception as exc:
        raise _handle_trash_err(exc)


# Обратная совместимость со старыми маршрутами /api/trash/docs/{id}
@router.post("/docs/{document_id}/restore")
def api_restore_document_legacy(
    document_id: int,
    restore_batch: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    try:
        res = restore_entity(db, EntityType.DOCUMENT.value, document_id, restore_batch=restore_batch)
        sync_registries_for_document(db, document_id)
        return res
    except Exception as exc:
        raise _handle_trash_err(exc)


@router.delete("/docs/{document_id}")
def api_hard_delete_document_legacy(document_id: int, db: Session = Depends(get_db)):
    try:
        return hard_delete_entity(db, EntityType.DOCUMENT.value, document_id)
    except Exception as exc:
        raise _handle_trash_err(exc)


# Универсальные маршруты для всех типов сущностей
@router.post("/{entity_type}/{entity_id}/restore")
def api_restore_entity(
    entity_type: str,
    entity_id: int,
    payload: TrashRestoreIn | None = None,
    db: Session = Depends(get_db),
):
    try:
        restore_batch = payload.restore_batch if payload else False
        res = restore_entity(db, entity_type, entity_id, restore_batch=restore_batch)
        if entity_type == EntityType.DOCUMENT.value:
            sync_registries_for_document(db, entity_id)
        return res
    except Exception as exc:
        raise _handle_trash_err(exc)


@router.delete("/{entity_type}/{entity_id}")
def api_hard_delete_entity(
    entity_type: str,
    entity_id: int,
    db: Session = Depends(get_db),
):
    try:
        return hard_delete_entity(db, entity_type, entity_id)
    except Exception as exc:
        raise _handle_trash_err(exc)


@router.post("/empty")
def api_empty_trash(
    entity_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return svc_empty_trash(db, entity_type_raw=entity_type)
    except Exception as exc:
        raise _handle_trash_err(exc)
