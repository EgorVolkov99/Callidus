from __future__ import annotations

import copy
import json
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.doc_registry import doc_registry
from app.db.models import (
    Organization,
    Project,
    ProjectSystem,
    Equipment,
    ProjectEquipment,
    Task,
    TaskEquipment,
    TaskDocument,
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
)
from app.services.project_package_service import match_system_by_kks
from app.services.linter_service import REQUIRED_SECTIONS_BY_TYPE
from app.core.doc_prompts_registry import DOC_NOTEBOOK_REFS, DOC_JSON_SKELETONS


# --- Pydantic-схемы пакета оборудования и задачи ---

class OrgPatchIn(BaseModel):
    full_name_rus: str
    full_name_eng: str = ""
    short_name_rus: str = ""
    short_name_eng: str = ""
    org_code: str = ""
    notes: str = ""
    is_issuer: bool = False
    is_manufacturer: bool = False
    is_supplier: bool = False
    is_default_issuer: bool = False


class SystemPatchNodeIn(BaseModel):
    parent_code: str = ""  # Код родительской системы в проекте (напр. "X" или "GK")
    code: str
    name_rus: str
    name_eng: str = ""
    building_rus: str = ""
    building_eng: str = ""


class EquipmentInstanceIn(BaseModel):
    kks_code: str = ""
    system_code: str = ""
    list_position: str = ""
    safety_class: str = ""
    seismic_category: str = ""
    pnae_group: str = ""
    climate_execution: str = ""
    extra_params: dict[str, Any] = Field(default_factory=dict)


class EquipmentItemIn(BaseModel):
    group_code: str = ""
    kd_designation: str = ""
    name_rus: str
    name_eng: str = ""
    brand: str = ""
    model: str = ""
    okpd_code: str = ""
    manufacturer_short: str = ""
    supplier_short: str = ""
    notes: str = ""
    default_specs: dict[str, Any] = Field(default_factory=dict)
    instances: list[EquipmentInstanceIn] = Field(default_factory=list)


class TaskDocPlanIn(BaseModel):
    doc_type: str
    designation: str = ""
    document_kks: str = ""
    title_rus: str = ""
    title_eng: str = ""
    is_group: bool = True
    scope: str = "by_kd_designation"  # by_kd_group | by_kd_designation | by_kks
    group_code: str = ""
    kd_designations: list[str] = Field(default_factory=list)
    kks_codes: list[str] = Field(default_factory=list)


class TaskPlanIn(BaseModel):
    title: str
    description: str = ""
    task_type: str = "initial_release"
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_code: str = ""
    documents: list[TaskDocPlanIn] = Field(default_factory=list)


class EquipmentPackageIn(BaseModel):
    schema_version: str = "1.0"
    organizations: list[OrgPatchIn] = Field(default_factory=list)
    systems_patch: list[SystemPatchNodeIn] = Field(default_factory=list)
    equipment: list[EquipmentItemIn] = Field(default_factory=list)
    task_plan: TaskPlanIn | None = None


class ContentBatchItemIn(BaseModel):
    document_id: int | None = None
    designation: str = ""
    user_content_json: dict[str, Any]


class ContentBatchImportIn(BaseModel):
    items: list[ContentBatchItemIn]
    create_new_version_if_approved: bool = True


# --- Основная логика пакетного импорта ---

def _find_org(db: Session, query_text: str) -> Organization | None:
    q = (query_text or "").strip().lower()
    if not q:
        return None
    orgs = db.scalars(select(Organization)).all()
    for o in orgs:
        if q in (o.org_code or "").lower() or q in (o.short_name_rus or "").lower() or q in (o.full_name_rus or "").lower():
            return o
    return None


def import_equipment_package(
    db: Session,
    project_id: int,
    payload: EquipmentPackageIn,
    *,
    create_task: bool = True,
) -> dict[str, Any]:
    """
    Транзакционно регистрирует в проекте пакет оборудования:
    1) дополняет Справочник организаций;
    2) доливает недостающие системы/подсистемы;
    3) создаёт/обновляет карточки Equipment и позиции ProjectEquipment (KKS);
    4) при наличии task_plan создаёт 1 задачу и всю матрицу черновых документов РД.
    """
    proj = db.get(Project, project_id)
    if not proj:
        raise ValueError(f"Проект id={project_id} не найден.")

    stats = {
        "orgs_created": 0,
        "systems_created": 0,
        "equipment_created": 0,
        "equipment_updated": 0,
        "instances_created": 0,
        "instances_updated": 0,
        "task_id": None,
        "docs_created": 0,
        "docs_linked": 0,
    }

    # 1. Организации
    for org_in in payload.organizations:
        if org_in.org_code:
            existing = db.scalar(select(Organization).where(Organization.org_code == org_in.org_code))
        else:
            existing = db.scalar(select(Organization).where(Organization.full_name_rus == org_in.full_name_rus))
        if not existing:
            db.add(Organization(**org_in.model_dump()))
            db.flush()
            stats["orgs_created"] += 1

    # 2. Долив систем/подсистем в проект
    all_systems = list(
        db.scalars(select(ProjectSystem).where(ProjectSystem.project_id == project_id)).all()
    )
    sys_by_code = {s.code.strip().upper(): s for s in all_systems}

    for sp in payload.systems_patch:
        code_u = sp.code.strip().upper()
        if code_u in sys_by_code:
            continue
        parent = sys_by_code.get(sp.parent_code.strip().upper()) if sp.parent_code else None
        new_sys = ProjectSystem(
            project_id=project_id,
            parent_id=parent.id if parent else None,
            code=sp.code.strip(),
            name_rus=sp.name_rus.strip(),
            name_eng=sp.name_eng.strip(),
            building_rus=sp.building_rus.strip(),
            building_eng=sp.building_eng.strip(),
        )
        db.add(new_sys)
        db.flush()
        all_systems.append(new_sys)
        sys_by_code[code_u] = new_sys
        stats["systems_created"] += 1

    # 3. Карточки Equipment и позиции ProjectEquipment (индексируем для task_plan)
    pe_ids_by_group: dict[str, list[int]] = {}
    pe_ids_by_kd: dict[str, list[int]] = {}
    pe_ids_by_kks: dict[str, list[int]] = {}
    all_pe_ids: list[int] = []

    for eq_in in payload.equipment:
        kd = eq_in.kd_designation.strip()
        eq = (
            db.scalar(select(Equipment).where(Equipment.kd_designation == kd))
            if kd else None
        )
        mfr = _find_org(db, eq_in.manufacturer_short)
        sup = _find_org(db, eq_in.supplier_short)

        specs = dict(eq_in.default_specs or {})
        if eq_in.group_code:
            specs.setdefault("group_code", eq_in.group_code.strip())

        if eq:
            eq.name_rus = eq_in.name_rus.strip()
            eq.name_eng = eq_in.name_eng.strip() or eq.name_eng
            eq.brand = eq_in.brand.strip() or eq.brand
            eq.model = eq_in.model.strip() or eq.model
            eq.okpd_code = eq_in.okpd_code.strip() or eq.okpd_code
            eq.notes = eq_in.notes.strip() or eq.notes
            if mfr:
                eq.manufacturer_id = mfr.id
            if sup:
                eq.supplier_id = sup.id
            merged_specs = dict(eq.default_specs or {})
            merged_specs.update(specs)
            eq.default_specs = merged_specs
            stats["equipment_updated"] += 1
        else:
            eq = Equipment(
                name_rus=eq_in.name_rus.strip(),
                name_eng=eq_in.name_eng.strip(),
                brand=eq_in.brand.strip(),
                model=eq_in.model.strip(),
                okpd_code=eq_in.okpd_code.strip(),
                kd_designation=kd,
                manufacturer_id=mfr.id if mfr else None,
                supplier_id=sup.id if sup else None,
                notes=eq_in.notes.strip(),
                default_specs=specs,
            )
            db.add(eq)
            db.flush()
            stats["equipment_created"] += 1

        group_key = (eq_in.group_code or specs.get("group_code") or "").strip()

        for inst in eq_in.instances:
            kks = inst.kks_code.strip()
            sys_obj = sys_by_code.get(inst.system_code.strip().upper()) if inst.system_code else None
            sys_id = sys_obj.id if sys_obj else match_system_by_kks(all_systems, kks)

            pe = db.scalar(
                select(ProjectEquipment).where(
                    ProjectEquipment.project_id == project_id,
                    ProjectEquipment.equipment_id == eq.id,
                    ProjectEquipment.kks_code == kks,
                )
            )
            if pe:
                pe.system_id = sys_id or pe.system_id
                pe.list_position = inst.list_position or pe.list_position
                pe.safety_class = inst.safety_class or pe.safety_class
                pe.seismic_category = inst.seismic_category or pe.seismic_category
                pe.pnae_group = inst.pnae_group or pe.pnae_group
                pe.climate_execution = inst.climate_execution or pe.climate_execution
                merged_ep = dict(pe.extra_params or {})
                merged_ep.update(inst.extra_params or {})
                pe.extra_params = merged_ep
                stats["instances_updated"] += 1
            else:
                pe = ProjectEquipment(
                    project_id=project_id,
                    equipment_id=eq.id,
                    system_id=sys_id,
                    kks_code=kks,
                    list_position=inst.list_position,
                    safety_class=inst.safety_class,
                    seismic_category=inst.seismic_category,
                    pnae_group=inst.pnae_group,
                    climate_execution=inst.climate_execution,
                    extra_params=dict(inst.extra_params or {}),
                )
                db.add(pe)
                db.flush()
                stats["instances_created"] += 1

            all_pe_ids.append(pe.id)
            if group_key:
                pe_ids_by_group.setdefault(group_key, []).append(pe.id)
            if kd:
                pe_ids_by_kd.setdefault(kd, []).append(pe.id)
            if kks:
                pe_ids_by_kks.setdefault(kks, []).append(pe.id)

    # 4. Создание 1 задачи и матрицы документов РД (если передан task_plan)
    if create_task and payload.task_plan:
        tp = payload.task_plan
        task = Task(
            project_id=project_id,
            title=tp.title.strip(),
            description=tp.description.strip(),
            task_type=tp.task_type or "initial_release",
        )
        db.add(task)
        db.flush()
        stats["task_id"] = task.id

        for pe_id in dict.fromkeys(all_pe_ids):
            db.add(TaskEquipment(task_id=task.id, project_equipment_id=pe_id))

        issuing_org = _find_org(db, tp.issuing_org_code) if tp.issuing_org_code else None

        for dplan in tp.documents:
            spec = doc_registry.get_optional(dplan.doc_type)
            if not spec:
                continue

            # Собираем привязки ProjectEquipment по области действия документа
            target_pe_ids: list[int] = []
            if dplan.scope == "by_kd_group" and dplan.group_code:
                target_pe_ids = pe_ids_by_group.get(dplan.group_code.strip(), [])
            elif dplan.scope == "by_kd_designation":
                for kd_code in dplan.kd_designations:
                    target_pe_ids.extend(pe_ids_by_kd.get(kd_code.strip(), []))
            elif dplan.scope == "by_kks":
                for k in dplan.kks_codes:
                    target_pe_ids.extend(pe_ids_by_kks.get(k.strip(), []))
            target_pe_ids = list(dict.fromkeys(target_pe_ids))

            desig = dplan.designation.strip()
            existing_doc = (
                db.scalar(
                    select(Document).where(
                        Document.project_id == project_id,
                        Document.designation == desig,
                        Document.doc_type == dplan.doc_type,
                        Document.deleted_at.is_(None),
                    )
                )
                if desig else None
            )

            if existing_doc:
                doc = existing_doc
                ver_id = doc.current_version_id
                existing_pe_ids = set(
                    db.scalars(
                        select(DocumentEquipment.project_equipment_id).where(
                            DocumentEquipment.document_id == doc.id
                        )
                    ).all()
                )
                next_order = len(existing_pe_ids)
                for pe_id in target_pe_ids:
                    if pe_id not in existing_pe_ids:
                        db.add(DocumentEquipment(
                            document_id=doc.id,
                            project_equipment_id=pe_id,
                            sort_order=next_order,
                        ))
                        next_order += 1
            else:
                doc = Document(
                    project_id=project_id,
                    doc_type=dplan.doc_type,
                    designation=desig,
                    document_kks=dplan.document_kks.strip(),
                    title_rus=dplan.title_rus.strip() or spec.default_name_rus,
                    title_eng=dplan.title_eng.strip() or spec.default_name_eng,
                    master_title_override=tp.master_title_override,
                    language_override=tp.language_override,
                    issuing_org_override_id=issuing_org.id if issuing_org else None,
                    is_group=dplan.is_group or len(target_pe_ids) > 1,
                )
                db.add(doc)
                db.flush()

                for idx, pe_id in enumerate(target_pe_ids):
                    db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=idx))

                ver = DocumentVersion(
                    document_id=doc.id,
                    version_num=1,
                    revision_num=0,
                    status=DocVersionStatus.DRAFT,
                    user_content_json={},
                )
                db.add(ver)
                db.flush()
                doc.current_version_id = ver.id
                ver_id = ver.id
                stats["docs_created"] += 1

            db.add(TaskDocument(task_id=task.id, document_id=doc.id, target_version_id=ver_id, status="todo"))
            stats["docs_linked"] += 1

    db.commit()
    return stats


# --- Пакетная загрузка контента из NotebookLM в карточки документов задачи ---

def import_content_batch_for_task(
    db: Session,
    task_id: int,
    payload: ContentBatchImportIn,
) -> dict[str, Any]:
    """
    Раскладывает массив сгенерированных JSON-разделов из NotebookLM по документам задачи
    (по document_id или точному designation). Утверждённые версии по ГОСТ 2.051 не затираются.
    """
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .options(
            selectinload(Task.document_links)
            .selectinload(TaskDocument.document)
            .selectinload(Document.versions)
        )
    )
    if not task:
        raise ValueError(f"Задача id={task_id} не найдена.")

    docs_by_id: dict[int, Document] = {}
    docs_by_desig: dict[str, Document] = {}
    for td in task.document_links:
        d = td.document
        if d.deleted_at is not None:
            continue
        docs_by_id[d.id] = d
        if d.designation:
            docs_by_desig[d.designation.strip().lower()] = d

    updated = 0
    branched = 0
    not_found: list[str] = []

    for item in payload.items:
        doc = None
        if item.document_id and item.document_id in docs_by_id:
            doc = docs_by_id[item.document_id]
        elif item.designation:
            doc = docs_by_desig.get(item.designation.strip().lower())

        if not doc:
            not_found.append(item.designation or f"id={item.document_id}")
            continue

        # Убираем служебные блоки, если нейросеть всё же их вернула — их собирает ContextAssembler
        clean_content = copy.deepcopy(item.user_content_json or {})
        for reserved in ("metadata", "company", "unit", "revision_history"):
            clean_content.pop(reserved, None)

        ver = next((v for v in doc.versions if v.id == doc.current_version_id), None)
        if not ver or (ver.status == DocVersionStatus.APPROVED and payload.create_new_version_if_approved):
            next_num = max((v.version_num for v in doc.versions), default=0) + 1
            rev_num = ver.revision_num if ver else 0
            new_ver = DocumentVersion(
                document_id=doc.id,
                version_num=next_num,
                revision_num=rev_num,
                status=DocVersionStatus.DRAFT,
                user_content_json=clean_content,
            )
            db.add(new_ver)
            db.flush()
            doc.current_version_id = new_ver.id
            branched += 1
        elif ver.status == DocVersionStatus.APPROVED:
            not_found.append(f"{doc.designation} (утверждён)")
            continue
        else:
            ver.user_content_json = clean_content

        doc.needs_rebuild = True
        updated += 1

    db.commit()
    return {
        "updated_documents": updated,
        "branched_versions": branched,
        "not_found": not_found,
    }


# --- Генератор точного промпта и контекста для NotebookLM ---

def build_notebook_prompt_for_document(db: Session, document_id: int) -> dict[str, Any]:
    """Формирует компактный промпт для ограниченного окна ввода NotebookLM со ссылкой на *_rules.md и *_example.md."""
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(
            selectinload(Document.project),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.system),
        )
    )
    if not doc:
        raise ValueError(f"Документ id={document_id} не найден.")

    spec = doc_registry.get(doc.doc_type)
    nb_ref = DOC_NOTEBOOK_REFS.get(doc.doc_type, {
        "trigger": spec.short_label,
        "rules": f"{doc.doc_type}_rules.md",
        "example": f"{doc.doc_type}_example.md",
    })
    lang = doc.language_override or doc.project.language
    target_label = doc.designation or doc.document_kks or f"#{doc.id}"

    # Группируем привязанное оборудование по типоразмеру (Equipment)
    grouped: dict[int, dict[str, Any]] = {}
    for lnk in sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id)):
        pe = lnk.project_equipment
        eq = pe.equipment
        entry = grouped.setdefault(eq.id, {
            "kd_designation": eq.kd_designation,
            "name_rus": eq.name_rus,
            "model": eq.model,
            "notes": eq.notes,
            "specs": eq.default_specs or {},
            "kks": [],
            "systems": set(),
            "media": set(),
        })
        if pe.kks_code:
            entry["kks"].append(pe.kks_code)
        if pe.system:
            entry["systems"].add(pe.system.code)
        med = (pe.extra_params or {}).get("working_medium")
        if med:
            entry["media"].add(med)

    lines = [
        f"Исходные данные для {nb_ref['trigger']} {target_label}",
        f"Сформируй содержательную часть документа «{spec.default_name_rus}» ({spec.standard}) строго по правилам `{nb_ref['rules']}` и примеру `{nb_ref['example']}` из источников блокнота.",
        f"Язык документа: {lang}.",
        "",
        "Охватываемые типоразмеры и параметры из БД Callidus PDM:",
    ]

    for idx, item in enumerate(grouped.values(), 1):
        s = item["specs"]
        sys_str = f" | Системы: {', '.join(sorted(item['systems']))}" if item["systems"] else ""
        med_str = f" | Среды: {', '.join(sorted(item['media']))}" if item["media"] else ""
        kks_str = f" | KKS ({len(item['kks'])} шт.): {', '.join(item['kks'])}" if item["kks"] else ""
        lines.append(
            f"{idx}) {item['kd_designation']} — {item['name_rus']} ({item['model']}); "
            f"СБ: {s.get('aku_drawing') or 'нет'}; DN {s.get('dn_mm', '—')}, Pp {s.get('pp_mpa', '—')} МПа, "
            f"Tp {s.get('tp_c', '—')} °C, корпус: {s.get('body_material', '—')}, масса: {s.get('mass_kg', '—')} кг"
            f"{sys_str}{med_str}{kks_str}"
        )
        if item["notes"]:
            lines.append(f"   Примечание ТЗ/СБ: {item['notes']}")

    lines.extend([
        "",
        "Формат ответа: выведи ТОЛЬКО валидный JSON содержательных разделов (без блоков metadata, company, unit, contents, revision_sheet и без текста вокруг).",
    ])

    return {
        "document_id": doc.id,
        "designation": doc.designation,
        "doc_type": doc.doc_type,
        "required_sections": REQUIRED_SECTIONS_BY_TYPE.get(doc.doc_type, []),
        "prompt_text": "\n".join(lines),
        "skeleton_json": DOC_JSON_SKELETONS.get(doc.doc_type, {}),
    }