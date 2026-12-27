from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models import (
    Document,
    DocumentVersion,
    ProjectEquipment,
    ProjectSystem,
    Task,
    TaskDocument,
)
from app.services.trash.types import (
    ENTITY_MODEL_MAP,
    EntityType,
    TrashNotFoundError,
    TrashValidationError,
    active_doc_ids_for_pe,
    collect_descendant_system_ids,
    parse_entity_type,
)


def _mark_deleted(rows: list[Any], now: datetime, batch_id: str) -> int:
    count = 0
    for obj in rows:
        if obj.deleted_at is None:
            obj.deleted_at = now
            obj.delete_batch_id = batch_id
            count += 1
    return count


def estimate_delete_impact(
    db: Session,
    entity_type_raw: str,
    ids: list[int],
) -> dict[str, Any]:
    """Подсчитывает связанные активные сущности для диалога подтверждения удаления."""
    etype = parse_entity_type(entity_type_raw)
    clean_ids = list(dict.fromkeys(ids))
    if not clean_ids:
        return {
            "entity_type": etype.value,
            "target_ids": [],
            "target_count": 0,
            "impact": {},
            "total_related": 0,
            "can_cascade": False,
            "blocked_reason": None,
        }

    impact: dict[str, int] = {}
    blocked_reason: str | None = None

    if etype == EntityType.PROJECT:
        impact = {
            "systems": db.scalar(
                select(func.count(ProjectSystem.id)).where(
                    ProjectSystem.project_id.in_(clean_ids), ProjectSystem.deleted_at.is_(None)
                )
            ) or 0,
            "project_equipment": db.scalar(
                select(func.count(ProjectEquipment.id)).where(
                    ProjectEquipment.project_id.in_(clean_ids), ProjectEquipment.deleted_at.is_(None)
                )
            ) or 0,
            "tasks": db.scalar(
                select(func.count(Task.id)).where(
                    Task.project_id.in_(clean_ids), Task.deleted_at.is_(None)
                )
            ) or 0,
            "documents": db.scalar(
                select(func.count(Document.id)).where(
                    Document.project_id.in_(clean_ids), Document.deleted_at.is_(None)
                )
            ) or 0,
        }
    elif etype == EntityType.SYSTEM:
        sub_ids = collect_descendant_system_ids(db, clean_ids, active_only=True)
        all_sys_ids = list(dict.fromkeys([*clean_ids, *sub_ids]))
        pe_ids = list(
            db.scalars(
                select(ProjectEquipment.id).where(
                    ProjectEquipment.system_id.in_(all_sys_ids),
                    ProjectEquipment.deleted_at.is_(None),
                )
            ).all()
        )
        impact = {
            "subsystems": len(sub_ids),
            "project_equipment": len(pe_ids),
            "documents": len(active_doc_ids_for_pe(db, pe_ids)),
        }
    elif etype == EntityType.EQUIPMENT:
        pe_ids = list(
            db.scalars(
                select(ProjectEquipment.id).where(
                    ProjectEquipment.equipment_id.in_(clean_ids),
                    ProjectEquipment.deleted_at.is_(None),
                )
            ).all()
        )
        impact = {
            "project_equipment": len(pe_ids),
            "documents": len(active_doc_ids_for_pe(db, pe_ids)),
        }
    elif etype == EntityType.PROJECT_EQUIPMENT:
        impact = {"documents": len(active_doc_ids_for_pe(db, clean_ids))}
    elif etype == EntityType.TASK:
        doc_ids = list(
            db.scalars(
                select(Document.id)
                .join(TaskDocument, TaskDocument.document_id == Document.id)
                .where(TaskDocument.task_id.in_(clean_ids), Document.deleted_at.is_(None))
                .distinct()
            ).all()
        )
        impact = {"documents": len(doc_ids)}
    elif etype == EntityType.DOCUMENT:
        ver_cnt = db.scalar(
            select(func.count(DocumentVersion.id)).where(
                DocumentVersion.document_id.in_(clean_ids), DocumentVersion.deleted_at.is_(None)
            )
        ) or 0
        impact = {"versions": ver_cnt}
    elif etype == EntityType.VERSION:
        vers = db.scalars(
            select(DocumentVersion).where(
                DocumentVersion.id.in_(clean_ids), DocumentVersion.deleted_at.is_(None)
            )
        ).all()
        by_doc: dict[int, set[int]] = {}
        for v in vers:
            by_doc.setdefault(v.document_id, set()).add(v.id)
        for doc_id, del_set in by_doc.items():
            active_cnt = db.scalar(
                select(func.count(DocumentVersion.id)).where(
                    DocumentVersion.document_id == doc_id, DocumentVersion.deleted_at.is_(None)
                )
            ) or 0
            if active_cnt <= len(del_set):
                blocked_reason = (
                    "Нельзя удалить единственную активную версию документа. "
                    "Переместите в корзину сам документ."
                )
                break

    total_related = sum(impact.values())
    can_cascade = etype in (
        EntityType.PROJECT,
        EntityType.SYSTEM,
        EntityType.EQUIPMENT,
        EntityType.PROJECT_EQUIPMENT,
        EntityType.TASK,
    ) and total_related > 0

    return {
        "entity_type": etype.value,
        "target_ids": clean_ids,
        "target_count": len(clean_ids),
        "impact": impact,
        "total_related": total_related,
        "can_cascade": can_cascade,
        "blocked_reason": blocked_reason,
    }


def _cascade_soft_delete(
    db: Session, etype: EntityType, target_ids: list[int], now: datetime, batch_id: str
) -> dict[str, int]:
    if etype == EntityType.PROJECT:
        return {
            "systems": _mark_deleted(
                list(db.scalars(select(ProjectSystem).where(ProjectSystem.project_id.in_(target_ids), ProjectSystem.deleted_at.is_(None))).all()),
                now, batch_id,
            ),
            "project_equipment": _mark_deleted(
                list(db.scalars(select(ProjectEquipment).where(ProjectEquipment.project_id.in_(target_ids), ProjectEquipment.deleted_at.is_(None))).all()),
                now, batch_id,
            ),
            "tasks": _mark_deleted(
                list(db.scalars(select(Task).where(Task.project_id.in_(target_ids), Task.deleted_at.is_(None))).all()),
                now, batch_id,
            ),
            "documents": _mark_deleted(
                list(db.scalars(select(Document).where(Document.project_id.in_(target_ids), Document.deleted_at.is_(None))).all()),
                now, batch_id,
            ),
        }

    if etype == EntityType.SYSTEM:
        sub_ids = collect_descendant_system_ids(db, target_ids, active_only=True)
        sub_rows = list(db.scalars(select(ProjectSystem).where(ProjectSystem.id.in_(sub_ids))).all()) if sub_ids else []
        all_sys_ids = list(dict.fromkeys([*target_ids, *sub_ids]))
        pe_rows = list(db.scalars(select(ProjectEquipment).where(ProjectEquipment.system_id.in_(all_sys_ids), ProjectEquipment.deleted_at.is_(None))).all())
        doc_ids = active_doc_ids_for_pe(db, [pe.id for pe in pe_rows])
        doc_rows = list(db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()) if doc_ids else []
        return {
            "subsystems": _mark_deleted(sub_rows, now, batch_id),
            "project_equipment": _mark_deleted(pe_rows, now, batch_id),
            "documents": _mark_deleted(doc_rows, now, batch_id),
        }

    if etype == EntityType.EQUIPMENT:
        pe_rows = list(db.scalars(select(ProjectEquipment).where(ProjectEquipment.equipment_id.in_(target_ids), ProjectEquipment.deleted_at.is_(None))).all())
        doc_ids = active_doc_ids_for_pe(db, [pe.id for pe in pe_rows])
        doc_rows = list(db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()) if doc_ids else []
        return {
            "project_equipment": _mark_deleted(pe_rows, now, batch_id),
            "documents": _mark_deleted(doc_rows, now, batch_id),
        }

    if etype == EntityType.PROJECT_EQUIPMENT:
        doc_ids = active_doc_ids_for_pe(db, target_ids)
        doc_rows = list(db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()) if doc_ids else []
        return {"documents": _mark_deleted(doc_rows, now, batch_id)}

    if etype == EntityType.TASK:
        doc_ids = list(
            db.scalars(
                select(Document.id)
                .join(TaskDocument, TaskDocument.document_id == Document.id)
                .where(TaskDocument.task_id.in_(target_ids), Document.deleted_at.is_(None))
                .distinct()
            ).all()
        )
        doc_rows = list(db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()) if doc_ids else []
        return {"documents": _mark_deleted(doc_rows, now, batch_id)}

    return {}


def soft_delete_entities(
    db: Session,
    entity_type_raw: str,
    ids: list[int],
    *,
    cascade: bool = False,
) -> dict[str, Any]:
    """Мягко удаляет одну или несколько сущностей в корзину с опциональным каскадом."""
    etype = parse_entity_type(entity_type_raw)
    clean_ids = list(dict.fromkeys(ids))
    if not clean_ids:
        raise TrashValidationError("Не переданы ID сущностей для удаления.")

    model = ENTITY_MODEL_MAP[etype]
    targets = list(
        db.scalars(select(model).where(model.id.in_(clean_ids), model.deleted_at.is_(None))).all()
    )
    if not targets:
        raise TrashNotFoundError("Указанные объекты не найдены или уже находятся в корзине.")

    now = utcnow()
    batch_id = str(uuid.uuid4())
    cascaded_counts: dict[str, int] = {}

    if etype == EntityType.VERSION:
        by_doc: dict[int, list[DocumentVersion]] = {}
        for v in targets:
            by_doc.setdefault(v.document_id, []).append(v)

        for doc_id, del_vers in by_doc.items():
            del_ids = {v.id for v in del_vers}
            all_active = list(
                db.scalars(
                    select(DocumentVersion)
                    .where(DocumentVersion.document_id == doc_id, DocumentVersion.deleted_at.is_(None))
                    .order_by(DocumentVersion.version_num.asc())
                ).all()
            )
            remaining = [v for v in all_active if v.id not in del_ids]
            if not remaining:
                raise TrashValidationError(
                    "Нельзя удалить единственную активную версию документа. "
                    "Переместите в корзину сам документ."
                )

            _mark_deleted(del_vers, now, batch_id)
            doc = db.get(Document, doc_id)
            if doc and doc.current_version_id in del_ids:
                doc.current_version_id = remaining[-1].id
                doc.needs_rebuild = True
    else:
        _mark_deleted(targets, now, batch_id)
        if cascade:
            cascaded_counts = _cascade_soft_delete(db, etype, [t.id for t in targets], now, batch_id)

    db.commit()
    return {
        "moved_to_trash": True,
        "entity_type": etype.value,
        "deleted_ids": [t.id for t in targets],
        "delete_batch_id": batch_id,
        "cascade": cascade,
        "cascaded": cascaded_counts,
    }


def restore_entity(
    db: Session,
    entity_type_raw: str,
    entity_id: int,
    *,
    restore_batch: bool = False,
) -> dict[str, Any]:
    """Восстанавливает сущность из корзины (либо весь пакет по delete_batch_id)."""
    etype = parse_entity_type(entity_type_raw)
    model = ENTITY_MODEL_MAP[etype]
    obj = db.get(model, entity_id)
    if not obj or obj.deleted_at is None:
        raise TrashNotFoundError("Объект не найден в корзине.")

    batch_id = obj.delete_batch_id
    restored_counts: dict[str, int] = {}

    if restore_batch and batch_id:
        for et, mdl in ENTITY_MODEL_MAP.items():
            rows = db.scalars(
                select(mdl).where(mdl.delete_batch_id == batch_id, mdl.deleted_at.is_not(None))
            ).all()
            for r in rows:
                r.deleted_at = None
                r.delete_batch_id = None
            if rows:
                restored_counts[et.value] = len(rows)
    else:
        obj.deleted_at = None
        obj.delete_batch_id = None
        restored_counts[etype.value] = 1

    if etype == EntityType.VERSION:
        doc = db.get(Document, obj.document_id)
        if doc and doc.current_version_id is None:
            doc.current_version_id = obj.id

    db.commit()
    return {
        "restored": True,
        "entity_type": etype.value,
        "id": entity_id,
        "restore_batch": restore_batch,
        "restored_counts": restored_counts,
    }
