from __future__ import annotations

import re
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Organization, Project, ProjectSystem


class SystemNodeIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name_rus: str = Field(..., min_length=1, max_length=500)
    name_eng: str = ""
    building_rus: str = ""
    building_eng: str = ""
    children: list["SystemNodeIn"] = Field(default_factory=list)


SystemNodeIn.model_rebuild()


class ProjectMetaIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    master_title: str = "nikimt"
    language: str = "rus-eng"
    render_backend: str = "word"
    issuing_org_code: str = ""
    plant_name_rus: str = ""
    plant_name_eng: str = ""
    designation_masks: dict[str, Any] = Field(default_factory=dict)
    extra_config: dict[str, Any] = Field(default_factory=dict)


class ProjectPackageIn(BaseModel):
    schema_version: str = "1.0"
    project: ProjectMetaIn
    systems: list[SystemNodeIn] = Field(default_factory=list)


class SystemsOnlyImportIn(BaseModel):
    systems: list[SystemNodeIn] = Field(default_factory=list)
    update_existing: bool = True


def _merge_systems_tree(
    db: Session,
    project_id: int,
    nodes: list[SystemNodeIn],
    parent_id: int | None,
    *,
    update_existing: bool,
    stats: dict[str, int],
) -> None:
    """Рекурсивно создаёт или обновляет дерево ProjectSystem без потери привязок оборудования."""
    for node in nodes:
        code = node.code.strip()
        stmt = select(ProjectSystem).where(
            ProjectSystem.project_id == project_id,
            ProjectSystem.code == code,
            ProjectSystem.parent_id.is_(None) if parent_id is None else ProjectSystem.parent_id == parent_id,
        )
        existing = db.scalar(stmt)

        if existing:
            if update_existing:
                existing.name_rus = node.name_rus.strip()
                existing.name_eng = node.name_eng.strip()
                if node.building_rus:
                    existing.building_rus = node.building_rus.strip()
                if node.building_eng:
                    existing.building_eng = node.building_eng.strip()
                stats["updated"] += 1
            else:
                stats["skipped"] += 1
            current = existing
        else:
            current = ProjectSystem(
                project_id=project_id,
                parent_id=parent_id,
                code=code,
                name_rus=node.name_rus.strip(),
                name_eng=node.name_eng.strip(),
                building_rus=node.building_rus.strip(),
                building_eng=node.building_eng.strip(),
            )
            db.add(current)
            db.flush()
            stats["created"] += 1

        if node.children:
            _merge_systems_tree(
                db,
                project_id,
                node.children,
                current.id,
                update_existing=update_existing,
                stats=stats,
            )


def import_project_package(
    db: Session,
    payload: ProjectPackageIn,
    *,
    on_exists: str = "error",  # "error" | "merge"
) -> dict[str, Any]:
    """Импортирует пакет проекта целиком (проект + рекурсивное дерево систем/подсистем)."""
    meta = payload.project
    code = meta.code.strip()
    proj = db.scalar(select(Project).where(Project.code == code))

    if proj and on_exists != "merge":
        raise ValueError(
            f"Проект с кодом '{code}' уже существует. Выберите режим «Обновить существующий (Merge)»."
        )

    # Опциональный подбор выпускающей организации по org_code
    issuing_org_id: int | None = None
    if meta.issuing_org_code.strip():
        org = db.scalar(
            select(Organization).where(Organization.org_code == meta.issuing_org_code.strip())
        )
        if org:
            issuing_org_id = org.id

    project_created = False
    if not proj:
        proj = Project(
            code=code,
            name=meta.name.strip(),
            description=meta.description.strip(),
            master_title=meta.master_title or "nikimt",
            language=meta.language or "rus-eng",
            render_backend=meta.render_backend or "word",
            issuing_org_id=issuing_org_id,
            plant_name_rus=meta.plant_name_rus.strip(),
            plant_name_eng=meta.plant_name_eng.strip(),
            designation_masks=dict(meta.designation_masks or {}),
            extra_config=dict(meta.extra_config or {}),
        )
        db.add(proj)
        db.flush()
        project_created = True
    else:
        proj.name = meta.name.strip() or proj.name
        if meta.description:
            proj.description = meta.description.strip()
        if meta.plant_name_rus:
            proj.plant_name_rus = meta.plant_name_rus.strip()
        if meta.plant_name_eng:
            proj.plant_name_eng = meta.plant_name_eng.strip()
        if issuing_org_id and not proj.issuing_org_id:
            proj.issuing_org_id = issuing_org_id
        merged_extra = dict(proj.extra_config or {})
        merged_extra.update(meta.extra_config or {})
        proj.extra_config = merged_extra
        if meta.designation_masks:
            merged_masks = dict(proj.designation_masks or {})
            merged_masks.update(meta.designation_masks)
            proj.designation_masks = merged_masks

    stats = {"created": 0, "updated": 0, "skipped": 0}
    _merge_systems_tree(
        db,
        proj.id,
        payload.systems,
        parent_id=None,
        update_existing=True,
        stats=stats,
    )
    db.commit()

    return {
        "project_id": proj.id,
        "project_code": proj.code,
        "project_created": project_created,
        "systems_created": stats["created"],
        "systems_updated": stats["updated"],
        "systems_skipped": stats["skipped"],
    }


def import_systems_into_project(
    db: Session,
    project_id: int,
    payload: SystemsOnlyImportIn,
) -> dict[str, Any]:
    """Дозагружает или обновляет дерево систем/подсистем в уже существующий проект."""
    proj = db.get(Project, project_id)
    if not proj:
        raise ValueError(f"Проект id={project_id} не найден.")
    stats = {"created": 0, "updated": 0, "skipped": 0}
    _merge_systems_tree(
        db,
        proj.id,
        payload.systems,
        parent_id=None,
        update_existing=payload.update_existing,
        stats=stats,
    )
    db.commit()
    return {
        "project_id": proj.id,
        "systems_created": stats["created"],
        "systems_updated": stats["updated"],
        "systems_skipped": stats["skipped"],
    }


def export_project_package(db: Session, project_id: int) -> dict[str, Any]:
    """Выгружает проект и всё его дерево систем в типовой JSON-пакет."""
    proj = db.get(Project, project_id)
    if not proj:
        raise ValueError(f"Проект id={project_id} не найден.")

    systems = db.scalars(
        select(ProjectSystem)
        .where(ProjectSystem.project_id == project_id)
        .order_by(ProjectSystem.id.asc())
    ).all()

    by_parent: dict[int | None, list[ProjectSystem]] = {}
    for s in systems:
        by_parent.setdefault(s.parent_id, []).append(s)

    def _serialize(parent_id: int | None) -> list[dict[str, Any]]:
        out = []
        for node in by_parent.get(parent_id, []):
            out.append({
                "code": node.code,
                "name_rus": node.name_rus,
                "name_eng": node.name_eng,
                "building_rus": node.building_rus,
                "building_eng": node.building_eng,
                "children": _serialize(node.id),
            })
        return out

    org_code = ""
    if proj.issuing_org_id:
        org = db.get(Organization, proj.issuing_org_id)
        if org:
            org_code = org.org_code

    return {
        "schema_version": "1.0",
        "project": {
            "code": proj.code,
            "name": proj.name,
            "description": proj.description,
            "master_title": proj.master_title,
            "language": proj.language,
            "render_backend": proj.render_backend,
            "issuing_org_code": org_code,
            "plant_name_rus": proj.plant_name_rus,
            "plant_name_eng": proj.plant_name_eng,
            "designation_masks": proj.designation_masks or {},
            "extra_config": proj.extra_config or {},
        },
        "systems": _serialize(None),
    }


_KKS_UNIT_PREFIX_RE = re.compile(r"^(\d{2})([A-Za-z][A-Za-z0-9]+)$")


def match_system_by_kks(systems: list[ProjectSystem], kks_code: str) -> int | None:
    """
    Автоматически определяет ID системы/подсистемы по KKS-коду оборудования.
    Пример: '00KPG73AA001' -> '00KPG'; '10KBA10AA005' -> 'KBA'; '11JNB50AA002' -> 'JNB50'.
    Выбирается наиболее специфичный (наиболее длинный) совпадающий код.
    """
    raw = (kks_code or "").strip().upper()
    if len(raw) < 3 or not systems:
        return None

    m = _KKS_UNIT_PREFIX_RE.match(raw)
    body = m.group(2) if m else raw

    best_id: int | None = None
    best_score: tuple[int, int] = (0, 0)  # (длина кода, точное совпадение с префиксом блока)

    for s in systems:
        code = (s.code or "").strip().upper()
        if len(code) < 2:
            continue
        if raw.startswith(code):
            score = (len(code), 2)
            if score > best_score:
                best_score = score
                best_id = s.id
        elif body.startswith(code):
            score = (len(code), 1)
            if score > best_score:
                best_score = score
                best_id = s.id

    return best_id