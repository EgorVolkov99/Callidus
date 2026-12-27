from __future__ import annotations

import copy
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.logger import logger
from app.db.models import (
    Document,
    DocumentVersion,
    DocVersionStatus,
)
from app.services.vrk_service import refresh_vrk_document
from app.services.ve_service import refresh_ve_document

VRK_TYPES = {"vrk", "vrs"}
VE_TYPES = {"ve"}
REGISTRY_TYPES = VRK_TYPES | VE_TYPES


def _current_active_version(doc: Document) -> DocumentVersion | None:
    active = [v for v in doc.versions if v.deleted_at is None]
    if not active:
        return None
    if doc.current_version_id:
        found = next((v for v in active if v.id == doc.current_version_id), None)
        if found:
            return found
    return sorted(active, key=lambda v: v.version_num)[-1]


def _ensure_draft_version_for_auto_sync(db: Session, doc: Document) -> bool:
    """
    Правило А10:
    - Если текущая версия ВРК/ВЭ в статусе DRAFT — обновляем на месте.
    - Если в любой другой стадии (in_review, approved, superseded, annulled) —
      выпускаем новую черновую версию v(N+1) и переключаем current_version_id на неё.
    Возвращает True, если была создана новая версия.
    """
    ver = _current_active_version(doc)
    if ver is None:
        next_num = max((v.version_num for v in doc.versions), default=0) + 1
        new_ver = DocumentVersion(
            document_id=doc.id,
            version_num=next_num,
            revision_num=0,
            status=DocVersionStatus.DRAFT,
            user_content_json={},
        )
        doc.versions.append(new_ver)
        db.add(new_ver)
        db.flush()
        doc.current_version_id = new_ver.id
        return True

    if ver.status != DocVersionStatus.DRAFT:
        next_num = max((v.version_num for v in doc.versions), default=0) + 1
        new_ver = DocumentVersion(
            document_id=doc.id,
            version_num=next_num,
            revision_num=ver.revision_num,
            status=DocVersionStatus.DRAFT,
            user_content_json=copy.deepcopy(ver.user_content_json or {}),
        )
        doc.versions.append(new_ver)
        db.add(new_ver)
        db.flush()
        doc.current_version_id = new_ver.id
        return True

    return False


def sync_registries_for_equipment(
    db: Session,
    project_id: int,
    pe_ids: list[int] | set[int],
    *,
    trigger_doc_id: int | None = None,
) -> dict[str, list[int]]:
    """
    Реактивно пересобирает все активные ВРК/ВРС и ВЭ проекта,
    чьё привязанное оборудование пересекается с pe_ids.
    """
    target_pe_set = {int(x) for x in pe_ids if x is not None}

    # Сбрасываем кэш коллекций в сессии (expire_on_commit=False),
    # чтобы selectinload гарантированно видел свежие versions и equipment_links.
    db.expire_all()

    stmt = (
        select(Document)
        .where(
            Document.project_id == project_id,
            Document.deleted_at.is_(None),
            Document.doc_type.in_(REGISTRY_TYPES),
        )
        .options(
            selectinload(Document.versions),
            selectinload(Document.equipment_links),
        )
    )
    registries = db.scalars(stmt).all()

    updated_vrk: list[int] = []
    updated_ve: list[int] = []
    branched_ids: list[int] = []

    for reg in registries:
        if trigger_doc_id is not None and reg.id == trigger_doc_id:
            continue

        reg_pe_ids = {lnk.project_equipment_id for lnk in reg.equipment_links}
        if reg_pe_ids and target_pe_set and not (reg_pe_ids & target_pe_set):
            continue
        if reg_pe_ids and not target_pe_set:
            continue

        reg_id = reg.id
        reg_type = reg.doc_type
        try:
            branched = _ensure_draft_version_for_auto_sync(db, reg)
            if branched:
                branched_ids.append(reg_id)
                db.commit()
                db.expire_all()

            if reg_type in VRK_TYPES:
                refresh_vrk_document(db, reg_id)
                updated_vrk.append(reg_id)
            elif reg_type in VE_TYPES:
                refresh_ve_document(db, reg_id)
                updated_ve.append(reg_id)
        except Exception as exc:
            logger.warning(
                f"[RegistrySync] Не удалось автообновить {reg_type} id={reg_id}: {exc}"
            )
            db.rollback()

    return {
        "updated_vrk_ids": updated_vrk,
        "updated_ve_ids": updated_ve,
        "branched_ids": branched_ids,
    }


def sync_registries_for_document(db: Session, doc_id: int) -> dict[str, list[int]]:
    """Хелпер: подгружает оборудование документа и синхронизирует зависимые ВРК/ВЭ."""
    db.expire_all()
    doc = db.scalar(
        select(Document)
        .where(Document.id == doc_id)
        .options(selectinload(Document.equipment_links))
    )
    if not doc or doc.doc_type in REGISTRY_TYPES:
        return {"updated_vrk_ids": [], "updated_ve_ids": [], "branched_ids": []}
    pe_ids = [lnk.project_equipment_id for lnk in doc.equipment_links]
    return sync_registries_for_equipment(db, doc.project_id, pe_ids, trigger_doc_id=doc.id)
