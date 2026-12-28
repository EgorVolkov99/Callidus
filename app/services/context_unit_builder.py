from __future__ import annotations

import copy
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentEquipment, ProjectSystem
from app.domain.context_policy import resolve_title_systems

_SSOT_DATA_KEYS = ("identity", "technical_data", "specifications", "materials", "spare_parts", "repair_materials", "tools", "welds", "valves", "delivery_set")


def _uniq_join(items: list[str], sep: str = ", ") -> str:
    return sep.join(dict.fromkeys(x for x in items if x))


def _merge_nested_dicts(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge_nested_dicts(out[k], v)
        elif v not in (None, ""):
            out[k] = copy.deepcopy(v)
    return out


def _extract_climate(climate_vals: list[str]) -> tuple[str, str, str]:
    climate_str, placement_str, atmosphere_str = "УХЛ", "4", "II"
    if not climate_vals:
        return climate_str, placement_str, atmosphere_str
    c_raw = climate_vals[0]
    m_pl = re.search(r"Кат\.?\s*([0-9.,]+)", c_raw, flags=re.IGNORECASE)
    m_at = re.search(r"Атм\.?\s*([IVX]+|\d+)", c_raw, flags=re.IGNORECASE)
    if m_pl:
        placement_str = m_pl.group(1)
    if m_at:
        atmosphere_str = m_at.group(1)
    if placement_str == "1" and atmosphere_str == "III":
        climate_str = "Т"
    return climate_str, placement_str, atmosphere_str


def _find_linked_manual_code(db: Session, doc: Document, pe_ids: set[int]) -> str:
    if not pe_ids:
        return ""
    manual_doc = db.scalar(
        select(Document)
        .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
        .where(
            Document.project_id == doc.project_id,
            Document.doc_type == "manual",
            Document.deleted_at.is_(None),
            DocumentEquipment.project_equipment_id.in_(pe_ids),
        )
        .limit(1)
    )
    return manual_doc.designation.strip() if (manual_doc and manual_doc.designation) else ""


def build_unit_block_with_sources(
    db: Session,
    doc: Document,
) -> tuple[dict[str, Any], dict[str, str]]:
    """
    Собирает канонический блок `unit` из Equipment + ProjectEquipment (включая ssot_data,
    ssot_overrides и serial_number) и возвращает карту источников SSOT.
    """
    links = sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id))
    plant_rus = doc.project.plant_name_rus if doc.project else ""
    plant_eng = doc.project.plant_name_eng if doc.project else ""
    sources: dict[str, str] = {}

    if not links:
        sys_info = resolve_title_systems(doc, [])
        sources["unit"] = f"document:{doc.id}"
        return {
            "kks_code": [],
            "serial_number": "",
            "serial_numbers": [],
            "product_name_rus": doc.title_rus,
            "product_name_eng": doc.title_eng,
            "product_name_2_rus": (doc.title_rus or "").lower(),
            "product_name_2_eng": (doc.title_eng or "").lower(),
            "kd_designation_rus": "",
            "kd_designation_eng": "",
            "product_brand": "",
            "product_model": "",
            **sys_info,
            "product_system_group_rus": "",
            "product_system_group_eng": "",
            "product_building_rus": plant_rus,
            "product_building_eng": plant_eng,
            "manufacturer_rus": "",
            "manufacturer_eng": "",
            "supplier_rus": "",
            "supplier_eng": "",
            "organization_info_rus": "",
            "organization_info_eng": "",
            "equipment_table_rus": [],
            "equipment_table_eng": [],
            "climate": "УХЛ",
            "placement": "4",
            "atmosphere": "II",
            "tz_code": "",
            "sb_code": "",
            "rr1_code": "",
            "rr2_code": "",
            "manual_code": "",
            "warranty_text_rus": "_____ лет",
            "warranty_text_eng": "_____ years",
        }, sources

    names_rus, names_eng, kd_list, brands, models, kks_codes, serial_nums = [], [], [], [], [], [], []
    group_rus_list, group_eng_list, bld_rus_list, bld_eng_list = [], [], [], []
    mfr_rus_list, mfr_eng_list, sup_rus_list, sup_eng_list, okpd_codes = [], [], [], [], []
    tz_codes, sb_codes, rr1_codes, rr2_codes, climate_vals = [], [], [], [], []
    system_chains: list[list[ProjectSystem]] = []
    eq_groups: dict[tuple[str, str], dict[str, Any]] = {}
    eq_ids: list[int] = []
    pe_ids_ordered: list[int] = []
    merged_ssot_extra: dict[str, Any] = {}

    for lnk in links:
        pe = lnk.project_equipment
        eq = pe.equipment
        eq_ids.append(eq.id)
        pe_ids_ordered.append(pe.id)

        if eq.name_rus:
            names_rus.append(eq.name_rus.strip())
        if eq.name_eng:
            names_eng.append(eq.name_eng.strip())
        if eq.kd_designation:
            kd_list.append(eq.kd_designation.strip())
        if eq.brand:
            brands.append(eq.brand.strip())
        if eq.model:
            models.append(eq.model.strip())
        if eq.okpd_code:
            okpd_codes.append(eq.okpd_code.strip())
        if pe.kks_code:
            kks_codes.append(pe.kks_code.strip())
        if getattr(pe, "serial_number", ""):
            serial_nums.append(str(pe.serial_number).strip())

        eq_ssot = getattr(eq, "ssot_data", None)
        if isinstance(eq_ssot, dict) and eq_ssot:
            merged_ssot_extra = _merge_nested_dicts(merged_ssot_extra, eq_ssot)
            for k in eq_ssot:
                sources[f"unit.{k}"] = f"equipment:{eq.id}"

        pe_ssot = getattr(pe, "ssot_overrides", None)
        if isinstance(pe_ssot, dict) and pe_ssot:
            merged_ssot_extra = _merge_nested_dicts(merged_ssot_extra, pe_ssot)
            for k in pe_ssot:
                sources[f"unit.{k}"] = f"project_equipment:{pe.id}"

        grp_key = (eq.kd_designation or f"#{eq.id}", eq.name_rus or "")
        grp = eq_groups.setdefault(grp_key, {
            "name_rus": f"{eq.name_rus} ({eq.model})" if eq.model else (eq.name_rus or ""),
            "name_eng": (
                f"{eq.name_eng} ({eq.model})"
                if (eq.name_eng and eq.model)
                else (eq.name_eng or eq.name_rus or "")
            ),
            "kd": eq.kd_designation or "—",
            "count": 0,
            "kks": [],
        })
        grp["count"] += 1
        if pe.kks_code and pe.kks_code.strip() not in grp["kks"]:
            grp["kks"].append(pe.kks_code.strip())

        if eq.manufacturer:
            mfr_rus_list.append(eq.manufacturer.full_name_rus)
            if eq.manufacturer.full_name_eng:
                mfr_eng_list.append(eq.manufacturer.full_name_eng)
        if eq.supplier:
            sup_rus_list.append(eq.supplier.full_name_rus)
            if eq.supplier.full_name_eng:
                sup_eng_list.append(eq.supplier.full_name_eng)

        specs = eq.default_specs or {}
        if specs.get("tz_doc"):
            tz_codes.append(str(specs["tz_doc"]).strip())
        if eq.kd_designation:
            sb_codes.append(f"{eq.kd_designation.strip()} СБ")
        elif specs.get("aku_drawing"):
            sb_codes.append(str(specs["aku_drawing"]).strip())
        if specs.get("rr1_code"):
            rr1_codes.append(str(specs["rr1_code"]).strip())
        if specs.get("rr2_code"):
            rr2_codes.append(str(specs["rr2_code"]).strip())
        if pe.climate_execution:
            climate_vals.append(pe.climate_execution.strip())

        chain: list[ProjectSystem] = []
        curr = pe.system
        visited: set[int] = set()
        while curr is not None and curr.id not in visited:
            visited.add(curr.id)
            chain.append(curr)
            curr = curr.parent
        if chain:
            system_chains.append(chain)
            if len(chain) > 1:
                if chain[1].name_rus:
                    group_rus_list.append(chain[1].name_rus.strip())
                if chain[1].name_eng:
                    group_eng_list.append(chain[1].name_eng.strip())
            b_rus = next((s.building_rus for s in chain if s.building_rus), "")
            b_eng = next((s.building_eng for s in chain if s.building_eng), "")
            if b_rus:
                bld_rus_list.append(b_rus.strip())
            if b_eng:
                bld_eng_list.append(b_eng.strip())

    sys_info = resolve_title_systems(doc, system_chains)
    kd_joined = _uniq_join(kd_list)
    mfr_rus, mfr_eng = _uniq_join(mfr_rus_list), _uniq_join(mfr_eng_list)
    sup_rus, sup_eng = _uniq_join(sup_rus_list), _uniq_join(sup_eng_list)
    org_parts_rus = (
        ([f"Изготовитель оборудования: {mfr_rus}."] if mfr_rus else [])
        + ([f"Поставщик: {sup_rus}."] if sup_rus else [])
    )
    org_parts_eng = (
        ([f"Equipment manufacturer: {mfr_eng}."] if mfr_eng else [])
        + ([f"Supplier: {sup_eng}."] if sup_eng else [])
    )
    climate_str, placement_str, atmosphere_str = _extract_climate(climate_vals)
    manual_code = _find_linked_manual_code(db, doc, set(pe_ids_ordered))
    prod_name_rus = _uniq_join(names_rus) or doc.title_rus
    prod_name_eng = _uniq_join(names_eng) or doc.title_eng
    unique_serials = list(dict.fromkeys(serial_nums))

    sources["unit"] = f"equipment:{','.join(str(x) for x in dict.fromkeys(eq_ids))}"
    sources["unit.kks_code"] = f"project_equipment:{','.join(str(x) for x in pe_ids_ordered)}"

    unit_block: dict[str, Any] = {
        "kks_code": list(dict.fromkeys(kks_codes)),
        "serial_number": ", ".join(unique_serials),
        "serial_numbers": unique_serials,
        "product_name_rus": prod_name_rus,
        "product_name_eng": prod_name_eng,
        "product_name_2_rus": (prod_name_rus.lower() if prod_name_rus else ""),
        "product_name_2_eng": (prod_name_eng.lower() if prod_name_eng else ""),
        "kd_designation_rus": kd_joined,
        "kd_designation_eng": kd_joined,
        "product_brand": _uniq_join(brands),
        "product_model": _uniq_join(models),
        **sys_info,
        "product_system_group_rus": _uniq_join(group_rus_list),
        "product_system_group_eng": _uniq_join(group_eng_list),
        "product_building_rus": _uniq_join(bld_rus_list) or plant_rus,
        "product_building_eng": _uniq_join(bld_eng_list) or plant_eng,
        "manufacturer_rus": mfr_rus,
        "manufacturer_eng": mfr_eng,
        "supplier_rus": sup_rus,
        "supplier_eng": sup_eng,
        "organization_info_rus": " ".join(org_parts_rus),
        "organization_info_eng": " ".join(org_parts_eng),
        "equipment_table_rus": [
            [g["name_rus"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"]
            for g in eq_groups.values()
        ],
        "equipment_table_eng": [
            [g["name_eng"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"]
            for g in eq_groups.values()
        ],
        "_okpd_code": (okpd_codes[0] if okpd_codes else ""),
        "climate": climate_str,
        "placement": placement_str,
        "atmosphere": atmosphere_str,
        "tz_code": _uniq_join(tz_codes),
        "sb_code": _uniq_join(sb_codes),
        "rr1_code": _uniq_join(rr1_codes),
        "rr2_code": _uniq_join(rr2_codes),
        "manual_code": manual_code,
        "warranty_text_rus": "_____ лет",
        "warranty_text_eng": "_____ years",
    }

    for extra_key, extra_val in merged_ssot_extra.items():
        if extra_key in _SSOT_DATA_KEYS or extra_key not in unit_block or not unit_block.get(extra_key):
            unit_block[extra_key] = extra_val

    return unit_block, sources
