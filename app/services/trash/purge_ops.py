from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy import func, inspect as sa_inspect, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logger import logger
from app.db.models import (
    Document,
    DocumentVersion,
    ProjectEquipment,
    ProjectSystem,
    Task,
)
from app.services.media_service import delete_stored_media
from app.services.trash.types import (
    ENTITY_MODEL_MAP,
    PURGE_ORDER,
    TRASH_RETENTION_DAYS,
    EntityType,
    TrashConflictError,
    TrashNotFoundError,
    active_doc_ids_for_pe,
    collect_descendant_system_ids,
    parse_entity_type,
)


def _order_for_purge(etype: EntityType, rows: list[Any]) -> list[Any]:
    """Сортирует иерархические системы снизу вверх (подсистемы перед родителями)."""
    if etype != EntityType.SYSTEM or len(rows) <= 1:
        return rows
    parent_map = {s.id: s.parent_id for s in rows}

    def _depth(sys_id: int) -> int:
        depth = 0
        curr = parent_map.get(sys_id)
        seen: set[int] = {sys_id}
        while curr is not None and curr in parent_map and curr not in seen:
            seen.add(curr)
            depth += 1
            curr = parent_map.get(curr)
        return depth

    return sorted(rows, key=lambda s: _depth(s.id), reverse=True)


def _check_active_references(db: Session, etype: EntityType, obj: Any) -> None:
    """Блокирует физическое удаление, если на объект ссылаются активные сущности."""
    if etype == EntityType.PROJECT:
        active_docs = db.scalar(select(func.count(Document.id)).where(Document.project_id == obj.id, Document.deleted_at.is_(None))) or 0
        active_tasks = db.scalar(select(func.count(Task.id)).where(Task.project_id == obj.id, Task.deleted_at.is_(None))) or 0
        active_sys = db.scalar(select(func.count(ProjectSystem.id)).where(ProjectSystem.project_id == obj.id, ProjectSystem.deleted_at.is_(None))) or 0
        active_pe = db.scalar(select(func.count(ProjectEquipment.id)).where(ProjectEquipment.project_id == obj.id, ProjectEquipment.deleted_at.is_(None))) or 0
        if active_docs or active_tasks or active_sys or active_pe:
            raise TrashConflictError(
                f"Нельзя навсегда удалить проект '{obj.code}': остались активные документы ({active_docs}), "
                f"задачи ({active_tasks}), системы ({active_sys}) или оборудование ({active_pe})."
            )

    elif etype == EntityType.SYSTEM:
        sub_ids = collect_descendant_system_ids(db, [obj.id], active_only=True)
        all_sys_ids = [obj.id, *sub_ids]
        active_pe = db.scalar(
            select(func.count(ProjectEquipment.id)).where(
                ProjectEquipment.system_id.in_(all_sys_ids), ProjectEquipment.deleted_at.is_(None)
            )
        ) or 0
        if sub_ids or active_pe:
            raise TrashConflictError(
                f"Нельзя навсегда удалить систему '{obj.code}': привязаны активные "
                f"подсистемы ({len(sub_ids)}) или оборудование ({active_pe})."
            )

    elif etype == EntityType.EQUIPMENT:
        active_pe = db.scalar(
            select(func.count(ProjectEquipment.id)).where(
                ProjectEquipment.equipment_id == obj.id, ProjectEquipment.deleted_at.is_(None)
            )
        ) or 0
        if active_pe:
            raise TrashConflictError(
                f"Нельзя навсегда удалить изделие '{obj.name_rus}': используется в активных позициях проектов ({active_pe})."
            )
        trashed_pe_ids = list(
            db.scalars(select(ProjectEquipment.id).where(ProjectEquipment.equipment_id == obj.id)).all()
        )
        active_docs = active_doc_ids_for_pe(db, trashed_pe_ids)
        if active_docs:
            raise TrashConflictError(
                f"Нельзя навсегда удалить изделие '{obj.name_rus}': на него ссылаются активные документы ({len(active_docs)})."
            )

    elif etype == EntityType.PROJECT_EQUIPMENT:
        active_docs = active_doc_ids_for_pe(db, [obj.id])
        if active_docs:
            raise TrashConflictError(
                f"Нельзя навсегда удалить позицию '{obj.kks_code or obj.id}': на неё ссылаются активные документы ({len(active_docs)})."
            )


def _hard_delete_no_commit(db: Session, etype: EntityType, obj: Any) -> None:
    _check_active_references(db, etype, obj)

    if etype == EntityType.DOCUMENT:
        vault_doc_dir = settings.VAULT_DIR / f"p_{obj.project_id}" / f"d_{obj.id}"
        obj.current_version_id = None
        db.flush()
        db.delete(obj)
        if vault_doc_dir.exists():
            shutil.rmtree(vault_doc_dir, ignore_errors=True)

    elif etype == EntityType.VERSION:
        doc = db.get(Document, obj.document_id)
        if doc and doc.current_version_id == obj.id:
            fallback = db.scalar(
                select(DocumentVersion.id)
                .where(
                    DocumentVersion.document_id == doc.id,
                    DocumentVersion.id != obj.id,
                    DocumentVersion.deleted_at.is_(None),
                )
                .order_by(DocumentVersion.version_num.desc())
                .limit(1)
            )
            doc.current_version_id = fallback
            db.flush()
        delete_stored_media(obj.docx_path)
        delete_stored_media(obj.pdf_path)
        if doc:
            ver_dir = settings.VAULT_DIR / f"p_{doc.project_id}" / f"d_{doc.id}" / f"v_{obj.version_num}"
            if ver_dir.exists():
                shutil.rmtree(ver_dir, ignore_errors=True)
        db.delete(obj)

    elif etype == EntityType.SYSTEM:
        db.expire(obj, ["subsystems"])
        db.delete(obj)

    elif etype == EntityType.EQUIPMENT:
        trashed_pes = db.scalars(
            select(ProjectEquipment).where(ProjectEquipment.equipment_id == obj.id)
        ).all()
        for pe in trashed_pes:
            db.delete(pe)
        db.flush()
        delete_stored_media(obj.image_path)
        db.expire(obj, ["project_usages"])
        db.delete(obj)

    elif etype == EntityType.PROJECT:
        for d in db.scalars(select(Document).where(Document.project_id == obj.id)).all():
            d.current_version_id = None
        db.flush()
        proj_dir = settings.VAULT_DIR / f"p_{obj.id}"
        db.expire(obj, ["systems", "equipment_items", "tasks", "documents"])
        db.delete(obj)
        if proj_dir.exists():
            shutil.rmtree(proj_dir, ignore_errors=True)

    else:
        db.delete(obj)


def hard_delete_entity(db: Session, entity_type_raw: str, entity_id: int) -> dict[str, Any]:
    """Окончательно удаляет объект из корзины вместе с его файлами на диске."""
    etype = parse_entity_type(entity_type_raw)
    model = ENTITY_MODEL_MAP[etype]
    obj = db.get(model, entity_id)
    if not obj or obj.deleted_at is None:
        raise TrashNotFoundError("Объект не найден в корзине.")

    _hard_delete_no_commit(db, etype, obj)
    db.commit()
    return {"permanently_deleted": True, "entity_type": etype.value, "id": entity_id}


def empty_trash(db: Session, *, entity_type_raw: str | None = None) -> dict[str, Any]:
    """Очищает корзину снизу вверх, пропуская объекты с активными ссылками."""
    target_types = (parse_entity_type(entity_type_raw),) if entity_type_raw else PURGE_ORDER
    deleted_count = 0
    skipped_active_refs = 0

    for etype in target_types:
        model = ENTITY_MODEL_MAP[etype]
        rows = _order_for_purge(
            etype,
            list(db.scalars(select(model).where(model.deleted_at.is_not(None))).all()),
        )
        for obj in rows:
            if sa_inspect(obj).was_deleted:
                continue
            try:
                _hard_delete_no_commit(db, etype, obj)
                db.flush()
                deleted_count += 1
            except TrashConflictError:
                skipped_active_refs += 1

    if deleted_count:
        db.commit()
    return {"deleted_count": deleted_count, "skipped_active_refs": skipped_active_refs}


def purge_expired_trash(db: Session) -> int:
    """Автоочистка при старте сервера: удаляет объекты, лежащие в корзине более 30 дней."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=TRASH_RETENTION_DAYS)
    deleted_count = 0

    for etype in PURGE_ORDER:
        model = ENTITY_MODEL_MAP[etype]
        expired = _order_for_purge(
            etype,
            list(
                db.scalars(
                    select(model).where(model.deleted_at.is_not(None), model.deleted_at < cutoff)
                ).all()
            ),
        )
        for obj in expired:
            if sa_inspect(obj).was_deleted:
                continue
            try:
                _hard_delete_no_commit(db, etype, obj)
                db.flush()
                deleted_count += 1
            except TrashConflictError:
                continue

    if deleted_count:
        db.commit()
        logger.info(f"[Trash] Автоочистка корзины: окончательно удалено объектов: {deleted_count}")
    return deleted_count
