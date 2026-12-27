from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FieldSpec:
    """Декларативное описание поля/подраздела внутри секции документа."""
    key: str
    title_rus: str
    title_eng: str
    kind: str  # text_bi | list_bi | table_2d_bi | table_2d_flat | dict_list_bi | kv_bi | columnar_bi | object_bi | scalar
    required: bool = False
    columns_rus: tuple[str, ...] = ()
    columns_eng: tuple[str, ...] = ()
    dict_keys: tuple[str, ...] = ()
    subfields: tuple["FieldSpec", ...] = ()
    default_rus: Any = None
    default_eng: Any = None
    example_rus: Any = None
    example_eng: Any = None


@dataclass(frozen=True)
class SectionSpec:
    """Декларативное описание корневого раздела документа."""
    key: str
    title_rus: str
    title_eng: str
    required: bool = True
    kind: str = "section"  # section | text_bi | dict_list_bi | kv_bi | columnar_bi | flat_object
    fields: tuple[FieldSpec, ...] = ()
    columns_rus: tuple[str, ...] = ()
    columns_eng: tuple[str, ...] = ()
    dict_keys: tuple[str, ...] = ()
    example_rus: Any = None
    example_eng: Any = None


@dataclass(frozen=True)
class DocTypeSchema:
    code: str
    trigger: str
    rules_file: str
    example_file: str
    sections: tuple[SectionSpec, ...] = field(default_factory=tuple)
    auto_managed: bool = False  # True для ВРК/ВРС/ВЭ (наполняются из БД)


def _empty_for_field(f: FieldSpec) -> Any:
    if f.kind == "text_bi":
        return {"rus": f.default_rus or "", "eng": f.default_eng or ""}
    if f.kind == "list_bi":
        return {"rus": [], "eng": []}
    if f.kind == "table_2d_bi":
        return {"rus": [], "eng": []}
    if f.kind == "table_2d_flat":
        return []
    if f.kind == "dict_list_bi":
        return {"rus": [], "eng": []}
    if f.kind == "kv_bi":
        return {"rus": {}, "eng": {}}
    if f.kind == "columnar_bi":
        return {
            "rus": {col: [] for col in f.columns_rus},
            "eng": {col: [] for col in f.columns_eng},
        }
    if f.kind == "object_bi":
        rus_obj: dict[str, Any] = {}
        eng_obj: dict[str, Any] = {}
        for sf in f.subfields:
            if sf.kind == "list_bi":
                rus_obj[sf.key] = []
                eng_obj[sf.key] = []
            elif sf.kind == "dict_list_bi":
                rus_obj[sf.key] = []
                eng_obj[sf.key] = []
            elif sf.kind == "scalar":
                rus_obj[sf.key] = copy.deepcopy(sf.default_rus)
                eng_obj[sf.key] = copy.deepcopy(sf.default_eng)
            else:
                rus_obj[sf.key] = "" if sf.default_rus is None else copy.deepcopy(sf.default_rus)
                eng_obj[sf.key] = "" if sf.default_eng is None else copy.deepcopy(sf.default_eng)
        return {"rus": rus_obj, "eng": eng_obj}
    if f.kind == "scalar":
        return copy.deepcopy(f.default_rus)
    return {}


def _skeleton_for_field(f: FieldSpec) -> Any:
    if f.kind == "text_bi":
        return {
            "rus": f.example_rus if f.example_rus is not None else "...",
            "eng": f.example_eng if f.example_eng is not None else "...",
        }
    if f.kind == "list_bi":
        return {
            "rus": copy.deepcopy(f.example_rus) if f.example_rus is not None else ["..."],
            "eng": copy.deepcopy(f.example_eng) if f.example_eng is not None else ["..."],
        }
    if f.kind == "table_2d_bi":
        return {
            "rus": [list(f.columns_rus)] if f.columns_rus else [["..."]],
            "eng": [list(f.columns_eng)] if f.columns_eng else [["..."]],
        }
    if f.kind == "table_2d_flat":
        return [list(f.columns_rus)] if f.columns_rus else [["..."]]
    if f.kind == "dict_list_bi":
        if f.example_rus is not None or f.example_eng is not None:
            return {
                "rus": copy.deepcopy(f.example_rus or []),
                "eng": copy.deepcopy(f.example_eng or []),
            }
        row = {k: "" for k in f.dict_keys} if f.dict_keys else {"name": "..."}
        return {"rus": [row], "eng": [dict(row)]}
    if f.kind == "kv_bi":
        return {
            "rus": copy.deepcopy(f.example_rus) if f.example_rus is not None else {"Группа": {"Параметр": "..."}},
            "eng": copy.deepcopy(f.example_eng) if f.example_eng is not None else {"Group": {"Parameter": "..."}},
        }
    if f.kind == "columnar_bi":
        return {
            "rus": {col: ["..."] for col in f.columns_rus},
            "eng": {col: ["..."] for col in f.columns_eng},
        }
    if f.kind == "object_bi":
        return _empty_for_field(f)
    if f.kind == "scalar":
        return copy.deepcopy(f.example_rus if f.example_rus is not None else f.default_rus)
    return {}


def build_empty_from_schema(schema: DocTypeSchema) -> dict[str, Any]:
    """Генерирует чистый пустой JSON-шаблон нового документа (без заглушек '...')."""
    out: dict[str, Any] = {}
    for sec in schema.sections:
        if sec.kind == "text_bi":
            out[sec.key] = {"rus": "", "eng": ""}
        elif sec.kind == "dict_list_bi":
            out[sec.key] = {"rus": [], "eng": []}
        elif sec.kind == "kv_bi":
            out[sec.key] = {"rus": {}, "eng": {}}
        elif sec.kind == "columnar_bi":
            out[sec.key] = {
                "rus": {c: [] for c in sec.columns_rus},
                "eng": {c: [] for c in sec.columns_eng},
            }
        elif sec.kind == "flat_object":
            out[sec.key] = {f.key: _empty_for_field(f) for f in sec.fields}
        else:
            sec_dict: dict[str, Any] = {}
            for f in sec.fields:
                if f.kind == "table_2d_flat" and f.key.endswith("_rus"):
                    sec_dict[f.key] = []
                else:
                    sec_dict[f.key] = _empty_for_field(f)
            out[sec.key] = sec_dict
    return out


def build_skeleton_from_schema(schema: DocTypeSchema) -> dict[str, Any]:
    """Генерирует эталонный каркас JSON для промптов NotebookLM."""
    out: dict[str, Any] = {}
    for sec in schema.sections:
        if sec.kind == "text_bi":
            out[sec.key] = {"rus": "...", "eng": "..."}
        elif sec.kind == "dict_list_bi":
            row_r = copy.deepcopy(sec.example_rus) if sec.example_rus is not None else ([{k: "..." for k in sec.dict_keys}] if sec.dict_keys else [])
            row_e = copy.deepcopy(sec.example_eng) if sec.example_eng is not None else ([{k: "..." for k in sec.dict_keys}] if sec.dict_keys else [])
            out[sec.key] = {"rus": row_r, "eng": row_e}
        elif sec.kind == "kv_bi":
            out[sec.key] = {
                "rus": copy.deepcopy(sec.example_rus or {"Группа параметров": {"Параметр": "..."}}),
                "eng": copy.deepcopy(sec.example_eng or {"Parameter group": {"Parameter": "..."}}),
            }
        elif sec.kind == "columnar_bi":
            out[sec.key] = {
                "rus": {c: ["..."] for c in sec.columns_rus},
                "eng": {c: ["..."] for c in sec.columns_eng},
            }
        elif sec.kind == "flat_object":
            out[sec.key] = {f.key: _skeleton_for_field(f) for f in sec.fields}
        else:
            out[sec.key] = {f.key: _skeleton_for_field(f) for f in sec.fields}
    return out


def serialize_schema_for_ui(schema: DocTypeSchema) -> dict[str, Any]:
    """Сериализует декларативную схему типа документа для UI (Фаза 5: добавление/удаление разделов)."""
    def _ser_field(f: FieldSpec) -> dict[str, Any]:
        return {
            "key": f.key,
            "title_rus": f.title_rus,
            "title_eng": f.title_eng,
            "kind": f.kind,
            "required": f.required,
            "columns_rus": list(f.columns_rus),
            "columns_eng": list(f.columns_eng),
            "dict_keys": list(f.dict_keys),
            "empty_value": _empty_for_field(f),
        }

    return {
        "code": schema.code,
        "trigger": schema.trigger,
        "auto_managed": schema.auto_managed,
        "empty_template": build_empty_from_schema(schema),
        "sections": [
            {
                "key": s.key,
                "title_rus": s.title_rus,
                "title_eng": s.title_eng,
                "required": s.required,
                "kind": s.kind,
                "columns_rus": list(s.columns_rus),
                "columns_eng": list(s.columns_eng),
                "dict_keys": list(s.dict_keys),
                "fields": [_ser_field(f) for f in s.fields],
            }
            for s in schema.sections
        ],
    }
