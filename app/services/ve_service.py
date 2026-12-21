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
    ProjectEquipment,
)

# Порядок строк в ВЭ по ГОСТ 2.601 / ГОСТ 2.610
VE_TYPE_ORDER: dict[str, int] = {
    "ve": 1,
    "manual": 2,
    "passport": 3,
    "vrk": 4,
    "vrs": 4,
    "rk": 5,
    "rs": 5,
    "tk": 6,
    "ts": 6,
    "toir": 7,
    "kttd": 8,
    "zik": 9,
    "zis": 9,
    "zk": 10,
    "zs": 10,
    "mk": 11,
    "ms": 11,
}

OPERATIONAL_DOC_TYPES: set[str] = {"passport", "manual"}


class VeRefreshIn(BaseModel):
    source_doc_ids: list[int] | None = Field(
        default=None,
        description="ID выбранных документов; если None — берутся все эксплуатационные документы (ПС, РЭ) по оборудованию ВЭ",
    )
    include_self_ve: bool = True
    include_tz_pm_sb_from_specs: bool = False
    include_folder_row: bool = False
    default_copy_number: str = "1"
    default_location_rus: str = "В комплекте поставки"
    default_location_eng: str = "In delivery set"
    create_new_version_if_approved: bool = True


def _current_version(doc: Document) -> DocumentVersion | None:
    if not doc.versions:
        return None
    if doc.current_version_id:
        found = next((v for v in doc.versions if v.id == doc.current_version_id), None)
        if found:
            return found
    return sorted(doc.versions, key=lambda v: v.version_num)[-1]


def _load_ve_and_project_docs(db: Session, document_id: int) -> tuple[Document, list[Document]]:
    ve_doc = db.scalar(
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
    if not ve_doc:
        raise ValueError(f"Документ id={document_id} не найден.")
    if ve_doc.doc_type != "ve":
        raise ValueError(f"Документ id={document_id} имеет тип '{ve_doc.doc_type}', ожидался 've'.")

    project_docs = list(
        db.scalars(
            select(Document)
            .where(Document.project_id == ve_doc.project_id, Document.deleted_at.is_(None))
            .options(
                selectinload(Document.project),
                selectinload(Document.versions),
                selectinload(Document.equipment_links),
            )
        ).all()
    )
    return ve_doc, project_docs


def _find_related_docs(ve_doc: Document, project_docs: list[Document]) -> list[Document]:
    """Находит все активные документы проекта, пересекающиеся с ВЭ по оборудованию (KKS)."""
    ve_pe_ids = {lnk.project_equipment_id for lnk in ve_doc.equipment_links}
    related: list[Document] = []
    for d in project_docs:
        if d.id == ve_doc.id or d.doc_type == "ve":
            continue
        d_pe_ids = {lnk.project_equipment_id for lnk in d.equipment_links}
        if not ve_pe_ids or (ve_pe_ids & d_pe_ids):
            related.append(d)

    related.sort(key=lambda d: (VE_TYPE_ORDER.get(d.doc_type, 99), d.designation or "", d.id))
    return related


def _format_ve_payload(
    general_rus: list[dict[str, str]],
    general_eng: list[dict[str, str]],
    component_rus: list[dict[str, str]] | None = None,
    component_eng: list[dict[str, str]] | None = None,
    folders_rus: list[dict[str, str]] | None = None,
    folders_eng: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Формирует структуру ve_data строго под TableFactory.build_ve_table.
    Если в адаптере ВЭ корневой ключ называется иначе (например, operational_docs_data),
    достаточно поменять имя корневого ключа здесь и в ContextAssembler.
    """
    return {
        "ve_data": {
            "general_docs": {
                "rus": general_rus,
                "eng": general_eng,
            },
            "component_docs": {
                "rus": component_rus or [],
                "eng": component_eng or [],
            },
            "folders_list": {
                "rus": folders_rus or [],
                "eng": folders_eng or [],
            },
        }
    }


def _build_rows_for_ve(
    ve_doc: Document,
    project_docs: list[Document],
    opts: VeRefreshIn,
) -> tuple[dict[str, Any], int]:
    related = _find_related_docs(ve_doc, project_docs)

    if opts.source_doc_ids is not None:
        selected_set = set(opts.source_doc_ids)
        chosen = [d for d in related if d.id in selected_set]
    else:
        chosen = [d for d in related if d.doc_type in OPERATIONAL_DOC_TYPES]

    ordered_docs: list[Document] = []
    if opts.include_self_ve:
        ordered_docs.append(ve_doc)
    ordered_docs.extend(chosen)
    ordered_docs.sort(key=lambda d: (VE_TYPE_ORDER.get(d.doc_type, 99), d.designation or "", d.id))

    copy_num = (opts.default_copy_number or "1").strip()
    loc_rus = (opts.default_location_rus or "В комплекте поставки").strip()
    loc_eng = (opts.default_location_eng or "In delivery set").strip()

    general_rus: list[dict[str, str]] = []
    general_eng: list[dict[str, str]] = []

    for d in ordered_docs:
        desig = d.designation or f"Документ #{d.id}"
        general_rus.append({
            "designation": desig,
            "name": d.title_rus or d.doc_type,
            "quantity": "1",
            "copy_number": copy_num,
            "location": loc_rus,
        })
        general_eng.append({
            "designation": desig,
            "name": d.title_eng or d.title_rus or d.doc_type,
            "quantity": "1",
            "copy_number": copy_num,
            "location": loc_eng,
        })

    if opts.include_tz_pm_sb_from_specs:
        seen_extra: set[str] = set()
        for lnk in ve_doc.equipment_links:
            eq = lnk.project_equipment.equipment
            specs = eq.default_specs or {}
            extra_items: list[tuple[str, str, str]] = []
            if eq.kd_designation:
                extra_items.append((f"{eq.kd_designation.strip()} СБ", "Сборочный чертёж", "Assembly drawing"))
            if specs.get("tz_doc"):
                extra_items.append((str(specs["tz_doc"]).strip(), "Техническое задание", "Technical Specification"))
            if specs.get("pm_doc"):
                extra_items.append((str(specs["pm_doc"]).strip(), "Программа и методика испытаний", "Test Program and Procedure"))

            for desig, n_rus, n_eng in extra_items:
                if desig and desig not in seen_extra:
                    seen_extra.add(desig)
                    general_rus.append({
                        "designation": desig,
                        "name": n_rus,
                        "quantity": "1",
                        "copy_number": copy_num,
                        "location": loc_rus,
                    })
                    general_eng.append({
                        "designation": desig,
                        "name": n_eng,
                        "quantity": "1",
                        "copy_number": copy_num,
                        "location": loc_eng,
                    })

    folders_rus: list[dict[str, str]] = []
    folders_eng: list[dict[str, str]] = []
    if opts.include_folder_row:
        folders_rus.append({
            "designation": "—",
            "name": "Папка с эксплуатационной документацией",
            "quantity": "1",
            "copy_number": copy_num,
            "location": loc_rus,
        })
        folders_eng.append({
            "designation": "—",
            "name": "Operational documentation folder",
            "quantity": "1",
            "copy_number": copy_num,
            "location": loc_eng,
        })

    payload = _format_ve_payload(
        general_rus,
        general_eng,
        folders_rus=folders_rus,
        folders_eng=folders_eng,
    )
    return payload, len(general_rus) + len(folders_rus)


def list_ve_candidates(db: Session, document_id: int) -> dict[str, Any]:
    """Возвращает связанные с оборудованием ВЭ документы для модального окна обновления."""
    ve_doc, project_docs = _load_ve_and_project_docs(db, document_id)
    related = _find_related_docs(ve_doc, project_docs)

    # Определяем, какие шифры уже присутствуют в текущей версии ВЭ
    ver = _current_version(ve_doc)
    existing_desigs: set[str] = set()
    if ver and isinstance(ver.user_content_json, dict):
        vd = ver.user_content_json.get("ve_data") or {}
        if isinstance(vd, dict):
            for sec_key in ("general_docs", "component_docs"):
                sec = vd.get(sec_key)
                raw_list = sec.get("rus") if isinstance(sec, dict) else []
                if isinstance(raw_list, list):
                    for row in raw_list:
                        if isinstance(row, dict) and row.get("designation"):
                            existing_desigs.add(str(row["designation"]).strip())

    candidates: list[dict[str, Any]] = []
    for d in related:
        dv = _current_version(d)
        desig = d.designation or f"Документ #{d.id}"
        is_operational = d.doc_type in OPERATIONAL_DOC_TYPES
        checked = (desig in existing_desigs) if existing_desigs else is_operational
        candidates.append({
            "document_id": d.id,
            "doc_type": d.doc_type,
            "designation": desig,
            "document_kks": d.document_kks or "",
            "title_rus": d.title_rus or "",
            "is_operational": is_operational,
            "page_count": dv.page_count if dv else None,
            "checked_by_default": checked,
        })

    return {
        "document_id": ve_doc.id,
        "designation": ve_doc.designation or f"Документ #{ve_doc.id}",
        "candidates": candidates,
    }


def refresh_ve_document(
    db: Session,
    document_id: int,
    payload: VeRefreshIn | None = None,
) -> dict[str, Any]:
    """Пересобирает JSON-структуру ВЭ по имеющимся/выбранным документам оборудования."""
    opts = payload or VeRefreshIn()
    ve_doc, project_docs = _load_ve_and_project_docs(db, document_id)

    new_content, rows_count = _build_rows_for_ve(ve_doc, project_docs, opts)

    ver = _current_version(ve_doc)
    branched = False
    if not ver or (ver.status == DocVersionStatus.APPROVED and opts.create_new_version_if_approved):
        next_num = max((v.version_num for v in ve_doc.versions), default=0) + 1
        rev_num = ver.revision_num if ver else 0
        ver = DocumentVersion(
            document_id=ve_doc.id,
            version_num=next_num,
            revision_num=rev_num,
            status=DocVersionStatus.DRAFT,
            user_content_json=new_content,
        )
        db.add(ver)
        db.flush()
        ve_doc.current_version_id = ver.id
        branched = True
    elif ver.status == DocVersionStatus.APPROVED:
        raise ValueError("Текущая версия ВЭ утверждена. Создайте новую версию или разрешите ветвление.")
    else:
        ver.user_content_json = new_content

    ve_doc.needs_rebuild = True
    db.commit()

    return {
        "document_id": ve_doc.id,
        "version_id": ver.id,
        "version_num": ver.version_num,
        "rows_count": rows_count,
        "branched": branched,
    }
