from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EffectiveDocSettings:
    master_title: str | None
    language: str | None
    issuing_org_id: int | None
    master_title_source: str  # generation | document | task | project | none
    language_source: str      # generation | document | task | project | none
    issuing_org_source: str   # generation | document | task | project | default
    missing_fields: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_complete(self) -> bool:
        return len(self.missing_fields) == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "master_title": self.master_title,
            "language": self.language,
            "issuing_org_id": self.issuing_org_id,
            "master_title_source": self.master_title_source,
            "language_source": self.language_source,
            "issuing_org_source": self.issuing_org_source,
            "missing_fields": list(self.missing_fields),
            "is_complete": self.is_complete,
        }


def _pick_active_task_for_doc(doc: Any, explicit_task: Any | None = None) -> Any | None:
    if explicit_task is not None:
        return explicit_task
    task_links = getattr(doc, "task_links", None) or []
    active_tasks = []
    for td in task_links:
        t = getattr(td, "task", None)
        if t is not None and getattr(t, "deleted_at", None) is None:
            active_tasks.append(t)
    if not active_tasks:
        return None
    # Предпочитаем самую свежую задачу, в которой задано хотя бы одно переопределение
    active_tasks.sort(key=lambda t: getattr(t, "id", 0), reverse=True)
    for t in active_tasks:
        if (
            getattr(t, "master_title_override", None)
            or getattr(t, "language_override", None)
            or getattr(t, "issuing_org_override_id", None)
        ):
            return t
    return active_tasks[0]


def resolve_effective_settings(
    doc: Any,
    *,
    task: Any | None = None,
    master_title_override: str | None = None,
    language_override: str | None = None,
    issuing_org_override_id: int | None = None,
) -> EffectiveDocSettings:
    """
    Цепочка наследования настроек оформления:
    GenerationOverride -> DocumentOverride -> TaskOverride -> ProjectDefault -> None.
    """
    eff_task = _pick_active_task_for_doc(doc, task)
    project = getattr(doc, "project", None)

    def _resolve_field(
        gen_val: Any, doc_val: Any, task_val: Any, proj_val: Any, empty_source: str = "none"
    ) -> tuple[Any, str]:
        if gen_val not in (None, ""):
            return gen_val, "generation"
        if doc_val not in (None, ""):
            return doc_val, "document"
        if task_val not in (None, ""):
            return task_val, "task"
        if proj_val not in (None, ""):
            return proj_val, "project"
        return None, empty_source

    mt, mt_src = _resolve_field(
        master_title_override,
        getattr(doc, "master_title_override", None),
        getattr(eff_task, "master_title_override", None) if eff_task else None,
        getattr(project, "master_title", None) if project else None,
    )
    lang, lang_src = _resolve_field(
        language_override,
        getattr(doc, "language_override", None),
        getattr(eff_task, "language_override", None) if eff_task else None,
        getattr(project, "language", None) if project else None,
    )
    org_id, org_src = _resolve_field(
        issuing_org_override_id,
        getattr(doc, "issuing_org_override_id", None),
        getattr(eff_task, "issuing_org_override_id", None) if eff_task else None,
        getattr(project, "issuing_org_id", None) if project else None,
        empty_source="default",
    )

    missing: list[str] = []
    if not mt:
        missing.append("master_title")
    if not lang:
        missing.append("language")

    return EffectiveDocSettings(
        master_title=mt,
        language=lang,
        issuing_org_id=org_id,
        master_title_source=mt_src,
        language_source=lang_src,
        issuing_org_source=org_src,
        missing_fields=tuple(missing),
    )


def _uniq(items: list[str]) -> list[str]:
    return list(dict.fromkeys(x.strip() for x in items if x and x.strip()))


def _find_lca_node(system_chains: list[list[Any]]) -> Any | None:
    """
    Находит ближайшего общего предка (LCA) среди цепочек [leaf, parent, ..., root].
    Возвращает узел ProjectSystem или None, если общего предка нет.
    """
    if not system_chains:
        return None
    # Разворачиваем каждую цепочку от корня к листу: [root, ..., leaf]
    root_to_leaf = [list(reversed(ch)) for ch in system_chains if ch]
    if not root_to_leaf:
        return None

    min_len = min(len(path) for path in root_to_leaf)
    lca = None
    for idx in range(min_len):
        first_node = root_to_leaf[0][idx]
        first_id = getattr(first_node, "id", None)
        if first_id is None:
            break
        if all(getattr(path[idx], "id", None) == first_id for path in root_to_leaf[1:]):
            lca = first_node
        else:
            break
    return lca


def resolve_title_systems(
    doc: Any,
    system_chains: list[list[Any]],
) -> dict[str, str]:
    """
    Формирует компактное отображение систем для титульного листа (А14) и полное для текста.
    - Ручной override на документе имеет высший приоритет.
    - При 1–2 системах выводятся полные наименования.
    - При >=3 системах выполняется свёртка до общего родителя (LCA) + компактного перечня кодов.
    """
    # Уникальные листовые системы в порядке появления
    seen_leaf_ids: set[int] = set()
    unique_chains: list[list[Any]] = []
    for ch in system_chains:
        if not ch:
            continue
        leaf = ch[0]
        lid = getattr(leaf, "id", id(leaf))
        if lid not in seen_leaf_ids:
            seen_leaf_ids.add(lid)
            unique_chains.append(ch)

    codes = _uniq([getattr(ch[0], "code", "") for ch in unique_chains])
    full_rus_list = _uniq([getattr(ch[0], "name_rus", "") for ch in unique_chains])
    full_eng_list = _uniq([getattr(ch[0], "name_eng", "") or getattr(ch[0], "name_rus", "") for ch in unique_chains])

    full_rus = ", ".join(full_rus_list)
    full_eng = ", ".join(full_eng_list)

    n = len(unique_chains)
    if n == 0:
        auto_rus, auto_eng = "", ""
    elif n <= 2:
        auto_rus, auto_eng = full_rus, full_eng
    else:
        lca = _find_lca_node(unique_chains)
        lca_rus = (getattr(lca, "name_rus", "") or "").strip() if lca else ""
        lca_eng = ((getattr(lca, "name_eng", "") or lca_rus).strip()) if lca else ""

        if lca_rus:
            if codes and len(codes) <= 6:
                code_str = ", ".join(codes)
                auto_rus = f"{lca_rus} ({code_str})"
                auto_eng = f"{lca_eng} ({code_str})"
            else:
                auto_rus = f"{lca_rus} ({n} систем)"
                auto_eng = f"{lca_eng} ({n} systems)"
        else:
            if len(codes) <= 6 and codes:
                code_str = ", ".join(codes)
                auto_rus = f"Системы {code_str}"
                auto_eng = f"Systems {code_str}"
            elif codes:
                head = ", ".join(codes[:5])
                auto_rus = f"Системы {head} и др. ({n} шт.)"
                auto_eng = f"Systems {head}, etc. ({n} total)"
            else:
                auto_rus = f"Системы объекта ({n} шт.)"
                auto_eng = f"Facility systems ({n} total)"

    ov_rus = (getattr(doc, "system_display_override_rus", None) or "").strip()
    ov_eng = (getattr(doc, "system_display_override_eng", None) or "").strip()

    return {
        "product_system_code": ", ".join(codes),
        "product_system_rus": ov_rus or auto_rus,
        "product_system_eng": ov_eng or auto_eng,
        "product_system_full_rus": full_rus,
        "product_system_full_eng": full_eng,
    }
