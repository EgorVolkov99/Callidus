from __future__ import annotations

from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentLink,
    DocumentVersion,
    DriftStatus,
)
from app.db.models.task import TaskDocument
from app.domain.ssot_graph import (
    DependencyEdge,
    append_drift_reason,
    collect_downstream_impacts,
    detect_dependency_cycle,
    merge_drift_status,
)
from app.schemas.ssot_contract import InvalidationSummaryOut


class SsotLinkCycleError(ValueError):
    """Попытка создать циклическую зависимость между документами."""


def is_version_immutable(ver: DocumentVersion) -> bool:
    try:
        return DocVersionStatus(ver.status).is_immutable
    except ValueError:
        return ver.status in ("approved", "superseded", "annulled")


def pick_current_version(doc: Document) -> DocumentVersion | None:
    active = [v for v in (doc.versions or []) if v.deleted_at is None]
    if doc.current_version_id:
        cur = next((v for v in active if v.id == doc.current_version_id), None)
        if cur is not None:
            return cur
    return active[-1] if active else None


def load_active_docs(
    db: Session,
    *,
    doc_ids: Iterable[int] | None = None,
    with_settings_rels: bool = False,
) -> list[Document]:
    opts = [selectinload(Document.versions)]
    if with_settings_rels:
        opts.extend([
            selectinload(Document.project),
            selectinload(Document.task_links).selectinload(TaskDocument.task),
        ])
    stmt = select(Document).where(Document.deleted_at.is_(None)).options(*opts)
    if doc_ids is not None:
        id_list = sorted(set(doc_ids))
        if not id_list:
            return []
        stmt = stmt.where(Document.id.in_(id_list))
    return list(db.scalars(stmt).all())


def apply_drift_to_document(
    doc: Document,
    *,
    target_status: str,
    reason_entry: dict[str, Any],
    dry_run: bool = False,
) -> tuple[int, int, int]:
    """
    Применяет статус дрифта с защитой ГОСТ 2.051:
    - Изменяемые активные версии (DRAFT / IN_REVIEW) получают drift_status и needs_rebuild=True (для drifted).
    - Текущая утверждённая версия помечается drift_status + requires_new_revision=True без перезаписи.
    - Исторические (не текущие) неизменяемые версии не затрагиваются.
    """
    active = [v for v in (doc.versions or []) if v.deleted_at is None]
    if not active:
        return 0, 0, 0

    current_ver = pick_current_version(doc)
    mutable_marked = immutable_flagged = soft_drifted = 0

    for ver in active:
        imm = is_version_immutable(ver)
        if imm and (current_ver is None or ver.id != current_ver.id):
            continue

        new_status = merge_drift_status(ver.drift_status, target_status)
        entry = dict(reason_entry)
        if imm:
            entry["requires_new_revision"] = True
            immutable_flagged += 1
        else:
            mutable_marked += 1
            if new_status == DriftStatus.SOFT_DRIFT:
                soft_drifted += 1

        if not dry_run:
            ver.drift_status = new_status
            ver.drift_reasons_json = append_drift_reason(ver.drift_reasons_json, entry)
            if not imm and new_status == DriftStatus.DRIFTED:
                doc.needs_rebuild = True

    return mutable_marked, immutable_flagged, soft_drifted


def load_active_edges(db: Session) -> list[DependencyEdge]:
    active_doc_ids = set(
        db.scalars(select(Document.id).where(Document.deleted_at.is_(None))).all()
    )
    return [
        DependencyEdge(
            source_doc_id=lnk.source_doc_id,
            target_doc_id=lnk.target_doc_id,
            link_type=lnk.link_type or "references",
            sync_policy=getattr(lnk, "sync_policy", None) or "soft",
        )
        for lnk in db.scalars(select(DocumentLink)).all()
        if lnk.source_doc_id in active_doc_ids and lnk.target_doc_id in active_doc_ids
    ]


def validate_new_document_link(
    db: Session,
    *,
    source_doc_id: int,
    target_doc_id: int,
    link_type: str = "references",
) -> None:
    """Проверяет отсутствие самоссылки и циклов в графе DocumentLink перед записью."""
    if source_doc_id == target_doc_id:
        raise SsotLinkCycleError("Документ не может ссылаться сам на себя.")
    edges = load_active_edges(db)
    strict_only = (link_type or "").strip().lower() == "derived_from"
    if detect_dependency_cycle(
        edges,
        source_doc_id=source_doc_id,
        target_doc_id=target_doc_id,
        strict_only=strict_only,
    ):
        raise SsotLinkCycleError(
            f"Связь {source_doc_id} -> {target_doc_id} ({link_type}) создаёт цикл в графе зависимостей."
        )


def propagate_downstream(
    db: Session,
    root_doc_ids: list[int],
    *,
    source_label: str,
    dry_run: bool = False,
) -> tuple[int, int, int, list[int], list[int]]:
    if not root_doc_ids:
        return 0, 0, 0, [], []
    impacts = collect_downstream_impacts(load_active_edges(db), root_doc_ids)
    if not impacts:
        return 0, 0, 0, [], []

    docs_by_id = {
        d.id: d for d in load_active_docs(db, doc_ids=[imp.document_id for imp in impacts])
    }
    m_cnt = i_cnt = s_cnt = 0
    downstream_ids: list[int] = []
    imm_doc_ids: list[int] = []

    for imp in impacts:
        doc = docs_by_id.get(imp.document_id)
        if not doc:
            continue
        m, i, s = apply_drift_to_document(
            doc,
            target_status=imp.drift_status,
            reason_entry={
                "reason": imp.reason,
                "source": f"document:{imp.via_doc_id}",
                "origin": source_label,
                "link_type": imp.link_type,
                "depth": imp.depth,
            },
            dry_run=dry_run,
        )
        m_cnt += m
        i_cnt += i
        s_cnt += s
        downstream_ids.append(doc.id)
        if i > 0:
            imm_doc_ids.append(doc.id)

    return m_cnt, i_cnt, s_cnt, downstream_ids, imm_doc_ids


def finalize_invalidation(
    db: Session,
    docs: list[Document],
    *,
    trigger: str,
    source: str,
    reason: str,
    changed_fields: list[str] | None = None,
    propagate_downstream_flag: bool = True,
    dry_run: bool = False,
) -> InvalidationSummaryOut:
    entry: dict[str, Any] = {"reason": reason, "source": source}
    if changed_fields:
        entry["changed_fields"] = sorted(set(changed_fields))

    m_total = i_total = s_total = 0
    direct_ids: list[int] = []
    imm_ids: set[int] = set()

    for doc in docs:
        m, i, s = apply_drift_to_document(
            doc,
            target_status=DriftStatus.DRIFTED,
            reason_entry=entry,
            dry_run=dry_run,
        )
        m_total += m
        i_total += i
        s_total += s
        direct_ids.append(doc.id)
        if i > 0:
            imm_ids.add(doc.id)

    ds_ids: list[int] = []
    if propagate_downstream_flag and direct_ids:
        dm, di, ds, ds_ids, ds_imm = propagate_downstream(
            db, direct_ids, source_label=source, dry_run=dry_run
        )
        m_total += dm
        i_total += di
        s_total += ds
        imm_ids.update(ds_imm)

    all_ids = sorted(set(direct_ids) | set(ds_ids))
    return InvalidationSummaryOut(
        trigger=trigger,
        source=source,
        affected_documents=len(all_ids),
        mutable_versions_marked=m_total,
        immutable_versions_flagged=i_total,
        soft_drifted_versions=s_total,
        downstream_documents=len(set(ds_ids)),
        affected_doc_ids=all_ids,
        immutable_doc_ids=sorted(imm_ids),
    )
