from __future__ import annotations

import copy
import re
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.doc_registry import doc_registry
from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    Equipment,
    Organization,
    ProjectEquipment,
    ProjectSystem,
    Signer,
    Task,
    TaskDocument,
)
from app.domain.context_hasher import compute_context_hash
from app.domain.context_policy import (
    EffectiveDocSettings,
    resolve_effective_settings,
    resolve_title_systems,
)


def format_stamp_date(val: Any) -> str:
    """Форматирует дату для штампов ЕСКД в формат ДД.ММ.ГГ (например, 24.12.26)."""
    if not val:
        return ""
    s = str(val).strip()
    if not s:
        return ""
    # ISO YYYY-MM-DD
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        yyyy, mm, dd = s[0:4], s[5:7], s[8:10]
        if yyyy.isdigit() and mm.isdigit() and dd.isdigit():
            return f"{dd}.{mm}.{yyyy[-2:]}"
    # Полный формат DD.MM.YYYY -> DD.MM.YY
    parts = s.split(".")
    if len(parts) == 3 and len(parts[2]) == 4 and all(p.isdigit() for p in parts):
        return f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{parts[2][-2:]}"
    return s


def _str_or_empty(val: Any) -> str:
    return "" if val is None else str(val)


def _clean_flat_dict(d: dict[str, Any]) -> dict[str, Any]:
    return {k: ("" if v is None else v) for k, v in d.items()}


def _merge_pdm_priority(db_block: dict[str, Any], user_block: Any) -> Any:
    """
    PDM-реквизиты из БД (шаблон, язык, шифр, выпускающая организация, подписанты)
    имеют приоритет над устаревшими ключами в user_content_json (фикс А12).
    Незаполненные в БД поля (например okpd_code или даты) могут дополняться из user_block.
    """
    if user_block is not None and not isinstance(user_block, dict):
        return user_block
    merged: dict[str, Any] = dict(user_block) if isinstance(user_block, dict) else {}
    for k, v in db_block.items():
        if v not in (None, "") or k not in merged:
            merged[k] = v
    return _clean_flat_dict(merged)


class ContextAssembler:
    def __init__(self, db: Session) -> None:
        self.db = db

    def resolve_settings(
        self,
        document_id: int,
        *,
        task_id: int | None = None,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
    ) -> EffectiveDocSettings:
        doc = self._load_document(document_id)
        explicit_task = self.db.get(Task, task_id) if task_id else None
        return resolve_effective_settings(
            doc,
            task=explicit_task,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
        )

    def build_raw_context(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        task_id: int | None = None,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
        strict_template: bool = False,
    ) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        """Собирает объединённый контекст до валидации и возвращает (resolved_raw, spec, raw_user_json)."""
        doc = self._load_document(document_id)
        version = self._resolve_version(doc, version_id)
        spec = doc_registry.get(doc.doc_type)

        explicit_task = self.db.get(Task, task_id) if task_id else None
        eff = resolve_effective_settings(
            doc,
            task=explicit_task,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
        )
        if strict_template and not eff.is_complete:
            missing_lbl = ", ".join(eff.missing_fields)
            raise ValueError(
                f"Для документа '{doc.designation or doc.id}' не заданы обязательные параметры оформления "
                f"({missing_lbl}). Назначьте их в проекте, задаче, карточке документа или окне генерации."
            )

        company_block = self._build_company_block(doc, eff.issuing_org_id, version)
        metadata_block = self._build_metadata_block(doc, version, spec, eff)
        unit_block = self._build_unit_block(doc)

        raw_user_json = version.user_content_json or {}
        user_content = copy.deepcopy(raw_user_json)

        user_meta = user_content.pop("metadata", None)
        merged_metadata = _merge_pdm_priority(metadata_block, user_meta)

        user_comp = user_content.pop("company", None)
        merged_company = _merge_pdm_priority(company_block, user_comp)

        user_unit = user_content.pop("unit", None)
        if user_unit is not None and not isinstance(user_unit, dict):
            merged_unit = user_unit
        else:
            merged_unit = _clean_flat_dict({
                **unit_block,
                **(user_unit if isinstance(user_unit, dict) else {}),
            })

        passport_params = user_content.pop("passport_params", None)
        if isinstance(passport_params, dict) and isinstance(merged_unit, dict):
            allowed_keys = {
                "product_name_2_rus", "product_name_2_eng",
                "warranty_text_rus", "warranty_text_eng",
                "manual_code", "rr1_code", "rr2_code",
                "sb_code", "tz_code", "climate", "placement", "atmosphere",
            }
            for pk, pv in passport_params.items():
                if pk in allowed_keys and pv not in (None, ""):
                    merged_unit[pk] = pv

        manual_params = user_content.pop("manual_params", None)
        if isinstance(manual_params, dict) and isinstance(merged_unit, dict):
            for mk in ("product_name_2_rus", "product_name_2_eng"):
                mv = manual_params.get(mk)
                if mv not in (None, ""):
                    merged_unit[mk] = mv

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

        self._apply_doc_type_defaults(doc, resolved_raw, merged_unit)
        return resolved_raw, spec, raw_user_json

    def compute_version_context_hash(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        task_id: int | None = None,
    ) -> str:
        resolved_raw, _, _ = self.build_raw_context(
            document_id, version_id, task_id=task_id, strict_template=False
        )
        return compute_context_hash(resolved_raw)

    def assemble(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        task_id: int | None = None,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
        strict_template: bool = False,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        resolved_raw, spec, _ = self.build_raw_context(
            document_id,
            version_id,
            task_id=task_id,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
            strict_template=strict_template,
        )
        prepared = self._validate_and_adapt(resolved_raw, spec)
        return resolved_raw, prepared

    @staticmethod
    def _apply_doc_type_defaults(
        doc: Document, resolved_raw: dict[str, Any], merged_unit: Any
    ) -> None:
        resolved_raw.setdefault("revision_sheet", True)
        if doc.doc_type in ("passport", "manual", "rk", "rs", "tk", "ts"):
            resolved_raw.setdefault("contents", True)
        else:
            resolved_raw.setdefault("contents", False)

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
        elif doc.doc_type == "passport":
            for sec_flag in ("warranties", "preservation", "packing", "deviations", "conclusion", "disposal"):
                resolved_raw.setdefault(sec_flag, True)
        elif doc.doc_type == "toir" and not resolved_raw.get("toir_po") and isinstance(merged_unit, dict):
            eq_rus = merged_unit.get("equipment_table_rus") or []
            eq_eng = merged_unit.get("equipment_table_eng") or []
            if eq_rus:
                resolved_raw["toir_po"] = {"po_data": {"rus": eq_rus, "eng": eq_eng}}

    def _load_document(self, document_id: int) -> Document:
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .options(
                selectinload(Document.project),
                selectinload(Document.versions),
                selectinload(Document.revisions),
                selectinload(Document.task_links).selectinload(TaskDocument.task),
                selectinload(Document.equipment_links)
                .selectinload(DocumentEquipment.project_equipment)
                .selectinload(ProjectEquipment.equipment)
                .selectinload(Equipment.manufacturer),
                selectinload(Document.equipment_links)
                .selectinload(DocumentEquipment.project_equipment)
                .selectinload(ProjectEquipment.equipment)
                .selectinload(Equipment.supplier),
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
        active_vers = [v for v in doc.versions if v.deleted_at is None]
        if version_id is not None:
            for v in active_vers:
                if v.id == version_id:
                    return v
            raise ValueError(f"Активная версия id={version_id} не найдена в документе id={doc.id}.")
        if doc.current_version_id:
            for v in active_vers:
                if v.id == doc.current_version_id:
                    return v
        if active_vers:
            return active_vers[-1]
        raise ValueError(f"У документа id={doc.id} нет ни одной активной версии.")

    def _build_company_block(
        self,
        doc: Document,
        effective_org_id: int | None,
        version: DocumentVersion | None = None,
    ) -> dict[str, Any]:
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

        # Собираем подписантов с приоритетом: по организации -> общие (organization_id IS NULL)
        by_role: dict[str, Signer] = {}
        global_signers = list(
            self.db.scalars(
                select(Signer).where(
                    Signer.organization_id.is_(None),
                    Signer.is_default_for_role.is_(True),
                )
            ).all()
        )
        for s in global_signers:
            by_role[s.role] = s

        if org:
            org_signers = list(
                self.db.scalars(
                    select(Signer).where(
                        Signer.organization_id == org.id,
                        Signer.is_default_for_role.is_(True),
                    )
                ).all()
            )
            for s in org_signers:
                by_role[s.role] = s

        designer = by_role.get("designer")
        norm_control = by_role.get("norm_control")
        inspector = by_role.get("inspector") or norm_control
        approver = by_role.get("approver")

        raw_dates = (version.signing_dates if version and isinstance(version.signing_dates, dict) else {}) or {}

        block = {
            "okpd_code": "",
            "company_full_name_rus": org.full_name_rus if org else "",
            "company_full_name_eng": org.full_name_eng if org else "",
            "company_short_name_rus": (org.short_name_rus or org.full_name_rus) if org else "",
            "company_short_name_eng": (org.short_name_eng or org.full_name_eng) if org else "",
            "designer_rus": designer.last_name_rus if designer else "",
            "designer_eng": designer.last_name_eng if designer else "",
            "designer_signature": (designer.signature_filename or "") if designer else "",
            "inspector_rus": inspector.last_name_rus if inspector else "",
            "inspector_eng": inspector.last_name_eng if inspector else "",
            "inspector_signature": (inspector.signature_filename or "") if inspector else "",
            "norm_control_rus": norm_control.last_name_rus if norm_control else "",
            "norm_control_eng": norm_control.last_name_eng if norm_control else "",
            "norm_control_signature": (norm_control.signature_filename or "") if norm_control else "",
            "approver_rus": approver.last_name_rus if approver else "",
            "approver_eng": approver.last_name_eng if approver else "",
            "approver_signature": (approver.signature_filename or "") if approver else "",
            "design_date": format_stamp_date(raw_dates.get("design_date")),
            "inspection_date": format_stamp_date(raw_dates.get("inspection_date")),
            "norm_control_date": format_stamp_date(raw_dates.get("norm_control_date") or raw_dates.get("inspection_date")),
            "approve_date": format_stamp_date(raw_dates.get("approve_date")),
            "registration_date": format_stamp_date(raw_dates.get("registration_date")),
            "inv_num": _str_or_empty(doc.inv_num),
        }

        project_company = (doc.project.extra_config or {}).get("company_overrides") if doc.project else None
        if isinstance(project_company, dict):
            block.update({k: v for k, v in project_company.items() if v is not None})
        return block

    def _build_metadata_block(
        self,
        doc: Document,
        version: DocumentVersion,
        spec: Any,
        eff: EffectiveDocSettings,
    ) -> dict[str, Any]:
        return {
            "type": doc.doc_type,
            "document_name_rus": doc.title_rus or spec.default_name_rus,
            "document_name_eng": doc.title_eng or spec.default_name_eng,
            "document_designation": doc.designation,
            "document_kks": doc.document_kks,
            "master_title": eff.master_title or "",
            "language": eff.language or "",
            "version_num": version.version_num,
            "revision_num": version.revision_num,
        }

    def _build_unit_block(self, doc: Document) -> dict[str, Any]:
        links = sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id))
        plant_rus = doc.project.plant_name_rus if doc.project else ""
        plant_eng = doc.project.plant_name_eng if doc.project else ""

        if not links:
            sys_info = resolve_title_systems(doc, [])
            return {
                "kks_code": [],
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
            }

        names_rus, names_eng, kd_list, brands, models, kks_codes = [], [], [], [], [], []
        group_rus_list, group_eng_list, bld_rus_list, bld_eng_list = [], [], [], []
        mfr_rus_list, mfr_eng_list, sup_rus_list, sup_eng_list, okpd_codes = [], [], [], [], []
        tz_codes, sb_codes, rr1_codes, rr2_codes, climate_vals = [], [], [], [], []
        system_chains: list[list[ProjectSystem]] = []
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

            grp_key = (eq.kd_designation or f"#{eq.id}", eq.name_rus or "")
            grp = eq_groups.setdefault(grp_key, {
                "name_rus": f"{eq.name_rus} ({eq.model})" if eq.model else (eq.name_rus or ""),
                "name_eng": (f"{eq.name_eng} ({eq.model})" if (eq.name_eng and eq.model) else (eq.name_eng or eq.name_rus or "")),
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

        def _uniq_join(items: list[str], sep: str = ", ") -> str:
            return sep.join(dict.fromkeys(x for x in items if x))

        sys_info = resolve_title_systems(doc, system_chains)
        kd_joined = _uniq_join(kd_list)
        mfr_rus, mfr_eng = _uniq_join(mfr_rus_list), _uniq_join(mfr_eng_list)
        sup_rus, sup_eng = _uniq_join(sup_rus_list), _uniq_join(sup_eng_list)

        org_parts_rus = ([f"Изготовитель оборудования: {mfr_rus}."] if mfr_rus else []) + ([f"Поставщик: {sup_rus}."] if sup_rus else [])
        org_parts_eng = ([f"Equipment manufacturer: {mfr_eng}."] if mfr_eng else []) + ([f"Supplier: {sup_eng}."] if sup_eng else [])

        climate_str, placement_str, atmosphere_str = "УХЛ", "4", "II"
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
            "equipment_table_rus": [[g["name_rus"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"] for g in eq_groups.values()],
            "equipment_table_eng": [[g["name_eng"], g["kd"], str(g["count"]), ", ".join(g["kks"]) or "—"] for g in eq_groups.values()],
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

    def _validate_and_adapt(self, raw_data: dict[str, Any], spec: Any) -> dict[str, Any]:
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
