from __future__ import annotations

import copy
from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.base import utcnow
from app.db.models import (
    BulkPatchLog,
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
    ProjectEquipment,
    TaskDocument,
)
from app.domain.json_search import (
    JsonSearchOptions,
    apply_replacements_to_json,
    find_matches_in_json,
)


class JsonSearchScopeIn(BaseModel):
    project_id: int | None = None
    task_id: int | None = None
    kd_group: str = ""
    doc_types: list[str] = Field(default_factory=list)
    document_ids: list[int] = Field(default_factory=list)


class JsonSearchPreviewIn(JsonSearchScopeIn):
    query: str = Field(..., min_length=1)
    replace_with: str | None = None
    is_regex: bool = False
    case_sensitive: bool = False
    whole_word: bool = False
    key_filter: str = ""
    lang_filter: str = "all"  # all | rus | eng


class JsonSearchApplyIn(JsonSearchPreviewIn):
    replace_with: str = ""
    approved_policy: str = "branch"  # branch | skip
    selected_paths_by_doc: dict[str, list[str]] | None = None  # {"doc_id": ["path1", ...]}


def _resolve_active_version(doc: Document) -> DocumentVersion | None:
    active = [v for v in doc.versions if v.deleted_at is None]
    if not active:
        return None
    if doc.current_version_id:
        found = next((v for v in active if v.id == doc.current_version_id), None)
        if found:
            return found
    return sorted(active, key=lambda v: v.version_num)[-1]


def _load_scoped_documents(db: Session, scope: JsonSearchScopeIn) -> list[Document]:
    stmt = (
        select(Document)
        .where(Document.deleted_at.is_(None))
        .options(
            selectinload(Document.project),
            selectinload(Document.versions),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
        )
        .order_by(Document.designation.asc(), Document.id.asc())
    )
    if scope.project_id is not None:
        stmt = stmt.where(Document.project_id == scope.project_id)
    if scope.doc_types:
        stmt = stmt.where(Document.doc_type.in_(scope.doc_types))
    if scope.document_ids:
        stmt = stmt.where(Document.id.in_(scope.document_ids))
    if scope.task_id is not None:
        task_doc_ids = list(
            db.scalars(
                select(TaskDocument.document_id).where(TaskDocument.task_id == scope.task_id)
            ).all()
        )
        if not task_doc_ids:
            return []
        stmt = stmt.where(Document.id.in_(task_doc_ids))

    docs = list(db.scalars(stmt).all())

    if scope.kd_group and scope.kd_group.strip():
        grp_needle = scope.kd_group.strip().lower()
        filtered: list[Document] = []
        for d in docs:
            for lnk in d.equipment_links:
                eq = lnk.project_equipment.equipment
                grp_code = str((eq.default_specs or {}).get("group_code") or "").lower()
                kd = (eq.kd_designation or "").lower()
                if grp_needle in grp_code or grp_needle in kd:
                    filtered.append(d)
                    break
        docs = filtered

    return docs


def preview_json_search(db: Session, payload: JsonSearchPreviewIn) -> dict[str, Any]:
    """Ищет совпадения по всем JSON-документам области и возвращает diff без мутации БД."""
    opts = JsonSearchOptions(
        query=payload.query,
        replace_with=payload.replace_with,
        is_regex=payload.is_regex,
        case_sensitive=payload.case_sensitive,
        whole_word=payload.whole_word,
        key_filter=payload.key_filter,
        lang_filter=payload.lang_filter,
    )
    docs = _load_scoped_documents(db, payload)

    results: list[dict[str, Any]] = []
    total_matches = 0

    for doc in docs:
        ver = _resolve_active_version(doc)
        if not ver or not isinstance(ver.user_content_json, dict):
            continue
        matches = find_matches_in_json(ver.user_content_json, opts)
        if not matches:
            continue
        total_matches += len(matches)
        results.append({
            "document_id": doc.id,
            "project_id": doc.project_id,
            "project_code": doc.project.code if doc.project else "",
            "doc_type": doc.doc_type,
            "designation": doc.designation or f"Документ #{doc.id}",
            "title_rus": doc.title_rus,
            "version_id": ver.id,
            "version_num": ver.version_num,
            "version_status": ver.status,
            "will_branch_new_version": ver.status == DocVersionStatus.APPROVED,
            "matches_count": len(matches),
            "matches": [m.to_dict() for m in matches[:100]],
        })

    return {
        "checked_documents": len(docs),
        "matched_documents": len(results),
        "total_matches": total_matches,
        "items": results,
    }


def apply_json_replace(db: Session, payload: JsonSearchApplyIn) -> dict[str, Any]:
    """Применяет массовую замену по JSON с соблюдением ГОСТ 2.051 и записью в BulkPatchLog."""
    opts = JsonSearchOptions(
        query=payload.query,
        replace_with=payload.replace_with,
        is_regex=payload.is_regex,
        case_sensitive=payload.case_sensitive,
        whole_word=payload.whole_word,
        key_filter=payload.key_filter,
        lang_filter=payload.lang_filter,
    )
    docs = _load_scoped_documents(db, payload)

    selected_map: dict[int, set[str]] | None = None
    if payload.selected_paths_by_doc is not None:
        selected_map = {int(k): set(v) for k, v in payload.selected_paths_by_doc.items()}

    log_entries: list[dict[str, Any]] = []
    affected_docs = 0
    total_replacements = 0
    branched_versions = 0
    skipped_approved = 0

    for doc in docs:
        if selected_map is not None and doc.id not in selected_map:
            continue
        ver = _resolve_active_version(doc)
        if not ver or not isinstance(ver.user_content_json, dict):
            continue

        doc_paths = selected_map.get(doc.id) if selected_map is not None else None
        old_json = copy.deepcopy(ver.user_content_json)
        new_json, applied = apply_replacements_to_json(old_json, opts, selected_paths=doc_paths)
        if not applied:
            continue

        is_approved = ver.status == DocVersionStatus.APPROVED
        if is_approved and payload.approved_policy == "skip":
            skipped_approved += 1
            continue

        affected_docs += 1
        total_replacements += len(applied)

        if is_approved:
            next_num = max((v.version_num for v in doc.versions), default=0) + 1
            new_ver = DocumentVersion(
                document_id=doc.id,
                version_num=next_num,
                revision_num=ver.revision_num,
                status=DocVersionStatus.DRAFT,
                user_content_json=new_json,
            )
            db.add(new_ver)
            db.flush()
            prev_ver_id = doc.current_version_id
            doc.current_version_id = new_ver.id
            doc.needs_rebuild = True
            branched_versions += 1
            log_entries.append({
                "document_id": doc.id,
                "designation": doc.designation or f"Документ #{doc.id}",
                "branched": True,
                "previous_version_id": prev_ver_id,
                "created_version_id": new_ver.id,
                "previous_json": None,
                "replacements_count": len(applied),
            })
        else:
            ver.user_content_json = new_json
            doc.needs_rebuild = True
            log_entries.append({
                "document_id": doc.id,
                "designation": doc.designation or f"Документ #{doc.id}",
                "branched": False,
                "version_id": ver.id,
                "previous_json": old_json,
                "replacements_count": len(applied),
            })

    log_id: int | None = None
    if log_entries:
        patch_log = BulkPatchLog(
            query_meta_json={
                "query": payload.query,
                "replace_with": payload.replace_with,
                "is_regex": payload.is_regex,
                "case_sensitive": payload.case_sensitive,
                "whole_word": payload.whole_word,
                "key_filter": payload.key_filter,
                "lang_filter": payload.lang_filter,
                "project_id": payload.project_id,
                "task_id": payload.task_id,
                "affected_documents": affected_docs,
                "total_replacements": total_replacements,
            },
            affected_versions_json=log_entries,
        )
        db.add(patch_log)
        db.commit()
        db.refresh(patch_log)
        log_id = patch_log.id

    return {
        "log_id": log_id,
        "affected_documents": affected_docs,
        "total_replacements": total_replacements,
        "branched_versions": branched_versions,
        "skipped_approved": skipped_approved,
    }


def undo_json_replace(db: Session, log_id: int) -> dict[str, Any]:
    """Откатывает массовую замену по записи BulkPatchLog."""
    log = db.get(BulkPatchLog, log_id)
    if not log:
        raise ValueError(f"Запись журнала замен id={log_id} не найдена.")
    if log.reverted_at is not None:
        raise ValueError("Эта массовая замена уже была отменена ранее.")

    reverted_docs = 0
    now = utcnow()

    for entry in log.affected_versions_json or []:
        doc = db.get(Document, entry["document_id"])
        if not doc:
            continue
        if entry.get("branched"):
            created_vid = entry.get("created_version_id")
            prev_vid = entry.get("previous_version_id")
            created_ver = db.get(DocumentVersion, created_vid) if created_vid else None
            if created_ver and created_ver.deleted_at is None:
                created_ver.deleted_at = now
            if prev_vid:
                doc.current_version_id = prev_vid
            doc.needs_rebuild = True
            reverted_docs += 1
        else:
            vid = entry.get("version_id")
            ver = db.get(DocumentVersion, vid) if vid else None
            if ver and entry.get("previous_json") is not None:
                ver.user_content_json = copy.deepcopy(entry["previous_json"])
                doc.needs_rebuild = True
                reverted_docs += 1

    log.reverted_at = now
    db.commit()
    return {
        "reverted": True,
        "log_id": log.id,
        "reverted_documents": reverted_docs,
    }


def list_json_patch_logs(db: Session, *, limit: int = 20) -> list[dict[str, Any]]:
    logs = db.scalars(
        select(BulkPatchLog).order_by(BulkPatchLog.id.desc()).limit(limit)
    ).all()
    return [
        {
            "id": lg.id,
            "created_at": lg.created_at,
            "reverted_at": lg.reverted_at,
            "query_meta": lg.query_meta_json,
            "documents_count": len(lg.affected_versions_json or []),
        }
        for lg in logs
    ]
