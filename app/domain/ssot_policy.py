from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FieldScope(str, Enum):
    SSOT_LOCKED = "ssot_locked"
    INHERITED_OVERRIDABLE = "inherited_overridable"
    DOCUMENT_SCOPED = "document_scoped"


class SignerRole(str, Enum):
    DESIGNER = "designer"
    INSPECTOR = "inspector"
    NORM_CONTROL = "norm_control"
    APPROVER = "approver"


@dataclass(frozen=True)
class FieldRule:
    pattern: str
    scope: FieldScope
    owner: str
    require_reason: bool = False


FIELD_RULES: tuple[FieldRule, ...] = (
    # Строго SSOT (только через карточку оборудования / организации)
    FieldRule("unit.product_name_rus", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.product_name_eng", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.kks_code", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.okpd_code", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.designation", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.kd_designation_rus", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.kd_designation_eng", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.product_brand", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.product_model", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.serial_number", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.serial_numbers", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.manufacturer_rus", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("unit.manufacturer_eng", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("unit.supplier_rus", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("unit.supplier_eng", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("unit.equipment_table_rus", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("unit.equipment_table_eng", FieldScope.SSOT_LOCKED, "equipment"),
    FieldRule("company.company_full_name_rus", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("company.company_full_name_eng", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("company.company_short_name_rus", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("company.company_short_name_eng", FieldScope.SSOT_LOCKED, "organization"),
    FieldRule("company.okpd_code", FieldScope.SSOT_LOCKED, "organization"),
    # Наследуемые поля с правом аудируемого переопределения
    FieldRule("unit.specifications", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.materials", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.welds", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.valves", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.delivery_set", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.identity", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.technical_data", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.spare_parts", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.repair_materials", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("unit.tools", FieldScope.INHERITED_OVERRIDABLE, "equipment", require_reason=True),
    FieldRule("company.designer", FieldScope.INHERITED_OVERRIDABLE, "signer", require_reason=True),
    FieldRule("company.inspector", FieldScope.INHERITED_OVERRIDABLE, "signer", require_reason=True),
    FieldRule("company.norm_control", FieldScope.INHERITED_OVERRIDABLE, "signer", require_reason=True),
    FieldRule("company.approver", FieldScope.INHERITED_OVERRIDABLE, "signer", require_reason=True),
    # Локальные данные документа
    FieldRule("metadata", FieldScope.DOCUMENT_SCOPED, "document"),
    FieldRule("signing_dates", FieldScope.DOCUMENT_SCOPED, "document"),
    FieldRule("revision_sheet", FieldScope.DOCUMENT_SCOPED, "document"),
    FieldRule("revision_history", FieldScope.DOCUMENT_SCOPED, "document"),
)

DOC_TYPE_ALIASES: dict[str, str] = {"ts": "tk"}

ALL_FOUR_ROLES = (
    SignerRole.DESIGNER,
    SignerRole.INSPECTOR,
    SignerRole.NORM_CONTROL,
    SignerRole.APPROVER,
)
BASE_THREE_ROLES = (
    SignerRole.DESIGNER,
    SignerRole.INSPECTOR,
    SignerRole.APPROVER,
)

DOC_TYPE_SIGNER_MATRIX: dict[str, tuple[SignerRole, ...]] = {
    "passport": ALL_FOUR_ROLES,
    "manual": ALL_FOUR_ROLES,
    "tk": ALL_FOUR_ROLES,
    "zk": ALL_FOUR_ROLES,
    "mk": ALL_FOUR_ROLES,
    "zik": BASE_THREE_ROLES,
    "vrk": ALL_FOUR_ROLES,
    "ve": BASE_THREE_ROLES,
    "toir": ALL_FOUR_ROLES,
    "kttd": ALL_FOUR_ROLES,
}


def normalize_doc_type(doc_type: str | None) -> str:
    raw = str(doc_type or "passport").strip().lower()
    return DOC_TYPE_ALIASES.get(raw, raw)


def get_required_roles(doc_type: str | None) -> tuple[SignerRole, ...]:
    return DOC_TYPE_SIGNER_MATRIX.get(normalize_doc_type(doc_type), ALL_FOUR_ROLES)


def doc_types_using_role(role: SignerRole) -> frozenset[str]:
    return frozenset(dt for dt, roles in DOC_TYPE_SIGNER_MATRIX.items() if role in roles)


def classify_field_path(field_path: str) -> FieldRule:
    clean = field_path.strip().strip(".")
    for rule in FIELD_RULES:
        if (
            clean == rule.pattern
            or clean.startswith(f"{rule.pattern}.")
            or clean.startswith(f"{rule.pattern}_")
        ):
            return rule
    return FieldRule(clean, FieldScope.DOCUMENT_SCOPED, "document", require_reason=False)


def validate_override_request(
    field_path: str,
    *,
    reason: str | None,
    author: str | None,
) -> tuple[bool, str | None]:
    rule = classify_field_path(field_path)
    if rule.scope == FieldScope.SSOT_LOCKED:
        return (
            False,
            f"Поле '{field_path}' защищено SSOT (владелец: {rule.owner}) и меняется только в источнике истины.",
        )
    if rule.require_reason and not (reason and reason.strip()):
        return False, f"Для переопределения '{field_path}' требуется указать причину (reason)."
    if rule.require_reason and not (author and author.strip()):
        return False, f"Для переопределения '{field_path}' требуется указать автора (author)."
    return True, None
