from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from app.domain.equipment_schema_catalog import (
    MODULE_BY_KEY,
    SHARED_MODULE_KEYS,
    is_module_data_non_empty,
)


@dataclass
class EquipmentImportExtract:
    detected_format: str
    modules: dict[str, Any] = field(default_factory=dict)
    skipped_single_doc_sections: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _s(val: Any) -> str:
    return "" if val is None else str(val).strip()


def _find_basic_info_val(rows: Any, keywords: tuple[str, ...]) -> str:
    if not isinstance(rows, list):
        return ""
    for item in rows:
        if not isinstance(item, dict):
            continue
        name = _s(item.get("name")).lower()
        if any(kw in name for kw in keywords):
            val = _s(item.get("value"))
            if val and not set(val).issubset({"_", "-"}):
                return val
    return ""


def _extract_identity_from_passport(raw: dict[str, Any]) -> dict[str, Any]:
    pp = raw.get("passport_params") if isinstance(raw.get("passport_params"), dict) else {}
    bi = raw.get("basic_info") if isinstance(raw.get("basic_info"), dict) else {}
    bi_rus = bi.get("rus") if isinstance(bi.get("rus"), list) else []
    bi_eng = bi.get("eng") if isinstance(bi.get("eng"), list) else []

    out = {
        "product_name_2": {
            "rus": _s(pp.get("product_name_2_rus")),
            "eng": _s(pp.get("product_name_2_eng")),
        },
        "purpose": {
            "rus": _find_basic_info_val(bi_rus, ("назначение",)),
            "eng": _find_basic_info_val(bi_eng, ("purpose",)),
        },
        "warranty_text": {
            "rus": _s(pp.get("warranty_text_rus")),
            "eng": _s(pp.get("warranty_text_eng")),
        },
        "tz_doc": _find_basic_info_val(bi_rus, ("изготовление и поставку", "тз", "technical specification")),
        "rr1_code": _s(pp.get("rr1_code")),
        "rr2_code": _s(pp.get("rr2_code")),
        "license_info": {
            "rus": _find_basic_info_val(bi_rus, ("лиценз",)) or "—",
            "eng": _find_basic_info_val(bi_eng, ("license",)) or "—",
        },
    }
    return out


def _compose_manual_purpose(block: Any) -> str:
    if not isinstance(block, dict):
        return ""
    if _s(block.get("text")):
        return _s(block.get("text"))
    parts = []
    pname = _s(block.get("product_name"))
    purp = _s(block.get("purpose"))
    app = _s(block.get("application"))
    if pname and purp:
        parts.append(f"{pname}: {purp}")
    elif purp:
        parts.append(purp)
    if app:
        parts.append(app)
    return "; ".join(parts)


def _extract_identity_from_manual(raw: dict[str, Any]) -> dict[str, Any]:
    mp = raw.get("manual_params") if isinstance(raw.get("manual_params"), dict) else {}
    dao = raw.get("description_and_operation") if isinstance(raw.get("description_and_operation"), dict) else {}
    unit = dao.get("unit") if isinstance(dao.get("unit"), dict) else {}
    purp = unit.get("purpose") if isinstance(unit.get("purpose"), dict) else {}

    return {
        "product_name_2": {
            "rus": _s(mp.get("product_name_2_rus")),
            "eng": _s(mp.get("product_name_2_eng")),
        },
        "purpose": {
            "rus": _compose_manual_purpose(purp.get("rus")),
            "eng": _compose_manual_purpose(purp.get("eng")),
        },
        "warranty_text": {"rus": "", "eng": ""},
        "tz_doc": "",
        "rr1_code": "",
        "rr2_code": "",
        "license_info": {"rus": "—", "eng": "—"},
    }


def _extract_tools_from_manual(tools_block: Any) -> dict[str, list[dict[str, str]]] | None:
    if not isinstance(tools_block, dict):
        return None
    out: dict[str, list[dict[str, str]]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        side_obj = tools_block.get(side)
        items = side_obj.get("list") if isinstance(side_obj, dict) else None
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            out[side].append({
                "designation": "",
                "name": _s(it.get("tool")),
                "quantity": "1",
                "purpose": _s(it.get("purpose")),
                "specifications": _s(it.get("specifications")),
                "note": _s(it.get("location")),
            })
    return out if (out["rus"] or out["eng"]) else None


def _extract_consumables_from_manual(maint_block: Any) -> dict[str, list[dict[str, str]]] | None:
    if not isinstance(maint_block, dict):
        return None
    unit = maint_block.get("unit") if isinstance(maint_block.get("unit"), dict) else {}
    gen = unit.get("general_instructions") if isinstance(unit.get("general_instructions"), dict) else {}
    out: dict[str, list[dict[str, str]]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        side_obj = gen.get(side)
        flist = side_obj.get("fuel_and_lubricants_list") if isinstance(side_obj, dict) else None
        if not isinstance(flist, list):
            continue
        for entry in flist:
            txt = _s(entry)
            if txt:
                out[side].append({"designation": "", "name": txt, "rate": "", "note": ""})
    return out if (out["rus"] or out["eng"]) else None


def _normalize_dict_rows(
    block: Any,
    *,
    field_map: dict[str, tuple[str, ...]],
) -> dict[str, list[dict[str, str]]] | None:
    if not isinstance(block, dict):
        return None
    out: dict[str, list[dict[str, str]]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        rows = block.get(side)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            norm: dict[str, str] = {}
            for dst_key, src_candidates in field_map.items():
                val = ""
                for cand in src_candidates:
                    if cand in row and row[cand] not in (None, ""):
                        val = _s(row[cand])
                        break
                norm[dst_key] = val
            if any(norm.values()):
                out[side].append(norm)
    return out if (out["rus"] or out["eng"]) else None


def extract_equipment_modules_from_json(raw: dict[str, Any]) -> EquipmentImportExtract:
    """
    Автоматически определяет формат входного JSON (карточка изделия, ПС, РЭ, ЗИК, МК, ЗК)
    и извлекает только кросс-документные модули изделия (6 модулей).
    """
    if not isinstance(raw, dict):
        raise ValueError("Ожидается JSON-объект верхнего уровня {}.")

    modules: dict[str, Any] = {}
    skipped: list[str] = []
    warnings: list[str] = []

    # 1. Канонический формат карточки изделия (или обёртка {ssot_data: {...}})
    source = raw.get("ssot_data") if isinstance(raw.get("ssot_data"), dict) else raw
    is_passport = any(k in source for k in ("passport_params", "basic_info", "approval_tests", "scope_of_delivery", "main_parts"))
    is_manual = any(k in source for k in ("manual_params", "description_and_operation", "maintenance", "usage"))
    is_zik = isinstance(source.get("zik_repair_data"), dict)
    is_mk = isinstance(source.get("mk_repair_data"), dict)
    is_zk = isinstance(source.get("zk_repair_data"), dict)

    if is_passport:
        detected = "passport"
        ident = _extract_identity_from_passport(source)
        if is_module_data_non_empty("identity", ident):
            modules["identity"] = ident
        if isinstance(source.get("technical_data"), dict):
            modules["technical_data"] = copy.deepcopy(source["technical_data"])
        mparts = source.get("main_parts")
        if isinstance(mparts, dict) and isinstance(mparts.get("materials"), dict):
            modules["materials"] = copy.deepcopy(mparts["materials"])
        for single_key in ("approval_tests", "scope_of_delivery"):
            if single_key in source:
                skipped.append(single_key)
        if isinstance(mparts, dict):
            for opt_key in ("welds", "valves"):
                if opt_key in mparts:
                    skipped.append(f"main_parts.{opt_key}")

    elif is_manual:
        detected = "manual"
        ident = _extract_identity_from_manual(source)
        if is_module_data_non_empty("identity", ident):
            modules["identity"] = ident
        dao = source.get("description_and_operation") if isinstance(source.get("description_and_operation"), dict) else {}
        unit = dao.get("unit") if isinstance(dao.get("unit"), dict) else {}
        if isinstance(unit.get("specifications"), dict):
            modules["technical_data"] = copy.deepcopy(unit["specifications"])
        tools = _extract_tools_from_manual(unit.get("tools"))
        if tools:
            modules["tools"] = tools
        cons = _extract_consumables_from_manual(source.get("maintenance"))
        if cons:
            modules["repair_materials"] = cons
        for single_key in ("introduction", "usage", "current_repair", "storage", "transportation", "disposal"):
            if single_key in source:
                skipped.append(single_key)

    elif is_zik:
        detected = "zik"
        zdata = source["zik_repair_data"]
        sp = _normalize_dict_rows(
            zdata.get("spare_parts"),
            field_map={"designation": ("designation",), "name": ("name",), "quantity": ("quantity", "rate"), "note": ("note",)},
        )
        if sp:
            modules["spare_parts"] = sp
        rm = _normalize_dict_rows(
            zdata.get("materials"),
            field_map={"designation": ("designation",), "name": ("name",), "rate": ("quantity", "rate"), "note": ("note",)},
        )
        if rm:
            modules["repair_materials"] = rm
        tl = _normalize_dict_rows(
            zdata.get("tools"),
            field_map={
                "designation": ("designation",),
                "name": ("name", "tool"),
                "quantity": ("quantity",),
                "purpose": ("purpose",),
                "specifications": ("specifications",),
                "note": ("note",),
            },
        )
        acc = _normalize_dict_rows(
            zdata.get("accessories"),
            field_map={
                "designation": ("designation",),
                "name": ("name",),
                "quantity": ("quantity",),
                "purpose": ("purpose",),
                "specifications": ("specifications",),
                "note": ("note",),
            },
        )
        if tl or acc:
            merged_tools = {"rus": list((tl or {}).get("rus", [])) + list((acc or {}).get("rus", [])), "eng": list((tl or {}).get("eng", [])) + list((acc or {}).get("eng", []))}
            if merged_tools["rus"] or merged_tools["eng"]:
                modules["tools"] = merged_tools

    elif is_mk:
        detected = "mk"
        mdata = source["mk_repair_data"]
        rm = _normalize_dict_rows(
            mdata.get("materials"),
            field_map={"designation": ("designation",), "name": ("name",), "rate": ("rate", "quantity"), "note": ("note",)},
        )
        if rm:
            modules["repair_materials"] = rm

    elif is_zk:
        detected = "zk"
        zdata = source["zk_repair_data"]
        sp = _normalize_dict_rows(
            zdata.get("spare_parts"),
            field_map={"designation": ("designation",), "name": ("name",), "quantity": ("rate", "quantity"), "note": ("note",)},
        )
        if sp:
            modules["spare_parts"] = sp

    else:
        detected = "equipment_canonical"
        for key in SHARED_MODULE_KEYS:
            val = source.get(key)
            if isinstance(val, dict) and is_module_data_non_empty(key, val):
                modules[key] = copy.deepcopy(val)
        # Поддержка legacy-ключа specifications -> technical_data
        if "technical_data" not in modules and isinstance(source.get("specifications"), dict):
            if "rus" in source["specifications"] or "eng" in source["specifications"]:
                modules["technical_data"] = copy.deepcopy(source["specifications"])

    if not modules:
        warnings.append(
            "В загруженном JSON не найдено ни одного общего модуля изделия "
            "(identity, technical_data, materials, spare_parts, repair_materials, tools)."
        )

    return EquipmentImportExtract(
        detected_format=detected,
        modules=modules,
        skipped_single_doc_sections=skipped,
        warnings=warnings,
    )


def summarize_module_size(module_key: str, data: Any) -> int:
    """Возвращает число заполненных записей/строк/параметров в модуле для предпросмотра импорта."""
    if not isinstance(data, dict):
        return 0
    if module_key == "identity":
        cnt = 0
        for v in data.values():
            if isinstance(v, dict) and any(_s(x) not in ("", "—") for x in v.values()):
                cnt += 1
            elif isinstance(v, str) and v.strip() not in ("", "—"):
                cnt += 1
        return cnt
    if module_key == "technical_data":
        rus = data.get("rus") if isinstance(data.get("rus"), dict) else {}
        return sum(len(g) for g in rus.values() if isinstance(g, dict))
    if module_key == "materials":
        rus = data.get("rus") if isinstance(data.get("rus"), dict) else {}
        for arr in rus.values():
            if isinstance(arr, list):
                return len(arr)
        return 0
    if module_key in ("spare_parts", "repair_materials", "tools"):
        rus = data.get("rus") if isinstance(data.get("rus"), list) else []
        eng = data.get("eng") if isinstance(data.get("eng"), list) else []
        return max(len(rus), len(eng))
    return len(data)


def merge_equipment_modules(
    current_ssot_data: dict[str, Any] | None,
    extracted_modules: dict[str, Any],
    *,
    selected_keys: list[str] | None = None,
    mode: str = "fill_empty",
) -> tuple[dict[str, Any], list[str], list[str]]:
    """
    Объединяет извлечённые модули с текущими данными карточки изделия.
    mode:
      - 'fill_empty': записывает только отсутствующие/пустые модули (не затирает заполненные);
      - 'replace': заменяет выбранные модули новыми данными.
    Возвращает (merged_ssot_data, applied_keys, skipped_existing_keys).
    """
    merged = copy.deepcopy(current_ssot_data) if isinstance(current_ssot_data, dict) else {}
    allowed = set(selected_keys) if selected_keys else set(extracted_modules.keys())
    applied: list[str] = []
    skipped_existing: list[str] = []

    for key in SHARED_MODULE_KEYS:
        if key not in extracted_modules or key not in allowed or key not in MODULE_BY_KEY:
            continue
        incoming = extracted_modules[key]
        if not is_module_data_non_empty(key, incoming):
            continue
        has_existing = is_module_data_non_empty(key, merged.get(key))
        if mode == "fill_empty" and has_existing:
            skipped_existing.append(key)
            continue
        merged[key] = copy.deepcopy(incoming)
        applied.append(key)

    return merged, applied, skipped_existing
