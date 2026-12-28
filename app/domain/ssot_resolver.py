from __future__ import annotations

import copy
from typing import Any

from app.domain.equipment_projector import project_equipment_modules_to_context
from app.domain.ssot_diff import classify_drift_status, compute_drift_diff
from app.domain.ssot_hasher import canonicalize_value, compute_canonical_context_hash
from app.domain.ssot_policy import (
    FieldScope,
    SignerRole,
    classify_field_path,
    get_required_roles,
    normalize_doc_type,
    validate_override_request,
)
from app.schemas.ssot_contract import (
    FieldOverrideDTO,
    PreRenderIssueDTO,
    ResolutionReportDTO,
)

__all__ = [
    "STAMP_DESIGNATION_MAX_LEN",
    "SsotContextResolver",
    "apply_doc_type_defaults",
    "classify_drift_status",
    "compute_drift_diff",
    "validate_resolved_context",
]

STAMP_DESIGNATION_MAX_LEN = 48
_PASSPORT_UNIT_KEYS = frozenset({
    "product_name_2_rus",
    "product_name_2_eng",
    "warranty_text_rus",
    "warranty_text_eng",
    "manual_code",
    "rr1_code",
    "rr2_code",
    "sb_code",
    "tz_code",
    "climate",
    "placement",
    "atmosphere",
})
_ROLE_LABELS: dict[SignerRole, tuple[str, str, str]] = {
    SignerRole.DESIGNER: ("designer_rus", "designer_signature", "Разработал"),
    SignerRole.INSPECTOR: ("inspector_rus", "inspector_signature", "Проверил"),
    SignerRole.NORM_CONTROL: ("norm_control_rus", "norm_control_signature", "Н. контр."),
    SignerRole.APPROVER: ("approver_rus", "approver_signature", "Утвердил"),
}


def _is_empty(val: Any) -> bool:
    return val is None or val == "" or val == [] or val == {}


def _clean_flat_dict(d: dict[str, Any]) -> dict[str, Any]:
    return {k: ("" if v is None else v) for k, v in d.items()}


def _set_nested_value(target: dict[str, Any], field_path: str, value: Any) -> None:
    parts = [p for p in field_path.strip().split(".") if p]
    if not parts:
        return
    curr: Any = target
    for part in parts[:-1]:
        nxt = curr.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            curr[part] = nxt
        curr = nxt
    curr[parts[-1]] = copy.deepcopy(value)


def _merge_protected_block(
    *,
    block_name: str,
    ssot_block: dict[str, Any],
    user_block: Any,
    blocked_overrides: list[str],
    issues: list[PreRenderIssueDTO],
    allow_empty_ssot_fallback: bool = True,
) -> Any:
    """
    Объединяет канонический блок (company / unit) с устаревшими ключами из user_content_json.
    Для SSOT_LOCKED полей при непустом каноническом значении попытка перезаписи блокируется явно.
    """
    if user_block is not None and not isinstance(user_block, dict):
        return user_block

    merged: dict[str, Any] = copy.deepcopy(ssot_block)
    if not isinstance(user_block, dict):
        return _clean_flat_dict(merged)

    for key, user_val in user_block.items():
        path = f"{block_name}.{key}"
        rule = classify_field_path(path)
        ssot_val = merged.get(key)

        if rule.scope == FieldScope.SSOT_LOCKED:
            if not _is_empty(ssot_val):
                if (
                    not _is_empty(user_val)
                    and canonicalize_value(user_val) != canonicalize_value(ssot_val)
                ):
                    blocked_overrides.append(path)
                    issues.append(
                        PreRenderIssueDTO(
                            level="warning",
                            code="SSOT_BLOCKED_OVERRIDE",
                            message=(
                                f"Локальное значение '{path}' из user_content_json проигнорировано: "
                                f"поле защищено SSOT (владелец: {rule.owner})."
                            ),
                            path=path,
                        )
                    )
                continue
            if allow_empty_ssot_fallback and not _is_empty(user_val):
                merged[key] = copy.deepcopy(user_val)
            continue

        if block_name == "company" and not _is_empty(ssot_val):
            continue

        if not _is_empty(user_val) or key not in merged:
            merged[key] = copy.deepcopy(user_val)

    return _clean_flat_dict(merged)


def _merge_metadata_block(db_meta: dict[str, Any], user_meta: Any) -> Any:
    if user_meta is not None and not isinstance(user_meta, dict):
        return user_meta
    merged: dict[str, Any] = copy.deepcopy(user_meta) if isinstance(user_meta, dict) else {}
    for k, v in db_meta.items():
        if not _is_empty(v) or k not in merged:
            merged[k] = v
    return _clean_flat_dict(merged)


def validate_resolved_context(
    resolved_context: dict[str, Any],
    *,
    doc_type: str,
) -> tuple[list[str], list[PreRenderIssueDTO]]:
    """Предрендер-проверка контекста до передачи в DOCX/PDF-билдер."""
    missing_required: list[str] = []
    issues: list[PreRenderIssueDTO] = []

    meta = resolved_context.get("metadata") if isinstance(resolved_context.get("metadata"), dict) else {}
    company = resolved_context.get("company") if isinstance(resolved_context.get("company"), dict) else {}

    designation = str(meta.get("document_designation") or "").strip()
    if not designation:
        missing_required.append("metadata.document_designation")
    elif len(designation) > STAMP_DESIGNATION_MAX_LEN:
        issues.append(
            PreRenderIssueDTO(
                level="warning",
                code="STAMP_DESIGNATION_TOO_LONG",
                message=(
                    f"Обозначение документа ({len(designation)} симв.) превышает рекомендуемый "
                    f"предел для основной надписи ЕСКД ({STAMP_DESIGNATION_MAX_LEN} симв.)."
                ),
                path="metadata.document_designation",
            )
        )

    if not str(meta.get("document_name_rus") or "").strip():
        missing_required.append("metadata.document_name_rus")

    if not str(company.get("company_full_name_rus") or "").strip():
        missing_required.append("company.company_full_name_rus")

    for role in get_required_roles(doc_type):
        name_key, sig_key, role_lbl = _ROLE_LABELS[role]
        signer_name = str(company.get(name_key) or "").strip()
        sig_file = str(company.get(sig_key) or "").strip()
        if signer_name and not sig_file:
            issues.append(
                PreRenderIssueDTO(
                    level="warning",
                    code="MISSING_SIGNATURE_FILE",
                    message=(
                        f"Для подписанта «{role_lbl}» ({signer_name}) не задан PNG-файл подписи "
                        f"в справочнике Signer."
                    ),
                    path=f"company.{sig_key}",
                )
            )

    return missing_required, issues


def apply_doc_type_defaults(doc_type: str, resolved_context: dict[str, Any]) -> None:
    """Проставляет флаги секций по типу документа до вычисления финального context_hash."""
    resolved_context.setdefault("revision_sheet", True)
    if doc_type in ("passport", "manual", "rk", "rs", "tk", "ts"):
        resolved_context.setdefault("contents", True)
    else:
        resolved_context.setdefault("contents", False)

    if doc_type in ("zik", "zis"):
        resolved_context.setdefault("zik_repair", True)
    elif doc_type in ("zk", "zs"):
        resolved_context.setdefault("zk_repair", True)
    elif doc_type in ("mk", "ms"):
        resolved_context.setdefault("mk_repair", True)
    elif doc_type in ("vrk", "vrs"):
        resolved_context.setdefault("repair_docs", True)
    elif doc_type == "ve":
        resolved_context.setdefault("ve", True)
    elif doc_type == "passport":
        for sec_flag in ("warranties", "preservation", "packing", "deviations", "conclusion", "disposal"):
            resolved_context.setdefault(sec_flag, True)
    elif doc_type == "toir" and not resolved_context.get("toir_po"):
        merged_unit = resolved_context.get("unit")
        if isinstance(merged_unit, dict):
            eq_rus = merged_unit.get("equipment_table_rus") or []
            eq_eng = merged_unit.get("equipment_table_eng") or []
            if eq_rus:
                resolved_context["toir_po"] = {"po_data": {"rus": eq_rus, "eng": eq_eng}}


class SsotContextResolver:
    """
    Чистый доменный резолвер контекста документа:
    объединяет SSOT-блоки (metadata, company, unit), пользовательский контент
    и аудируемые переопределения версии (DocumentVersionOverride).
    """

    def resolve(
        self,
        *,
        doc_type: str,
        metadata_block: dict[str, Any],
        company_block: dict[str, Any],
        unit_block: dict[str, Any],
        user_content: dict[str, Any] | None = None,
        revision_history: list[dict[str, Any]] | None = None,
        version_overrides: list[FieldOverrideDTO] | None = None,
        base_sources: dict[str, str] | None = None,
        builder_backend: str = "docxtpl",
        builder_version: str = "1.0.0",
        allow_empty_ssot_fallback: bool = True,
        with_doc_type_defaults: bool = True,
    ) -> ResolutionReportDTO:
        norm_type = normalize_doc_type(doc_type)
        content = copy.deepcopy(user_content or {})
        sources_used: dict[str, str] = dict(base_sources or {})
        overrides_applied: list[str] = []
        blocked_overrides: list[str] = []
        issues: list[PreRenderIssueDTO] = []

        user_meta = content.pop("metadata", None)
        merged_metadata = _merge_metadata_block(metadata_block, user_meta)

        user_company = content.pop("company", None)
        merged_company = _merge_protected_block(
            block_name="company",
            ssot_block=company_block,
            user_block=user_company,
            blocked_overrides=blocked_overrides,
            issues=issues,
            allow_empty_ssot_fallback=allow_empty_ssot_fallback,
        )

        user_unit = content.pop("unit", None)
        merged_unit = _merge_protected_block(
            block_name="unit",
            ssot_block=unit_block,
            user_block=user_unit,
            blocked_overrides=blocked_overrides,
            issues=issues,
            allow_empty_ssot_fallback=allow_empty_ssot_fallback,
        )

        passport_params = content.pop("passport_params", None)
        if isinstance(passport_params, dict) and isinstance(merged_unit, dict):
            for pk, pv in passport_params.items():
                if pk in _PASSPORT_UNIT_KEYS and not _is_empty(pv):
                    merged_unit[pk] = pv

        manual_params = content.pop("manual_params", None)
        if isinstance(manual_params, dict) and isinstance(merged_unit, dict):
            for mk in ("product_name_2_rus", "product_name_2_eng"):
                mv = manual_params.get(mk)
                if not _is_empty(mv):
                    merged_unit[mk] = mv

        if isinstance(merged_company, dict) and isinstance(merged_unit, dict):
            if not merged_company.get("okpd_code") and merged_unit.get("_okpd_code"):
                merged_company["okpd_code"] = merged_unit["_okpd_code"]
            merged_unit.pop("_okpd_code", None)

        resolved_context: dict[str, Any] = {
            "metadata": merged_metadata,
            "company": merged_company,
            "unit": merged_unit,
            **content,
            "revision_history": list(revision_history or []),
        }

        for ov in version_overrides or []:
            if not ov.is_active:
                continue
            ok, err_msg = validate_override_request(
                ov.field_path, reason=ov.reason, author=ov.author
            )
            if not ok:
                blocked_overrides.append(ov.field_path)
                issues.append(
                    PreRenderIssueDTO(
                        level="error",
                        code="SSOT_BLOCKED_OVERRIDE",
                        message=err_msg or f"Переопределение '{ov.field_path}' заблокировано политикой SSOT.",
                        path=ov.field_path,
                    )
                )
                continue

            _set_nested_value(resolved_context, ov.field_path, ov.value)
            overrides_applied.append(ov.field_path)
            author_tag = (ov.author or "unknown").strip()
            sources_used[ov.field_path] = f"override:{author_tag}"

        project_equipment_modules_to_context(
            doc_type=doc_type,
            resolved_context=resolved_context,
            sources_used=sources_used,
        )

        if with_doc_type_defaults:
            apply_doc_type_defaults(doc_type, resolved_context)

        missing_required, pre_issues = validate_resolved_context(resolved_context, doc_type=norm_type)
        issues.extend(pre_issues)

        ctx_hash = compute_canonical_context_hash(
            resolved_context,
            doc_type=norm_type,
            builder_backend=builder_backend,
            builder_version=builder_version,
        )

        return ResolutionReportDTO(
            doc_type=norm_type,
            builder_backend=builder_backend,
            builder_version=builder_version,
            context_hash=ctx_hash,
            resolved_context=resolved_context,
            sources_used=sources_used,
            overrides_applied=overrides_applied,
            blocked_overrides=list(dict.fromkeys(blocked_overrides)),
            missing_required=missing_required,
            warnings=[item.message for item in issues if item.level in ("warning", "error")],
            issues=issues,
        )
