from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from docx import Document as open_docx
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from jinja2 import Environment, Undefined

from engine.builders.header_signatures import inject_form2_header_signatures
from engine.builders.ooxml_utils import MC_NS, W_NS

logger = logging.getLogger("callidus")

_OPAQUE_RUN_CHILDREN = frozenset({
    f"{{{W_NS}}}drawing",
    f"{{{W_NS}}}pict",
    f"{{{W_NS}}}object",
    f"{{{W_NS}}}fldChar",
    f"{{{W_NS}}}instrText",
    f"{{{MC_NS}}}AlternateContent",
})
_TRANSPARENT_P_CHILDREN = frozenset({
    f"{{{W_NS}}}pPr",
    f"{{{W_NS}}}bookmarkStart",
    f"{{{W_NS}}}bookmarkEnd",
    f"{{{W_NS}}}proofErr",
    f"{{{W_NS}}}permStart",
    f"{{{W_NS}}}permEnd",
})
_BREAK_RUN_CHILDREN = frozenset({
    f"{{{W_NS}}}br",
    f"{{{W_NS}}}cr",
    f"{{{W_NS}}}tab",
})
_SMART_QUOTES_RE = re.compile(r"[\u2018\u2019\u201A\u201B]")
_SMART_DQUOTES_RE = re.compile(r"[\u201C\u201D\u201E\u201F]")
_JINJA_TAG_RE = re.compile(r"(\{\{.*?\}\}|\{%.*?%\})", re.DOTALL)


class _SilentUndefined(Undefined):
    def __str__(self) -> str:
        return ""

    def __bool__(self) -> bool:
        return False

    def __iter__(self):
        return iter(())


_JINJA_ENV = Environment(undefined=_SilentUndefined, autoescape=False)


def resolve_master_template_path(
    templates_dir: Path,
    master_name: str,
    language: str,
) -> Path | None:
    masters_dir = templates_dir / "ms_word" / "masters"
    if not masters_dir.exists():
        return None
    for cand_name in (
        f"{master_name}_{language}.docx",
        f"base_{language}.docx",
        f"{master_name}_rus-eng.docx",
        "base_rus-eng.docx",
    ):
        cand = masters_dir / cand_name
        if cand.exists():
            return cand
    return None


def _normalize_jinja_expr(text: str) -> str:
    def _clean(match: re.Match[str]) -> str:
        raw = match.group(0)
        raw = _SMART_QUOTES_RE.sub("'", raw)
        raw = _SMART_DQUOTES_RE.sub('"', raw)
        if raw.startswith("{{p "):
            raw = "{{" + raw[4:]
        return raw

    return _JINJA_TAG_RE.sub(_clean, text)


def _render_jinja_text(text: str, render_ctx: dict[str, Any]) -> str:
    if "{{" not in text and "{%" not in text:
        return text
    cleaned = _normalize_jinja_expr(text)
    try:
        rendered = _JINJA_ENV.from_string(cleaned).render(**render_ctx)
        if rendered.strip() == "()" and "kks_code" in cleaned:
            return ""
        return rendered
    except Exception as exc:
        logger.warning(f"[MasterTemplateEngine] Ошибка Jinja '{cleaned[:80]}': {exc}")
        return _JINJA_TAG_RE.sub("", cleaned)


def _has_unclosed_jinja(text: str) -> bool:
    if text.count("{{") > text.count("}}"):
        return True
    if text.count("{%") > text.count("%}"):
        return True
    return False


def _is_opaque_run(run_el: Any) -> bool:
    return any(child.tag in _OPAQUE_RUN_CHILDREN for child in run_el)


def _render_paragraph_runs(p_el: Any, render_ctx: dict[str, Any]) -> None:
    """
    Надёжный рендер Jinja2 в абзаце OOXML:
    - проходит сквозь bookmarkStart/bookmarkEnd/proofErr и <w:lastRenderedPageBreak/>;
    - корректно обрабатывает <w:br/> внутри run (например, <w:br/><w:t>{{ ... }}</w:t>);
    - не трогает поля Word (PAGE/NUMPAGES), рисунки и вложенные текстовые блоки;
    - сохраняет шрифт и стиль первого <w:t> в каждом сегменте.
    """
    t_seg: list[Any] = []

    def _flush() -> None:
        if not t_seg:
            return
        combined = "".join(t.text or "" for t in t_seg)
        if "{{" in combined or "{%" in combined:
            rendered = _render_jinja_text(combined, render_ctx)
            first_t = t_seg[0]
            first_t.text = rendered
            if rendered.startswith(" ") or rendered.endswith(" "):
                first_t.set(qn("xml:space"), "preserve")
            for extra_t in t_seg[1:]:
                extra_t.text = ""
                parent_r = extra_t.getparent()
                if parent_r is not None and parent_r.tag == f"{{{W_NS}}}r":
                    has_non_empty = any(
                        ch is not extra_t
                        and ch.tag != f"{{{W_NS}}}rPr"
                        and (ch.tag != f"{{{W_NS}}}t" or bool(ch.text))
                        for ch in parent_r
                    )
                    if not has_non_empty and parent_r.getparent() is p_el:
                        p_el.remove(parent_r)
        t_seg.clear()

    for ch in list(p_el):
        if ch.tag in _TRANSPARENT_P_CHILDREN:
            continue
        if ch.tag != f"{{{W_NS}}}r" or _is_opaque_run(ch):
            _flush()
            continue

        for sub in list(ch):
            if sub.tag == f"{{{W_NS}}}t":
                t_seg.append(sub)
            elif sub.tag in _BREAK_RUN_CHILDREN:
                cur_text = "".join(t.text or "" for t in t_seg)
                if cur_text and not _has_unclosed_jinja(cur_text):
                    _flush()
    _flush()


def _fix_approver_date_typo_in_row(tr_el: Any) -> None:
    """
    Исправляет опечатку в оригинальных шаблонах base/nikimt: в строке 'Утв.' / 'Approved'
    стоит {{ company.design_date }} вместо {{ company.approve_date }}.
    """
    row_text = "".join(t.text or "" for t in tr_el.findall(f".//{{{W_NS}}}t"))
    if "Утв." not in row_text and "Approved" not in row_text:
        return
    for p_el in tr_el.findall(f".//{{{W_NS}}}p"):
        t_list = p_el.findall(f".//{{{W_NS}}}t")
        p_txt = "".join(t.text or "" for t in t_list)
        if "design_date" not in p_txt:
            continue
        replaced = False
        for t_el in t_list:
            if t_el.text and "design_date" in t_el.text:
                t_el.text = t_el.text.replace("design_date", "approve_date")
                replaced = True
        if not replaced and t_list:
            t_list[0].text = p_txt.replace("design_date", "approve_date")
            for extra in t_list[1:]:
                extra.text = ""


def _render_xml_tree(root_el: Any, render_ctx: dict[str, Any]) -> None:
    for tr_el in root_el.iter(f"{{{W_NS}}}tr"):
        _fix_approver_date_typo_in_row(tr_el)
    for p_el in root_el.iter(f"{{{W_NS}}}p"):
        _render_paragraph_runs(p_el, render_ctx)


def _strip_docxtpl_control_paragraphs(doc: DocxDocument) -> Any | None:
    """
    Находит и удаляет служебные абзацы docxtpl ({%p if sec_toc %}, {{p sec_toc }}, {%p endif %}, {{p main_body }}),
    а также лишний пустой абзац после main_body. Возвращает элемент-маркер вставки тела документа.
    """
    body = doc.element.body
    anchor_after: Any = None
    removed_main = False

    for child in list(body):
        if child.tag != f"{{{W_NS}}}p":
            continue
        txt = "".join(t.text or "" for t in child.findall(f".//{{{W_NS}}}t")).strip()
        if any(tok in txt for tok in ("{%p ", "{{p sec_toc", "{{p main_body")):
            if "{{p main_body" in txt:
                siblings = list(body)
                idx = siblings.index(child)
                anchor_after = siblings[idx + 1] if idx + 1 < len(siblings) else None
                removed_main = True
            body.remove(child)
            continue

        if removed_main and not txt and child.find(f"{{{W_NS}}}pPr/{{{W_NS}}}sectPr") is None:
            if anchor_after is child:
                siblings = list(body)
                idx = siblings.index(child)
                anchor_after = siblings[idx + 1] if idx + 1 < len(siblings) else None
            body.remove(child)

    if anchor_after is None:
        anchor_after = body.find(f"{{{W_NS}}}sectPr")
    return anchor_after


def load_and_render_master_template(
    master_path: Path,
    context: dict[str, Any],
    *,
    templates_dir: Path,
) -> tuple[DocxDocument, Any | None]:
    """
    Открывает реальный мастер-шаблон (base_* / nikimt_*), рендерит все Jinja2-выражения
    в document.xml и колонтитулах без docxtpl, вставляет PNG-подписи в Форму 2
    как чистые sibling-рисунки и возвращает (doc, insertion_anchor_el).
    """
    doc = open_docx(str(master_path))

    render_ctx = {
        **context,
        "designer_sign": "",
        "inspector_sign": "",
        "norm_control_sign": "",
        "approver_sign": "",
        "sec_toc": "",
        "main_body": "",
    }

    anchor_el = _strip_docxtpl_control_paragraphs(doc)
    _render_xml_tree(doc.element.body, render_ctx)

    seen_parts: set[int] = set()
    sig_id_base = 8000
    for rel in list(doc.part.rels.values()):
        rtype = str(rel.reltype)
        if "header" not in rtype and "footer" not in rtype:
            continue
        part = rel.target_part
        if id(part) in seen_parts:
            continue
        seen_parts.add(id(part))
        _render_xml_tree(part._element, render_ctx)
        if "header" in rtype:
            added = inject_form2_header_signatures(
                part,
                context,
                templates_dir=templates_dir,
                base_drawing_id=sig_id_base,
            )
            sig_id_base += max(50, added * 20)

    return doc, anchor_el
