from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.services import job_service

router = APIRouter()


@router.get("")
def api_list_jobs(
    limit: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
):
    return job_service.list_jobs(db, limit=limit)


@router.delete("")
def api_clear_jobs(
    include_queued: bool = Query(default=True, description="Удалять ли также задачи в статусе queued"),
    db: Session = Depends(get_db),
):
    """Очищает историю очереди генерации (завершённые, ошибочные, ожидающие)."""
    return job_service.clear_jobs(db, include_queued=include_queued, force_all=False)


@router.get("/{job_id}")
def api_get_job(job_id: int, db: Session = Depends(get_db)):
    detail = job_service.get_job_detail(db, job_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Задача генерации не найдена.")
    return detail


@router.get("/{job_id}/archive")
def api_download_job_archive(job_id: int, db: Session = Depends(get_db)):
    archive_path = job_service.get_job_archive_path(db, job_id)
    if not archive_path:
        raise HTTPException(status_code=404, detail="Архив не найден.")
    return FileResponse(
        path=archive_path,
        media_type="application/zip",
        filename=archive_path.name,
    )
