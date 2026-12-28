from __future__ import annotations

from typing import Any

from app.domain.ssot_hasher import build_canonical_envelope
from app.domain.ssot_policy import FieldScope, classify_field_path, normalize_doc_type
from app.schemas.ssot_contract import DriftItemDTO, DriftStatus


def _flatten_canonical(obj: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(obj, dict):
        flat: dict[str, Any] = {}
        for k, v in obj.items():
            sub = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                flat.update(_flatten_canonical(v, sub))
            else:
                flat[sub] = v
        return flat
    return {prefix: obj} if prefix else {}


def _resolve_source_label(path: str, sources_used: dict[str, str], fallback_owner: str) -> str:
    if path in sources_used:
        return sources_used[path]
    parts = path.split(".")
    for end in range(len(parts) - 1, 0, -1):
        cand = ".".join(parts[:end])
        if cand in sources_used:
            return sources_used[cand]
    return fallback_owner


def compute_drift_diff(
    baseline_snapshot: dict[str, Any] | None,
    current_context: dict[str, Any],
    *,
    doc_type: str,
    sources_used: dict[str, str] | None = None,
    builder_backend: str = "docxtpl",
    builder_version: str = "1.0.0",
) -> list[DriftItemDTO]:
    """
    Сравнивает последний сохранённый снапшот (resolved_snapshot_json) с текущим
    собранным контекстом. Игнорирует волатильные ключи и неактивные роли подписантов.
    """
    if not baseline_snapshot:
        return []

    norm_type = normalize_doc_type(doc_type)
    old_env = build_canonical_envelope(
        baseline_snapshot,
        doc_type=norm_type,
        builder_backend=builder_backend,
        builder_version=builder_version,
    )["payload"]
    new_env = build_canonical_envelope(
        current_context,
        doc_type=norm_type,
        builder_backend=builder_backend,
        builder_version=builder_version,
    )["payload"]

    old_flat = _flatten_canonical(old_env)
    new_flat = _flatten_canonical(new_env)
    sources = sources_used or {}
    diff_items: list[DriftItemDTO] = []

    for path in sorted(set(old_flat.keys()) | set(new_flat.keys())):
        old_val = old_flat.get(path)
        new_val = new_flat.get(path)
        if old_val == new_val:
            continue
        rule = classify_field_path(path)
        severity = (
            "blocking"
            if rule.scope in (FieldScope.SSOT_LOCKED, FieldScope.INHERITED_OVERRIDABLE)
            else "warning"
        )
        diff_items.append(
            DriftItemDTO(
                field_path=path,
                old_value=old_val,
                new_value=new_val,
                source=_resolve_source_label(path, sources, rule.owner),
                scope=rule.scope,
                severity=severity,
            )
        )
    return diff_items


def classify_drift_status(
    diff_items: list[DriftItemDTO],
    *,
    has_baseline: bool,
    current_hash: str,
    rendered_hash: str = "",
    builder_changed: bool = False,
) -> DriftStatus:
    if any(item.severity == "blocking" for item in diff_items) or builder_changed:
        return DriftStatus.DRIFTED
    if diff_items:
        return DriftStatus.SOFT_DRIFT
    if rendered_hash and rendered_hash != current_hash:
        return DriftStatus.DRIFTED
    if not has_baseline:
        return DriftStatus.SYNCED
    return DriftStatus.SYNCED
