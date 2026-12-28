from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Iterable

DRIFT_RANK: dict[str, int] = {
    "synced": 0,
    "soft_drift": 1,
    "drifted": 2,
}

STRICT_LINK_TYPES: frozenset[str] = frozenset({"derived_from"})


@dataclass(frozen=True)
class DependencyEdge:
    """
    Направленная связь документа (соответствует DocumentLink):
    source_doc_id --[link_type]--> target_doc_id.
    Семантика: source_doc_id зависит от / ссылается на target_doc_id
    (например, ЗК --[derived_from]--> ТК, ПС --[references_manual]--> РЭ).
    При изменении target_doc_id затронут зависимый source_doc_id.
    """

    source_doc_id: int
    target_doc_id: int
    link_type: str = "references"
    sync_policy: str = "soft"


@dataclass(frozen=True)
class DownstreamImpact:
    document_id: int
    drift_status: str  # "drifted" | "soft_drift"
    reason: str        # "upstream_doc_updated" | "referenced_doc_updated"
    via_doc_id: int
    link_type: str
    depth: int


def merge_drift_status(current: str | None, incoming: str) -> str:
    """Объединяет статусы дрифта без понижения серьёзности (synced < soft_drift < drifted)."""
    cur = (current or "synced").strip().lower()
    inc = (incoming or "synced").strip().lower()
    return inc if DRIFT_RANK.get(inc, 0) > DRIFT_RANK.get(cur, 0) else cur


def append_drift_reason(
    existing: list[dict[str, Any]] | None,
    entry: dict[str, Any],
) -> list[dict[str, Any]]:
    """Добавляет или обновляет запись о причине дрифта с дедупликацией по (reason, source)."""
    items = [dict(r) for r in (existing or []) if isinstance(r, dict)]
    key = (entry.get("reason"), entry.get("source"))
    for idx, cur in enumerate(items):
        if (cur.get("reason"), cur.get("source")) == key:
            merged = dict(cur)
            merged.update(entry)
            items[idx] = merged
            return items
    items.append(dict(entry))
    return items


def _edge_impact(edge: DependencyEdge) -> tuple[str, str] | None:
    policy = (edge.sync_policy or "soft").strip().lower()
    if policy == "manual":
        return None
    ltype = (edge.link_type or "references").strip().lower()
    if policy == "strict" or ltype in STRICT_LINK_TYPES:
        return "drifted", "upstream_doc_updated"
    return "soft_drift", "referenced_doc_updated"


def detect_dependency_cycle(
    edges: Iterable[DependencyEdge],
    *,
    source_doc_id: int,
    target_doc_id: int,
    strict_only: bool = False,
) -> bool:
    """
    Возвращает True, если добавление ребра source_doc_id -> target_doc_id
    создаст петлю или цикл в графе зависимостей документов.
    """
    if source_doc_id == target_doc_id:
        return True

    adj: dict[int, list[int]] = {}
    for e in edges:
        if strict_only:
            ltype = (e.link_type or "").strip().lower()
            policy = (e.sync_policy or "").strip().lower()
            if ltype not in STRICT_LINK_TYPES and policy != "strict":
                continue
        adj.setdefault(e.source_doc_id, []).append(e.target_doc_id)

    visited: set[int] = set()
    queue: deque[int] = deque([target_doc_id])
    while queue:
        node = queue.popleft()
        if node == source_doc_id:
            return True
        if node in visited:
            continue
        visited.add(node)
        for nxt in adj.get(node, ()):
            if nxt not in visited:
                queue.append(nxt)
    return False


def collect_downstream_impacts(
    edges: Iterable[DependencyEdge],
    root_doc_ids: Iterable[int],
    *,
    max_depth: int = 8,
) -> list[DownstreamImpact]:
    """
    Выполняет безопасный к циклам BFS по зависимым документам при изменении root_doc_ids.
    - Ребро source -> target означает «source зависит от target», поэтому идём от target к source.
    - Политика manual пропускается; derived_from / strict -> drifted; references / supplements -> soft_drift.
    - При множественных путях побеждает более строгий статус (drifted > soft_drift).
    """
    roots = set(root_doc_ids)
    if not roots:
        return []

    reverse_adj: dict[int, list[DependencyEdge]] = {}
    for edge in edges:
        if edge.source_doc_id == edge.target_doc_id:
            continue
        reverse_adj.setdefault(edge.target_doc_id, []).append(edge)

    best: dict[int, DownstreamImpact] = {}
    queue: deque[tuple[int, int, str]] = deque((rid, 0, "drifted") for rid in sorted(roots))

    while queue:
        curr_id, depth, curr_status = queue.popleft()
        if depth >= max_depth:
            continue

        for edge in reverse_adj.get(curr_id, ()):
            dep_id = edge.source_doc_id
            if dep_id in roots:
                continue
            impact_pair = _edge_impact(edge)
            if impact_pair is None:
                continue

            edge_status, reason = impact_pair
            eff_status = (
                "soft_drift"
                if (curr_status == "soft_drift" or edge_status == "soft_drift")
                else "drifted"
            )
            eff_reason = "referenced_doc_updated" if eff_status == "soft_drift" else reason

            candidate = DownstreamImpact(
                document_id=dep_id,
                drift_status=eff_status,
                reason=eff_reason,
                via_doc_id=curr_id,
                link_type=edge.link_type,
                depth=depth + 1,
            )

            prev = best.get(dep_id)
            if prev is None:
                best[dep_id] = candidate
                queue.append((dep_id, depth + 1, eff_status))
            else:
                prev_rank = DRIFT_RANK.get(prev.drift_status, 0)
                cand_rank = DRIFT_RANK.get(candidate.drift_status, 0)
                if cand_rank > prev_rank or (cand_rank == prev_rank and candidate.depth < prev.depth):
                    best[dep_id] = candidate
                    queue.append((dep_id, depth + 1, eff_status))

    return sorted(best.values(), key=lambda x: (x.depth, x.document_id))
