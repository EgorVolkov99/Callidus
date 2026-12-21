from __future__ import annotations

import shutil
import uuid
import json
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse, Response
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
    ProjectEquipmentBatchCreate
)
from app.services.hash_service import sanitize_filename, sha256_file
from app.services.kks_parser import parse_kks_input

from app.services.project_package_service import (
    ProjectPackageIn,
    SystemsOnlyImportIn,
    import_project_package,
    import_systems_into_project,
    export_project_package,
    match_system_by_kks,
)

from app.services.equipment_package_service import EquipmentPackageIn, import_equipment_package

router = APIRouter()


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(Project).order_by(Project.updated_at.desc())).all()


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    exists = db.scalar(select(Project).where(Project.code == payload.code.strip()))
    if exists:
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


@router.delete("/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Проект не найден.")
    # Разрываем циклические current_version_id перед каскадным удалением
    docs = db.scalars(select(Document).where(Document.project_id == project_id)).all()
    for d in docs:
        d.current_version_id = None
    db.flush()

    db.delete(proj)
    db.commit()
    return {"deleted": True}


# --- Системы внутри проекта ---

@router.get("/{project_id}/systems", response_model=list[ProjectSystemOut])
def list_project_systems(project_id: int, db: Session = Depends(get_db)):
    return db.scalars(
        select(ProjectSystem)
        .where(ProjectSystem.project_id == project_id)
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


@router.delete("/{project_id}/systems/{system_id}")
def delete_project_system(project_id: int, system_id: int, db: Session = Depends(get_db)):
    sys_obj = db.scalar(
        select(ProjectSystem).where(
            ProjectSystem.id == system_id, ProjectSystem.project_id == project_id
        )
    )
    if not sys_obj:
        raise HTTPException(status_code=404, detail="Система не найдена.")
    db.delete(sys_obj)
    db.commit()
    return {"deleted": True}


# --- Оборудование в составе проекта (ProjectEquipment) ---

@router.get("/{project_id}/equipment", response_model=list[ProjectEquipmentOut])
def list_project_equipment(project_id: int, db: Session = Depends(get_db)):
    stmt = (
        select(ProjectEquipment)
        .where(ProjectEquipment.project_id == project_id)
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


@router.delete("/{project_id}/equipment/{pe_id}")
def remove_equipment_from_project(project_id: int, pe_id: int, db: Session = Depends(get_db)):
    pe = db.scalar(
        select(ProjectEquipment).where(
            ProjectEquipment.id == pe_id, ProjectEquipment.project_id == project_id
        )
    )
    if not pe:
        raise HTTPException(status_code=404, detail="Позиция оборудования в проекте не найдена.")
    db.delete(pe)
    db.commit()
    return {"deleted": True}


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
        list(db.scalars(select(ProjectSystem).where(ProjectSystem.project_id == project_id)).all())
        if payload.system_id is None else []
    )
    kks_list = parse_kks_input(payload.kks_raw) or [""]
    created_ids: list[int] = []
    for kks in kks_list:
        auto_sys_id = payload.system_id or match_system_by_kks(project_systems, kks)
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
    ext = Path(file.filename or "cover.jpg").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Допустимы только PNG, JPG, WEBP.")

    target_dir = settings.VAULT_DIR / f"p_{project_id}"
    target_dir.mkdir(parents=True, exist_ok=True)
    # Удаляем старую обложку с другим расширением, если была
    for old in target_dir.glob("cover.*"):
        old.unlink(missing_ok=True)

    target = target_dir / f"cover{ext}"
    with target.open("wb") as buf:
        shutil.copyfileobj(file.file, buf)

    cfg = dict(proj.extra_config or {})
    cfg["cover_path"] = str(target.relative_to(settings.STORAGE_DIR).as_posix())
    proj.extra_config = cfg
    db.commit()
    return {"cover_url": f"/api/projects/{project_id}/cover"}


@router.get("/{project_id}/cover")
def get_project_cover(project_id: int, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    rel = (proj.extra_config or {}).get("cover_path") if proj else None
    if not rel:
        raise HTTPException(status_code=404, detail="Обложка проекта не задана.")
    full_path = settings.STORAGE_DIR / rel
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл обложки не найден.")
    return FileResponse(full_path)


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