from __future__ import annotations

import copy
import re

from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.doc_registry import doc_registry
from app.db.models import (
    Equipment,
    Organization,
    Signer,
    Document,
    DocumentVersion,
    DocumentEquipment,
    ProjectEquipment,
    ProjectSystem,
)


def _str_or_empty(val: Any) -> str:
    return "" if val is None else str(val)


def _clean_flat_dict(d: dict[str, Any]) -> dict[str, Any]:
    return {k: ("" if v is None else v) for k, v in d.items()}


class ContextAssembler:
    def __init__(self, db: Session) -> None:
        self.db = db

    def build_raw_context(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
    ) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        """Собирает объединённый контекст до валидации и возвращает (resolved_raw, spec, raw_user_json)."""
        doc = self._load_document(document_id)
        version = self._resolve_version(doc, version_id)
        spec = doc_registry.get(doc.doc_type)

        effective_org_id = (
            issuing_org_override_id
            or doc.issuing_org_override_id
            or doc.project.issuing_org_id
        )

        company_block = self._build_company_block(doc, effective_org_id)
        metadata_block = self._build_metadata_block(
            doc, version, spec,
            master_title_override=master_title_override,
            language_override=language_override,
        )
        unit_block = self._build_unit_block(doc)

        raw_user_json = version.user_content_json or {}
        user_content = copy.deepcopy(raw_user_json)

        user_meta = user_content.pop("metadata", None)
        merged_metadata = _clean_flat_dict({
            **metadata_block,
            **(user_meta if isinstance(user_meta, dict) else {}),
        })
        if master_title_override:
            merged_metadata["master_title"] = master_title_override
        if language_override:
            merged_metadata["language"] = language_override

        user_comp = user_content.pop("company", None)
        merged_company = _clean_flat_dict({
            **company_block,
            **(user_comp if isinstance(user_comp, dict) else {}),
        })

        user_unit = user_content.pop("unit", None)
        merged_unit = _clean_flat_dict({
            **unit_block,
            **(user_unit if isinstance(user_unit, dict) else {}),
        })

        passport_params = user_content.pop("passport_params", None)
        if isinstance(passport_params, dict) and isinstance(merged_unit, dict):
            _ALLOWED_PASSPORT_UNIT_KEYS = {
                "product_name_2_rus", "product_name_2_eng",
                "warranty_text_rus", "warranty_text_eng",
                "manual_code", "rr1_code", "rr2_code",
                "sb_code", "tz_code", "climate", "placement", "atmosphere",
            }
            for pk, pv in passport_params.items():
                if pk in _ALLOWED_PASSPORT_UNIT_KEYS and pv not in (None, ""):
                    merged_unit[pk] = pv

        manual_params = user_content.pop("manual_params", None)
        if isinstance(manual_params, dict) and isinstance(merged_unit, dict):
            for mk in ("product_name_2_rus", "product_name_2_eng"):
                mv = manual_params.get(mk)
                if mv not in (None, ""):
                    merged_unit[mk] = mv

        # Если пользователь записал в metadata/company/unit не словарь — сохраняем как есть,
        # чтобы валидатор контракта указал точную ошибку типа
        if user_meta is not None and not isinstance(user_meta, dict):
            merged_metadata = user_meta
        if user_comp is not None and not isinstance(user_comp, dict):
            merged_company = user_comp
        if user_unit is not None and not isinstance(user_unit, dict):
            merged_unit = user_unit

        if isinstance(merged_company, dict) and isinstance(merged_unit, dict):
            if not merged_company.get("okpd_code") and merged_unit.get("_okpd_code"):
                merged_company["okpd_code"] = merged_unit["_okpd_code"]
            merged_unit.pop("_okpd_code", None)

        revision_history = self._build_revision_history(doc)

        resolved_raw: dict[str, Any] = {
            "metadata": merged_metadata,
            "company": merged_company,
            "unit": merged_unit,
            **user_content,
            "revision_history": revision_history,
        }

        resolved_raw.setdefault("revision_sheet", True)
        if doc.doc_type in ("passport", "manual", "rk", "rs", "tk", "ts"):
            resolved_raw.setdefault("contents", True)
        else:
            resolved_raw.setdefault("contents", False)

        # Автоактивация сборочных таблиц ремонтных ведомостей
        if doc.doc_type in ("zik", "zis"):
            resolved_raw.setdefault("zik_repair", True)
        elif doc.doc_type in ("zk", "zs"):
            resolved_raw.setdefault("zk_repair", True)
        elif doc.doc_type in ("mk", "ms"):
            resolved_raw.setdefault("mk_repair", True)
        elif doc.doc_type in ("vrk", "vrs"):
            resolved_raw.setdefault("repair_docs", True)
        elif doc.doc_type == "ve":
            resolved_raw.setdefault("ve", True)


        if doc.doc_type == "passport":
            for sec_flag in ("warranties", "preservation", "packing", "deviations", "conclusion", "disposal"):
                resolved_raw.setdefault(sec_flag, True)

        if doc.doc_type == "toir" and not resolved_raw.get("toir_po") and isinstance(merged_unit, dict):
            eq_rus = merged_unit.get("equipment_table_rus") or []
            eq_eng = merged_unit.get("equipment_table_eng") or []
            if eq_rus:
                resolved_raw["toir_po"] = {
                    "po_data": {
                        "rus": eq_rus,
                        "eng": eq_eng,
                    }
                }

        return resolved_raw, spec, raw_user_json

    def assemble(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        resolved_raw, spec, _ = self.build_raw_context(
            document_id,
            version_id,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
        )
        prepared = self._validate_and_adapt(resolved_raw, spec)
        return resolved_raw, prepared

    def _load_document(self, document_id: int) -> Document:
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .options(
                selectinload(Document.project),
                selectinload(Document.versions),
                selectinload(Document.revisions),
                selectinload(Document.equipment_links)
                .selectinload(DocumentEquipment.project_equipment)
                .selectinload(ProjectEquipment.equipment)
                .selectinload(Equipment.manufacturer),
                selectinload(Document.equipment_links)
                .selectinload(DocumentEquipment.project_equipment)
                .selectinload(ProjectEquipment.system)
                .selectinload(ProjectSystem.parent),
            )
        )
        doc = self.db.scalar(stmt)
        if not doc:
            raise ValueError(f"Документ id={document_id} не найден в БД.")
        return doc

    def _resolve_version(self, doc: Document, version_id: int | None) -> DocumentVersion:
        if version_id is not None:
            for v in doc.versions:
                if v.id == version_id:
                    return v
            raise ValueError(f"Версия id={version_id} не принадлежит документу id={doc.id}.")
        if doc.current_version_id:
            for v in doc.versions:
                if v.id == doc.current_version_id:
                    return v
        if doc.versions:
            return doc.versions[-1]
        raise ValueError(f"У документа id={doc.id} нет ни одной версии.")

    def _build_company_block(self, doc: Document, effective_org_id: int | None) -> dict[str, Any]:
        org = self.db.get(Organization, effective_org_id) if effective_org_id else None
        if not org:
            org = (
                self.db.scalar(
                    select(Organization).where(
                        Organization.is_issuer.is_(True),
                        Organization.is_default_issuer.is_(True),
                    )
                )
                or self.db.scalar(select(Organization).where(Organization.is_issuer.is_(True)))
            )

        # Сначала ищем дефолтных подписантов конкретной выпускающей организации, затем глобальных
        signers: list[Signer] = []
        if org:
            signers = list(
                self.db.scalars(
                    select(Signer).where(
                        Signer.organization_id == org.id,
                        Signer.is_default_for_role.is_(True),
                    )
                ).all()
            )
        if not signers:
            signers = list(
                self.db.scalars(
                    select(Signer).where(
                        Signer.organization_id.is_(None),
                        Signer.is_default_for_role.is_(True),
                    )
                ).all()
            )
        by_role = {s.role: s for s in signers}

        designer = by_role.get("designer")
        inspector = by_role.get("inspector")
        approver = by_role.get("approver")

        block = {
            "okpd_code": "",
            "company_full_name_rus": org.full_name_rus if org else "",
            "company_full_name_eng": org.full_name_eng if org else "",
            "company_short_name_rus": (org.short_name_rus or org.full_name_rus) if org else "",
            "company_short_name_eng": (org.short_name_eng or org.full_name_eng) if org else "",
            "designer_rus": designer.last_name_rus if designer else "",
            "designer_eng": designer.last_name_eng if designer else "",
            "inspector_rus": inspector.last_name_rus if inspector else "",
            "inspector_eng": inspector.last_name_eng if inspector else "",
            "approver_rus": approver.last_name_rus if approver else "",
            "approver_eng": approver.last_name_eng if approver else "",
            "approve_date": "",
            "inspection_date": "",
            "design_date": "",
            "registration_date": "",
            "inv_num": _str_or_empty(doc.inv_num),
        }

        project_company = (doc.project.extra_config or {}).get("company_overrides")
        if isinstance(project_company, dict):
            block.update({k: v for k, v in project_company.items() if v is not None})
        return block

    def _build_metadata_block(
        self,
        doc: Document,
        version: DocumentVersion,
        spec,
        *,
        master_title_override: str | None = None,
        language_override: str | None = None,
    ) -> dict[str, Any]:
        project = doc.project
        return {
            "type": doc.doc_type,
            "document_name_rus": doc.title_rus or spec.default_name_rus,
            "document_name_eng": doc.title_eng or spec.default_name_eng,
            "document_designation": doc.designation,
            "document_kks": doc.document_kks,
            "master_title": master_title_override or doc.master_title_override or project.master_title or "base",
            "language": language_override or doc.language_override or project.language or "rus-eng",
            "version_num": version.version_num,
            "revision_num": version.revision_num,
        }

    def _build_unit_block(self, doc: Document) -> dict[str, Any]:
        """Собирает блок unit из всех привязанных позиций ProjectEquipment (включая групповые документы)."""
        links = sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id))
        if not links:
            return {
                "kks_code": [],
                "product_name_rus": doc.title_rus,
                "product_name_eng": doc.title_eng,
                "kd_designation_rus": "",
                "kd_designation_eng": "",
                "product_brand": "",
                "product_model": "",
                "product_system_code": "",
                "product_system_rus": "",
                "product_system_eng": "",
                "product_system_group_rus": "",
                "product_system_group_eng": "",
                "product_building_rus": doc.project.plant_name_rus,
                "product_building_eng": doc.project.plant_name_eng,
                "manufacturer_rus": "",
                "manufacturer_eng": "",
                "supplier_rus": "",
                "supplier_eng": "",
                "organization_info_rus": "",
                "organization_info_eng": "",
                "equipment_table_rus": [],
                "equipment_table_eng": [],
            }

        names_rus: list[str] = []
        names_eng: list[str] = []
        kd_list: list[str] = []
        brands: list[str] = []
        models: list[str] = []
        kks_codes: list[str] = []
        sys_codes: list[str] = []
        sys_rus_list: list[str] = []
        sys_eng_list: list[str] = []
        group_rus_list: list[str] = []
        group_eng_list: list[str] = []
        bld_rus_list: list[str] = []
        bld_eng_list: list[str] = []
        mfr_rus_list: list[str] = []
        mfr_eng_list: list[str] = []
        sup_rus_list: list[str] = []
        sup_eng_list: list[str] = []
        okpd_codes: list[str] = []
        eq_groups: dict[tuple[str, str], dict[str, Any]] = {}

        for lnk in links:
            pe = lnk.project_equipment
            eq = pe.equipment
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

            # Группировка по типоразмерам КД для таблиц перечня оборудования (напр., Раздел 3 ТОиР)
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

            # Цепочка иерархии систем (подсистема -> система -> класс)
            chain: list[ProjectSystem] = []
            curr = pe.system
            visited: set[int] = set()
            while curr is not None and curr.id not in visited:
                visited.add(curr.id)
                chain.append(curr)
                curr = curr.parent

            if chain:
                leaf = chain[0]
                if leaf.code:
                    sys_codes.append(leaf.code.strip())
                if leaf.name_rus:
                    sys_rus_list.append(leaf.name_rus.strip())
                if leaf.name_eng:
                    sys_eng_list.append(leaf.name_eng.strip())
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

        def _uniq_join(items: list[str], sep: str = ", ") -> str:
            return sep.join(dict.fromkeys(x for x in items if x))

        kd_joined = _uniq_join(kd_list)
        mfr_rus = _uniq_join(mfr_rus_list)
        mfr_eng = _uniq_join(mfr_eng_list)
        sup_rus = _uniq_join(sup_rus_list)
        sup_eng = _uniq_join(sup_eng_list)

        org_parts_rus = []
        org_parts_eng = []
        if mfr_rus:
            org_parts_rus.append(f"Изготовитель оборудования: {mfr_rus}.")
        if sup_rus:
            org_parts_rus.append(f"Поставщик: {sup_rus}.")
        if mfr_eng:
            org_parts_eng.append(f"Equipment manufacturer: {mfr_eng}.")
        if sup_eng:
            org_parts_eng.append(f"Supplier: {sup_eng}.")

        equipment_table_rus = [
            [g["name_rus"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"]
            for g in eq_groups.values()
        ]
        equipment_table_eng = [
            [g["name_eng"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"]
            for g in eq_groups.values()
        ]

        # Паспортные реквизиты из default_specs, climate_execution и связанных документов РЭ
        tz_codes: list[str] = []
        sb_codes: list[str] = []
        rr1_codes: list[str] = []
        rr2_codes: list[str] = []
        climate_vals: list[str] = []

        for lnk in links:
            pe = lnk.project_equipment
            eq = pe.equipment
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

        # Разбор строки вида "Кат. 4 / Атм. II" -> climate, placement, atmosphere (ГОСТ 15150)
        climate_str = "УХЛ"
        placement_str = "4"
        atmosphere_str = "II"
        if climate_vals:
            c_raw = climate_vals[0]
            m_pl = re.search(r"Кат\.?\s*([0-9.,]+)", c_raw, flags=re.IGNORECASE)
            m_at = re.search(r"Атм\.?\s*([IVX]+|\d+)", c_raw, flags=re.IGNORECASE)
            if m_pl:
                placement_str = m_pl.group(1)
            if m_at:
                atmosphere_str = m_at.group(1)
            if placement_str == "1" and atmosphere_str == "III":
                climate_str = "Т"

        # Автопоиск обозначения РЭ по тому же оборудованию в проекте
        manual_code = ""
        pe_ids = {lnk.project_equipment_id for lnk in links}
        if pe_ids:
            manual_doc = self.db.scalar(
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
            if manual_doc and manual_doc.designation:
                manual_code = manual_doc.designation.strip()

        prod_name_rus = _uniq_join(names_rus) or doc.title_rus
        prod_name_eng = _uniq_join(names_eng) or doc.title_eng

        return {
            "kks_code": list(dict.fromkeys(kks_codes)),
            "product_name_rus": _uniq_join(names_rus) or doc.title_rus,
            "product_name_eng": _uniq_join(names_eng) or doc.title_eng,
            "kd_designation_rus": kd_joined,
            "kd_designation_eng": kd_joined,
            "product_brand": _uniq_join(brands),
            "product_model": _uniq_join(models),
            "product_system_code": _uniq_join(sys_codes),
            "product_system_rus": _uniq_join(sys_rus_list),
            "product_system_eng": _uniq_join(sys_eng_list),
            "product_system_group_rus": _uniq_join(group_rus_list),
            "product_system_group_eng": _uniq_join(group_eng_list),
            "product_building_rus": _uniq_join(bld_rus_list) or doc.project.plant_name_rus,
            "product_building_eng": _uniq_join(bld_eng_list) or doc.project.plant_name_eng,
            "manufacturer_rus": mfr_rus,
            "manufacturer_eng": mfr_eng,
            "supplier_rus": sup_rus,
            "supplier_eng": sup_eng,
            "organization_info_rus": " ".join(org_parts_rus),
            "organization_info_eng": " ".join(org_parts_eng),
            "equipment_table_rus": equipment_table_rus,
            "equipment_table_eng": equipment_table_eng,
            "_okpd_code": (okpd_codes[0] if okpd_codes else ""),
            "product_name_2_rus": (prod_name_rus.lower() if prod_name_rus else ""),
            "product_name_2_eng": (prod_name_eng.lower() if prod_name_eng else ""),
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

    def _build_revision_history(self, doc: Document) -> list[dict[str, Any]]:
        return [
            {
                "rev_label": r.rev_label,
                "sheets_changed": r.sheets_changed,
                "sheets_replaced": r.sheets_replaced,
                "sheets_new": r.sheets_new,
                "sheets_annulled": r.sheets_annulled,
                "total_sheets": r.total_sheets or "",
                "doc_number": r.doc_number,
                "incoming_doc": r.incoming_doc,
                "signer_name": r.signer_name,
                "rev_date": r.rev_date,
            }
            for r in sorted(doc.revisions, key=lambda x: x.id)
        ]

    def _validate_and_adapt(self, raw_data: dict[str, Any], spec) -> dict[str, Any]:
        data = copy.deepcopy(raw_data)
        if spec.schema_cls is not None:
            data = spec.schema_cls.model_validate(data).model_dump()
        prepared = spec.adapter_fn(data)
        unit = prepared.setdefault("unit", {})
        kks_val = unit.get("kks_code")
        if not kks_val:
            unit["kks_code"] = []
        elif isinstance(kks_val, str):
            unit["kks_code"] = [k.strip() for k in kks_val.split(",") if k.strip()]
        return prepared