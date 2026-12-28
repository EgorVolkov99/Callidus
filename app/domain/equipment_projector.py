from __future__ import annotations

import copy
from typing import Any

from app.domain.equipment_schema_catalog import is_module_data_non_empty
from app.domain.ssot_policy import normalize_doc_type


def _s(val: Any) -> str:
    return "" if val is None else str(val).strip()


def _is_empty_section(val: Any) -> bool:
    if val is None or val == "" or val == [] or val == {}:
        return True
    if isinstance(val, dict):
        return all(_is_empty_section(v) for v in val.values())
    if isinstance(val, list):
        return all(_is_empty_section(x) for x in val)
    return False


def _project_identity_to_unit(
    identity: dict[str, Any],
    unit: dict[str, Any],
    sources: dict[str, str],
    eq_source: str,
) -> None:
    p2 = identity.get("product_name_2") if isinstance(identity.get("product_name_2"), dict) else {}
    if _s(p2.get("rus")) and (not _s(unit.get("product_name_2_rus")) or _s(unit.get("product_name_2_rus")) == _s(unit.get("product_name_rus")).lower()):
        unit["product_name_2_rus"] = _s(p2["rus"])
        sources["unit.product_name_2_rus"] = eq_source
    if _s(p2.get("eng")) and (not _s(unit.get("product_name_2_eng")) or _s(unit.get("product_name_2_eng")) == _s(unit.get("product_name_eng")).lower()):
        unit["product_name_2_eng"] = _s(p2["eng"])
        sources["unit.product_name_2_eng"] = eq_source

    wt = identity.get("warranty_text") if isinstance(identity.get("warranty_text"), dict) else {}
    if _s(wt.get("rus")) and _s(unit.get("warranty_text_rus")) in ("", "_____ лет"):
        unit["warranty_text_rus"] = _s(wt["rus"])
        sources["unit.warranty_text_rus"] = eq_source
    if _s(wt.get("eng")) and _s(unit.get("warranty_text_eng")) in ("", "_____ years"):
        unit["warranty_text_eng"] = _s(wt["eng"])
        sources["unit.warranty_text_eng"] = eq_source

    for src_k, dst_k in (("tz_doc", "tz_code"), ("rr1_code", "rr1_code"), ("rr2_code", "rr2_code")):
        if _s(identity.get(src_k)) and not _s(unit.get(dst_k)):
            unit[dst_k] = _s(identity[src_k])
            sources[f"unit.{dst_k}"] = eq_source


def _map_repair_materials_to_zik(rm: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        for row in rm.get(side) or []:
            if not isinstance(row, dict):
                continue
            out[side].append({
                "designation": _s(row.get("designation")),
                "name": _s(row.get("name")),
                "quantity": _s(row.get("rate") or row.get("quantity")),
                "note": _s(row.get("note")),
            })
    return out


def _map_tools_to_zik(tools: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        for row in tools.get(side) or []:
            if not isinstance(row, dict):
                continue
            out[side].append({
                "designation": _s(row.get("designation")),
                "name": _s(row.get("name")),
                "quantity": _s(row.get("quantity")) or "1",
                "note": _s(row.get("note") or row.get("purpose")),
            })
    return out


def _map_tools_to_manual(tools: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {"rus": {"text": None, "list": []}, "eng": {"text": None, "list": []}}
    for side in ("rus", "eng"):
        default_loc = "Инструментальный ящик" if side == "rus" else "Toolbox"
        for row in tools.get(side) or []:
            if not isinstance(row, dict):
                continue
            name = _s(row.get("name"))
            desig = _s(row.get("designation"))
            tool_label = f"{name} {desig}".strip() if desig and desig not in name else name
            out[side]["list"].append({
                "tool": tool_label,
                "purpose": _s(row.get("purpose")),
                "location": _s(row.get("note")) or default_loc,
                "specifications": _s(row.get("specifications")),
            })
    return out


def _map_consumables_to_manual_list(rm: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"rus": [], "eng": []}
    for side in ("rus", "eng"):
        for row in rm.get(side) or []:
            if not isinstance(row, dict):
                continue
            name = _s(row.get("name"))
            desig = _s(row.get("designation"))
            if name and desig:
                out[side].append(f"{name} {desig}")
            elif name:
                out[side].append(name)
    return out


def project_equipment_modules_to_context(
    *,
    doc_type: str,
    resolved_context: dict[str, Any],
    sources_used: dict[str, str],
) -> list[str]:
    """
    Неразрушающе проецирует заполненные кросс-документные модули из `resolved_context['unit']`
    в пустые разделы целевого документа (ПС, РЭ, ЗИК/ЗИС, МК/МС).
    Никогда не перезаписывает уже заполненные вручную разделы документа.
    Возвращает список путей спроецированных разделов.
    """
    unit = resolved_context.get("unit")
    if not isinstance(unit, dict):
        return []

    norm_type = normalize_doc_type(doc_type)
    eq_src = sources_used.get("unit", "equipment")
    projected: list[str] = []

    identity = unit.get("identity")
    if isinstance(identity, dict) and is_module_data_non_empty("identity", identity):
        _project_identity_to_unit(identity, unit, sources_used, eq_src)
        projected.append("unit.identity")

    tech = unit.get("technical_data")
    has_tech = isinstance(tech, dict) and is_module_data_non_empty("technical_data", tech)
    mats = unit.get("materials")
    has_mats = isinstance(mats, dict) and is_module_data_non_empty("materials", mats)
    sp = unit.get("spare_parts")
    has_sp = isinstance(sp, dict) and is_module_data_non_empty("spare_parts", sp)
    rm = unit.get("repair_materials")
    has_rm = isinstance(rm, dict) and is_module_data_non_empty("repair_materials", rm)
    tools = unit.get("tools")
    has_tools = isinstance(tools, dict) and is_module_data_non_empty("tools", tools)

    if norm_type == "passport":
        if has_tech and _is_empty_section(resolved_context.get("technical_data")):
            resolved_context["technical_data"] = copy.deepcopy(tech)
            sources_used["technical_data"] = sources_used.get("unit.technical_data", eq_src)
            projected.append("technical_data")
        if has_mats:
            mp = resolved_context.setdefault("main_parts", {})
            if isinstance(mp, dict) and _is_empty_section(mp.get("materials")):
                mp["materials"] = copy.deepcopy(mats)
                sources_used["main_parts.materials"] = sources_used.get("unit.materials", eq_src)
                projected.append("main_parts.materials")

    elif norm_type == "manual":
        if has_tech:
            dao = resolved_context.setdefault("description_and_operation", {})
            if isinstance(dao, dict):
                du = dao.setdefault("unit", {})
                if isinstance(du, dict) and _is_empty_section(du.get("specifications")):
                    du["specifications"] = copy.deepcopy(tech)
                    sources_used["description_and_operation.unit.specifications"] = sources_used.get("unit.technical_data", eq_src)
                    projected.append("description_and_operation.unit.specifications")
        if has_tools:
            dao = resolved_context.setdefault("description_and_operation", {})
            if isinstance(dao, dict):
                du = dao.setdefault("unit", {})
                if isinstance(du, dict) and _is_empty_section(du.get("tools")):
                    du["tools"] = _map_tools_to_manual(tools)
                    sources_used["description_and_operation.unit.tools"] = sources_used.get("unit.tools", eq_src)
                    projected.append("description_and_operation.unit.tools")
        if has_rm:
            maint = resolved_context.get("maintenance")
            if isinstance(maint, dict) and isinstance(maint.get("unit"), dict):
                gen = maint["unit"].get("general_instructions")
                if isinstance(gen, dict):
                    mapped = _map_consumables_to_manual_list(rm)
                    changed = False
                    for side in ("rus", "eng"):
                        if isinstance(gen.get(side), dict) and _is_empty_section(gen[side].get("fuel_and_lubricants_list")) and mapped[side]:
                            gen[side]["fuel_and_lubricants_list"] = mapped[side]
                            changed = True
                    if changed:
                        sources_used["maintenance.unit.general_instructions.fuel_and_lubricants_list"] = sources_used.get("unit.repair_materials", eq_src)
                        projected.append("maintenance.unit.general_instructions.fuel_and_lubricants_list")

    elif norm_type in ("zik", "zis"):
        zdata = resolved_context.setdefault("zik_repair_data", {})
        if isinstance(zdata, dict):
            if has_sp and _is_empty_section(zdata.get("spare_parts")):
                zdata["spare_parts"] = copy.deepcopy(sp)
                sources_used["zik_repair_data.spare_parts"] = sources_used.get("unit.spare_parts", eq_src)
                projected.append("zik_repair_data.spare_parts")
            if has_rm and _is_empty_section(zdata.get("materials")):
                zdata["materials"] = _map_repair_materials_to_zik(rm)
                sources_used["zik_repair_data.materials"] = sources_used.get("unit.repair_materials", eq_src)
                projected.append("zik_repair_data.materials")
            if has_tools and _is_empty_section(zdata.get("tools")):
                zdata["tools"] = _map_tools_to_zik(tools)
                sources_used["zik_repair_data.tools"] = sources_used.get("unit.tools", eq_src)
                projected.append("zik_repair_data.tools")

    elif norm_type in ("mk", "ms"):
        mdata = resolved_context.setdefault("mk_repair_data", {})
        if isinstance(mdata, dict) and has_rm and _is_empty_section(mdata.get("materials")):
            mdata["materials"] = copy.deepcopy(rm)
            sources_used["mk_repair_data.materials"] = sources_used.get("unit.repair_materials", eq_src)
            projected.append("mk_repair_data.materials")

    return projected
