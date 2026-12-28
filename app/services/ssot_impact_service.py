from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentEquipment,
    DriftStatus,
)
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.task import TaskDocument
from app.domain.context_policy import resolve_effective_settings
from app.schemas.ssot_contract import (
    EquipmentDocumentImpactOut,
    EquipmentImpactOut,
    RebuildDriftedIn,
)
from app.services.ssot_invalidation_core import is_version_immutable, pick_current_version


def get_equipment_impact_matrix(db: Session, equipment_id: int) -> EquipmentImpactOut:
    """Возвращает матрицу связанных документов и статусов дрифта для карточки #equipment/{id}."""
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise ValueError(f"Изделие id={equipment_id} не найдено.")

    rows = db.execute(
        select(Document, DocumentEquipment.role)
        .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
        .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
        .where(
            ProjectEquipment.equipment_id == equipment_id,
            ProjectEquipment.deleted_at.is_(None),
            Document.deleted_at.is_(None),
        )
        .options(selectinload(Document.versions))
        .order_by(Document.project_id, Document.doc_type, Document.id)
    ).all()

    seen: set[int] = set()
    items: list[EquipmentDocumentImpactOut] = []
    drifted = soft_drifted = imm_drifted = 0

    for doc, link_role in rows:
        if doc.id in seen:
            continue
        seen.add(doc.id)
        cur_ver = pick_current_version(doc)
        imm = is_version_immutable(cur_ver) if cur_ver else False
        d_status = (cur_ver.drift_status if cur_ver else DriftStatus.SYNCED) or DriftStatus.SYNCED
        if d_status == DriftStatus.DRIFTED:
            drifted += 1
            if imm:
                imm_drifted += 1
        elif d_status == DriftStatus.SOFT_DRIFT:
            soft_drifted += 1

        items.append(
            EquipmentDocumentImpactOut(
                document_id=doc.id,
                project_id=doc.project_id,
                doc_type=doc.doc_type,
                designation=doc.designation or "",
                title_rus=doc.title_rus or "",
                link_role=link_role or "primary",
                version_id=cur_ver.id if cur_ver else None,
                version_num=cur_ver.version_num if cur_ver else None,
                status=str(cur_ver.status) if cur_ver else DocVersionStatus.DRAFT,
                is_immutable=imm,
                drift_status=str(d_status),
                needs_rebuild=bool(doc.needs_rebuild),
                rendered_context_hash=(cur_ver.rendered_context_hash or "") if cur_ver else "",
                drift_reasons=list(cur_ver.drift_reasons_json or []) if cur_ver else [],
            )
        )

    return EquipmentImpactOut(
        equipment_id=eq.id,
        name_rus=eq.name_rus,
        kd_designation=eq.kd_designation or "",
        total_documents=len(items),
        drifted_count=drifted,
        soft_drifted_count=soft_drifted,
        immutable_drifted_count=imm_drifted,
        items=items,
    )


def collect_rebuild_targets(
    db: Session,
    payload: RebuildDriftedIn,
) -> tuple[list[tuple[int, int]], list[int], list[int], list[int]]:
    """
    Отбирает (document_id, version_id) для пакетной пересборки:
    - учитывает фильтры project_id / equipment_id / document_ids;
    - при exclude_immutable=True защищает утверждённые версии (ГОСТ 2.051);
    - при only_drifted=True берёт только устаревшие версии;
    - отфильтровывает документы с незаданным шаблоном/языком.
    """
    stmt = (
        select(Document)
        .where(Document.deleted_at.is_(None))
        .options(
            selectinload(Document.project),
            selectinload(Document.versions),
            selectinload(Document.task_links).selectinload(TaskDocument.task),
        )
        .order_by(Document.id.asc())
    )
    if payload.project_id is not None:
        stmt = stmt.where(Document.project_id == payload.project_id)
    if payload.document_ids:
        stmt = stmt.where(Document.id.in_(payload.document_ids))
    if payload.equipment_id is not None:
        eq_doc_ids = list(
            db.scalars(
                select(Document.id)
                .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
                .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
                .where(
                    ProjectEquipment.equipment_id == payload.equipment_id,
                    ProjectEquipment.deleted_at.is_(None),
                    Document.deleted_at.is_(None),
                )
                .distinct()
            ).all()
        )
        if not eq_doc_ids:
            return [], [], [], []
        stmt = stmt.where(Document.id.in_(eq_doc_ids))

    docs = list(db.scalars(stmt).all())
    targets: list[tuple[int, int]] = []
    skipped_immutable: list[int] = []
    skipped_synced: list[int] = []
    skipped_incomplete: list[int] = []

    allowed_drift = {DriftStatus.DRIFTED}
    if payload.include_soft_drift:
        allowed_drift.add(DriftStatus.SOFT_DRIFT)

    for doc in docs:
        ver = pick_current_version(doc)
        if not ver:
            continue
        if payload.exclude_immutable and is_version_immutable(ver):
            skipped_immutable.append(doc.id)
            continue
        if payload.only_drifted:
            is_drifted = (ver.drift_status in allowed_drift) or bool(doc.needs_rebuild)
            if not is_drifted:
                skipped_synced.append(doc.id)
                continue
        eff = resolve_effective_settings(
            doc,
            master_title_override=payload.master_title,
            language_override=payload.language,
            issuing_org_override_id=payload.issuing_org_id,
        )
        if not eff.is_complete:
            skipped_incomplete.append(doc.id)
            continue
        targets.append((doc.id, ver.id))

    return targets, skipped_immutable, skipped_synced, skipped_incomplete
