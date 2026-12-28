from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Any

from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn

from engine.builders.ooxml_utils import (
    MC_NS,
    R_NS,
    W_NS,
    resolve_signature_path,
)

logger = logging.getLogger("callidus")

WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"


def _load_signature_image(
    img_path: Path,
    *,
    rotate_ccw_90: bool = False,
) -> tuple[Any, int, int, str]:
    """
    Загружает PNG-подпись. При rotate_ccw_90=True физически поворачивает изображение на 90°
    против часовой стрелки (под вертикальную графу btLr бокового штампа ГОСТ 2.104),
    чтобы избежать смещений bounding-box при экспорте PDF через MS Word COM.
    Возвращает (image_source_path_or_bytesio, width_px, height_px, display_name).
    """
    from PIL import Image as PilImage

    with PilImage.open(img_path) as im:
        if rotate_ccw_90:
            rot = im.convert("RGBA").rotate(90, expand=True)
            buf = io.BytesIO()
            rot.save(buf, format="PNG")
            buf.seek(0)
            pw, ph = rot.size
            return buf, pw, ph, f"{img_path.stem}_rot90.png"
        pw, ph = im.size
        return str(img_path), pw, ph, img_path.name


def append_floating_signature_to_header(
    header_part: Any,
    img_path: Path,
    *,
    x_mm: float,
    y_mm: float,
    width_mm: float = 12.5,
    max_height_mm: float = 6.8,
    rotate_ccw_90: bool = False,
    box_w_mm: float | None = None,
    box_h_mm: float | None = None,
    rel_height: int = 251700000,
    drawing_id: int = 9001,
) -> bool:
    """
    Добавляет PNG-подпись в колонтитул как отдельный sibling <w:drawing> (wp:anchor relativeFrom="page"),
    ВНЕ <mc:AlternateContent> и ВНЕ <w:txbxContent>, полностью исключая вложенные <w:drawing>.
    Если заданы box_w_mm и box_h_mm, центрирует изображение внутри прямоугольника (x_mm, y_mm, box_w_mm, box_h_mm).
    """
    if not img_path or not img_path.exists():
        return False
    try:
        img_source, pw, ph, disp_name = _load_signature_image(img_path, rotate_ccw_90=rotate_ccw_90)
        aspect = (ph / pw) if pw > 0 else 0.45

        eff_w = width_mm
        eff_h = eff_w * aspect
        if eff_h > max_height_mm:
            eff_h = max_height_mm
            eff_w = eff_h / aspect if aspect > 0 else width_mm

        pos_x_mm = x_mm + max(0.0, (box_w_mm - eff_w) / 2.0) if box_w_mm is not None else x_mm
        pos_y_mm = y_mm + max(0.0, (box_h_mm - eff_h) / 2.0) if box_h_mm is not None else y_mm

        r_id, _image = header_part.get_or_add_image(img_source)
        cx = int(round(eff_w * 36000))
        cy = int(round(eff_h * 36000))
        pos_x = int(round(pos_x_mm * 36000))
        pos_y = int(round(pos_y_mm * 36000))

        drawing_xml = (
            f'<w:drawing xmlns:w="{W_NS}" '
            f'xmlns:wp="{WP_NS}" '
            f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            f'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
            f'xmlns:r="{R_NS}">'
            f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" '
            f'relativeHeight="{rel_height}" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
            f'<wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{pos_x}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{pos_y}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
            f'<wp:wrapNone/>'
            f'<wp:docPr id="{drawing_id}" name="Signature_{drawing_id}"/>'
            f'<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic>'
            f'<pic:nvPicPr><pic:cNvPr id="{drawing_id + 1}" name="{disp_name}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{r_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            f'</pic:pic></a:graphicData></a:graphic>'
            f'</wp:anchor></w:drawing>'
        )

        root_el = header_part._element
        p_el = root_el.find(f"{{{W_NS}}}p")
        if p_el is None:
            p_el = OxmlElement("w:p")
            root_el.append(p_el)
        run_el = OxmlElement("w:r")
        run_el.append(parse_xml(drawing_xml))
        p_el.append(run_el)
        return True
    except Exception as exc:
        logger.warning(f"[HeaderSignatures] Не удалось добавить плавающую подпись {img_path.name}: {exc}")
        return False


def _extract_frame_table_geometry(header_part: Any) -> tuple[Any, float, float, int, list[float]] | None:
    """Находит таблицу ГОСТ-рамки в колонтитуле и возвращает (tbl, ax_mm, ay_mm, rel_h, grid_mm)."""
    root_el = header_part._element
    choice = root_el.find(f".//{{{MC_NS}}}Choice")
    search_root = choice if choice is not None else root_el
    anchor = search_root.find(f".//{{{WP_NS}}}anchor")
    if anchor is None:
        return None
    tbl = anchor.find(f".//{{{W_NS}}}tbl")
    if tbl is None:
        return None

    pos_h = anchor.find(f"{{{WP_NS}}}positionH/{{{WP_NS}}}posOffset")
    pos_v = anchor.find(f"{{{WP_NS}}}positionV/{{{WP_NS}}}posOffset")
    ax_mm = int(pos_h.text) / 36000.0 if (pos_h is not None and pos_h.text) else 5.0
    ay_mm = int(pos_v.text) / 36000.0 if (pos_v is not None and pos_v.text) else 5.0
    rel_h = int(anchor.get("relativeHeight") or "251665408")
    grid_mm = [int(gc.get(qn("w:w"))) / 56.693 for gc in tbl.findall(f"{{{W_NS}}}tblGrid/{{{W_NS}}}gridCol")]
    return tbl, ax_mm, ay_mm, rel_h, grid_mm


def _vmerge_state(tc_el: Any) -> str:
    vm = tc_el.find(f"{{{W_NS}}}tcPr/{{{W_NS}}}vMerge")
    if vm is None:
        return "none"
    return vm.get(qn("w:val")) or "cont"


def inject_side_stamp_approver_signature(
    header_part: Any,
    context: dict[str, Any],
    *,
    templates_dir: Path,
    drawing_id: int = 8900,
) -> int:
    """
    Вставляет повёрнутую на 90° против часовой стрелки PNG-подпись утверждающего
    в нижнюю ячейку графы «Подп. и дата» бокового штампа (непосредственно над «Инв. № подл.»)
    на всех страницах документа (титул, Форма 2, Форма 2а, отрезной лист).
    """
    comp = context.get("company") or {}
    approver_sig = resolve_signature_path(
        templates_dir,
        comp.get("approver_signature"),
        comp.get("approver_eng"),
    )
    if approver_sig is None:
        return 0

    geom = _extract_frame_table_geometry(header_part)
    if geom is None:
        return 0
    tbl, ax_mm, ay_mm, rel_h, grid_mm = geom
    if len(grid_mm) < 2:
        return 0

    rows = tbl.findall(f"{{{W_NS}}}tr")
    row_meta: list[tuple[float, float, str, str]] = []
    y_acc = 0.0
    for tr in rows:
        trh = tr.find(f"{{{W_NS}}}trPr/{{{W_NS}}}trHeight")
        h_mm = int(trh.get(qn("w:val"))) / 56.693 if trh is not None else 4.5
        tcs = tr.findall(f"{{{W_NS}}}tc")
        c0_txt = "".join(t.text or "" for t in tcs[0].findall(f".//{{{W_NS}}}t")).strip().lower() if len(tcs) > 0 else ""
        c1_vm = _vmerge_state(tcs[1]) if len(tcs) > 1 else "none"
        row_meta.append((y_acc, h_mm, c0_txt, c1_vm))
        y_acc += h_mm

    # Ищем строку начала графы «Инв. № подл.» (нижняя граница блока «Подп. и дата»)
    inv_idx: int | None = None
    for idx, (_y, _h, c0_txt, _vm) in enumerate(row_meta):
        if "инв" in c0_txt and "подл" in c0_txt:
            inv_idx = idx
            break
    if inv_idx is None:
        return 0

    # Ищем последнюю графу «Подп. и дата» выше «Инв. № подл.» (исключаем верхнюю «Инв. № дубл.»)
    podp_idx: int | None = None
    for idx in range(inv_idx - 1, -1, -1):
        c0_txt = row_meta[idx][2]
        if "подп" in c0_txt and "дата" in c0_txt:
            podp_idx = idx
            break
    if podp_idx is None:
        return 0

    y_podp_start = row_meta[podp_idx][0]
    y_inv_start = row_meta[inv_idx][0]

    # Определяем нижнюю подъячейку C1 (под датой): если C1 разделена на дату и подпись — берём её точную границу,
    # иначе (единая 35-мм ячейка, как на отрезном листе НИКИМТ) берём нижние 15 мм.
    y_sig_start: float | None = None
    for idx in range(podp_idx + 1, inv_idx):
        if row_meta[idx][3] in ("none", "restart"):
            y_sig_start = row_meta[idx][0]
            break

    if y_sig_start is None:
        y_sig_start = max(y_podp_start, y_inv_start - 15.0)

    sig_box_h = max(6.0, y_inv_start - y_sig_start)
    col0_w, col1_w = grid_mm[0], grid_mm[1]

    ok = append_floating_signature_to_header(
        header_part,
        approver_sig,
        x_mm=ax_mm + col0_w,
        y_mm=ay_mm + y_sig_start,
        width_mm=max(4.5, col1_w - 1.2),
        max_height_mm=max(6.0, sig_box_h - 1.6),
        rotate_ccw_90=True,
        box_w_mm=col1_w,
        box_h_mm=sig_box_h,
        rel_height=rel_h + 15000,
        drawing_id=drawing_id,
    )
    return 1 if ok else 0


def inject_form2_header_signatures(
    header_part: Any,
    context: dict[str, Any],
    *,
    templates_dir: Path,
    base_drawing_id: int = 8000,
) -> int:
    """
    Вставляет все PNG-подписи колонтитула как чистые sibling <w:drawing>:
    1. Повёрнутую на 90° подпись утверждающего в боковой штамп «Подп. и дата» (на всех листах).
    2. Горизонтальные подписи (Разраб. / Пров. / Н.контр. / Утв.) в колонку «Подп.» Формы 2 (если она есть в колонтитуле).
    """
    injected = inject_side_stamp_approver_signature(
        header_part,
        context,
        templates_dir=templates_dir,
        drawing_id=base_drawing_id,
    )

    geom = _extract_frame_table_geometry(header_part)
    if geom is None:
        return injected
    tbl, ax_mm, ay_mm, rel_h, grid_mm = geom
    if len(grid_mm) < 6:
        return injected

    sig_col_x_mm: float | None = None
    sig_col_w_mm: float = 15.0
    for tr in tbl.findall(f"{{{W_NS}}}tr"):
        cur_col = 0
        for tc in tr.findall(f"{{{W_NS}}}tc"):
            gs_el = tc.find(f"{{{W_NS}}}tcPr/{{{W_NS}}}gridSpan")
            gs = int(gs_el.get(qn("w:val"))) if gs_el is not None else 1
            txt = "".join(t.text or "" for t in tc.findall(f".//{{{W_NS}}}t")).strip()
            if txt in ("Подп.", "Signature"):
                sig_col_x_mm = sum(grid_mm[:cur_col])
                sig_col_w_mm = sum(grid_mm[cur_col : cur_col + gs])
                break
            cur_col += gs
        if sig_col_x_mm is not None:
            break

    if sig_col_x_mm is None:
        return injected

    comp = context.get("company") or {}
    role_map = [
        ("Разраб.", resolve_signature_path(templates_dir, comp.get("designer_signature"), comp.get("designer_eng"))),
        ("Пров.", resolve_signature_path(templates_dir, comp.get("inspector_signature"), comp.get("inspector_eng"))),
        (
            "Н.контр.",
            resolve_signature_path(
                templates_dir,
                comp.get("norm_control_signature") or comp.get("inspector_signature"),
                comp.get("norm_control_eng") or comp.get("inspector_eng"),
            ),
        ),
        ("Утв.", resolve_signature_path(templates_dir, comp.get("approver_signature"), comp.get("approver_eng"))),
    ]

    y_acc = 0.0
    for tr in tbl.findall(f"{{{W_NS}}}tr"):
        trh = tr.find(f"{{{W_NS}}}trPr/{{{W_NS}}}trHeight")
        h_mm = int(trh.get(qn("w:val"))) / 56.693 if trh is not None else 4.5
        row_txt = "".join(t.text or "" for t in tr.findall(f".//{{{W_NS}}}t"))
        for marker, sig_path in role_map:
            if marker in row_txt and sig_path is not None:
                sig_w = max(8.0, min(sig_col_w_mm - 2.0, 13.0))
                sig_x = ax_mm + sig_col_x_mm + max(0.8, (sig_col_w_mm - sig_w) / 2.0)
                sig_y = ay_mm + y_acc + 0.6
                ok = append_floating_signature_to_header(
                    header_part,
                    sig_path,
                    x_mm=sig_x,
                    y_mm=sig_y,
                    width_mm=sig_w,
                    max_height_mm=6.8,
                    rel_height=rel_h + 10000 + injected * 100,
                    drawing_id=base_drawing_id + 10 + injected * 10,
                )
                if ok:
                    injected += 1
                break
        y_acc += h_mm

    return injected
