"""Publication three-line tables for Word (OOXML) and LaTeX (booktabs).

Word rules implemented (strict academic three-line table):
* top rule 1.5 pt (``w:sz="12"``), header bottom rule 0.75 pt (``sz="6"``),
  bottom rule 1.5 pt (``sz="12"``);
* zero vertical borders and zero inner horizontal borders — the only optional
  exception is an intermediate ``cmidrule`` under a multi-level header group;
* multi-level merged headers (``gridSpan`` / ``vMerge``), repeating header row
  (``w:tblHeader``), non-splitting rows (``w:cantSplit``), caption above the
  table with ``keep_with_next``, footnote below, and total width never exceeding
  ``page_width_mm``.

All formatting is strictly formatting-only: cell text and numeric values are
never modified (no padding, no rounding, no number rewriting).
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"


def wq(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _local(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return etree.QName(tag).localname


# ---------------------------------------------------------------------------
# Schema ordering helpers
# ---------------------------------------------------------------------------
_TBLPR_ORDER = [
    "tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
    "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
    "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription",
]
_TRPR_ORDER = [
    "cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter",
    "cantSplit", "trHeight", "tblHeader", "tblCellSpacing", "jc", "hidden",
    "ins", "del", "trPrChange",
]
_TCPR_ORDER = [
    "cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd",
    "noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark",
    "headers", "cellIns", "cellDel", "cellMerge", "tcPrChange",
]


def _insert_ordered(parent: etree._Element, child: etree._Element, order: list[str]) -> None:
    local = _local(child.tag)
    # remove existing same-tag elements
    for old in parent.findall(child.tag):
        parent.remove(old)
    idx = order.index(local) if local in order else len(order)
    successors = {wq(t) for t in order[idx + 1 :]}
    for i, existing in enumerate(list(parent)):
        if existing.tag in successors:
            parent.insert(i, child)
            return
    parent.append(child)


def _set_trpr_flag(trPr: etree._Element, tag: str, value: bool = True) -> None:
    for old in trPr.findall(wq(tag)):
        trPr.remove(old)
    if value:
        child = etree.Element(wq(tag))
        _insert_ordered(trPr, child, _TRPR_ORDER)


# ---------------------------------------------------------------------------
# Text utilities (display width / numeric parsing; never mutates text)
# ---------------------------------------------------------------------------
def _display_width(s: str) -> int:
    w = 0
    for ch in str(s):
        w += 2 if ord(ch) > 0x2E7F else 1
    return w


_NUM_RE = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)")
_NUMERIC_LIKE_RE = re.compile(r"^\s*[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?\s*\*{0,3}\s*$")


def _parse_leading_number(text: Any) -> float | None:
    if text is None:
        return None
    m = _NUM_RE.match(str(text))
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Header normalisation & merge regions
# ---------------------------------------------------------------------------
def _normalize_header_grid(headers: Any, ncols: int) -> list[list[str]]:
    if isinstance(headers, str):
        raw_rows: list[Any] = [headers]
    elif headers is None:
        raw_rows = [[]]
    else:
        raw_rows = list(headers)
    if raw_rows and all(isinstance(h, (list, tuple)) for h in raw_rows):
        rows = [[("" if c is None else str(c)) for c in row] for row in raw_rows]
    else:
        rows = [[("" if c is None else str(c)) for c in raw_rows]]
    if not rows:
        rows = [[]]
    ncols = max(1, ncols, max(len(r) for r in rows))
    for r in rows:
        if len(r) < ncols:
            r.extend([""] * (ncols - len(r)))
    return rows


def _normalize_regions(
    merged_header_groups: Any,
    n_header_rows: int,
    ncols: int,
    grid: list[list[str]],
) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = []
    if not merged_header_groups:
        return regions
    for item in merged_header_groups:
        if isinstance(item, dict):
            r0 = int(
                item.get(
                    "row",
                    item.get("row_start", item.get("start_row", item.get("r", 0))),
                )
            )
            if "row_end" in item:
                r1 = int(item["row_end"])
            elif "end_row" in item:
                r1 = int(item["end_row"])
            elif "r_end" in item:
                r1 = int(item["r_end"])
            elif "row_span" in item or "rowspan" in item or "rows" in item:
                rspan = item.get("row_span", item.get("rowspan", item.get("rows")))
                r1 = r0 + int(rspan) - 1
            else:
                r1 = r0
            c0 = int(
                item.get(
                    "col_start",
                    item.get(
                        "start_col",
                        item.get("start", item.get("col", item.get("c", 0))),
                    ),
                )
            )
            if "col_end" in item:
                c1 = int(item["col_end"])
            elif "end_col" in item:
                c1 = int(item["end_col"])
            elif "c_end" in item:
                c1 = int(item["c_end"])
            elif "end" in item:
                c1 = int(item["end"])
            elif any(k in item for k in ("span", "col_span", "colspan", "cols")):
                cspan = item.get("span", item.get("col_span", item.get("colspan", item.get("cols"))))
                c1 = c0 + int(cspan) - 1
            elif isinstance(item.get("columns"), (list, tuple)) and item.get("columns"):
                cols = list(item["columns"])
                c0 = int(cols[0])
                c1 = int(cols[-1])
            else:
                c1 = c0
            label = item.get("label", item.get("text", item.get("title")))
            cmidrule = item.get("cmidrule", item.get("rule"))
        elif isinstance(item, (list, tuple)) and len(item) >= 3:
            r0 = int(item[0])
            c0 = int(item[1])
            c1 = int(item[2])
            r1 = r0
            label = item[3] if len(item) > 3 else None
            cmidrule = None
        else:
            continue
        if c1 < c0:
            c0, c1 = c1, c0
        if r1 < r0:
            r0, r1 = r1, r0
        if r0 < 0 or r0 >= n_header_rows or c0 < 0 or c0 >= ncols:
            continue
        r1 = min(r1, n_header_rows - 1)
        c1 = min(c1, ncols - 1)
        if label is None:
            label = ""
            for rr in range(r0, r1 + 1):
                for cc in range(c0, c1 + 1):
                    if not label and grid[rr][cc]:
                        label = grid[rr][cc]
                        break
                if label:
                    break
        label = str(label)
        for rr in range(r0, r1 + 1):
            for cc in range(c0, c1 + 1):
                grid[rr][cc] = ""
        grid[r0][c0] = label
        regions.append(
            {
                "r0": r0,
                "r1": r1,
                "c0": c0,
                "c1": c1,
                "label": label,
                "cmidrule": cmidrule,
            }
        )
    return regions


def _region_has_cmidrule(reg: dict[str, Any], n_header_rows: int) -> bool:
    if reg["c1"] <= reg["c0"]:
        return False
    if reg["r1"] >= n_header_rows - 1:
        return False
    flag = reg.get("cmidrule")
    if flag is None:
        return True
    return bool(flag)


def _row_cell_specs(
    r: int,
    ncols: int,
    header_grid: list[list[str]],
    regions: list[dict[str, Any]],
    owner: list[list[int]],
    n_header_rows: int,
) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    c = 0
    while c < ncols:
        ri = owner[r][c]
        if ri >= 0:
            reg = regions[ri]
            span = reg["c1"] - reg["c0"] + 1
            if r == reg["r0"] and c == reg["c0"]:
                specs.append(
                    {
                        "c0": c,
                        "span": span,
                        "text": reg["label"],
                        "vmerge": "restart" if reg["r1"] > reg["r0"] else None,
                        "region": reg,
                        "kind": "region_top",
                    }
                )
                c += span
            elif r > reg["r0"] and c == reg["c0"] and r <= reg["r1"]:
                specs.append(
                    {
                        "c0": c,
                        "span": span,
                        "text": "",
                        "vmerge": "continue",
                        "region": reg,
                        "kind": "region_continue",
                    }
                )
                c += span
            else:
                c += 1
        else:
            specs.append(
                {
                    "c0": c,
                    "span": 1,
                    "text": header_grid[r][c],
                    "vmerge": None,
                    "region": None,
                    "kind": "normal",
                }
            )
            c += 1
    return specs


def _build_owner(n_header_rows: int, ncols: int, regions: list[dict[str, Any]]) -> list[list[int]]:
    owner = [[-1] * ncols for _ in range(n_header_rows)]
    for ri, reg in enumerate(regions):
        for r in range(reg["r0"], reg["r1"] + 1):
            for c in range(reg["c0"], reg["c1"] + 1):
                owner[r][c] = ri
    return owner


# ---------------------------------------------------------------------------
# Alignment / widths / bold-best
# ---------------------------------------------------------------------------
_ALIGN_ALIASES = {
    "l": "left", "left": "left", "start": "left",
    "c": "center", "center": "center", "centre": "center",
    "r": "right", "right": "right", "end": "right",
    "d": "right", "decimal": "right", "numeric": "right",
    "s": "right",
}


def _normalize_alignments(alignments: Any, ncols: int) -> list[str]:
    defaults = ["left"] + ["center"] * max(0, ncols - 1)
    if alignments is None:
        return defaults[:ncols]
    if isinstance(alignments, str):
        compact = alignments.replace(",", " ").split()
        if len(compact) == 1 and len(compact[0]) >= ncols and all(ch.lower() in _ALIGN_ALIASES for ch in compact[0]):
            raw = list(compact[0])[:ncols]
        else:
            raw = alignments.replace(",", " ").split()
    else:
        raw = [str(a) for a in alignments]
    out: list[str] = []
    for i in range(ncols):
        val = raw[i] if i < len(raw) else defaults[i]
        out.append(_ALIGN_ALIASES.get(val.strip().lower(), "center"))
    return out


def _alignment_is_decimal(alignments: Any, ncols: int, col: int) -> bool:
    if alignments is None:
        return False
    if isinstance(alignments, str):
        parts = alignments.replace(",", " ").split()
        if len(parts) == 1 and len(parts[0]) >= ncols and all(ch.lower() in _ALIGN_ALIASES for ch in parts[0]):
            val = parts[0][col]
        else:
            val = parts[col] if col < len(parts) else ""
    else:
        seq = list(alignments)
        val = str(seq[col]) if col < len(seq) else ""
    return val.strip().lower() in ("d", "decimal", "numeric", "s")


def _compute_col_widths(
    header_grid: list[list[str]],
    rows: list[list[str]],
    col_widths_mm: Any,
    page_width_mm: float,
    ncols: int,
) -> tuple[list[int], list[float]]:
    page_mm = max(10.0, float(page_width_mm))
    max_tw = max(1, int(page_mm * 1440.0 / 25.4))
    if col_widths_mm is not None:
        vals = [float(v) for v in list(col_widths_mm)]
        if len(vals) < ncols:
            fill = sum(vals) / len(vals) if vals else page_mm / ncols
            vals.extend([fill] * (ncols - len(vals)))
        vals = vals[:ncols]
        vals = [v if v > 0 else 10.0 for v in vals]
        total = sum(vals)
        if total > page_mm:
            factor = page_mm / total
            vals = [v * factor for v in vals]
    else:
        weights: list[float] = []
        for c in range(ncols):
            samples = [header_grid[r][c] if c < len(header_grid[r]) else "" for r in range(len(header_grid))]
            samples += [row[c] if c < len(row) else "" for row in rows]
            maxw = max((_display_width(s) for s in samples), default=6)
            weights.append(max(4.0, min(38.0, float(maxw) + 1.5)))
        tw_total = sum(weights)
        vals = [w / tw_total * page_mm for w in weights]

    tw = [max(1, int(v * 1440.0 / 25.4)) for v in vals]
    if sum(tw) > max_tw:
        factor = max_tw / sum(tw)
        tw = [max(1, int(t * factor)) for t in tw]
        guard = 0
        while sum(tw) > max_tw and guard < 10000:
            idx = max(range(len(tw)), key=lambda i: tw[i])
            tw[idx] -= 1
            guard += 1
    mm = [t * 25.4 / 1440.0 for t in tw]
    return tw, mm


def _normalize_best_specs(bold_best_per_col: Any) -> dict[int, str]:
    spec: dict[int, str] = {}
    if bold_best_per_col is None:
        return spec
    if isinstance(bold_best_per_col, dict):
        for k, v in bold_best_per_col.items():
            if v is False:
                continue
            mode = "min" if str(v).strip().lower() in ("min", "lowest", "smallest", "minimum") else "max"
            try:
                spec[int(k)] = mode
            except (TypeError, ValueError):
                continue
    elif isinstance(bold_best_per_col, int):
        spec[int(bold_best_per_col)] = "max"
    elif isinstance(bold_best_per_col, (list, tuple, set)):
        for c in bold_best_per_col:
            try:
                if isinstance(c, (list, tuple)) and len(c) >= 2:
                    col = int(c[0])
                    mode = "min" if str(c[1]).lower().startswith("min") else "max"
                    spec[col] = mode
                else:
                    spec[int(c)] = "max"
            except (TypeError, ValueError):
                continue
    return spec


def _compute_bold_cells(
    rows: list[list[str]], ncols: int, bold_best_per_col: Any
) -> tuple[set[tuple[int, int]], dict[int, dict[str, Any]]]:
    spec = _normalize_best_specs(bold_best_per_col)
    bold: set[tuple[int, int]] = set()
    info: dict[int, dict[str, Any]] = {}
    for c, mode in spec.items():
        if c < 0 or c >= ncols:
            continue
        vals: list[tuple[int, float]] = []
        for r_idx, row in enumerate(rows):
            txt = row[c] if c < len(row) else ""
            num = _parse_leading_number(txt)
            if num is not None:
                vals.append((r_idx, num))
        if not vals:
            continue
        best = (max if mode == "max" else min)(v for _, v in vals)
        ties = [r_idx for r_idx, v in vals if math.isclose(v, best, rel_tol=1e-9, abs_tol=1e-12)]
        for r_idx in ties:
            bold.add((r_idx, c))
        info[c] = {"mode": mode, "best_value": best, "rows": ties}
    return bold, info


# ---------------------------------------------------------------------------
# Word XML builders
# ---------------------------------------------------------------------------
def _set_run_fonts(rPr: etree._Element, font_en: str, font_zh: str, size_pt: float, bold: bool) -> None:
    rFonts = etree.SubElement(rPr, wq("rFonts"))
    rFonts.set(wq("ascii"), font_en)
    rFonts.set(wq("hAnsi"), font_en)
    rFonts.set(wq("eastAsia"), font_zh)
    rFonts.set(wq("cs"), font_en)
    if bold:
        etree.SubElement(rPr, wq("b"))
        etree.SubElement(rPr, wq("bCs"))
    half = max(2, int(round(float(size_pt) * 2)))
    sz = etree.SubElement(rPr, wq("sz"))
    sz.set(wq("val"), str(half))
    szCs = etree.SubElement(rPr, wq("szCs"))
    szCs.set(wq("val"), str(half))


def _append_run_to_p(
    p: etree._Element,
    text: str,
    *,
    font_en: str,
    font_zh: str,
    size_pt: float,
    bold: bool = False,
) -> None:
    r = etree.SubElement(p, wq("r"))
    rPr = etree.SubElement(r, wq("rPr"))
    _set_run_fonts(rPr, font_en, font_zh, size_pt, bold)
    t = etree.SubElement(r, wq("t"))
    t.text = str(text)
    t.set(f"{{{XML_NS}}}space", "preserve")


def _border_child(parent: etree._Element, edge: str, val: str, sz: int = 0) -> None:
    e = etree.SubElement(parent, wq(edge))
    e.set(wq("val"), val)
    if val != "nil":
        e.set(wq("sz"), str(int(sz)))
        e.set(wq("space"), "0")
        e.set(wq("color"), "000000")
    else:
        e.set(wq("sz"), "0")
        e.set(wq("space"), "0")
        e.set(wq("color"), "auto")


def _make_tc(
    text: str,
    width_tw: int,
    *,
    align: str,
    header: bool,
    bold: bool,
    span: int = 1,
    vmerge: str | None = None,
    borders: dict[str, int] | None = None,
    font_en: str,
    font_zh: str,
    font_size_pt: float,
) -> etree._Element:
    tc = etree.Element(wq("tc"))
    tcPr = etree.SubElement(tc, wq("tcPr"))
    tcW = etree.SubElement(tcPr, wq("tcW"))
    tcW.set(wq("w"), str(int(width_tw)))
    tcW.set(wq("type"), "dxa")
    if span > 1:
        gs = etree.SubElement(tcPr, wq("gridSpan"))
        gs.set(wq("val"), str(int(span)))
    if vmerge:
        vm = etree.SubElement(tcPr, wq("vMerge"))
        if vmerge == "restart":
            vm.set(wq("val"), "restart")
    if borders:
        tcBorders = etree.SubElement(tcPr, wq("tcBorders"))
        for edge in ("top", "bottom"):
            if edge in borders:
                _border_child(tcBorders, edge, "single", borders[edge])
    vAlign = etree.SubElement(tcPr, wq("vAlign"))
    vAlign.set(wq("val"), "center")

    p = etree.SubElement(tc, wq("p"))
    pPr = etree.SubElement(p, wq("pPr"))
    if header:
        etree.SubElement(pPr, wq("keepNext"))
    spacing = etree.SubElement(pPr, wq("spacing"))
    spacing.set(wq("before"), "30")
    spacing.set(wq("after"), "30")
    spacing.set(wq("line"), "240")
    spacing.set(wq("lineRule"), "auto")
    jc = etree.SubElement(pPr, wq("jc"))
    jc.set(wq("val"), align)
    if str(text) != "":
        _append_run_to_p(
            p,
            str(text),
            font_en=font_en,
            font_zh=font_zh,
            size_pt=font_size_pt,
            bold=bool(header or bold),
        )
    return tc


def _make_borders_tbl(top_sz: int, bottom_sz: int) -> etree._Element:
    b = etree.Element(wq("tblBorders"))
    _border_child(b, "top", "single", top_sz)
    _border_child(b, "left", "nil")
    _border_child(b, "bottom", "single", bottom_sz)
    _border_child(b, "right", "nil")
    _border_child(b, "insideH", "nil")
    _border_child(b, "insideV", "nil")
    return b


def _apply_tbl_props(
    tblPr: etree._Element,
    *,
    total_tw: int,
    top_sz: int,
    bottom_sz: int,
) -> None:
    # Remove table style so no inherited vertical borders appear.
    for tag in ("tblStyle",):
        for old in tblPr.findall(wq(tag)):
            tblPr.remove(old)
    tblW = etree.Element(wq("tblW"))
    tblW.set(wq("w"), str(int(total_tw)))
    tblW.set(wq("type"), "dxa")
    _insert_ordered(tblPr, tblW, _TBLPR_ORDER)
    jc = etree.Element(wq("jc"))
    jc.set(wq("val"), "center")
    _insert_ordered(tblPr, jc, _TBLPR_ORDER)
    _insert_ordered(tblPr, _make_borders_tbl(top_sz, bottom_sz), _TBLPR_ORDER)
    layout = etree.Element(wq("tblLayout"))
    layout.set(wq("type"), "fixed")
    _insert_ordered(tblPr, layout, _TBLPR_ORDER)
    cellmar = etree.Element(wq("tblCellMar"))
    for edge, w in (("top", "30"), ("left", "80"), ("bottom", "30"), ("right", "80")):
        e = etree.SubElement(cellmar, wq(edge))
        e.set(wq("w"), w)
        e.set(wq("type"), "dxa")
    _insert_ordered(tblPr, cellmar, _TBLPR_ORDER)


_BOOKMARK_SAFE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")


def _sanitize_bookmark(name: str | None) -> str | None:
    if not name:
        return None
    raw = str(name).strip()
    if _BOOKMARK_SAFE_RE.match(raw):
        return raw
    clean = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    if not clean or not re.match(r"[A-Za-z_]", clean[0]):
        clean = "bm_" + clean
    return clean[:40]


def _next_bookmark_id(doc: Any) -> int:
    max_id = -1
    for bm in doc.element.iter(wq("bookmarkStart")):
        try:
            max_id = max(max_id, int(bm.get(wq("id"), "-1")))
        except (TypeError, ValueError):
            pass
    attr = "_scifig_table_bm_next"
    prev = getattr(doc, attr, None)
    nxt = max(prev if prev is not None else 0, max_id + 1)
    setattr(doc, attr, nxt + 1)
    return nxt


def _add_styled_run(paragraph: Any, text: str, *, font_en: str, font_zh: str, size_pt: float, bold: bool = False) -> Any:
    run = paragraph.add_run(text)
    run.bold = bold
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(wq("rFonts"))
    if rFonts is None:
        rFonts = etree.Element(wq("rFonts"))
        rPr.insert(0, rFonts)
    rFonts.set(wq("ascii"), font_en)
    rFonts.set(wq("hAnsi"), font_en)
    rFonts.set(wq("eastAsia"), font_zh)
    rFonts.set(wq("cs"), font_en)
    half = max(2, int(round(float(size_pt) * 2)))
    for tag in ("sz", "szCs"):
        el = rPr.find(wq(tag))
        if el is None:
            el = etree.SubElement(rPr, wq(tag))
        el.set(wq("val"), str(half))
    return run


# ---------------------------------------------------------------------------
# Public Word three-line table builder
# ---------------------------------------------------------------------------
def build_three_line_table_docx(
    doc: Any,
    headers: Any,
    rows: Any,
    caption: str | None = None,
    table_label: str = "表",
    bookmark_name: str | None = None,
    col_widths_mm: Any = None,
    page_width_mm: float = 146.6,
    alignments: Any = None,
    merged_header_groups: Any = None,
    bold_best_per_col: Any = None,
    note: str | None = None,
    repeat_header: bool = True,
    prevent_row_split: bool = True,
    top_border_pt: float = 1.5,
    mid_border_pt: float = 0.75,
    bottom_border_pt: float = 1.5,
    font_zh: str = "宋体",
    font_en: str = "Times New Roman",
    font_size_pt: float = 9.5,
) -> dict[str, Any]:
    """Append a publication three-line table (with optional caption/note) to a docx."""
    rows_norm: list[list[str]] = []
    for row in (rows or []):
        if isinstance(row, (list, tuple)):
            rows_norm.append([("" if c is None else str(c)) for c in row])
        else:
            rows_norm.append([("" if row is None else str(row))])
    header_rows_raw = headers
    if isinstance(header_rows_raw, str):
        header_ncols = 1
    elif header_rows_raw and all(isinstance(h, (list, tuple)) for h in header_rows_raw):
        header_ncols = max((len(h) for h in header_rows_raw), default=1)
    else:
        header_ncols = len(header_rows_raw) if header_rows_raw else 1
    ncols = max(1, header_ncols, max((len(r) for r in rows_norm), default=1))
    for r in rows_norm:
        if len(r) < ncols:
            r.extend([""] * (ncols - len(r)))

    header_grid = _normalize_header_grid(header_rows_raw, ncols)
    for r in header_grid:
        if len(r) < ncols:
            r.extend([""] * (ncols - len(r)))
    n_header_rows = len(header_grid)
    regions = _normalize_regions(merged_header_groups, n_header_rows, ncols, header_grid)
    owner = _build_owner(n_header_rows, ncols, regions)

    align_list = _normalize_alignments(alignments, ncols)
    bold_cells, best_info = _compute_bold_cells(rows_norm, ncols, bold_best_per_col)
    widths_tw, widths_mm = _compute_col_widths(header_grid, rows_norm, col_widths_mm, page_width_mm, ncols)
    total_tw = sum(widths_tw)
    max_tw = int(float(page_width_mm) * 1440.0 / 25.4)
    if total_tw > max_tw:
        # Defensive guard; _compute_col_widths already guarantees this.
        widths_tw[-1] = max(1, widths_tw[-1] - (total_tw - max_tw))
        widths_mm = [t * 25.4 / 1440.0 for t in widths_tw]
        total_tw = sum(widths_tw)

    top_sz = max(2, int(round(float(top_border_pt) * 8)))
    mid_sz = max(2, int(round(float(mid_border_pt) * 8)))
    bottom_sz = max(2, int(round(float(bottom_border_pt) * 8)))
    group_rule_sz = max(2, int(round(mid_sz * 2 / 3)))  # ~0.5 pt cmidrule

    result: dict[str, Any] = {
        "caption_paragraph": None,
        "note_paragraph": None,
        "table_number": None,
        "bookmark_name": None,
        "bold_cells": sorted(bold_cells),
        "best_values": best_info,
        "n_rows": n_header_rows + len(rows_norm),
        "n_header_rows": n_header_rows,
        "n_body_rows": len(rows_norm),
        "n_cols": ncols,
        "widths_mm": widths_mm,
        "widths_twips": widths_tw,
        "total_width_mm": total_tw * 25.4 / 1440.0,
        "total_width_twips": total_tw,
        "page_width_mm": float(page_width_mm),
        "merged_regions": regions,
        "alignment_per_col": align_list,
    }

    # Caption ABOVE the table, keep_with_next=True
    if caption is not None:
        from docx.shared import Pt

        attr = "_scifig_table_seq"
        prev = getattr(doc, attr, None)
        if prev is None:
            prev = sum(
                1 for tbl in doc.tables
                if not tbl._tbl.xpath(".//*[local-name()='oMath' or local-name()='oMathPara']")
            )
        seq = int(prev) + 1
        setattr(doc, attr, seq)
        result["table_number"] = seq
        cap_text = str(caption).strip()
        if not re.match(rf"^\s*(?:{re.escape(str(table_label))}|Table)\s*\d", cap_text, flags=re.I):
            cap_text = f"{table_label} {seq} {cap_text}"
        cap_p = doc.add_paragraph()
        cap_p.alignment = 1  # center
        cap_p.paragraph_format.keep_with_next = True
        cap_p.paragraph_format.space_before = Pt(6)
        cap_p.paragraph_format.space_after = Pt(3)
        cap_p.paragraph_format.line_spacing = 1.0
        pPr = cap_p._p.get_or_add_pPr()
        bm = _sanitize_bookmark(bookmark_name)
        bid = None
        if bm:
            bid = _next_bookmark_id(doc)
            bstart = etree.Element(wq("bookmarkStart"))
            bstart.set(wq("id"), str(bid))
            bstart.set(wq("name"), bm)
            # insert directly after pPr
            pPr_idx = list(cap_p._p).index(pPr) if pPr in list(cap_p._p) else 0
            cap_p._p.insert(pPr_idx + 1, bstart)
            result["bookmark_name"] = bm
        _add_styled_run(
            cap_p,
            cap_text,
            font_en=font_en,
            font_zh=font_zh,
            size_pt=max(10.0, float(font_size_pt) + 1.0),
            bold=True,
        )
        if bm and bid is not None:
            bend = etree.Element(wq("bookmarkEnd"))
            bend.set(wq("id"), str(bid))
            cap_p._p.append(bend)
        result["caption_paragraph"] = cap_p

    # Table
    table = doc.add_table(rows=0, cols=ncols)
    tbl = table._tbl
    tblPr = tbl.tblPr
    _apply_tbl_props(tblPr, total_tw=total_tw, top_sz=top_sz, bottom_sz=bottom_sz)
    grid = tbl.tblGrid
    grid_cols = grid.findall(wq("gridCol"))
    for i, col in enumerate(grid_cols):
        if i < len(widths_tw):
            col.set(wq("w"), str(widths_tw[i]))

    # Header rows
    for r in range(n_header_rows):
        tr = etree.SubElement(tbl, wq("tr"))
        trPr = etree.SubElement(tr, wq("trPr"))
        if prevent_row_split:
            _set_trpr_flag(trPr, "cantSplit", True)
        if repeat_header:
            _set_trpr_flag(trPr, "tblHeader", True)
        specs = _row_cell_specs(r, ncols, header_grid, regions, owner, n_header_rows)
        for spec in specs:
            c0 = spec["c0"]
            span = spec["span"]
            width_tw = sum(widths_tw[c0 : c0 + span])
            borders: dict[str, int] = {}
            if r == 0:
                borders["top"] = top_sz
            if r == n_header_rows - 1:
                borders["bottom"] = mid_sz
            elif spec["region"] is not None and _region_has_cmidrule(spec["region"], n_header_rows) and r == spec["region"]["r1"]:
                borders["bottom"] = group_rule_sz
            tc = _make_tc(
                spec["text"],
                width_tw,
                align="center",
                header=True,
                bold=True,
                span=span,
                vmerge=spec["vmerge"],
                borders=borders,
                font_en=font_en,
                font_zh=font_zh,
                font_size_pt=font_size_pt,
            )
            tr.append(tc)

    # Body rows
    n_body = len(rows_norm)
    for r_idx, row in enumerate(rows_norm):
        tr = etree.SubElement(tbl, wq("tr"))
        trPr = etree.SubElement(tr, wq("trPr"))
        if prevent_row_split:
            _set_trpr_flag(trPr, "cantSplit", True)
        for c_idx in range(ncols):
            text = row[c_idx] if c_idx < len(row) else ""
            borders = {"bottom": bottom_sz} if r_idx == n_body - 1 else {}
            tc = _make_tc(
                text,
                widths_tw[c_idx],
                align=align_list[c_idx],
                header=False,
                bold=(r_idx, c_idx) in bold_cells,
                span=1,
                vmerge=None,
                borders=borders,
                font_en=font_en,
                font_zh=font_zh,
                font_size_pt=font_size_pt,
            )
            tr.append(tc)

    result["table"] = table

    # Note below table
    if note is not None:
        from docx.shared import Pt

        note_p = doc.add_paragraph()
        note_p.alignment = 0  # left
        note_p.paragraph_format.space_before = Pt(3)
        note_p.paragraph_format.space_after = Pt(6)
        note_p.paragraph_format.line_spacing = 1.0
        _add_styled_run(
            note_p,
            str(note),
            font_en=font_en,
            font_zh=font_zh,
            size_pt=max(7.5, float(font_size_pt) - 1.0),
            bold=False,
        )
        result["note_paragraph"] = note_p

    return result


# ---------------------------------------------------------------------------
# Upgrade existing tables safely
# ---------------------------------------------------------------------------
def _get_tc_text(tc: etree._Element) -> str:
    return "".join(t.text or "" for t in tc.iter(wq("t")))


def _ensure_tcpr_child(tcPr: etree._Element, child: etree._Element) -> None:
    _insert_ordered(tcPr, child, _TCPR_ORDER)


def _tc_borders_element(borders: dict[str, int]) -> etree._Element:
    b = etree.Element(wq("tcBorders"))
    for edge in ("top", "left", "bottom", "right"):
        if edge in borders:
            _border_child(b, edge, "single", borders[edge])
    return b


def format_existing_tables_three_line(
    docx_path: str | Path,
    out_docx: str | Path,
    page_width_mm: float = 146.6,
) -> dict[str, Any]:
    """Upgrade every existing Word table to strict three-line borders in place (save-as).

    Cell text, numeric strings, merges and paragraph content are never altered;
    a before/after text snapshot is verified for every table.
    """
    from docx import Document

    src = Path(docx_path)
    out = Path(out_docx)
    doc = Document(str(src))
    body = doc.element.body
    tables = list(body.iter(wq("tbl")))
    report: dict[str, Any] = {
        "input": str(src),
        "output": str(out),
        "tables_found": len(tables),
        "tables_formatted": 0,
        "total_rows": 0,
        "total_cells": 0,
        "text_preserved": True,
        "width_adjusted_tables": 0,
        "per_table": [],
    }
    max_tw = int(float(page_width_mm) * 1440.0 / 25.4)
    top_sz, mid_sz, bottom_sz = 12, 6, 12

    for ti, tbl in enumerate(tables):
        before_texts = [_get_tc_text(tc) for tc in tbl.iter(wq("tc"))]
        rows = [tr for tr in tbl if isinstance(tr.tag, str) and tr.tag == wq("tr")]
        # Detect existing repeated header rows; fall back to first row as header.
        header_flags: list[bool] = []
        for tr in rows:
            trPr = tr.find(wq("trPr"))
            flag = False
            if trPr is not None:
                th = trPr.find(wq("tblHeader"))
                if th is not None:
                    val = (th.get(wq("val")) or "true").lower()
                    flag = val not in ("0", "false", "off")
            header_flags.append(flag)
        n_header = 0
        for f in header_flags:
            if f:
                n_header += 1
            else:
                break
        if n_header == 0 and rows:
            n_header = 1
        n_rows = len(rows)

        # Table-level borders (strict three-line); zero vertical/inner
        tblPr = tbl.find(wq("tblPr"))
        if tblPr is None:
            tblPr = etree.Element(wq("tblPr"))
            tbl.insert(0, tblPr)
        for tag in ("tblStyle",):
            for old in tblPr.findall(wq(tag)):
                tblPr.remove(old)

        # Width normalisation (never overflow page_width_mm)
        grid = tbl.find(wq("tblGrid"))
        grid_cols = grid.findall(wq("gridCol")) if grid is not None else []
        widths: list[int] = []
        for col in grid_cols:
            try:
                widths.append(max(0, int(float(col.get(wq("w")) or 0))))
            except (TypeError, ValueError):
                widths.append(0)
        n_grid_cols = len(widths)
        if n_grid_cols == 0:
            # infer from first row gridSpan
            n_grid_cols = 0
            if rows:
                for tc in rows[0].findall(wq("tc")):
                    gs = tc.find(f"{wq('tcPr')}/{wq('gridSpan')}")
                    span = int(gs.get(wq("val"), "1")) if gs is not None else 1
                    n_grid_cols += max(1, span)
            n_grid_cols = max(1, n_grid_cols)
            widths = [int(max_tw / n_grid_cols)] * n_grid_cols
            if grid is None:
                grid = etree.Element(wq("tblGrid"))
                # insert after tblPr
                tbl.insert(list(tbl).index(tblPr) + 1, grid)
            for _ in range(n_grid_cols):
                etree.SubElement(grid, wq("gridCol"))
            grid_cols = grid.findall(wq("gridCol"))
        total_w = sum(widths)
        if total_w <= 0:
            widths = [int(max_tw / max(1, len(widths)))] * max(1, len(widths))
            total_w = sum(widths)
        adjusted = False
        if total_w > max_tw:
            factor = max_tw / total_w
            widths = [max(1, int(w * factor)) for w in widths]
            while sum(widths) > max_tw:
                idx = max(range(len(widths)), key=lambda i: widths[i])
                widths[idx] -= 1
            adjusted = True
        # If grid cols and inferred count mismatch, keep grid cols count
        for i, col in enumerate(grid_cols):
            if i < len(widths):
                col.set(wq("w"), str(widths[i]))
        total_w = sum(widths[: len(grid_cols)]) if grid_cols else sum(widths)
        # Set tblW dxa if adjusted or missing/inconsistent
        tblW = tblPr.find(wq("tblW"))
        old_tblW_dxa = None
        if tblW is not None:
            try:
                if (tblW.get(wq("type")) or "dxa") == "dxa":
                    old_tblW_dxa = int(float(tblW.get(wq("w")) or 0))
            except (TypeError, ValueError):
                old_tblW_dxa = None
        if adjusted or old_tblW_dxa is None or old_tblW_dxa > max_tw or old_tblW_dxa != total_w:
            # Only rewrite when needed or adjusted; fixed layout ensures exact width
            new_tblW = etree.Element(wq("tblW"))
            new_tblW.set(wq("w"), str(total_w))
            new_tblW.set(wq("type"), "dxa")
            _insert_ordered(tblPr, new_tblW, _TBLPR_ORDER)
            layout = etree.Element(wq("tblLayout"))
            layout.set(wq("type"), "fixed")
            _insert_ordered(tblPr, layout, _TBLPR_ORDER)
            if old_tblW_dxa is not None and old_tblW_dxa > max_tw:
                adjusted = True
        if adjusted:
            report["width_adjusted_tables"] += 1

        new_borders = _make_borders_tbl(top_sz, bottom_sz)
        _insert_ordered(tblPr, new_borders, _TBLPR_ORDER)

        # Rows and cells
        for r_idx, tr in enumerate(rows):
            trPr = tr.find(wq("trPr"))
            if trPr is None:
                trPr = etree.Element(wq("trPr"))
                tr.insert(0, trPr)
            _set_trpr_flag(trPr, "cantSplit", True)
            if r_idx < n_header:
                _set_trpr_flag(trPr, "tblHeader", True)
            c_cursor = 0
            for tc in tr.findall(wq("tc")):
                tcPr = tc.find(wq("tcPr"))
                if tcPr is None:
                    tcPr = etree.Element(wq("tcPr"))
                    tc.insert(0, tcPr)
                gs = tcPr.find(wq("gridSpan"))
                span = 1
                if gs is not None:
                    try:
                        span = max(1, int(gs.get(wq("val"), "1")))
                    except (TypeError, ValueError):
                        span = 1
                # normalize tcW if widths were adjusted or missing
                if adjusted or tcPr.find(wq("tcW")) is None:
                    if widths:
                        cell_w = sum(widths[c_cursor : c_cursor + span]) if c_cursor < len(widths) else widths[-1]
                    else:
                        cell_w = 0
                    if cell_w > 0:
                        tcW = etree.Element(wq("tcW"))
                        tcW.set(wq("w"), str(cell_w))
                        tcW.set(wq("type"), "dxa")
                        _insert_ordered(tcPr, tcW, _TCPR_ORDER)
                # Remove all old cell borders
                for old in tcPr.findall(wq("tcBorders")):
                    tcPr.remove(old)
                borders: dict[str, int] = {}
                if r_idx == 0:
                    borders["top"] = top_sz
                if r_idx == n_header - 1 and n_rows > n_header:
                    borders["bottom"] = mid_sz
                if r_idx == n_rows - 1:
                    # final bottom rule wins over header mid rule if header-only table
                    borders["bottom"] = bottom_sz
                if borders:
                    _ensure_tcpr_child(tcPr, _tc_borders_element(borders))
                c_cursor += span
            # cells count
            report["total_cells"] += len(tr.findall(wq("tc")))
        report["total_rows"] += n_rows

        after_texts = [_get_tc_text(tc) for tc in tbl.iter(wq("tc"))]
        preserved = before_texts == after_texts
        if not preserved:
            report["text_preserved"] = False
        report["per_table"].append(
            {
                "table_index": ti,
                "rows": n_rows,
                "header_rows": n_header,
                "cells": len(after_texts),
                "text_preserved": preserved,
                "width_total_twips": total_w,
                "width_total_mm": round(total_w * 25.4 / 1440.0, 3),
                "width_adjusted": adjusted,
            }
        )
        report["tables_formatted"] += 1

    if not report["text_preserved"]:
        raise RuntimeError("format_existing_tables_three_line detected altered cell text")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return report


# ---------------------------------------------------------------------------
# LaTeX booktabs + threeparttable output
# ---------------------------------------------------------------------------
_UNICODE_LATEX = {
    "±": r"$\pm$",
    "×": r"$\times$",
    "÷": r"$\div$",
    "≤": r"$\le$",
    "≥": r"$\ge$",
    "≈": r"$\approx$",
    "≠": r"$\neq$",
    "→": r"$\rightarrow$",
    "←": r"$\leftarrow$",
    "∞": r"$\infty$",
    "°": r"$^{\circ}$",
    "µ": r"$\mu$",
    "μ": r"$\mu$",
    "α": r"$\alpha$",
    "β": r"$\beta$",
    "γ": r"$\gamma$",
    "δ": r"$\delta$",
    "λ": r"$\lambda$",
    "σ": r"$\sigma$",
    "τ": r"$\tau$",
    "–": "--",
    "—": "---",
    "−": r"$-$",
}


def _escape_latex_segment(seg: str) -> str:
    out: list[str] = []
    for ch in seg:
        if ch == "\\":
            out.append(r"\textbackslash{}")
        elif ch == "&":
            out.append(r"\&")
        elif ch == "%":
            out.append(r"\%")
        elif ch == "#":
            out.append(r"\#")
        elif ch == "_":
            out.append(r"\_")
        elif ch == "$":
            out.append(r"\$")
        elif ch == "{":
            out.append(r"\{")
        elif ch == "}":
            out.append(r"\}")
        elif ch == "~":
            out.append(r"\textasciitilde{}")
        elif ch == "^":
            out.append(r"\textasciicircum{}")
        elif ch in _UNICODE_LATEX:
            out.append(_UNICODE_LATEX[ch])
        else:
            out.append(ch)
    return "".join(out)


def _latex_escape(text: Any) -> str:
    """Escape text for LaTeX while preserving inline ``$...$`` math segments."""
    s = "" if text is None else str(text)
    pattern = re.compile(r"\$([^$]*)\$")
    out: list[str] = []
    pos = 0
    for m in pattern.finditer(s):
        out.append(_escape_latex_segment(s[pos : m.start()]))
        out.append("$" + m.group(1) + "$")
        pos = m.end()
    out.append(_escape_latex_segment(s[pos:]))
    return "".join(out)


def _is_pure_siunitx_number(text: str) -> bool:
    return bool(re.match(r"^\s*[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?\s*$", str(text)))


def _detect_siunitx_columns(
    rows: list[list[str]], alignments: Any, ncols: int
) -> set[int]:
    s_cols: set[int] = set()
    for c in range(ncols):
        if _alignment_is_decimal(alignments, ncols, c):
            s_cols.add(c)
            continue
        vals = [row[c].strip() for row in rows if c < len(row) and str(row[c]).strip() != ""]
        if vals and all(_NUMERIC_LIKE_RE.match(v) for v in vals):
            s_cols.add(c)
    return s_cols


def build_booktabs_latex(
    headers: Any,
    rows: Any,
    caption: str | None = None,
    label: str | None = None,
    merged_header_groups: Any = None,
    alignments: Any = None,
    note: str | None = None,
    use_siunitx: bool = False,
) -> str:
    """Return a publication LaTeX ``table`` float using booktabs + threeparttable."""
    rows_norm: list[list[str]] = []
    for row in (rows or []):
        if isinstance(row, (list, tuple)):
            rows_norm.append([("" if c is None else str(c)) for c in row])
        else:
            rows_norm.append([("" if row is None else str(row))])
    if isinstance(headers, str):
        header_ncols = 1
    elif headers and all(isinstance(h, (list, tuple)) for h in headers):
        header_ncols = max((len(h) for h in headers), default=1)
    else:
        header_ncols = len(headers) if headers else 1
    ncols = max(1, header_ncols, max((len(r) for r in rows_norm), default=1))
    for r in rows_norm:
        if len(r) < ncols:
            r.extend([""] * (ncols - len(r)))
    header_grid = _normalize_header_grid(headers, ncols)
    for r in header_grid:
        if len(r) < ncols:
            r.extend([""] * (ncols - len(r)))
    n_header_rows = len(header_grid)
    regions = _normalize_regions(merged_header_groups, n_header_rows, ncols, header_grid)
    owner = _build_owner(n_header_rows, ncols, regions)

    s_cols = _detect_siunitx_columns(rows_norm, alignments, ncols) if use_siunitx else set()
    # Column spec
    spec_parts: list[str] = []
    for c in range(ncols):
        if use_siunitx and c in s_cols:
            spec_parts.append("S")
            continue
        if alignments is None:
            spec_parts.append("l" if c == 0 else "c")
            continue
        if isinstance(alignments, str):
            parts = alignments.replace(",", " ").split()
            if len(parts) == 1 and len(parts[0]) >= ncols and all(ch.lower() in _ALIGN_ALIASES for ch in parts[0]):
                raw = parts[0][c]
            else:
                raw = parts[c] if c < len(parts) else "c"
        else:
            seq = list(alignments)
            raw = str(seq[c]) if c < len(seq) else "c"
        al = _ALIGN_ALIASES.get(raw.strip().lower(), "center")
        spec_parts.append({"left": "l", "center": "c", "right": "r"}[al])
    col_spec = "".join(spec_parts)

    lines: list[str] = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\begin{threeparttable}",
    ]
    if caption is not None:
        lines.append(r"\caption{" + _latex_escape(caption) + "}")
    if label:
        lab = str(label)
        if not lab.startswith("tab:"):
            lab = "tab:" + lab
        lines.append(r"\label{" + lab + "}")
    lines.append(r"\begin{tabular}{" + col_spec + "}")
    lines.append(r"\toprule")

    for r in range(n_header_rows):
        specs = _row_cell_specs(r, ncols, header_grid, regions, owner, n_header_rows)
        cells: list[str] = []
        for spec in specs:
            c0 = spec["c0"]
            span = spec["span"]
            label_text = spec["text"]
            escaped = _latex_escape(label_text)
            kind = spec["kind"]
            if kind == "region_top":
                reg = spec["region"]
                vspan = reg["r1"] - reg["r0"] + 1
                if span > 1 and vspan > 1:
                    cell = rf"\multicolumn{{{span}}}{{c}}{{\multirow{{{vspan}}}{{*}}{{{escaped}}}}}"
                elif span > 1:
                    cell = rf"\multicolumn{{{span}}}{{c}}{{{escaped}}}"
                elif vspan > 1:
                    cell = rf"\multirow{{{vspan}}}{{*}}{{{escaped}}}"
                else:
                    cell = escaped
            elif kind == "region_continue":
                if span > 1:
                    cell = rf"\multicolumn{{{span}}}{{c}}{{\multirow{{-1}}{{*}}{{}}}}"
                else:
                    cell = ""
            else:
                if use_siunitx and c0 in s_cols:
                    cell = "{" + escaped + "}"
                else:
                    cell = escaped
            cells.append(cell)
        lines.append(" & ".join(cells) + r" \\")
        if r < n_header_rows - 1:
            for reg in regions:
                if reg["r1"] == r and _region_has_cmidrule(reg, n_header_rows):
                    lines.append(rf"\cmidrule(lr){{{reg['c0'] + 1}-{reg['c1'] + 1}}}")

    lines.append(r"\midrule")
    for row in rows_norm:
        cells = []
        for c in range(ncols):
            raw = row[c] if c < len(row) else ""
            escaped = _latex_escape(raw)
            if use_siunitx and c in s_cols:
                if str(raw).strip() == "":
                    cell = "{}"
                elif _is_pure_siunitx_number(str(raw)):
                    cell = str(raw).strip()
                else:
                    cell = "{" + escaped + "}"
            else:
                cell = escaped
            cells.append(cell)
        lines.append(" & ".join(cells) + r" \\")
    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    if note is not None:
        lines.append(r"\begin{tablenotes}[flushleft]")
        lines.append(r"\small")
        lines.append(r"\item " + _latex_escape(note))
        lines.append(r"\end{tablenotes}")
    lines.append(r"\end{threeparttable}")
    lines.append(r"\end{table}")
    return "\n".join(lines) + "\n"
