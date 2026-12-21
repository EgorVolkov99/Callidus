from __future__ import annotations

import copy
import re
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Document, DocumentVersion, DocVersionStatus


def _replace_in_obj(
    obj: Any,
    *,
    find_text: str,
    replace_with: str,
    case_sensitive: bool,
    use_regex: bool,
    path: str,
    changes: list[dict[str, str]],
) -> Any:
    if isinstance(obj, dict):
        return {
            k: _replace_in_obj(
                v,
                find_text=find_text,
                replace_with=replace_with,
                case_sensitive=case_sensitive,
                use_regex=use_regex,
                path=f"{path}.{k}" if path else k,
                changes=changes,
            )
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [
            _replace_in_obj(
                item,
                find_text=find_text,
                replace_with=replace_with,
                case_sensitive=case_sensitive,
                use_regex=use_regex,
                path=f"{path}[{i}]",
                changes=changes,
            )
            for i, item in enumerate(obj)
        ]
    if isinstance(obj, str):
        flags = 0 if case_sensitive else re.IGNORECASE
        pattern = find_text if use_regex else re.escape(find_text)
        new_str, n = re.subn(pattern, replace_with, obj, flags=flags)
        if n > 0 and new_str != obj:
            changes.append({"path": path, "old": obj, "new": new_str})
            return new_str
    return obj


def _set_by_dot_path(data: dict[str, Any], dot_path: str, new_value: Any) -> tuple[bool, Any]:
    """Устанавливает значение по вложенному ключу вида 'warranties.warranty_period.rus'."""
    parts = [p.strip() for p in dot_path.split(".") if p.strip()]
    if not parts:
        raise ValueError("Путь поля не может быть пустым.")
    curr: Any = data
    for p in parts[:-1]:
        if p not in curr or not isinstance(curr[p], dict):
            curr[p] = {}
        curr = curr[p]
    last = parts[-1]
    old_val = curr.get(last)
    if old_val == new_value:
        return False, old_val
    curr[last] = new_value
    return True, old_val


def run_bulk_patch(
    db: Session,
    *,
    document_ids: list[int],
    mode: str,  # "replace_text" | "set_field"
    find_text: str = "",
    replace_with: str = "",
    field_path: str = "",
    field_value: Any = None,
    section_filter: str = "",
    case_sensitive: bool = False,
    use_regex: bool = False,
    dry_run: bool = True,
) -> dict[str, Any]:
    """
    Выполняет предпросмотр (dry_run=True) или применение (dry_run=False) массовой правки.
    Утверждённые версии (ГОСТ 2.051) не мутируются — для них автоматически создаётся v(N+1).
    """
    if not document_ids:
        raise ValueError("Не выбраны документы для массовой правки.")

    docs = db.scalars(
        select(Document)
        .where(Document.id.in_(document_ids), Document.deleted_at.is_(None))
        .options(selectinload(Document.versions))
    ).all()

    report: list[dict[str, Any]] = []
    affected_docs = 0
    total_changes = 0
    branched_versions = 0

    for doc in docs:
        ver = next((v for v in doc.versions if v.id == doc.current_version_id), doc.versions[-1] if doc.versions else None)
        if not ver:
            continue

        content_copy = copy.deepcopy(ver.user_content_json or {})
        doc_changes: list[dict[str, Any]] = []

        if mode == "replace_text":
            if not find_text:
                raise ValueError("Укажите текст для поиска (find_text).")
            if section_filter and section_filter in content_copy:
                content_copy[section_filter] = _replace_in_obj(
                    content_copy[section_filter],
                    find_text=find_text,
                    replace_with=replace_with,
                    case_sensitive=case_sensitive,
                    use_regex=use_regex,
                    path=section_filter,
                    changes=doc_changes,
                )
            elif not section_filter:
                content_copy = _replace_in_obj(
                    content_copy,
                    find_text=find_text,
                    replace_with=replace_with,
                    case_sensitive=case_sensitive,
                    use_regex=use_regex,
                    path="",
                    changes=doc_changes,
                )
        elif mode == "set_field":
            changed, old_val = _set_by_dot_path(content_copy, field_path, field_value)
            if changed:
                doc_changes.append({
                    "path": field_path,
                    "old": "" if old_val is None else str(old_val),
                    "new": str(field_value),
                })
        else:
            raise ValueError(f"Неизвестный режим патчера: {mode}")

        if not doc_changes:
            continue

        affected_docs += 1
        total_changes += len(doc_changes)
        will_branch = ver.status == DocVersionStatus.APPROVED

        if not dry_run:
            if will_branch:
                next_num = max(v.version_num for v in doc.versions) + 1
                new_ver = DocumentVersion(
                    document_id=doc.id,
                    version_num=next_num,
                    revision_num=ver.revision_num,
                    status=DocVersionStatus.DRAFT,
                    user_content_json=content_copy,
                )
                db.add(new_ver)
                db.flush()
                doc.current_version_id = new_ver.id
                branched_versions += 1
            else:
                ver.user_content_json = content_copy
            doc.needs_rebuild = True

        report.append({
            "document_id": doc.id,
            "designation": doc.designation or f"Документ #{doc.id}",
            "doc_type": doc.doc_type,
            "version_num": ver.version_num,
            "will_branch_new_version": will_branch,
            "changes_count": len(doc_changes),
            "changes": doc_changes[:50],  # Ограничиваем вывод в UI для лёгкости
        })

    if not dry_run and affected_docs > 0:
        db.commit()

    return {
        "dry_run": dry_run,
        "checked_documents": len(docs),
        "affected_documents": affected_docs,
        "total_changes": total_changes,
        "branched_versions": branched_versions,
        "items": report,
    }