from __future__ import annotations

from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    DocumentEquipment,
    Project,
    ProjectEquipment,
    ProjectSystem,
)


def _serialize_pe_item(pe: ProjectEquipment, *, orphan_system: bool = False) -> dict[str, Any]:
    eq = pe.equipment
    active_docs = [
        lnk.document
        for lnk in pe.document_links
        if lnk.document is not None and lnk.document.deleted_at is None
    ]
    return {
        "project_equipment_id": pe.id,
        "equipment_id": pe.equipment_id,
        "kks_code": pe.kks_code or "",
        "equipment_name_rus": eq.name_rus if eq else f"Изделие #{pe.equipment_id}",
        "equipment_name_eng": eq.name_eng if eq else "",
        "kd_designation": (eq.kd_designation or "") if eq else "",
        "brand": (eq.brand or "") if eq else "",
        "model": (eq.model or "") if eq else "",
        "safety_class": pe.safety_class or "",
        "seismic_category": pe.seismic_category or "",
        "pnae_group": pe.pnae_group or "",
        "docs_count": len(active_docs),
        "doc_types": sorted({d.doc_type for d in active_docs}),
        "orphan_system": orphan_system,
    }


def _group_equipment_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Группирует позиции оборудования одного узла по типоразмеру (equipment_id)."""
    groups: dict[int, dict[str, Any]] = {}
    for it in items:
        eq_id = it["equipment_id"]
        if eq_id not in groups:
            groups[eq_id] = {
                "equipment_id": eq_id,
                "name_rus": it["equipment_name_rus"],
                "kd_designation": it["kd_designation"],
                "brand": it["brand"],
                "model": it["model"],
                "kks_items": [],
                "project_equipment_ids": [],
                "docs_count": 0,
                "doc_types": set(),
                "has_orphan_system": False,
            }
        grp = groups[eq_id]
        grp["project_equipment_ids"].append(it["project_equipment_id"])
        grp["kks_items"].append({
            "project_equipment_id": it["project_equipment_id"],
            "kks_code": it["kks_code"],
            "docs_count": it["docs_count"],
        })
        grp["docs_count"] += it["docs_count"]
        grp["doc_types"].update(it["doc_types"])
        if it["orphan_system"]:
            grp["has_orphan_system"] = True

    result = []
    for grp in groups.values():
        result.append({
            **grp,
            "count": len(grp["project_equipment_ids"]),
            "doc_types": sorted(grp["doc_types"]),
        })
    result.sort(key=lambda g: (g["kd_designation"], g["name_rus"]))
    return result


def build_project_structure_graph(db: Session, project_id: int) -> dict[str, Any]:
    """
    Строит иерархическое дерево структуры проекта (Проект -> Системы -> Подсистемы -> Оборудование)
    с поддержкой оборудования на верхнем уровне проекта (system_id=None) и на любом уровне вложенности.
    """
    proj = db.get(Project, project_id)
    if not proj:
        raise ValueError(f"Проект id={project_id} не найден.")

    systems = list(
        db.scalars(
            select(ProjectSystem)
            .where(
                ProjectSystem.project_id == project_id,
                ProjectSystem.deleted_at.is_(None),
            )
            .order_by(ProjectSystem.code.asc(), ProjectSystem.id.asc())
        ).all()
    )
    active_sys_ids = {s.id for s in systems}

    pe_rows = list(
        db.scalars(
            select(ProjectEquipment)
            .where(
                ProjectEquipment.project_id == project_id,
                ProjectEquipment.deleted_at.is_(None),
            )
            .options(
                selectinload(ProjectEquipment.equipment),
                selectinload(ProjectEquipment.document_links).selectinload(DocumentEquipment.document),
            )
            .order_by(ProjectEquipment.kks_code.asc(), ProjectEquipment.id.asc())
        ).all()
    )

    # Распределяем оборудование по системам; позиции с system_id=None или удалённой системой -> на корень
    root_equipment_raw: list[dict[str, Any]] = []
    eq_by_sys: dict[int, list[dict[str, Any]]] = {}

    for pe in pe_rows:
        if pe.system_id is not None and pe.system_id in active_sys_ids:
            eq_by_sys.setdefault(pe.system_id, []).append(_serialize_pe_item(pe, orphan_system=False))
        else:
            is_orphan = pe.system_id is not None and pe.system_id not in active_sys_ids
            root_equipment_raw.append(_serialize_pe_item(pe, orphan_system=is_orphan))

    # Строим дерево систем (если у подсистемы удалён родитель, поднимаем её в корень)
    children_by_parent: dict[int | None, list[ProjectSystem]] = {}
    for s in systems:
        parent_key = s.parent_id if (s.parent_id in active_sys_ids) else None
        children_by_parent.setdefault(parent_key, []).append(s)

    visited: set[int] = set()

    def _build_sys_node(sys_obj: ProjectSystem, depth: int) -> dict[str, Any]:
        visited.add(sys_obj.id)
        sub_nodes = [
            _build_sys_node(ch, depth + 1)
            for ch in children_by_parent.get(sys_obj.id, [])
            if ch.id not in visited
        ]
        direct_eq = eq_by_sys.get(sys_obj.id, [])
        grouped_eq = _group_equipment_items(direct_eq)
        total_eq_in_subtree = len(direct_eq) + sum(sn["total_equipment_count"] for sn in sub_nodes)

        return {
            "id": sys_obj.id,
            "node_id": f"sys_{sys_obj.id}",
            "kind": "system",
            "parent_id": sys_obj.parent_id if sys_obj.parent_id in active_sys_ids else None,
            "depth": depth,
            "code": sys_obj.code,
            "name_rus": sys_obj.name_rus,
            "name_eng": sys_obj.name_eng or "",
            "building_rus": sys_obj.building_rus or "",
            "building_eng": sys_obj.building_eng or "",
            "equipment_items": direct_eq,
            "equipment_groups": grouped_eq,
            "direct_equipment_count": len(direct_eq),
            "total_equipment_count": total_eq_in_subtree,
            "subsystems": sub_nodes,
        }

    root_systems = [
        _build_sys_node(s, 1)
        for s in children_by_parent.get(None, [])
        if s.id not in visited
    ]

    return {
        "project": {
            "id": proj.id,
            "node_id": f"proj_{proj.id}",
            "kind": "project",
            "code": proj.code,
            "name": proj.name,
            "plant_name_rus": proj.plant_name_rus or "",
            "master_title": proj.master_title,
            "language": proj.language,
            "is_deleted": proj.is_deleted,
        },
        "root_equipment_items": root_equipment_raw,
        "root_equipment_groups": _group_equipment_items(root_equipment_raw),
        "systems": root_systems,
        "stats": {
            "systems_count": len(systems),
            "equipment_positions_count": len(pe_rows),
            "root_equipment_count": len(root_equipment_raw),
        },
    }
