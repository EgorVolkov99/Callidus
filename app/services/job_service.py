from __future__ import annotations

from pathlib import Path
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.logger import logger
from app.db.models import (
    Document,
    DocumentEquipment,
    GenerationJob,
    JobStatus,
    Project,
    ProjectEquipment,
    Task,
)

TERMINAL_JOB_STATUSES: tuple[str, ...] = (
    JobStatus.COMPLETED,
    JobStatus.FAILED,
    JobStatus.INTERRUPTED,
    JobStatus.CANCELLED,
)


def _delete_job_archive(job: GenerationJob) -> None:
    if not job.archive_path:
        return
    storage_root = settings.STORAGE_DIR.resolve()
    full_path = (storage_root / job.archive_path).resolve()
    try:
        full_path.relative_to(storage_root)
    except ValueError:
        return
    full_path.unlink(missing_ok=True)


def list_jobs(db: Session, *, limit: int = 20) -> list[dict[str, Any]]:
    jobs = db.scalars(
        select(GenerationJob).order_by(GenerationJob.id.desc()).limit(limit)
    ).all()

    proj_ids = {j.project_id for j in jobs if j.project_id is not None}
    task_ids = {j.task_id for j in jobs if j.task_id is not None}

    proj_map = (
        {p.id: p for p in db.scalars(select(Project).where(Project.id.in_(proj_ids))).all()}
        if proj_ids else {}
    )
    task_map = (
        {t.id: t for t in db.scalars(select(Task).where(Task.id.in_(task_ids))).all()}
        if task_ids else {}
    )

    result: list[dict[str, Any]] = []
    for j in jobs:
        proj = proj_map.get(j.project_id)
        task = task_map.get(j.task_id)
        result.append({
            "id": j.id,
            "batch_uuid": j.batch_uuid,
            "project_id": j.project_id,
            "project_code": proj.code if proj else None,
            "project_name": proj.name if proj else None,
            "task_id": j.task_id,
            "task_title": task.title if task else None,
            "status": j.status,
            "total_items": j.total_items,
            "completed_items": j.completed_items,
            "error_items": j.error_items,
            "global_log": j.global_log,
            "has_archive": bool(j.archive_path),
            "created_at": j.created_at,
        })
    return result


def get_job_detail(db: Session, job_id: int) -> dict[str, Any] | None:
    job = db.scalar(
        select(GenerationJob)
        .where(GenerationJob.id == job_id)
        .options(selectinload(GenerationJob.items))
    )
    if not job:
        return None

    proj = db.get(Project, job.project_id) if job.project_id else None
    task = db.get(Task, job.task_id) if job.task_id else None

    doc_ids = {it.document_id for it in job.items if it.document_id is not None}
    docs_map: dict[int, Document] = {}
    if doc_ids:
        docs = db.scalars(
            select(Document)
            .where(Document.id.in_(doc_ids))
            .options(
                selectinload(Document.equipment_links)
                .selectinload(DocumentEquipment.project_equipment)
                .selectinload(ProjectEquipment.equipment)
            )
        ).all()
        docs_map = {d.id: d for d in docs}

    items_payload = []
    for it in job.items:
        doc = docs_map.get(it.document_id)
        eq_refs = []
        if doc:
            for lnk in doc.equipment_links:
                pe = lnk.project_equipment
                eq_refs.append({
                    "equipment_id": pe.equipment_id,
                    "project_equipment_id": pe.id,
                    "kks_code": pe.kks_code,
                    "name_rus": pe.equipment.name_rus if pe.equipment else "",
                })
        items_payload.append({
            "id": it.id,
            "document_id": it.document_id,
            "version_id": it.version_id,
            "doc_designation": doc.designation if doc else "",
            "doc_type": doc.doc_type if doc else "",
            "display_name": it.display_name,
            "status": it.status,
            "stage": it.stage,
            "error_message": it.error_message,
            "equipment_refs": eq_refs,
        })

    return {
        "id": job.id,
        "batch_uuid": job.batch_uuid,
        "project_id": job.project_id,
        "project_code": proj.code if proj else None,
        "project_name": proj.name if proj else None,
        "task_id": job.task_id,
        "task_title": task.title if task else None,
        "status": job.status,
        "total_items": job.total_items,
        "completed_items": job.completed_items,
        "error_items": job.error_items,
        "global_log": job.global_log,
        "archive_url": f"/api/jobs/{job.id}/archive" if job.archive_path else None,
        "items": items_payload,
    }


def get_job_archive_path(db: Session, job_id: int) -> Path | None:
    job = db.get(GenerationJob, job_id)
    if not job or not job.archive_path:
        return None
    full_path = settings.STORAGE_DIR / job.archive_path
    return full_path if full_path.exists() else None


def clear_jobs(
    db: Session,
    *,
    include_queued: bool = True,
    force_all: bool = False,
) -> dict[str, int]:
    """
    Очищает очередь генерации и удаляет связанные ZIP-архивы.
    Активно выполняемая задача (PROCESSING) сохраняется, если не передан force_all=True.
    """
    stmt = select(GenerationJob)
    if not force_all:
        allowed = list(TERMINAL_JOB_STATUSES)
        if include_queued:
            allowed.append(JobStatus.QUEUED)
        stmt = stmt.where(GenerationJob.status.in_(allowed))

    jobs = db.scalars(stmt).all()
    deleted_count = 0
    for job in jobs:
        _delete_job_archive(job)
        db.delete(job)
        deleted_count += 1

    remaining_active = len(
        db.scalars(
            select(GenerationJob.id).where(GenerationJob.status == JobStatus.PROCESSING)
        ).all()
    ) if not force_all else 0

    if deleted_count:
        db.commit()

    return {
        "deleted_count": deleted_count,
        "remaining_active": remaining_active,
    }


def cleanup_jobs_on_lifecycle(db: Session, *, phase: str = "startup") -> int:
    """Вызывается при запуске и закрытии приложения (lifespan)."""
    if settings.CLEAR_QUEUE_ON_LIFECYCLE:
        res = clear_jobs(db, force_all=True)
        if res["deleted_count"]:
            logger.info(
                f"[Queue] Автоочистка очереди ({phase}): удалено задач {res['deleted_count']}"
            )
        return res["deleted_count"]

    stuck = db.scalars(
        select(GenerationJob).where(
            GenerationJob.status.in_([JobStatus.PROCESSING, JobStatus.QUEUED])
        )
    ).all()
    for job in stuck:
        job.status = JobStatus.INTERRUPTED
        job.global_log = "Прервано перезапуском сервера."
    if stuck:
        db.commit()
    return len(stuck)
