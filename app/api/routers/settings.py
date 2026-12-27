from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.doc_registry import doc_registry
from app.db.models import (
    Project,
    Equipment,
    Task,
    TaskStatus,
    Document,
    Remark,
    RemarkStatus,
    GenerationJob,
    JobStatus,
)
from app.services.trash_service import get_trash_counts

router = APIRouter()


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    """Сводка для стартовой страницы (только активные сущности, без корзины)."""
    active_jobs = db.scalars(
        select(GenerationJob)
        .where(GenerationJob.status.in_([JobStatus.QUEUED, JobStatus.PROCESSING]))
        .order_by(GenerationJob.id.desc())
        .limit(5)
    ).all()

    recent_tasks = db.scalars(
        select(Task)
        .where(Task.deleted_at.is_(None))
        .order_by(Task.updated_at.desc())
        .limit(6)
    ).all()

    trash_counts = get_trash_counts(db)

    return {
        "counts": {
            "projects": db.scalar(
                select(func.count(Project.id)).where(Project.deleted_at.is_(None))
            ) or 0,
            "tasks_open": db.scalar(
                select(func.count(Task.id)).where(
                    Task.deleted_at.is_(None),
                    Task.status.in_([TaskStatus.OPEN, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW]),
                )
            ) or 0,
            "equipment": db.scalar(
                select(func.count(Equipment.id)).where(Equipment.deleted_at.is_(None))
            ) or 0,
            "documents": db.scalar(
                select(func.count(Document.id)).where(Document.deleted_at.is_(None))
            ) or 0,
            "documents_need_rebuild": db.scalar(
                select(func.count(Document.id)).where(
                    Document.deleted_at.is_(None),
                    Document.needs_rebuild.is_(True),
                )
            ) or 0,
            "trash_docs": trash_counts["total"],
            "trash_total": trash_counts["total"],
            "trash_breakdown": trash_counts,
            "remarks_open": db.scalar(
                select(func.count(Remark.id)).where(
                    Remark.status.in_([RemarkStatus.NEW, RemarkStatus.IN_PROGRESS, RemarkStatus.QUESTION])
                )
            ) or 0,
        },
        "active_jobs": [
            {
                "id": j.id,
                "batch_uuid": j.batch_uuid,
                "status": j.status,
                "total_items": j.total_items,
                "completed_items": j.completed_items,
                "error_items": j.error_items,
                "global_log": j.global_log,
            }
            for j in active_jobs
        ],
        "recent_tasks": [
            {
                "id": t.id,
                "project_id": t.project_id,
                "title": t.title,
                "status": t.status,
                "task_type": t.task_type,
                "due_date": t.due_date,
            }
            for t in recent_tasks
        ],
    }


@router.get("/settings/doc-types")
def list_doc_types():
    return [
        {
            "code": s.code,
            "short_label": s.short_label,
            "default_name_rus": s.default_name_rus,
            "default_name_eng": s.default_name_eng,
            "standard": s.standard,
            "is_group_supported": s.is_group_supported,
        }
        for s in doc_registry.all()
    ]


@router.get("/settings/app")
def get_app_settings():
    return {
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "host": settings.HOST,
        "port": settings.PORT,
        "open_browser": settings.OPEN_BROWSER,
        "com_restart_every": settings.COM_RESTART_EVERY,
        "clear_queue_on_lifecycle": settings.CLEAR_QUEUE_ON_LIFECYCLE,
        "db_path": str(settings.DB_PATH),
        "vault_dir": str(settings.VAULT_DIR),
        "templates_dir": str(settings.TEMPLATES_DIR),
    }
