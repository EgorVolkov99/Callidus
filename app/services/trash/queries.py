from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Document,
    DocumentVersion,
    Equipment,
    Project,
    ProjectEquipment,
    ProjectSystem,
    Task,
)
from app.services.trash.types import (
    ENTITY_MODEL_MAP,
    EntityType,
    compute_days_left,
    parse_entity_type,
)


def get_trash_counts(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    total = 0
    for etype, model in ENTITY_MODEL_MAP.items():
        cnt = db.scalar(
            select(func.count(model.id)).where(model.deleted_at.is_not(None))
        ) or 0
        counts[etype.value] = cnt
        total += cnt
    counts["total"] = total
    return counts


def list_trash_summary(
    db: Session,
    *,
    entity_type_raw: str | None = None,
) -> dict[str, Any]:
    """Возвращает унифицированный список всех объектов в корзине и счётчики по типам."""
    filter_type = parse_entity_type(entity_type_raw) if entity_type_raw else None
    now = datetime.now(timezone.utc)
    items: list[dict[str, Any]] = []

    def _want(et: EntityType) -> bool:
        return filter_type is None or filter_type == et

    if _want(EntityType.DOCUMENT):
        docs = db.scalars(
            select(Document)
            .where(Document.deleted_at.is_not(None))
            .options(selectinload(Document.project), selectinload(Document.versions))
        ).all()
        for d in docs:
            items.append({
                "entity_type": EntityType.DOCUMENT.value,
                "id": d.id,
                "project_id": d.project_id,
                "project_code": d.project.code if d.project else "",
                "doc_type": d.doc_type,
                "designation": d.designation or f"Документ #{d.id}",
                "title_rus": d.title_rus,
                "subtitle": d.title_rus,
                "versions_count": len(d.versions),
                "deleted_at": d.deleted_at,
                "days_left": compute_days_left(d.deleted_at, now),
                "delete_batch_id": d.delete_batch_id,
            })

    if _want(EntityType.VERSION):
        vers = db.scalars(
            select(DocumentVersion)
            .where(DocumentVersion.deleted_at.is_not(None))
            .options(selectinload(DocumentVersion.document).selectinload(Document.project))
        ).all()
        for v in vers:
            doc = v.document
            items.append({
                "entity_type": EntityType.VERSION.value,
                "id": v.id,
                "document_id": v.document_id,
                "project_id": doc.project_id if doc else None,
                "project_code": doc.project.code if (doc and doc.project) else "",
                "doc_type": f"v{v.version_num} ({doc.doc_type})" if doc else f"v{v.version_num}",
                "designation": f"{doc.designation or f'#{v.document_id}'} · v{v.version_num}" if doc else f"v{v.version_num}",
                "title_rus": f"Версия v{v.version_num} ({v.status}) — {doc.title_rus}" if doc else f"Версия v{v.version_num}",
                "subtitle": f"Изм. {v.revision_num} · {v.status}",
                "versions_count": 1,
                "deleted_at": v.deleted_at,
                "days_left": compute_days_left(v.deleted_at, now),
                "delete_batch_id": v.delete_batch_id,
            })

    if _want(EntityType.TASK):
        tasks = db.scalars(
            select(Task).where(Task.deleted_at.is_not(None)).options(selectinload(Task.project))
        ).all()
        for t in tasks:
            items.append({
                "entity_type": EntityType.TASK.value,
                "id": t.id,
                "project_id": t.project_id,
                "project_code": t.project.code if t.project else "",
                "doc_type": "task",
                "designation": f"Задача #{t.id}",
                "title_rus": t.title,
                "subtitle": f"{t.task_type} · {t.status}",
                "versions_count": 0,
                "deleted_at": t.deleted_at,
                "days_left": compute_days_left(t.deleted_at, now),
                "delete_batch_id": t.delete_batch_id,
            })

    if _want(EntityType.PROJECT):
        for p in db.scalars(select(Project).where(Project.deleted_at.is_not(None))).all():
            items.append({
                "entity_type": EntityType.PROJECT.value,
                "id": p.id,
                "project_id": p.id,
                "project_code": p.code,
                "doc_type": "project",
                "designation": p.code,
                "title_rus": p.name,
                "subtitle": p.plant_name_rus or p.description,
                "versions_count": 0,
                "deleted_at": p.deleted_at,
                "days_left": compute_days_left(p.deleted_at, now),
                "delete_batch_id": p.delete_batch_id,
            })

    if _want(EntityType.SYSTEM):
        systems = db.scalars(
            select(ProjectSystem)
            .where(ProjectSystem.deleted_at.is_not(None))
            .options(selectinload(ProjectSystem.project))
        ).all()
        for s in systems:
            items.append({
                "entity_type": EntityType.SYSTEM.value,
                "id": s.id,
                "project_id": s.project_id,
                "project_code": s.project.code if s.project else "",
                "doc_type": "system",
                "designation": s.code,
                "title_rus": s.name_rus,
                "subtitle": s.building_rus or s.name_eng,
                "versions_count": 0,
                "deleted_at": s.deleted_at,
                "days_left": compute_days_left(s.deleted_at, now),
                "delete_batch_id": s.delete_batch_id,
            })

    if _want(EntityType.EQUIPMENT):
        for eq in db.scalars(select(Equipment).where(Equipment.deleted_at.is_not(None))).all():
            items.append({
                "entity_type": EntityType.EQUIPMENT.value,
                "id": eq.id,
                "project_id": None,
                "project_code": "Каталог",
                "doc_type": "equipment",
                "designation": eq.kd_designation or eq.model or f"Изделие #{eq.id}",
                "title_rus": eq.name_rus,
                "subtitle": " · ".join(x for x in (eq.brand, eq.model) if x),
                "versions_count": 0,
                "deleted_at": eq.deleted_at,
                "days_left": compute_days_left(eq.deleted_at, now),
                "delete_batch_id": eq.delete_batch_id,
            })

    if _want(EntityType.PROJECT_EQUIPMENT):
        pes = db.scalars(
            select(ProjectEquipment)
            .where(ProjectEquipment.deleted_at.is_not(None))
            .options(selectinload(ProjectEquipment.project), selectinload(ProjectEquipment.equipment))
        ).all()
        for pe in pes:
            items.append({
                "entity_type": EntityType.PROJECT_EQUIPMENT.value,
                "id": pe.id,
                "project_id": pe.project_id,
                "project_code": pe.project.code if pe.project else "",
                "doc_type": "kks",
                "designation": pe.kks_code or f"Поз. #{pe.id}",
                "title_rus": pe.equipment.name_rus if pe.equipment else f"Позиция #{pe.id}",
                "subtitle": pe.equipment.kd_designation if pe.equipment else "",
                "versions_count": 0,
                "deleted_at": pe.deleted_at,
                "days_left": compute_days_left(pe.deleted_at, now),
                "delete_batch_id": pe.delete_batch_id,
            })

    items.sort(
        key=lambda x: x["deleted_at"] or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return {
        "items": items,
        "counts": get_trash_counts(db),
    }
