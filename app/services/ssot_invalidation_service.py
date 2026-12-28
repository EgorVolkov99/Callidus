from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models.company import Organization, Signer
from app.db.models.document import Document, DocumentEquipment
from app.db.models.equipment import Equipment, ProjectEquipment
from app.domain.context_policy import resolve_effective_settings
from app.domain.ssot_policy import SignerRole, doc_types_using_role, normalize_doc_type
from app.schemas.ssot_contract import InvalidationSummaryOut
from app.services.ssot_invalidation_core import (
    SsotLinkCycleError,
    finalize_invalidation,
    is_version_immutable,
    load_active_docs,
    pick_current_version,
    propagate_downstream,
    validate_new_document_link,
)

__all__ = [
    "SsotLinkCycleError",
    "invalidate_downstream_for_document",
    "invalidate_for_equipment",
    "invalidate_for_organization",
    "invalidate_for_project_equipment",
    "invalidate_for_signer",
    "is_version_immutable",
    "pick_current_version",
    "validate_new_document_link",
]

_UNSET: Any = object()


def _get_default_issuer_id(db: Session) -> int | None:
    org = (
        db.scalar(
            select(Organization).where(
                Organization.is_issuer.is_(True),
                Organization.is_default_issuer.is_(True),
            )
        )
        or db.scalar(select(Organization).where(Organization.is_issuer.is_(True)))
    )
    return org.id if org else None


def invalidate_for_equipment(
    db: Session,
    equipment_id: int,
    *,
    changed_fields: list[str] | None = None,
    propagate_downstream: bool = True,
) -> InvalidationSummaryOut:
    """Точечная инвалидация документов, связанных с изделием каталога Equipment."""
    doc_ids = list(
        db.scalars(
            select(Document.id)
            .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
            .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
            .where(
                ProjectEquipment.equipment_id == equipment_id,
                ProjectEquipment.deleted_at.is_(None),
                Document.deleted_at.is_(None),
            )
            .distinct()
        ).all()
    )
    return finalize_invalidation(
        db,
        load_active_docs(db, doc_ids=doc_ids),
        trigger="equipment_updated",
        source=f"equipment:{equipment_id}",
        reason="equipment_updated",
        changed_fields=changed_fields,
        propagate_downstream_flag=propagate_downstream,
    )


def invalidate_for_project_equipment(
    db: Session,
    project_equipment_id: int,
    *,
    changed_fields: list[str] | None = None,
    propagate_downstream: bool = True,
) -> InvalidationSummaryOut:
    """Точечная инвалидация документов, связанных с позицией ProjectEquipment."""
    doc_ids = list(
        db.scalars(
            select(Document.id)
            .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
            .where(
                DocumentEquipment.project_equipment_id == project_equipment_id,
                Document.deleted_at.is_(None),
            )
            .distinct()
        ).all()
    )
    return finalize_invalidation(
        db,
        load_active_docs(db, doc_ids=doc_ids),
        trigger="project_equipment_updated",
        source=f"project_equipment:{project_equipment_id}",
        reason="project_equipment_updated",
        changed_fields=changed_fields,
        propagate_downstream_flag=propagate_downstream,
    )


def invalidate_for_organization(
    db: Session,
    org_id: int,
    *,
    prev_is_issuer: bool = False,
    prev_is_default_issuer: bool = False,
    changed_fields: list[str] | None = None,
    propagate_downstream: bool = True,
) -> InvalidationSummaryOut:
    """
    Точечная инвалидация при правке Organization:
    - как выпускающей организации (только документы с effective issuing_org_id == org_id / fallback);
    - как изготовителя или поставщика (только документы, привязанные к её Equipment).
    """
    org = db.get(Organization, org_id)
    is_issuer_now = bool(org and org.is_issuer)
    is_default_now = bool(org and org.is_default_issuer)
    default_issuer_id = _get_default_issuer_id(db)
    affected_ids: set[int] = set()

    if is_issuer_now or prev_is_issuer or is_default_now or prev_is_default_issuer:
        for doc in load_active_docs(db, with_settings_rels=True):
            eff_org = resolve_effective_settings(doc).issuing_org_id
            if eff_org == org_id:
                affected_ids.add(doc.id)
            elif eff_org is None and (
                default_issuer_id == org_id or is_default_now or prev_is_default_issuer
            ):
                affected_ids.add(doc.id)

    affected_ids.update(
        db.scalars(
            select(Document.id)
            .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
            .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
            .join(Equipment, Equipment.id == ProjectEquipment.equipment_id)
            .where(
                Document.deleted_at.is_(None),
                ProjectEquipment.deleted_at.is_(None),
                or_(Equipment.manufacturer_id == org_id, Equipment.supplier_id == org_id),
            )
            .distinct()
        ).all()
    )
    return finalize_invalidation(
        db,
        load_active_docs(db, doc_ids=affected_ids),
        trigger="org_updated",
        source=f"organization:{org_id}",
        reason="org_updated",
        changed_fields=changed_fields,
        propagate_downstream_flag=propagate_downstream,
    )


def _expand_signer_roles(db: Session, raw_roles: set[str], org_id: int | None) -> set[SignerRole]:
    roles: set[SignerRole] = set()
    for r in raw_roles:
        try:
            roles.add(SignerRole(str(r).strip().lower()))
        except ValueError:
            continue

    # В ContextAssembler: inspector = by_role.get("inspector") or norm_control
    if SignerRole.NORM_CONTROL in roles and SignerRole.INSPECTOR not in roles:
        stmt = select(Signer.id).where(
            Signer.role == SignerRole.INSPECTOR.value,
            Signer.is_default_for_role.is_(True),
        )
        stmt = (
            stmt.where(or_(Signer.organization_id == org_id, Signer.organization_id.is_(None)))
            if org_id is not None
            else stmt.where(Signer.organization_id.is_(None))
        )
        if db.scalar(stmt.limit(1)) is None:
            roles.add(SignerRole.INSPECTOR)
    return roles


def invalidate_for_signer(
    db: Session,
    *,
    role: str,
    organization_id: int | None,
    signer_id: int | None = None,
    prev_role: str | None = None,
    prev_organization_id: Any = _UNSET,
    propagate_downstream: bool = True,
) -> InvalidationSummaryOut:
    """
    Точечная инвалидация при изменении Signer:
    фильтрует документы по матрице ролей DOC_TYPE_SIGNER_MATRIX и эффективной выпускающей организации.
    Использует sentinel _UNSET для prev_organization_id, чтобы не добавлять глобальную область (None) по умолчанию.
    """
    raw_roles = {r for r in (role, prev_role) if r}
    org_scopes: set[int | None] = {organization_id}
    if prev_organization_id is not _UNSET and prev_organization_id != organization_id:
        org_scopes.add(prev_organization_id)

    roles_by_scope: dict[int | None, set[SignerRole]] = {
        sc_org: _expand_signer_roles(db, raw_roles, sc_org) for sc_org in org_scopes
    }
    all_effective_roles: set[SignerRole] = set().union(*roles_by_scope.values()) if roles_by_scope else set()
    if not all_effective_roles:
        return InvalidationSummaryOut(
            trigger="signer_updated",
            source=f"signer:{signer_id or 'unknown'}",
        )

    doc_types_by_scope: dict[int | None, set[str]] = {}
    for sc_org, sc_roles in roles_by_scope.items():
        dts: set[str] = set()
        for srole in sc_roles:
            dts.update(doc_types_using_role(srole))
        doc_types_by_scope[sc_org] = dts

    orgs_with_override: set[int] = set()
    if None in roles_by_scope and roles_by_scope[None]:
        orgs_with_override = set(
            db.scalars(
                select(Signer.organization_id).where(
                    Signer.organization_id.is_not(None),
                    Signer.role.in_([r.value for r in roles_by_scope[None]]),
                    Signer.is_default_for_role.is_(True),
                )
            ).all()
        )

    default_issuer_id = _get_default_issuer_id(db)
    matched_docs: list[Document] = []
    for doc in load_active_docs(db, with_settings_rels=True):
        norm_dt = normalize_doc_type(doc.doc_type)
        eff_org = resolve_effective_settings(doc).issuing_org_id
        eff_org_id = eff_org if eff_org is not None else default_issuer_id

        matched = False
        if None in doc_types_by_scope and norm_dt in doc_types_by_scope[None]:
            if eff_org_id is None or eff_org_id not in orgs_with_override:
                matched = True
        if not matched and eff_org_id in doc_types_by_scope and norm_dt in doc_types_by_scope[eff_org_id]:
            matched = True
        if matched:
            matched_docs.append(doc)

    return finalize_invalidation(
        db,
        matched_docs,
        trigger="signer_updated",
        source=f"signer:{signer_id or role}",
        reason="signer_updated",
        changed_fields=sorted(r.value for r in all_effective_roles),
        propagate_downstream_flag=propagate_downstream,
    )


def invalidate_downstream_for_document(
    db: Session,
    document_id: int,
    *,
    dry_run: bool = False,
    commit: bool = False,
) -> InvalidationSummaryOut:
    """Распространяет дрифт на зависимые документы по рёбрам DocumentLink."""
    source = f"document:{document_id}"
    dm, di, ds, ds_ids, ds_imm = propagate_downstream(
        db, [document_id], source_label=source, dry_run=dry_run
    )
    if commit and not dry_run:
        db.commit()
    return InvalidationSummaryOut(
        trigger="upstream_doc_updated",
        source=source,
        affected_documents=len(set(ds_ids)),
        mutable_versions_marked=dm,
        immutable_versions_flagged=di,
        soft_drifted_versions=ds,
        downstream_documents=len(set(ds_ids)),
        affected_doc_ids=sorted(set(ds_ids)),
        immutable_doc_ids=sorted(set(ds_imm)),
    )
