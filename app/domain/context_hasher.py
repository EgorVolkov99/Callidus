from __future__ import annotations

from typing import Any

from app.domain.ssot_hasher import compute_canonical_context_hash


def compute_context_hash(
    resolved_raw: dict[str, Any],
    *,
    builder_backend: str = "docxtpl",
    builder_version: str = "1.0.0",
) -> str:
    """
    Детерминированный SHA-256 от собранного контекста документа.
    Делегирует в канонический SSOT-хэшер (игнорирует metadata.version_num,
    волатильные пути/таймстемпы и неактивные роли подписантов для типа документа).
    """
    return compute_canonical_context_hash(
        resolved_raw,
        builder_backend=builder_backend,
        builder_version=builder_version,
    )


def is_version_pdf_stale(current_context_hash: str, version: Any) -> bool:
    """
    True, если у версии есть ранее собранный PDF, но текущий контекст документа
    изменился с момента той сборки (шаблон, язык, подписант, SSOT или версия билдера).
    """
    if not version or not getattr(version, "pdf_path", None):
        return False
    rendered = getattr(version, "rendered_context_hash", "") or ""
    if not rendered:
        doc = getattr(version, "document", None)
        return bool(doc and getattr(doc, "needs_rebuild", False))
    return rendered != current_context_hash
