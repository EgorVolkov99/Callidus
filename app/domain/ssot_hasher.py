from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from app.domain.ssot_policy import SignerRole, get_required_roles, normalize_doc_type

VOLATILE_EXACT_KEYS: frozenset[str] = frozenset({
    "job_id",
    "version_id",
    "created_at",
    "updated_at",
    "generated_at",
    "rendered_at",
    "temp_path",
    "output_path",
    "docx_path",
    "pdf_path",
    "vault_path",
    "cache_key",
    "rendered_context_hash",
    "needs_rebuild",
})
VOLATILE_SUFFIXES: tuple[str, ...] = ("_path", "_timestamp", "_cache")
IGNORED_META_KEYS: frozenset[str] = frozenset({"version_num"})

ROLE_FIELD_PREFIXES: dict[SignerRole, tuple[str, ...]] = {
    SignerRole.DESIGNER: ("designer",),
    SignerRole.INSPECTOR: ("inspector",),
    SignerRole.NORM_CONTROL: ("norm_control",),
    SignerRole.APPROVER: ("approver",),
}


def is_volatile_key(key: str) -> bool:
    low = key.strip().lower()
    return low in VOLATILE_EXACT_KEYS or any(low.endswith(sfx) for sfx in VOLATILE_SUFFIXES)


def canonicalize_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, Enum):
        return canonicalize_value(val.value)
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, Decimal):
        val = float(val)
    if isinstance(val, float):
        if val == 0.0:
            return 0
        return int(val) if val.is_integer() else round(val, 10)
    if isinstance(val, str):
        cleaned = val.replace("\r\n", "\n").replace("\r", "\n").strip()
        return cleaned if cleaned else None
    if isinstance(val, dict):
        out: dict[str, Any] = {}
        for k in sorted(val.keys(), key=lambda x: str(x)):
            ks = str(k)
            if is_volatile_key(ks):
                continue
            cv = canonicalize_value(val[k])
            if cv is not None:
                out[ks] = cv
        return out or None
    if isinstance(val, (set, frozenset)):
        items = [canonicalize_value(x) for x in val]
        items = [x for x in items if x is not None]
        items.sort(key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True))
        return items or None
    if isinstance(val, (list, tuple)):
        items = [canonicalize_value(x) for x in val]
        items = [x for x in items if x is not None]
        return items or None
    return str(val).strip() or None


def filter_company_by_doc_type(company: dict[str, Any], doc_type: str) -> dict[str, Any]:
    active_roles = set(get_required_roles(doc_type))
    inactive_prefixes = tuple(
        pfx
        for role, pfxs in ROLE_FIELD_PREFIXES.items()
        if role not in active_roles
        for pfx in pfxs
    )
    return {
        k: v
        for k, v in (company or {}).items()
        if not any(k == pfx or k.startswith(f"{pfx}_") for pfx in inactive_prefixes)
    }


def build_canonical_envelope(
    context: dict[str, Any],
    *,
    doc_type: str | None = None,
    builder_backend: str = "docxtpl",
    builder_version: str = "1.0.0",
    schema_version: str = "ssot-v1",
) -> dict[str, Any]:
    raw_meta = context.get("metadata") if isinstance(context.get("metadata"), dict) else {}
    norm_type = normalize_doc_type(doc_type or raw_meta.get("type"))
    ctx_copy = dict(context)
    if raw_meta:
        meta_copy = {k: v for k, v in raw_meta.items() if k not in IGNORED_META_KEYS}
        meta_copy["type"] = norm_type
        ctx_copy["metadata"] = meta_copy
    if isinstance(ctx_copy.get("company"), dict):
        ctx_copy["company"] = filter_company_by_doc_type(ctx_copy["company"], norm_type)
    payload = canonicalize_value(ctx_copy) or {}
    return {
        "schema_version": schema_version,
        "builder_backend": builder_backend.strip().lower(),
        "builder_version": builder_version.strip(),
        "doc_type": norm_type,
        "payload": payload,
    }


def canonical_dumps(
    context: dict[str, Any],
    *,
    doc_type: str | None = None,
    builder_backend: str = "docxtpl",
    builder_version: str = "1.0.0",
    schema_version: str = "ssot-v1",
) -> str:
    env = build_canonical_envelope(
        context,
        doc_type=doc_type,
        builder_backend=builder_backend,
        builder_version=builder_version,
        schema_version=schema_version,
    )
    return json.dumps(env, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def compute_canonical_context_hash(
    context: dict[str, Any],
    *,
    doc_type: str | None = None,
    builder_backend: str = "docxtpl",
    builder_version: str = "1.0.0",
    schema_version: str = "ssot-v1",
) -> str:
    raw = canonical_dumps(
        context,
        doc_type=doc_type,
        builder_backend=builder_backend,
        builder_version=builder_version,
        schema_version=schema_version,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
