from __future__ import annotations

import copy

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db, get_worker
from app.core.doc_registry import doc_registry
from app.db.models import (
    Project,
    ProjectSystem,
    ProjectEquipment,
    Task,
    TaskEquipment,
    TaskDocument,
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
)
from app.schemas.pdm import (
    TaskCreate,
    TaskUpdate,
    TaskOut,
    TaskEquipmentBatchIn,
    TaskRegisterDocumentIn,
    GenerateRequestIn,
    ProjectEquipmentBatchCreate,
    FanoutPassportsIn,
    BulkDeleteIn,
)
from app.services.kks_parser import parse_kks_input
from app.services.hash_service import compute_template_bundle_hash
from workers.generation_worker import LocalGenerationWorker, enqueue_generation_job
from app.services.project_package_service import match_system_by_kks
from app.services.equipment_package_service import ContentBatchImportIn, import_content_batch_for_task
from app.services.vrk_service import refresh_vrk_document
from app.services.trash_service import EntityType, TrashNotFoundError, TrashValidationError, soft_delete_entities
from app.services.ve_service import refresh_ve_document
from app.services.context_assembler import ContextAssembler
from app.domain.doc_schema_catalog import build_empty_json
from app.services.registry_sync_service import sync_registries_for_equipment

router = APIRouter()


@router.get("", response_model=list[TaskOut])
def list_tasks(
    project_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Task).where(Task.deleted_at.is_(None)).order_by(Task.updated_at.desc())
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    if status:
        stmt = stmt.where(Task.status == status)
    return db.scalars(stmt).all()


@router.post("", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")

    task_data = payload.model_dump(exclude={"project_equipment_ids"})
    task = Task(**task_data)
    db.add(task)
    db.flush()

    for pe_id in dict.fromkeys(payload.project_equipment_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == payload.project_id:
            db.add(TaskEquipment(task_id=task.id, project_equipment_id=pe_id))

    db.commit()
    db.refresh(task)
    return task


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    return task


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(task, k, v)
    if any(k in updates for k in ("master_title_override", "language_override", "issuing_org_override_id")):
        task_docs = db.scalars(
            select(Document)
            .join(TaskDocument, TaskDocument.document_id == Document.id)
            .where(TaskDocument.task_id == task_id, Document.deleted_at.is_(None))
        ).all()
        for td_doc in task_docs:
            td_doc.needs_rebuild = True
    db.commit()
    db.refresh(task)
    return task


@router.post("/bulk-delete")
def bulk_delete_tasks(payload: BulkDeleteIn, db: Session = Depends(get_db)):
    try:
        return soft_delete_entities(db, EntityType.TASK.value, payload.ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    cascade: bool = Query(default=False, description="Удалить также документы, привязанные к задаче"),
    db: Session = Depends(get_db),
):
    try:
        return soft_delete_entities(db, EntityType.TASK.value, [task_id], cascade=cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# --- Управление составом оборудования внутри задачи ---

@router.post("/{task_id}/equipment")
def add_equipment_to_task(task_id: int, payload: TaskEquipmentBatchIn, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")

    existing_ids = set(
        db.scalars(select(TaskEquipment.project_equipment_id).where(TaskEquipment.task_id == task_id)).all()
    )
    added = 0
    for pe_id in dict.fromkeys(payload.project_equipment_ids):
        if pe_id in existing_ids:
            continue
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == task.project_id:
            db.add(TaskEquipment(task_id=task_id, project_equipment_id=pe_id))
            added += 1
    db.commit()
    return {"added": added}


@router.delete("/{task_id}/equipment/{pe_id}")
def remove_equipment_from_task(task_id: int, pe_id: int, db: Session = Depends(get_db)):
    link = db.scalar(
        select(TaskEquipment).where(
            TaskEquipment.task_id == task_id,
            TaskEquipment.project_equipment_id == pe_id,
        )
    )
    if not link:
        raise HTTPException(status_code=404, detail="Оборудование не привязано к задаче.")
    db.delete(link)
    db.commit()
    return {"deleted": True}


# --- Матрица комплектности (Оборудование задачи x Типы документов) ---

@router.get("/{task_id}/matrix")
def get_task_matrix(task_id: int, db: Session = Depends(get_db)):
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .options(
            selectinload(Task.project),
            selectinload(Task.equipment_links)
            .selectinload(TaskEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
            selectinload(Task.equipment_links)
            .selectinload(TaskEquipment.project_equipment)
            .selectinload(ProjectEquipment.system)
            .selectinload(ProjectSystem.parent),
            selectinload(Task.document_links)
            .selectinload(TaskDocument.document)
            .selectinload(Document.current_version),
            selectinload(Task.document_links)
            .selectinload(TaskDocument.document)
            .selectinload(Document.equipment_links),
        )
    )
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")

    tpl_hash_cache: dict[tuple[str, str, str], str] = {}

    def _current_tpl_hash(doc: Document) -> str:
        key = (
            doc.doc_type,
            doc.master_title_override or task.master_title_override or task.project.master_title or "base",
            doc.language_override or task.language_override or task.project.language or "rus-eng",
        )
        if key not in tpl_hash_cache:
            tpl_hash_cache[key] = compute_template_bundle_hash(*key)
        return tpl_hash_cache[key]

    rows = []
    for te in sorted(task.equipment_links, key=lambda x: (x.project_equipment.kks_code, x.id)):
        pe = te.project_equipment
        sys_obj = pe.system
        rows.append({
            "project_equipment_id": pe.id,
            "equipment_id": pe.equipment_id,
            "kks_code": pe.kks_code,
            "system_id": pe.system_id,
            "system_code": sys_obj.code if sys_obj else "",
            "system_parent_code": sys_obj.parent.code if (sys_obj and sys_obj.parent) else "",
            "equipment_name_rus": pe.equipment.name_rus,
            "brand": pe.equipment.brand,
            "model": pe.equipment.model,
            "kd_designation": pe.equipment.kd_designation or "",
            "group_code": (pe.equipment.default_specs or {}).get("group_code", ""),
            "dn_mm": (pe.equipment.default_specs or {}).get("dn_mm", ""),
            "body_material": (pe.equipment.default_specs or {}).get("body_material", ""),
            "is_deleted": pe.is_deleted,
            "equipment_deleted": bool(pe.equipment and pe.equipment.is_deleted),
            "system_deleted": bool(sys_obj and sys_obj.is_deleted),
        })

    docs_payload = []
    for td in task.document_links:
        doc = td.document
        # Пропускаем документы, отправленные в корзину
        if doc.deleted_at is not None:
            continue

        ver = doc.current_version
        tpl_outdated = bool(
            ver and ver.template_bundle_hash and ver.template_bundle_hash != _current_tpl_hash(doc)
        )
        docs_payload.append({
            "task_document_id": td.id,
            "task_status": td.status,
            "document_id": doc.id,
            "doc_type": doc.doc_type,
            "designation": doc.designation,
            "document_kks": doc.document_kks,
            "is_group": doc.is_group,
            "needs_rebuild": doc.needs_rebuild,
            "template_outdated": tpl_outdated,
            "project_equipment_ids": [lnk.project_equipment_id for lnk in doc.equipment_links],
            "current_version": {
                "id": ver.id,
                "version_num": ver.version_num,
                "revision_num": ver.revision_num,
                "status": ver.status,
                "has_docx": bool(ver.docx_path),
                "has_pdf": bool(ver.pdf_path),
                "page_count": ver.page_count,
                "linter_passed": ver.linter_passed,
            } if ver else None,
        })

    return {
        "task": TaskOut.model_validate(task),
        "project": {"id": task.project.id, "code": task.project.code, "name": task.project.name, "is_deleted": task.project.is_deleted},
        "columns": [
            {
                "code": s.code,
                "short_label": s.short_label,
                "default_name_rus": s.default_name_rus,
                "is_group_supported": s.is_group_supported,
            }
            for s in doc_registry.all()
        ],
        "rows": rows,
        "documents": docs_payload,
    }


@router.post("/{task_id}/documents", status_code=201)
def register_document_in_task(
    task_id: int,
    payload: TaskRegisterDocumentIn,
    db: Session = Depends(get_db),
):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    spec = doc_registry.get_optional(payload.doc_type)
    if not spec:
        raise HTTPException(status_code=400, detail=f"Неизвестный тип документа: {payload.doc_type}")

    pe_ids = list(dict.fromkeys(payload.project_equipment_ids))
    is_group = payload.is_group or len(pe_ids) > 1

    doc = Document(
        project_id=task.project_id,
        doc_type=payload.doc_type,
        designation=payload.designation,
        document_kks=payload.document_kks,
        title_rus=payload.title_rus or spec.default_name_rus,
        title_eng=payload.title_eng or spec.default_name_eng,
        master_title_override=payload.master_title_override,
        language_override=payload.language_override,
        issuing_org_override_id=payload.issuing_org_override_id,
        is_group=is_group,
    )
    db.add(doc)
    db.flush()

    for idx, pe_id in enumerate(pe_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == task.project_id:
            db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=idx))
            te_exists = db.scalar(
                select(TaskEquipment.id).where(
                    TaskEquipment.task_id == task_id,
                    TaskEquipment.project_equipment_id == pe_id,
                )
            )
            if not te_exists:
                db.add(TaskEquipment(task_id=task_id, project_equipment_id=pe_id))

    initial_json = payload.user_content_json or (
        {} if doc.doc_type in ("vrk", "vrs", "ve") else build_empty_json(doc.doc_type)
    )
    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        revision_num=0,
        status=DocVersionStatus.DRAFT,
        user_content_json=initial_json,
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id

    td = TaskDocument(task_id=task_id, document_id=doc.id, target_version_id=ver.id, status="todo")
    db.add(td)
    db.commit()

    if doc.doc_type in ("vrk", "vrs") and not (payload.user_content_json or {}):
        refresh_vrk_document(db, doc.id)
    elif doc.doc_type == "ve" and not (payload.user_content_json or {}):
        refresh_ve_document(db, doc.id)
    else:
        sync_registries_for_equipment(db, task.project_id, pe_ids, trigger_doc_id=doc.id)

    return {"document_id": doc.id, "version_id": ver.id, "task_document_id": td.id}


@router.post("/{task_id}/documents/{document_id}/attach")
def attach_existing_document_to_task(task_id: int, document_id: int, db: Session = Depends(get_db)):
    """Прикрепляет существующий документ проекта к новой задаче (например, задаче по замечаниям)."""
    task = db.get(Task, task_id)
    doc = db.get(Document, document_id)
    if not task or not doc or doc.project_id != task.project_id:
        raise HTTPException(status_code=404, detail="Задача или документ не найдены в одном проекте.")

    exists = db.scalar(
        select(TaskDocument).where(
            TaskDocument.task_id == task_id,
            TaskDocument.document_id == document_id,
        )
    )
    if exists:
        return {"task_document_id": exists.id, "already_attached": True}

    td = TaskDocument(
        task_id=task_id,
        document_id=document_id,
        target_version_id=doc.current_version_id,
        status="todo",
    )
    db.add(td)
    db.commit()
    return {"task_document_id": td.id, "already_attached": False}


@router.delete("/{task_id}/documents/{document_id}")
def detach_document_from_task(task_id: int, document_id: int, db: Session = Depends(get_db)):
    """Убирает документ из задачи (сам документ и его версии в проекте сохраняются)."""
    td = db.scalar(
        select(TaskDocument).where(
            TaskDocument.task_id == task_id,
            TaskDocument.document_id == document_id,
        )
    )
    if not td:
        raise HTTPException(status_code=404, detail="Документ не привязан к задаче.")
    db.delete(td)
    db.commit()
    return {"detached": True}


@router.post("/{task_id}/generate")
def generate_task_documents(
    task_id: int,
    payload: GenerateRequestIn,
    db: Session = Depends(get_db),
    worker: LocalGenerationWorker = Depends(get_worker),
):
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.document_links).selectinload(TaskDocument.document))
    )
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")

    filter_ids = set(payload.document_ids)
    targets: list[tuple[int, int]] = []
    for td in task.document_links:
        doc = td.document
        # Не генерируем документы, находящиеся в корзине
        if doc.deleted_at is not None:
            continue
        if filter_ids and doc.id not in filter_ids:
            continue
        ver_id = doc.current_version_id or td.target_version_id
        if ver_id:
            targets.append((doc.id, ver_id))

    if not targets:
        raise HTTPException(status_code=400, detail="В задаче нет активных документов для генерации.")

    assembler = ContextAssembler(db)
    for doc_id, _ in targets:
        eff = assembler.resolve_settings(
            doc_id,
            task_id=task.id,
            master_title_override=payload.master_title,
            language_override=payload.language,
            issuing_org_override_id=payload.issuing_org_id,
        )
        if not eff.is_complete:
            missing_lbl = ", ".join(eff.missing_fields)
            raise HTTPException(
                status_code=400,
                detail=f"Невозможно запустить генерацию: для документа #{doc_id} не заданы {missing_lbl}. "
                f"Выберите шаблон и язык в проекте, задаче, документе или окне генерации.",
            )

    job = enqueue_generation_job(
        db,
        targets,
        project_id=task.project_id,
        task_id=task.id,
        need_docx=payload.need_docx,
        need_pdf=payload.need_pdf,
        need_zip=payload.need_zip or len(targets) > 1,
        master_title_override=payload.master_title,
        language_override=payload.language,
        issuing_org_override_id=payload.issuing_org_id,
        worker=worker,
    )
    return {"job_id": job.id, "batch_uuid": job.batch_uuid, "total_items": job.total_items}


@router.post("/{task_id}/equipment/from-catalog", status_code=201)
def add_catalog_equipment_to_task(
    task_id: int,
    payload: ProjectEquipmentBatchCreate,
    db: Session = Depends(get_db),
):
    """
    Решает п. 14 и 15: позволяет добавить изделие из глобального каталога прямо в задачу
    (автоматически регистрируя позиции с нужными KKS и системой внутри проекта).
    """
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")

    project_systems = (
        list(db.scalars(select(ProjectSystem).where(ProjectSystem.project_id == task.project_id, ProjectSystem.deleted_at.is_(None))).all())
        if payload.system_id is None else []
    )
    kks_list = parse_kks_input(payload.kks_raw) or [""]
    created_pe_ids: list[int] = []
    for kks in kks_list:
        auto_sys_id = payload.system_id or match_system_by_kks(project_systems, kks)
        pe = ProjectEquipment(
            project_id=task.project_id,
            equipment_id=payload.equipment_id,
            system_id=auto_sys_id,
            kks_code=kks,
            safety_class=payload.safety_class,
            seismic_category=payload.seismic_category,
            pnae_group=payload.pnae_group,
            climate_execution=payload.climate_execution,
        )
        db.add(pe)
        db.flush()
        db.add(TaskEquipment(task_id=task.id, project_equipment_id=pe.id))
        created_pe_ids.append(pe.id)

    db.commit()
    return {"created_project_equipment_ids": created_pe_ids, "count": len(created_pe_ids)}


@router.post("/{task_id}/documents/fanout-passports", status_code=201)
def fanout_passports_for_task(
    task_id: int,
    payload: FanoutPassportsIn,
    db: Session = Depends(get_db),
):
    """
    Решает п. 15 и 16: по одному эталонному контенту создаёт серию отдельных паспортов (ПС)
    для каждого выбранного KKS (с учётом его индивидуальной системы/подсистемы).
    """
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    spec = doc_registry.get("passport")

    created_ids: list[int] = []
    updated_ids: list[int] = []
    seq = payload.start_seq

    for pe_id in dict.fromkeys(payload.project_equipment_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if not pe or pe.project_id != task.project_id:
            continue

        # Проверяем, есть ли уже активный паспорт для этой позиции
        existing_doc = db.scalar(
            select(Document)
            .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
            .where(
                Document.project_id == task.project_id,
                Document.doc_type == "passport",
                Document.deleted_at.is_(None),
                DocumentEquipment.project_equipment_id == pe_id,
            )
        )

        if existing_doc:
            if payload.overwrite_existing and existing_doc.current_version_id:
                ver = db.get(DocumentVersion, existing_doc.current_version_id)
                if ver and ver.status != DocVersionStatus.APPROVED:
                    ver.user_content_json = copy.deepcopy(payload.base_content_json)
                    existing_doc.needs_rebuild = True
                    updated_ids.append(existing_doc.id)
            # Гарантируем привязку к текущей задаче
            if not db.scalar(
                select(TaskDocument.id).where(
                    TaskDocument.task_id == task_id, TaskDocument.document_id == existing_doc.id
                )
            ):
                db.add(TaskDocument(
                    task_id=task_id, document_id=existing_doc.id,
                    target_version_id=existing_doc.current_version_id, status="todo",
                ))
            continue

        designation = ""
        if payload.designation_template:
            try:
                designation = payload.designation_template.format(seq=seq, kks=pe.kks_code)
            except Exception:
                designation = f"{payload.designation_template}{seq:03d}"

        doc = Document(
            project_id=task.project_id,
            doc_type="passport",
            designation=designation,
            document_kks=pe.kks_code,
            title_rus=spec.default_name_rus,
            title_eng=spec.default_name_eng,
            master_title_override=payload.master_title_override,
            language_override=payload.language_override,
            issuing_org_override_id=payload.issuing_org_override_id,
            is_group=False,
        )
        db.add(doc)
        db.flush()
        db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=0))

        ver = DocumentVersion(
            document_id=doc.id,
            version_num=1,
            revision_num=0,
            status=DocVersionStatus.DRAFT,
            user_content_json=copy.deepcopy(payload.base_content_json) if payload.base_content_json else build_empty_json("passport"),
        )
        db.add(ver)
        db.flush()
        doc.current_version_id = ver.id

        db.add(TaskDocument(task_id=task_id, document_id=doc.id, target_version_id=ver.id, status="todo"))
        created_ids.append(doc.id)
        seq += 1

    db.commit()
    if created_ids:
        sync_registries_for_equipment(db, task.project_id, payload.project_equipment_ids)
    return {"created_doc_ids": created_ids, "updated_doc_ids": updated_ids}


@router.post("/{task_id}/documents/import-content-batch")
def api_import_task_content_batch(
    task_id: int,
    payload: ContentBatchImportIn,
    db: Session = Depends(get_db),
):
    """Раскладывает пакетный JSON из NotebookLM сразу по множеству документов задачи."""
    try:
        return import_content_batch_for_task(db, task_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))