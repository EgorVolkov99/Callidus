from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
    Organization,
    ProjectEquipment,
)

# Порядок строк в ВРК по ГОСТ 2.602
VRK_TYPE_ORDER: dict[str, int] = {
    "vrk": 1,
    "vrs": 1,
    "rk": 2,
    "tk": 3,
    "ts": 4,
    "toir": 5,
    "kttd": 6,
    "zik": 7,
    "zis": 7,
    "zk": 8,
    "zs": 8,
    "mk": 9,
    "ms": 9,
    "manual": 10,
    "passport": 11,
    "ve": 12,
}

REPAIR_DOC_TYPES: set[str] = {
    "rk", "tk", "ts", "toir", "kttd", "zik", "zis", "zk", "zs", "mk", "ms",
}


class VrkRefreshIn(BaseModel):
    source_doc_ids: list[int] | None = Field(
        default=None,
        description="ID выбранных документов; если None — берутся все ремонтные документы по оборудованию ВРК",
    )
    include_self_vrk: bool = True
    include_tz_pm_from_specs: bool = False
    create_new_version_if_approved: bool = True


def _current_version(doc: Document) -> DocumentVersion | None:
    if not doc.versions:
        return None
    if doc.current_version_id:
        found = next((v for v in doc.versions if v.id == doc.current_version_id), None)
        if found:
            return found
    return sorted(doc.versions, key=lambda v: v.version_num)[-1]


def _resolve_holder(db: Session, doc: Document) -> tuple[str, str]:
    org_id = doc.issuing_org_override_id or doc.project.issuing_org_id
    org = db.get(Organization, org_id) if org_id else None
    if org:
        rus = org.short_name_rus or org.full_name_rus
        eng = org.short_name_eng or org.full_name_eng or rus
        return rus, eng
    return (doc.project.plant_name_rus or ""), (doc.project.plant_name_eng or "")


def _load_vrk_and_project_docs(db: Session, document_id: int) -> tuple[Document, list[Document]]:
    vrk = db.scalar(
        select(Document)
        .where(Document.id == document_id, Document.deleted_at.is_(None))
        .options(
            selectinload(Document.project),
            selectinload(Document.versions),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
        )
    )
    if not vrk:
        raise ValueError(f"Документ id={document_id} не найден.")
    if vrk.doc_type not in ("vrk", "vrs"):
        raise ValueError(f"Документ id={document_id} имеет тип '{vrk.doc_type}', ожидался 'vrk'/'vrs'.")

    project_docs = list(
        db.scalars(
            select(Document)
            .where(Document.project_id == vrk.project_id, Document.deleted_at.is_(None))
            .options(
                selectinload(Document.project),
                selectinload(Document.versions),
                selectinload(Document.equipment_links),
            )
        ).all()
    )
    return vrk, project_docs


def _find_related_docs(vrk: Document, project_docs: list[Document]) -> list[Document]:
    """Находит активные документы проекта, пересекающиеся с ВРК по оборудованию (KKS)."""
    vrk_pe_ids = {lnk.project_equipment_id for lnk in vrk.equipment_links}
    related: list[Document] = []
    for d in project_docs:
        if d.id == vrk.id or d.doc_type in ("vrk", "vrs"):
            continue
        d_pe_ids = {lnk.project_equipment_id for lnk in d.equipment_links}
        if not vrk_pe_ids or (vrk_pe_ids & d_pe_ids):
            related.append(d)

    related.sort(key=lambda d: (VRK_TYPE_ORDER.get(d.doc_type, 99), d.designation or "", d.id))
    return related


def _format_vrk_payload(
    product_rus: list[dict[str, str]],
    product_eng: list[dict[str, str]],
    component_rus: list[dict[str, str]] | None = None,
    component_eng: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Формирует структуру repair_docs_data строго под TableFactory.build_repair_docs_table."""
    return {
        "repair_docs_data": {
            "product_docs": {
                "rus": product_rus,
                "eng": product_eng,
            },
            "component_docs": {
                "rus": component_rus or [],
                "eng": component_eng or [],
            },
        }
    }


def _build_rows_for_vrk(
    db: Session,
    vrk: Document,
    project_docs: list[Document],
    *,
    source_doc_ids: list[int] | None = None,
    include_self_vrk: bool = True,
    include_tz_pm_from_specs: bool = False,
) -> tuple[dict[str, Any], int]:
    related = _find_related_docs(vrk, project_docs)

    if source_doc_ids is not None:
        selected_set = set(source_doc_ids)
        chosen = [d for d in related if d.id in selected_set]
    else:
        chosen = [d for d in related if d.doc_type in REPAIR_DOC_TYPES]

    ordered_docs: list[Document] = []
    if include_self_vrk:
        ordered_docs.append(vrk)
    ordered_docs.extend(chosen)
    ordered_docs.sort(key=lambda d: (VRK_TYPE_ORDER.get(d.doc_type, 99), d.designation or "", d.id))

    rus_rows: list[dict[str, str]] = []
    eng_rows: list[dict[str, str]] = []

    for d in ordered_docs:
        desig = d.designation or f"Документ #{d.id}"
        # В колонку «Примечание» (3 см) не кладём длинные списки KKS через запятую
        doc_kks = (d.document_kks or "").strip()
        note = doc_kks if (doc_kks and "," not in doc_kks) else ""

        rus_rows.append({
            "designation": desig,
            "name": d.title_rus or d.doc_type,
            "note": note,
        })
        eng_rows.append({
            "designation": desig,
            "name": d.title_eng or d.title_rus or d.doc_type,
            "note": note,
        })

    if include_tz_pm_from_specs:
        seen_extra: set[str] = set()
        for lnk in vrk.equipment_links:
            specs = lnk.project_equipment.equipment.default_specs or {}
            for key, n_rus, n_eng in (
                ("tz_doc", "Техническое задание", "Technical Specification"),
                ("pm_doc", "Программа и методика испытаний", "Test Program and Procedure"),
            ):
                val = str(specs.get(key) or "").strip()
                if val and val not in seen_extra:
                    seen_extra.add(val)
                    rus_rows.append({"designation": val, "name": n_rus, "note": ""})
                    eng_rows.append({"designation": val, "name": n_eng, "note": ""})

    return _format_vrk_payload(rus_rows, eng_rows), len(rus_rows)


def list_vrk_candidates(db: Session, document_id: int) -> dict[str, Any]:
    """Возвращает список связанных с оборудованием ВРК документов для окна обновления структуры."""
    vrk, project_docs = _load_vrk_and_project_docs(db, document_id)
    related = _find_related_docs(vrk, project_docs)

    # Определяем, какие шифры уже присутствуют в текущей версии ВРК
    ver = _current_version(vrk)
    existing_desigs: set[str] = set()
    if ver and isinstance(ver.user_content_json, dict):
        rd = ver.user_content_json.get("repair_docs_data") or {}
        if isinstance(rd, dict):
            for sec_key in ("product_docs", "component_docs"):
                sec = rd.get(sec_key)
                raw_list = sec.get("rus") if isinstance(sec, dict) else []
                if isinstance(raw_list, list):
                    for row in raw_list:
                        if isinstance(row, dict) and row.get("designation"):
                            existing_desigs.add(str(row["designation"]).strip())

    candidates: list[dict[str, Any]] = []
    for d in related:
        dv = _current_version(d)
        desig = d.designation or f"Документ #{d.id}"
        is_repair = d.doc_type in REPAIR_DOC_TYPES
        checked = (desig in existing_desigs) if existing_desigs else is_repair
        candidates.append({
            "document_id": d.id,
            "doc_type": d.doc_type,
            "designation": desig,
            "document_kks": d.document_kks or "",
            "title_rus": d.title_rus or "",
            "is_repair": is_repair,
            "page_count": dv.page_count if dv else None,
            "checked_by_default": checked,
        })

    return {
        "document_id": vrk.id,
        "designation": vrk.designation or f"Документ #{vrk.id}",
        "candidates": candidates,
    }


def refresh_vrk_document(
    db: Session,
    document_id: int,
    payload: VrkRefreshIn | None = None,
) -> dict[str, Any]:
    """Пересобирает JSON-структуру ВРК по имеющимся/выбранным ремонтным документам."""
    opts = payload or VrkRefreshIn()
    vrk, project_docs = _load_vrk_and_project_docs(db, document_id)

    new_content, rows_count = _build_rows_for_vrk(
        db,
        vrk,
        project_docs,
        source_doc_ids=opts.source_doc_ids,
        include_self_vrk=opts.include_self_vrk,
        include_tz_pm_from_specs=opts.include_tz_pm_from_specs,
    )

    ver = _current_version(vrk)
    branched = False
    if not ver or (ver.status == DocVersionStatus.APPROVED and opts.create_new_version_if_approved):
        next_num = max((v.version_num for v in vrk.versions), default=0) + 1
        rev_num = ver.revision_num if ver else 0
        ver = DocumentVersion(
            document_id=vrk.id,
            version_num=next_num,
            revision_num=rev_num,
            status=DocVersionStatus.DRAFT,
            user_content_json=new_content,
        )
        db.add(ver)
        db.flush()
        vrk.current_version_id = ver.id
        branched = True
    elif ver.status == DocVersionStatus.APPROVED:
        raise ValueError("Текущая версия ВРК утверждена. Создайте новую версию или разрешите ветвление.")
    else:
        ver.user_content_json = new_content

    vrk.needs_rebuild = True
    db.commit()

    return {
        "document_id": vrk.id,
        "version_id": ver.id,
        "version_num": ver.version_num,
        "rows_count": rows_count,
        "branched": branched,
    }