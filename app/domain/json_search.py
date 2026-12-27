from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class JsonSearchOptions:
    query: str
    replace_with: str | None = None
    is_regex: bool = False
    case_sensitive: bool = False
    whole_word: bool = False
    key_filter: str = ""
    lang_filter: str = "all"  # all | rus | eng


@dataclass(frozen=True)
class JsonMatch:
    path: str
    json_path: list[str | int]
    key_name: str
    lang: str  # rus | eng | neutral
    line: int | None
    before: str
    after: str | None
    occurrences: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "json_path": self.json_path,
            "key_name": self.key_name,
            "lang": self.lang,
            "line": self.line,
            "before": self.before,
            "after": self.after,
            "occurrences": self.occurrences,
        }


def compile_search_pattern(options: JsonSearchOptions) -> re.Pattern[str]:
    if not options.query:
        raise ValueError("Строка поиска не может быть пустой.")
    raw = options.query if options.is_regex else re.escape(options.query)
    if options.whole_word:
        raw = rf"\b(?:{raw})\b"
    flags = 0 if options.case_sensitive else re.IGNORECASE
    try:
        return re.compile(raw, flags)
    except re.error as exc:
        raise ValueError(f"Некорректное регулярное выражение: {exc}") from exc


def _detect_lang(json_path: list[str | int]) -> str:
    for part in reversed(json_path):
        if isinstance(part, str):
            low = part.lower()
            if low == "rus" or low.endswith("_rus"):
                return "rus"
            if low == "eng" or low.endswith("_eng"):
                return "eng"
    return "neutral"


def _format_path(json_path: list[str | int]) -> str:
    out = ""
    for part in json_path:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out = f"{out}.{part}" if out else part
    return out or "root"


def _build_line_locator(data: dict[str, Any]) -> list[str]:
    return json.dumps(data, ensure_ascii=False, indent=2).splitlines()


def _locate_line(lines: list[str], json_path: list[str | int]) -> int | None:
    if not lines or not json_path:
        return None
    search_from = 0
    depth = 0
    matched_any = False

    for part in json_path:
        expected_indent = "  " * (depth + 1)
        found_idx: int | None = None
        if isinstance(part, str):
            needle = f'{expected_indent}"{part}":'
            for i in range(search_from, len(lines)):
                ln = lines[i]
                if i > search_from and (len(ln) - len(ln.lstrip(" "))) < len(expected_indent):
                    break
                if ln.startswith(needle):
                    found_idx = i
                    break
        elif isinstance(part, int):
            item_idx = -1
            for i in range(search_from + 1, len(lines)):
                ln = lines[i]
                lead = len(ln) - len(ln.lstrip(" "))
                if lead < len(expected_indent):
                    break
                if lead == len(expected_indent) and ln[lead] not in ("}", "]"):
                    item_idx += 1
                    if item_idx == part:
                        found_idx = i
                        break
        if found_idx is None:
            return (search_from + 1) if matched_any else None
        search_from = found_idx
        depth += 1
        matched_any = True

    return (search_from + 1) if matched_any else None


def _passes_filters(json_path: list[str | int], key_name: str, lang: str, options: JsonSearchOptions) -> bool:
    if options.lang_filter in ("rus", "eng") and lang != options.lang_filter:
        return False
    kf = (options.key_filter or "").strip().lower()
    if kf:
        path_str = _format_path(json_path).lower()
        if kf not in key_name.lower() and kf not in path_str:
            return False
    return True


def find_matches_in_json(
    data: dict[str, Any],
    options: JsonSearchOptions,
) -> list[JsonMatch]:
    """Рекурсивно находит все совпадения в строковых значениях JSON-документа."""
    pattern = compile_search_pattern(options)
    lines = _build_line_locator(data)
    matches: list[JsonMatch] = []

    def _walk(node: Any, path: list[str | int], key_name: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                _walk(v, [*path, str(k)], str(k))
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, [*path, idx], key_name)
        elif isinstance(node, str) and node:
            lang = _detect_lang(path)
            if not _passes_filters(path, key_name, lang, options):
                return
            found = list(pattern.finditer(node))
            if not found:
                return
            after_val: str | None = None
            if options.replace_with is not None:
                after_val = pattern.sub(options.replace_with, node)
            matches.append(
                JsonMatch(
                    path=_format_path(path),
                    json_path=path,
                    key_name=key_name,
                    lang=lang,
                    line=_locate_line(lines, path),
                    before=node,
                    after=after_val,
                    occurrences=len(found),
                )
            )

    _walk(data, [], "")
    return matches


def apply_replacements_to_json(
    data: dict[str, Any],
    options: JsonSearchOptions,
    *,
    selected_paths: set[str] | None = None,
) -> tuple[dict[str, Any], list[JsonMatch]]:
    """Применяет замену ко всем (или выбранным по path) совпадениям и возвращает (new_data, applied)."""
    if options.replace_with is None:
        raise ValueError("Не указана строка замены (replace_with).")

    pattern = compile_search_pattern(options)
    lines = _build_line_locator(data)
    applied: list[JsonMatch] = []

    def _transform(node: Any, path: list[str | int], key_name: str) -> Any:
        if isinstance(node, dict):
            return {k: _transform(v, [*path, str(k)], str(k)) for k, v in node.items()}
        if isinstance(node, list):
            return [_transform(item, [*path, idx], key_name) for idx, item in enumerate(node)]
        if isinstance(node, str) and node:
            lang = _detect_lang(path)
            path_str = _format_path(path)
            if selected_paths is not None and path_str not in selected_paths:
                return node
            if not _passes_filters(path, key_name, lang, options):
                return node
            new_str, n = pattern.subn(options.replace_with, node)
            if n > 0 and new_str != node:
                applied.append(
                    JsonMatch(
                        path=path_str,
                        json_path=path,
                        key_name=key_name,
                        lang=lang,
                        line=_locate_line(lines, path),
                        before=node,
                        after=new_str,
                        occurrences=n,
                    )
                )
                return new_str
        return node

    new_data = _transform(copy.deepcopy(data), [], "")
    return new_data, applied
