from __future__ import annotations

import copy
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
from app.domain.context_policy import EffectiveDocSettings, resolve_effective_settings
from app.domain.ssot_resolver import SsotContextResolver, apply_doc_type_defaults
from app.schemas.ssot_contract import FieldOverrideDTO, ResolutionReportDTO
from app.services.context_unit_builder import build_unit_block_with_sources


def format_stamp_date(val: Any) -> str:
    """Форматирует дату для штампов ЕСКД в формат ДД.ММ.ГГ (например, 24.12.26)."""
    if not val:
        return ""
    s = str(val).strip()
    if not s:
        return ""
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        yyyy, mm, dd = s[0:4], s[5:7], s[8:10]
        if yyyy.isdigit() and mm.isdigit() and dd.isdigit():
            return f"{dd}.{mm}.{yyyy[-2:]}"
    parts = s.split(".")
    if len(parts) == 3 and len(parts[2]) == 4 and all(p.isdigit() for p in parts):
        return f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{parts[2][-2:]}"
    return s


def _str_or_empty(val: Any) -> str:
    return "" if val is None else str(val)


class ContextAssembler:
    def __init__(self, db: Session) -> None:
        self.db = db
        self._resolver = SsotContextResolver()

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

    def build_resolution_report(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        task_id: int | None = None,
        master_title_override: str | None = None,
        language_override: str | None = None,
        issuing_org_override_id: int | None = None,
        strict_template: bool = False,
        builder_backend: str | None = None,
        builder_version: str | None = None,
    ) -> tuple[ResolutionReportDTO, Any, dict[str, Any]]:
        """
        Собирает контекст документа через SsotContextResolver и возвращает:
        (ResolutionReportDTO, spec, raw_user_json).
        Флаги разделов по типу документа применяются до расчёта context_hash.
        """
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

        company_block, company_sources = self._build_company_block(doc, eff.issuing_org_id, version)
        metadata_block = self._build_metadata_block(doc, version, spec, eff)
        unit_block, unit_sources = build_unit_block_with_sources(self.db, doc)
        revision_history = self._build_revision_history(doc)

        raw_user_json = version.user_content_json or {}
        override_dtos = [
            FieldOverrideDTO(
                field_path=ov.field_path,
                value=ov.value_json,
                reason=ov.reason,
                author=ov.author,
                approved_by=ov.approved_by,
                is_active=ov.is_active,
            )
            for ov in (getattr(version, "overrides", None) or [])
        ]

        eff_backend = builder_backend or getattr(version, "rendered_builder_backend", None) or "docxtpl"
        eff_bver = builder_version or getattr(version, "rendered_builder_version", None) or "1.0.0"

        base_sources = {
            "metadata": f"document:{doc.id}",
            **company_sources,
            **unit_sources,
        }

        report = self._resolver.resolve(
            doc_type=doc.doc_type,
            metadata_block=metadata_block,
            company_block=company_block,
            unit_block=unit_block,
            user_content=raw_user_json,
            revision_history=revision_history,
            version_overrides=override_dtos,
            base_sources=base_sources,
            builder_backend=eff_backend,
            builder_version=eff_bver,
            with_doc_type_defaults=True,
        )
        return report, spec, raw_user_json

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
        """Обратная совместимость: возвращает (resolved_raw, spec, raw_user_json)."""
        report, spec, raw_user_json = self.build_resolution_report(
            document_id,
            version_id,
            task_id=task_id,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
            strict_template=strict_template,
        )
        return report.resolved_context, spec, raw_user_json

    def compute_version_context_hash(
        self,
        document_id: int,
        version_id: int | None = None,
        *,
        task_id: int | None = None,
        builder_backend: str | None = None,
        builder_version: str | None = None,
    ) -> str:
        report, _, _ = self.build_resolution_report(
            document_id,
            version_id,
            task_id=task_id,
            strict_template=False,
            builder_backend=builder_backend,
            builder_version=builder_version,
        )
        return report.context_hash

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
        report, spec, _ = self.build_resolution_report(
            document_id,
            version_id,
            task_id=task_id,
            master_title_override=master_title_override,
            language_override=language_override,
            issuing_org_override_id=issuing_org_override_id,
            strict_template=strict_template,
        )
        prepared = self.validate_and_adapt(report.resolved_context, spec)
        return report.resolved_context, prepared

    def validate_and_adapt(self, raw_data: dict[str, Any], spec: Any) -> dict[str, Any]:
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

    def _validate_and_adapt(self, raw_data: dict[str, Any], spec: Any) -> dict[str, Any]:
        """Обратная совместимость: делегирует в validate_and_adapt."""
        return self.validate_and_adapt(raw_data, spec)

    @staticmethod
    def _apply_doc_type_defaults(
        doc: Document,
        resolved_raw: dict[str, Any],
        merged_unit: Any = None,
    ) -> None:
        """Обратная совместимость (preview_service.py): делегирует в apply_doc_type_defaults."""
        if merged_unit is not None and "unit" not in resolved_raw:
            resolved_raw["unit"] = merged_unit
        apply_doc_type_defaults(doc.doc_type, resolved_raw)

    def _load_document(self, document_id: int) -> Document:
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .options(
                selectinload(Document.project),
                selectinload(Document.versions).selectinload(DocumentVersion.overrides),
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
    ) -> tuple[dict[str, Any], dict[str, str]]:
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

        sources: dict[str, str] = {"company": f"organization:{org.id}" if org else "organization:none"}
        for role_key, signer_obj in (
            ("designer", designer),
            ("inspector", inspector),
            ("norm_control", norm_control),
            ("approver", approver),
        ):
            if signer_obj is not None:
                sources[f"company.{role_key}_rus"] = f"signer:{signer_obj.id}"
                sources[f"company.{role_key}_eng"] = f"signer:{signer_obj.id}"
                sources[f"company.{role_key}_signature"] = f"signer:{signer_obj.id}"

        project_company = (doc.project.extra_config or {}).get("company_overrides") if doc.project else None
        if isinstance(project_company, dict):
            block.update({k: v for k, v in project_company.items() if v is not None})
        return block, sources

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
