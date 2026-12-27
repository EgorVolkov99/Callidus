from __future__ import annotations

import shutil
import uuid
import json
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db
from app.core.config import settings
from app.db.models import (
    Project,
    ProjectSystem,
    ProjectAsset,
    Equipment,
    ProjectEquipment,
    Document,
    DocumentEquipment,
)
from app.schemas.pdm import (
    ProjectCreate,
    ProjectUpdate,
    ProjectOut,
    ProjectSystemCreate,
    ProjectSystemUpdate,
    ProjectSystemOut,
    ProjectEquipmentCreate,
    ProjectEquipmentUpdate,
    ProjectEquipmentOut,
    ProjectEquipmentBatchCreate,
    BulkDeleteIn,
)
from app.services.hash_service import sanitize_filename, sha256_file
from app.services.kks_parser import parse_kks_input
from app.services.media_service import save_image_file, resolve_stored_media
from app.services.trash_service import EntityType, TrashNotFoundError, TrashValidationError, soft_delete_entities

from app.services.project_package_service import (
    ProjectPackageIn,
    SystemsOnlyImportIn,
    import_project_package,
    import_systems_into_project,
    export_project_package,
    match_system_by_kks,
)

from app.services.equipment_package_service import EquipmentPackageIn, import_equipment_package
from app.services.project_graph_service import build_project_structure_graph

router = APIRouter()


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(Project).where(Project.deleted_at.is_(None)).order_by(Project.updated_at.desc())).all()


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    exists = db.scalar(select(Project).where(Project.code == payload.code.strip()))
    if exists:
        if exists.deleted_at is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Проект с кодом '{payload.code}' находится в корзине. Восстановите его или удалите окончательно.",
            )
        raise HTTPException(status_code=400, detail=f"Проект с кодом '{payload.code}' уже существует.")

    proj = Project(**payload.model_dump())
    proj.code = proj.code.strip()
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Проект не найден.")
    return proj


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Проект не найден.")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(proj, k, v)

    # При изменении ключевых реквизитов проекта помечаем документы к пересборке
    if any(k in updates for k in
           ("master_title", "language", "plant_name_rus", "plant_name_eng", "extra_config", "issuing_org_id")):
        docs = db.scalars(select(Document).where(Document.project_id == project_id)).all()
        for doc in docs:
            doc.needs_rebuild = True

    db.commit()
    db.refresh(proj)
    return proj


@router.post("/bulk-delete")
def bulk_delete_projects(payload: BulkDeleteIn, db: Session = Depends(get_db)):
    try:
        return soft_delete_entities(db, EntityType.PROJECT.value, payload.ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    cascade: bool = Query(default=False, description="Удалить вместе со связанными системами, задачами и документами"),
    db: Session = Depends(get_db),
):
    try:
        return soft_delete_entities(db, EntityType.PROJECT.value, [project_id], cascade=cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# --- Системы внутри проекта ---

@router.get("/{project_id}/systems", response_model=list[ProjectSystemOut])
def list_project_systems(project_id: int, db: Session = Depends(get_db)):
    return db.scalars(
        select(ProjectSystem)
        .where(ProjectSystem.project_id == project_id, ProjectSystem.deleted_at.is_(None))
        .order_by(ProjectSystem.code)
    ).all()


@router.post("/{project_id}/systems", response_model=ProjectSystemOut, status_code=201)
def create_project_system(project_id: int, payload: ProjectSystemCreate, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    sys_obj = ProjectSystem(project_id=project_id, **payload.model_dump())
    db.add(sys_obj)
    db.commit()
    db.refresh(sys_obj)
    return sys_obj


@router.patch("/{project_id}/systems/{system_id}", response_model=ProjectSystemOut)
def update_project_system(
        project_id: int, system_id: int, payload: ProjectSystemUpdate, db: Session = Depends(get_db)
):
    sys_obj = db.scalar(
        select(ProjectSystem).where(
            ProjectSystem.id == system_id, ProjectSystem.project_id == project_id
        )
    )
    if not sys_obj:
        raise HTTPException(status_code=404, detail="Система не найдена.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sys_obj, k, v)

    # Помечаем все документы оборудования этой системы к пересборке
    affected_docs = db.scalars(
        select(Document)
        .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
        .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
        .where(ProjectEquipment.system_id == system_id)
    ).all()
    for doc in affected_docs:
        doc.needs_rebuild = True

    db.commit()
    db.refresh(sys_obj)
    return sys_obj


@router.post("/{project_id}/systems/bulk-delete")
def bulk_delete_project_systems(
    project_id: int, payload: BulkDeleteIn, db: Session = Depends(get_db)
):
    valid_ids = list(
        db.scalars(
            select(ProjectSystem.id).where(
                ProjectSystem.project_id == project_id,
                ProjectSystem.id.in_(payload.ids),
                ProjectSystem.deleted_at.is_(None),
            )
        ).all()
    )
    try:
        return soft_delete_entities(db, EntityType.SYSTEM.value, valid_ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{project_id}/systems/{system_id}")
def delete_project_system(
    project_id: int,
    system_id: int,
    cascade: bool = Query(default=False, description="Удалить также подсистемы, оборудование и связанные документы"),
    db: Session = Depends(get_db),
):
    sys_obj = db.scalar(
        select(ProjectSystem).where(
            ProjectSystem.id == system_id,
            ProjectSystem.project_id == project_id,
            ProjectSystem.deleted_at.is_(None),
        )
    )
    if not sys_obj:
        raise HTTPException(status_code=404, detail="Система не найдена.")
    return soft_delete_entities(db, EntityType.SYSTEM.value, [system_id], cascade=cascade)


# --- Оборудование в составе проекта (ProjectEquipment) ---

@router.get("/{project_id}/equipment", response_model=list[ProjectEquipmentOut])
def list_project_equipment(project_id: int, db: Session = Depends(get_db)):
    stmt = (
        select(ProjectEquipment)
        .where(ProjectEquipment.project_id == project_id, ProjectEquipment.deleted_at.is_(None))
        .options(
            selectinload(ProjectEquipment.equipment),
            selectinload(ProjectEquipment.system),
        )
        .order_by(ProjectEquipment.kks_code, ProjectEquipment.id)
    )
    return db.scalars(stmt).all()


@router.post("/{project_id}/equipment", response_model=ProjectEquipmentOut, status_code=201)
def add_equipment_to_project(
        project_id: int, payload: ProjectEquipmentCreate, db: Session = Depends(get_db)
):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    if not db.get(Equipment, payload.equipment_id):
        raise HTTPException(status_code=404, detail="Изделие в каталоге не найдено.")

    pe = ProjectEquipment(project_id=project_id, **payload.model_dump())
    db.add(pe)
    db.commit()

    return db.scalar(
        select(ProjectEquipment)
        .where(ProjectEquipment.id == pe.id)
        .options(
            selectinload(ProjectEquipment.equipment),
            selectinload(ProjectEquipment.system),
        )
    )


@router.patch("/{project_id}/equipment/{pe_id}", response_model=ProjectEquipmentOut)
def update_project_equipment(
        project_id: int, pe_id: int, payload: ProjectEquipmentUpdate, db: Session = Depends(get_db)
):
    pe = db.scalar(
        select(ProjectEquipment).where(
            ProjectEquipment.id == pe_id, ProjectEquipment.project_id == project_id
        )
    )
    if not pe:
        raise HTTPException(status_code=404, detail="Позиция оборудования в проекте не найдена.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pe, k, v)

    affected_docs = db.scalars(
        select(Document)
        .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
        .where(DocumentEquipment.project_equipment_id == pe_id)
    ).all()
    for doc in affected_docs:
        doc.needs_rebuild = True

    db.commit()
    return db.scalar(
        select(ProjectEquipment)
        .where(ProjectEquipment.id == pe.id)
        .options(
            selectinload(ProjectEquipment.equipment),
            selectinload(ProjectEquipment.system),
        )
    )


@router.post("/{project_id}/equipment/bulk-delete")
def bulk_remove_project_equipment(
    project_id: int, payload: BulkDeleteIn, db: Session = Depends(get_db)
):
    valid_ids = list(
        db.scalars(
            select(ProjectEquipment.id).where(
                ProjectEquipment.project_id == project_id,
                ProjectEquipment.id.in_(payload.ids),
                ProjectEquipment.deleted_at.is_(None),
            )
        ).all()
    )
    try:
        return soft_delete_entities(db, EntityType.PROJECT_EQUIPMENT.value, valid_ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{project_id}/equipment/{pe_id}")
def remove_equipment_from_project(
    project_id: int,
    pe_id: int,
    cascade: bool = Query(default=False, description="Удалить также связанные документы"),
    db: Session = Depends(get_db),
):
    pe = db.scalar(
        select(ProjectEquipment).where(
            ProjectEquipment.id == pe_id,
            ProjectEquipment.project_id == project_id,
            ProjectEquipment.deleted_at.is_(None),
        )
    )
    if not pe:
        raise HTTPException(status_code=404, detail="Позиция оборудования в проекте не найдена.")
    return soft_delete_entities(db, EntityType.PROJECT_EQUIPMENT.value, [pe_id], cascade=cascade)


# --- Ассеты проекта (схемы, эскизы, логотипы) ---

@router.post("/{project_id}/assets", status_code=201)
def upload_project_asset(
        project_id: int,
        asset_type: str = "image",
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")

    safe_orig = sanitize_filename(Path(file.filename or "asset").name, max_len=120)
    ext = Path(safe_orig).suffix.lower() or ".bin"
    stored_name = f"{uuid.uuid4().hex[:12]}{ext}"

    assets_dir = settings.VAULT_DIR / f"p_{project_id}" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    target_path = assets_dir / stored_name

    with target_path.open("wb") as buf:
        shutil.copyfileobj(file.file, buf)

    asset = ProjectAsset(
        project_id=project_id,
        original_filename=safe_orig,
        stored_path=str(target_path.relative_to(settings.STORAGE_DIR).as_posix()),
        sha256=sha256_file(target_path),
        asset_type=asset_type,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {
        "id": asset.id,
        "original_filename": asset.original_filename,
        "stored_path": asset.stored_path,
        "sha256": asset.sha256,
        "asset_type": asset.asset_type,
    }

@router.post("/{project_id}/equipment/batch", response_model=list[ProjectEquipmentOut], status_code=201)
def add_equipment_batch_to_project(
    project_id: int,
    payload: ProjectEquipmentBatchCreate,
    db: Session = Depends(get_db),
):
    """Создаёт сразу N позиций ProjectEquipment из строки с несколькими KKS / диапазонами."""
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    if not db.get(Equipment, payload.equipment_id):
        raise HTTPException(status_code=404, detail="Изделие не найдено.")

    project_systems = (
        list(db.scalars(select(ProjectSystem).where(ProjectSystem.project_id == project_id, ProjectSystem.deleted_at.is_(None))).all())
        if (payload.system_id is None and payload.auto_match_system) else []
    )
    kks_list = parse_kks_input(payload.kks_raw) or [""]
    created_ids: list[int] = []
    for kks in kks_list:
        auto_sys_id = (
            payload.system_id
            if payload.system_id is not None
            else (match_system_by_kks(project_systems, kks) if payload.auto_match_system else None)
        )
        pe = ProjectEquipment(
            project_id=project_id,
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
        created_ids.append(pe.id)

    db.commit()
    return db.scalars(
        select(ProjectEquipment)
        .where(ProjectEquipment.id.in_(created_ids))
        .options(selectinload(ProjectEquipment.equipment), selectinload(ProjectEquipment.system))
    ).all()

@router.post("/{project_id}/cover")
def upload_project_cover(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Проект не найден.")

    rel_path, short_hash = save_image_file(
        file,
        target_dir=settings.VAULT_DIR / f"p_{project_id}",
        stem="cover",
    )
    cfg = dict(proj.extra_config or {})
    cfg["cover_path"] = rel_path
    cfg["cover_hash"] = short_hash
    proj.extra_config = cfg
    db.commit()
    return {"cover_url": f"/api/projects/{project_id}/cover?v={short_hash}"}


@router.get("/{project_id}/cover")
def get_project_cover(project_id: int, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    rel = (proj.extra_config or {}).get("cover_path") if proj else None
    return resolve_stored_media(rel, not_found_detail="Обложка проекта не задана.")


@router.post("/import-package", status_code=201)
def api_import_project_package(
    payload: ProjectPackageIn,
    on_exists: str = Query(default="error", description="error | merge"),
    db: Session = Depends(get_db),
):
    """Создаёт проект и всё дерево систем/подсистем из JSON-пакета (либо сливает с существующим)."""
    try:
        return import_project_package(db, payload, on_exists=on_exists)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{project_id}/import-systems")
def api_import_project_systems(
    project_id: int,
    payload: SystemsOnlyImportIn,
    db: Session = Depends(get_db),
):
    """Дозагружает или обновляет дерево систем/подсистем внутри существующего проекта."""
    try:
        return import_systems_into_project(db, project_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{project_id}/export-package")
def api_export_project_package(project_id: int, db: Session = Depends(get_db)):
    """Выгружает проект и дерево его систем в типовой JSON-пакет."""
    try:
        pkg = export_project_package(db, project_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    fname = f"project_package_{pkg['project']['code']}.json"
    content = json.dumps(pkg, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"package.json\"; filename*=UTF-8''{quote(fname)}"},
    )


@router.post("/{project_id}/import-equipment-package", status_code=201)
def api_import_equipment_package(
    project_id: int,
    payload: EquipmentPackageIn,
    create_task: bool = Query(default=True, description="Создать задачу и черновики документов из task_plan"),
    db: Session = Depends(get_db),
):
    """Пакетно регистрирует организации, системы, оборудование (KKS) и матрицу документов РД."""
    try:
        return import_equipment_package(db, project_id, payload, create_task=create_task)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{project_id}/structure-graph")
def get_project_structure_graph(project_id: int, db: Session = Depends(get_db)):
    """Возвращает графическую иерархическую структуру проекта: Проект -> Системы -> Подсистемы -> Оборудование (А3, А4)."""
    try:
        return build_project_structure_graph(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
