from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.services.json_search_service import (
    JsonSearchApplyIn,
    JsonSearchPreviewIn,
    apply_json_replace,
    list_json_patch_logs,
    preview_json_search,
    undo_json_replace,
)

router = APIRouter()


@router.post("/json/preview")
def api_json_search_preview(payload: JsonSearchPreviewIn, db: Session = Depends(get_db)):
    try:
        return preview_json_search(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/json/apply")
def api_json_search_apply(payload: JsonSearchApplyIn, db: Session = Depends(get_db)):
    try:
        return apply_json_replace(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/json/undo/{log_id}")
def api_json_search_undo(log_id: int, db: Session = Depends(get_db)):
    try:
        return undo_json_replace(db, log_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/json/logs")
def api_json_search_logs(
    limit: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
):
    return list_json_patch_logs(db, limit=limit)
