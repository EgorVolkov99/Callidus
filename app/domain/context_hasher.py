from __future__ import annotations

import hashlib
import json
from typing import Any

# Ключи метаданных, не влияющие на визуальное содержание или не зависящие от сборки
_IGNORED_META_KEYS = {"version_num"}


def _canonicalize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _canonicalize(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_canonicalize(x) for x in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def compute_context_hash(resolved_raw: dict[str, Any]) -> str:
    """
    Вычисляет детерминированный SHA-256 от всего собранного контекста документа
    (шаблон, язык, организация, подписанты, оборудование/системы, разделы JSON, история изменений).
    Любое изменение любого из этих параметров меняет хэш и инвалидирует старый PDF на DRAFT.
    """
    payload: dict[str, Any] = {}
    for k, v in resolved_raw.items():
        if k == "metadata" and isinstance(v, dict):
            payload[k] = {mk: mv for mk, mv in v.items() if mk not in _IGNORED_META_KEYS}
        else:
            payload[k] = v

    canonical = json.dumps(
        _canonicalize(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_version_pdf_stale(current_context_hash: str, version: Any) -> bool:
    """
    True, если у версии есть ранее собранный PDF, но текущий контекст документа
    изменился с момента той сборки (например, сменили шаблон, язык, подписанта или текст).
    """
    if not version or not getattr(version, "pdf_path", None):
        return False
    rendered = getattr(version, "rendered_context_hash", "") or ""
    if not rendered:
        # Для старых версий (до миграции Фазы 1) опираемся на флаг needs_rebuild документа
        doc = getattr(version, "document", None)
        return bool(doc and getattr(doc, "needs_rebuild", False))
    return rendered != current_context_hash
