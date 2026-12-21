from __future__ import annotations

import copy
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db, get_worker
from app.core.config import settings
from app.core.doc_registry import doc_registry
from app.db.models import (
    Project,
    ProjectEquipment,
    Task,
    Document,
    DocumentEquipment,
    DocumentLink,
    DocumentVersion,
    DocVersionStatus,
    GenerationJob,
)
from app.db.base import utcnow
from app.schemas.pdm import (
    DocumentCreate,
    DocumentUpdate,
    DocumentVersionContentUpdate,
    DocumentVersionOut,
    DocumentLinkCreate,
    GenerateRequestIn,
)
from app.services.context_assembler import ContextAssembler
from app.services.hash_service import build_export_filename
from workers.generation_worker import LocalGenerationWorker, enqueue_generation_job
from app.services.preview_service import validate_and_build_preview
from app.services.equipment_package_service import build_notebook_prompt_for_document
from app.services.vrk_service import VrkRefreshIn, list_vrk_candidates, refresh_vrk_document
from app.services.ve_service import VeRefreshIn, list_ve_candidates, refresh_ve_document

router = APIRouter()


def _content_disposition(filename: str) -> str:
    encoded = quote(filename)
    return f"attachment; filename=\"document\"; filename*=UTF-8''{encoded}"


# --- Реестр документов ---

@router.get("/docs")
def list_documents(
    project_id: int | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Document)
        .where(Document.deleted_at.is_(None))  # <-- не показываем документы из корзины
        .options(
            selectinload(Document.project),
            selectinload(Document.current_version),
            selectinload(Document.equipment_links).selectinload(DocumentEquipment.project_equipment),
        )
        .order_by(Document.updated_at.desc())
    )
    if project_id is not None:
        stmt = stmt.where(Document.project_id == project_id)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)

    docs = db.scalars(stmt).all()
    if q and q.strip():
        needle = q.strip().lower()
        docs = [
            d for d in docs
            if needle in (d.designation or "").lower()
            or needle in (d.document_kks or "").lower()
            or needle in (d.title_rus or "").lower()
            or any(needle in (lnk.project_equipment.kks_code or "").lower() for lnk in d.equipment_links)
        ]

    return [
        {
            "id": d.id,
            "project_id": d.project_id,
            "project_code": d.project.code,
            "doc_type": d.doc_type,
            "designation": d.designation,
            "document_kks": d.document_kks,
            "inv_num": d.inv_num,
            "title_rus": d.title_rus,
            "title_eng": d.title_eng,
            "is_group": d.is_group,
            "needs_rebuild": d.needs_rebuild,
            "kks_list": [lnk.project_equipment.kks_code for lnk in d.equipment_links if lnk.project_equipment.kks_code],
            "current_version": DocumentVersionOut.model_validate(d.current_version) if d.current_version else None,
        }
        for d in docs
    ]


@router.post("/docs", status_code=201)
def create_document(payload: DocumentCreate, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    spec = doc_registry.get_optional(payload.doc_type)
    if not spec:
        raise HTTPException(status_code=400, detail=f"Неизвестный тип документа: {payload.doc_type}")

    pe_ids = list(dict.fromkeys(payload.project_equipment_ids))
    doc = Document(
        project_id=payload.project_id,
        doc_type=payload.doc_type,
        designation=payload.designation,
        document_kks=payload.document_kks,
        inv_num=payload.inv_num,
        title_rus=payload.title_rus or spec.default_name_rus,
        title_eng=payload.title_eng or spec.default_name_eng,
        master_title_override=payload.master_title_override,
        language_override=payload.language_override,
        is_group=payload.is_group or len(pe_ids) > 1,
    )
    db.add(doc)
    db.flush()

    for idx, pe_id in enumerate(pe_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == payload.project_id:
            db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=idx))

    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        revision_num=0,
        status=DocVersionStatus.DRAFT,
        user_content_json=payload.user_content_json,
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id
    db.commit()
    return {"id": doc.id, "version_id": ver.id}


@router.get("/docs/{document_id}")
def get_document_detail(document_id: int, db: Session = Depends(get_db)):
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(
            selectinload(Document.project),
            selectinload(Document.versions),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
            selectinload(Document.outgoing_links).selectinload(DocumentLink.target_document),
        )
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    current_ver = next((v for v in doc.versions if v.id == doc.current_version_id), None)
    return {
        "id": doc.id,
        "project_id": doc.project_id,
        "project_code": doc.project.code,
        "doc_type": doc.doc_type,
        "designation": doc.designation,
        "document_kks": doc.document_kks,
        "inv_num": doc.inv_num,
        "title_rus": doc.title_rus,
        "title_eng": doc.title_eng,
        "master_title_override": doc.master_title_override,
        "language_override": doc.language_override,
        "is_group": doc.is_group,
        "needs_rebuild": doc.needs_rebuild,
        "current_version_id": doc.current_version_id,
        "current_user_content_json": current_ver.user_content_json if current_ver else {},
        "versions": [DocumentVersionOut.model_validate(v) for v in doc.versions],
        "equipment": [
            {
                "project_equipment_id": lnk.project_equipment_id,
                "kks_code": lnk.project_equipment.kks_code,
                "name_rus": lnk.project_equipment.equipment.name_rus,
                "brand": lnk.project_equipment.equipment.brand,
                "model": lnk.project_equipment.equipment.model,
            }
            for lnk in sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id))
        ],
        "links": [
            {
                "id": lnk.id,
                "target_doc_id": lnk.target_doc_id,
                "target_designation": lnk.target_document.designation,
                "target_doc_type": lnk.target_document.doc_type,
                "link_type": lnk.link_type,
            }
            for lnk in doc.outgoing_links
        ],
        "issuing_org_override_id": doc.issuing_org_override_id
    }


@router.patch("/docs/{document_id}")
def update_document(document_id: int, payload: DocumentUpdate, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    updates = payload.model_dump(exclude_unset=True)
    pe_ids = updates.pop("project_equipment_ids", None)

    for k, v in updates.items():
        setattr(doc, k, v)

    if pe_ids is not None:
        old_links = db.scalars(
            select(DocumentEquipment).where(DocumentEquipment.document_id == document_id)
        ).all()
        for lnk in old_links:
            db.delete(lnk)
        db.flush()
        for idx, pe_id in enumerate(dict.fromkeys(pe_ids)):
            pe = db.get(ProjectEquipment, pe_id)
            if pe and pe.project_id == doc.project_id:
                db.add(DocumentEquipment(document_id=document_id, project_equipment_id=pe_id, sort_order=idx))
        doc.is_group = len(pe_ids) > 1

    doc.needs_rebuild = True
    db.commit()
    return {"updated": True, "id": doc.id}


@router.delete("/docs/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc or doc.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Документ не найден.")
    doc.deleted_at = utcnow()
    db.commit()
    return {"moved_to_trash": True, "id": doc.id}


# --- Версии документов (ГОСТ 2.051: утвержденную версию нельзя править, только создать новую) ---

@router.post("/docs/{document_id}/versions", response_model=DocumentVersionOut, status_code=201)
def create_new_version(document_id: int, db: Session = Depends(get_db)):
    """Создаёт следующую версию документа v(N+1), копируя user_content_json из текущей."""
    doc = db.scalar(
        select(Document).where(Document.id == document_id).options(selectinload(Document.versions))
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    last_ver = doc.versions[-1] if doc.versions else None
    next_num = (last_ver.version_num + 1) if last_ver else 1
    next_rev = last_ver.revision_num if last_ver else 0
    cloned_content = copy.deepcopy(last_ver.user_content_json) if last_ver else {}

    new_ver = DocumentVersion(
        document_id=doc.id,
        version_num=next_num,
        revision_num=next_rev,
        status=DocVersionStatus.DRAFT,
        user_content_json=cloned_content,
    )
    db.add(new_ver)
    db.flush()
    doc.current_version_id = new_ver.id
    doc.needs_rebuild = True
    db.commit()
    db.refresh(new_ver)
    return new_ver


@router.put("/docs/{document_id}/versions/{version_id}", response_model=DocumentVersionOut)
def update_version_content(
    document_id: int,
    version_id: int,
    payload: DocumentVersionContentUpdate,
    db: Session = Depends(get_db),
):
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
        )
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Версия документа не найдена.")

    if ver.status == DocVersionStatus.APPROVED:
        raise HTTPException(
            status_code=409,
            detail="Утверждённая версия неизменяема (ГОСТ 2.051). Создайте новую версию документа.",
        )

    ver.user_content_json = payload.user_content_json
    if payload.status:
        ver.status = payload.status

    doc = db.get(Document, document_id)
    if doc:
        doc.needs_rebuild = True

    db.commit()
    db.refresh(ver)
    return ver


@router.get("/docs/{document_id}/preview-context")
def preview_assembled_context(
    document_id: int,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Предпросмотр 4-уровневого склеенного JSON (удобно для отладки без запуска Word)."""
    try:
        resolved_raw, _ = ContextAssembler(db).assemble(document_id, version_id)
        return resolved_raw
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Перекрёстные связи документов (например, ПС -> РЭ) ---

@router.post("/docs/{document_id}/links", status_code=201)
def add_document_link(document_id: int, payload: DocumentLinkCreate, db: Session = Depends(get_db)):
    if document_id == payload.target_doc_id:
        raise HTTPException(status_code=400, detail="Документ не может ссылаться сам на себя.")
    if not db.get(Document, document_id) or not db.get(Document, payload.target_doc_id):
        raise HTTPException(status_code=404, detail="Один из документов не найден.")

    link = DocumentLink(
        source_doc_id=document_id,
        target_doc_id=payload.target_doc_id,
        link_type=payload.link_type,
    )
    db.add(link)
    db.commit()
    return {"id": link.id}


@router.delete("/docs/{document_id}/links/{link_id}")
def delete_document_link(document_id: int, link_id: int, db: Session = Depends(get_db)):
    link = db.scalar(
        select(DocumentLink).where(DocumentLink.id == link_id, DocumentLink.source_doc_id == document_id)
    )
    if not link:
        raise HTTPException(status_code=404, detail="Связь не найдена.")
    db.delete(link)
    db.commit()
    return {"deleted": True}


# --- Генерация документов и скачивание из vault ---

@router.post("/docs/generate")
def generate_documents(
    payload: GenerateRequestIn,
    db: Session = Depends(get_db),
    worker: LocalGenerationWorker = Depends(get_worker),
):
    if not payload.document_ids:
        raise HTTPException(status_code=400, detail="Укажите document_ids для генерации.")

    docs = db.scalars(select(Document).where(Document.id.in_(payload.document_ids))).all()
    targets = [(d.id, d.current_version_id) for d in docs if d.current_version_id]
    if not targets:
        raise HTTPException(status_code=400, detail="Не найдено версий для генерации.")

    job = enqueue_generation_job(
        db,
        targets,
        project_id=docs[0].project_id if len({d.project_id for d in docs}) == 1 else None,
        need_docx=payload.need_docx,
        need_pdf=payload.need_pdf,
        need_zip=payload.need_zip or len(targets) > 1,
        worker=worker,
        master_title_override=payload.master_title,
        language_override=payload.language,
        issuing_org_override_id=payload.issuing_org_id
    )
    return {"job_id": job.id, "batch_uuid": job.batch_uuid, "total_items": job.total_items}


@router.get("/docs/versions/{version_id}/download/{fmt}")
def download_version_artifact(version_id: int, fmt: str, db: Session = Depends(get_db)):
    ver = db.get(DocumentVersion, version_id)
    if not ver:
        raise HTTPException(status_code=404, detail="Версия документа не найдена.")

    if fmt == "docx":
        rel_path, media_type = ver.docx_path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt == "pdf":
        rel_path, media_type = ver.pdf_path, "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="Формат должен быть 'docx' или 'pdf'.")

    if not rel_path:
        raise HTTPException(status_code=404, detail=f"Файл {fmt.upper()} ещё не сгенерирован.")

    full_path = settings.STORAGE_DIR / rel_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл отсутствует на диске.")

    nice_base = build_export_filename(ver.resolved_snapshot_json or {}, fallback_id=ver.document_id)
    filename = f"{nice_base}_v{ver.version_num}.{fmt}"
    return FileResponse(
        path=full_path,
        media_type=media_type,
        headers={"Content-Disposition": _content_disposition(filename)},
    )


# --- Персистентная очередь генерации (GenerationJob) ---

@router.get("/jobs")
def list_jobs(limit: int = Query(default=20, le=100), db: Session = Depends(get_db)):
    jobs = db.scalars(select(GenerationJob).order_by(GenerationJob.id.desc()).limit(limit)).all()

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

    result = []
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


@router.get("/jobs/{job_id}")
def get_job_status(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(
        select(GenerationJob)
        .where(GenerationJob.id == job_id)
        .options(selectinload(GenerationJob.items))
    )
    if not job:
        raise HTTPException(status_code=404, detail="Задача генерации не найдена.")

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


@router.get("/jobs/{job_id}/archive")
def download_job_archive(job_id: int, db: Session = Depends(get_db)):
    job = db.get(GenerationJob, job_id)
    if not job or not job.archive_path:
        raise HTTPException(status_code=404, detail="Архив не найден.")
    full_path = settings.STORAGE_DIR / job.archive_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл архива отсутствует на диске.")
    return FileResponse(
        path=full_path,
        media_type="application/zip",
        filename=full_path.name,
    )

@router.get("/docs/{document_id}/versions/{version_id}")
def get_version_detail(document_id: int, version_id: int, db: Session = Depends(get_db)):
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
        )
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Версия не найдена.")
    return {
        **DocumentVersionOut.model_validate(ver).model_dump(),
        "user_content_json": ver.user_content_json or {},
    }


@router.get("/docs/{document_id}/preview-readable")
def preview_readable_document(
    document_id: int,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Валидирует исходник документа и возвращает либо предпросмотр, либо точный список ошибок."""
    try:
        return validate_and_build_preview(db, document_id, version_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/docs/versions/{version_id}/view/pdf")
def view_version_pdf_inline(version_id: int, db: Session = Depends(get_db)):
    """Отдаёт PDF inline для встроенного просмотрщика на странице документа."""
    ver = db.get(DocumentVersion, version_id)
    if not ver or not ver.pdf_path:
        raise HTTPException(status_code=404, detail="PDF для этой версии ещё не сгенерирован.")
    full_path = settings.STORAGE_DIR / ver.pdf_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл PDF отсутствует на диске.")
    return FileResponse(
        path=full_path,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )


@router.get("/docs/{document_id}/notebook-prompt")
def api_get_notebook_prompt(document_id: int, db: Session = Depends(get_db)):
    """Генерирует готовый инженерный промпт + каркас JSON для NotebookLM по конкретному документу."""
    try:
        return build_notebook_prompt_for_document(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/docs/{document_id}/vrk-candidates")
def api_list_vrk_candidates(document_id: int, db: Session = Depends(get_db)):
    """Возвращает связанные ремонтные и эксплуатационные документы для обновления ВРК."""
    try:
        return list_vrk_candidates(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/docs/{document_id}/vrk-refresh")
def api_refresh_vrk(
    document_id: int,
    payload: VrkRefreshIn,
    db: Session = Depends(get_db),
):
    """Обновляет структуру ВРК с учётом имеющихся ремонтных документов."""
    try:
        return refresh_vrk_document(db, document_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/docs/{document_id}/ve-candidates")
def api_list_ve_candidates(document_id: int, db: Session = Depends(get_db)):
    """Возвращает связанные эксплуатационные и ремонтные документы для обновления ВЭ."""
    try:
        return list_ve_candidates(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/docs/{document_id}/ve-refresh")
def api_refresh_ve(
    document_id: int,
    payload: VeRefreshIn,
    db: Session = Depends(get_db),
):
    """Обновляет структуру ВЭ с учётом имеющихся эксплуатационных документов."""
    try:
        return refresh_ve_document(db, document_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))