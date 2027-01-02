"""Physical placement width resolution, scaling math, and pre-manuscript audits.

Implements the pure-core half of Core Upgrade 5 (Real Word & LaTeX Placement
Verification) using only standard library + core SciFig dependencies (no
``python-docx``, no COM, no TeX Live required).

Key principles:
- Exact calibrated venue/manuscript width profiles (including Chinese A4 146.5 mm).
- Pure-stdlib OOXML ``word/document.xml`` layout reader (``zipfile`` + ElementTree).
- Exact LaTeX width expression parser (``\\linewidth``, ``\\columnwidth``,
  ``\\textwidth``, ``mm``, ``cm``, ``in``, TeX ``pt`` = 1/72.27 in, PostScript ``bp``).
- Exact scaling diagnostics for effective font, stroke, and marker sizes.
- Honest verification status: inspecting a standalone figure file NEVER claims
  ``"manuscript_verified"`` — real manuscript verification requires rendering
  inside Word/LaTeX and auditing the exported manuscript PDF.
"""
from __future__ import annotations

from copy import deepcopy
from math import isfinite
from pathlib import Path
import re
from typing import Any
from xml.etree import ElementTree
import zipfile

from .audit import inspect_file

__all__ = [
    "PLACEMENT_PROFILES",
    "read_docx_layout",
    "resolve_latex_width",
    "compute_placement_scaling",
    "audit_placement",
]

TWIPS_PER_INCH = 1440.0
MM_PER_INCH = 25.4
TEX_PT_PER_INCH = 72.27
PS_BP_PER_INCH = 72.0

_WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W = f"{{{_WORD_NS}}}"

PLACEMENT_PROFILES: dict[str, dict[str, Any]] = {
    "chinese_a4_146_5": {
        "display_name": "Chinese Academic A4 (210x297 mm, 31.75 mm L/R margins)",
        "width_mm": 146.5,
        "textwidth_mm": 146.5,
        "half_width_mm": 70.0,
        "columnwidth_mm": 146.5,
        "page_width_mm": 210.0,
        "page_height_mm": 297.0,
        "margin_left_mm": 31.75,
        "margin_right_mm": 31.75,
        "columns": 1,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "ieee_single": {
        "display_name": "IEEE Single Column (3.5 in)",
        "width_mm": 88.9,
        "textwidth_mm": 182.0,
        "columnwidth_mm": 88.9,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "ieee_double": {
        "display_name": "IEEE Double Column (7.16 in)",
        "width_mm": 182.0,
        "textwidth_mm": 182.0,
        "columnwidth_mm": 88.9,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "acm_single": {
        "display_name": "ACM Single Column (3.33 in)",
        "width_mm": 84.6,
        "textwidth_mm": 177.8,
        "columnwidth_mm": 84.6,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "acm_double": {
        "display_name": "ACM Double Column (7.0 in)",
        "width_mm": 177.8,
        "textwidth_mm": 177.8,
        "columnwidth_mm": 84.6,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "nature_single": {
        "display_name": "Nature Single Column (89 mm)",
        "width_mm": 89.0,
        "textwidth_mm": 183.0,
        "columnwidth_mm": 89.0,
        "columns": 2,
        "min_font_pt": 5.0,
        "target_font_pt": 7.0,
        "min_stroke_pt": 0.25,
    },
    "nature_1_5": {
        "display_name": "Nature 1.5 Column (136 mm)",
        "width_mm": 136.0,
        "textwidth_mm": 183.0,
        "columnwidth_mm": 89.0,
        "columns": 2,
        "min_font_pt": 5.0,
        "target_font_pt": 7.0,
        "min_stroke_pt": 0.25,
    },
    "nature_double": {
        "display_name": "Nature Double Column (183 mm)",
        "width_mm": 183.0,
        "textwidth_mm": 183.0,
        "columnwidth_mm": 89.0,
        "columns": 2,
        "min_font_pt": 5.0,
        "target_font_pt": 7.0,
        "min_stroke_pt": 0.25,
    },
    "neurips_iclr": {
        "display_name": "NeurIPS / ICLR Full Text Width (5.5 in)",
        "width_mm": 139.7,
        "textwidth_mm": 139.7,
        "columnwidth_mm": 139.7,
        "columns": 1,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "icml_single": {
        "display_name": "ICML Single Column (3.25 in)",
        "width_mm": 82.55,
        "textwidth_mm": 171.45,
        "columnwidth_mm": 82.55,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "icml_double": {
        "display_name": "ICML Double Column (6.75 in)",
        "width_mm": 171.45,
        "textwidth_mm": 171.45,
        "columnwidth_mm": 82.55,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "cvpr_single": {
        "display_name": "CVPR / ICCV Single Column (3.25 in)",
        "width_mm": 82.55,
        "textwidth_mm": 174.6,
        "columnwidth_mm": 82.55,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "cvpr_double": {
        "display_name": "CVPR / ICCV Double Column (6.875 in)",
        "width_mm": 174.6,
        "textwidth_mm": 174.6,
        "columnwidth_mm": 82.55,
        "columns": 2,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
    "siam_full": {
        "display_name": "SIAM Full Text Width (6.5 in)",
        "width_mm": 165.1,
        "textwidth_mm": 165.1,
        "columnwidth_mm": 165.1,
        "columns": 1,
        "min_font_pt": 7.0,
        "target_font_pt": 8.0,
        "min_stroke_pt": 0.25,
    },
}


def _twips_to_mm(value: str | None, default_twips: float) -> float:
    if value is None or not str(value).strip():
        twips = default_twips
    else:
        twips = float(str(value).strip())
    return twips * MM_PER_INCH / TWIPS_PER_INCH


def _parse_sect_pr(sect_pr: ElementTree.Element, index: int) -> dict[str, Any]:
    pg_sz = sect_pr.find(f"{_W}pgSz")
    pg_mar = sect_pr.find(f"{_W}pgMar")
    cols_el = sect_pr.find(f"{_W}cols")

    # OOXML defaults (Word Letter 8.5x11 in, 1 in margins) when elements are omitted.
    page_w_mm = _twips_to_mm(pg_sz.get(f"{_W}w") if pg_sz is not None else None, 12240.0)
    page_h_mm = _twips_to_mm(pg_sz.get(f"{_W}h") if pg_sz is not None else None, 15840.0)
    orient = (pg_sz.get(f"{_W}orient") if pg_sz is not None else None) or (
        "landscape" if page_w_mm > page_h_mm else "portrait"
    )

    margin_left_mm = _twips_to_mm(pg_mar.get(f"{_W}left") if pg_mar is not None else None, 1440.0)
    margin_right_mm = _twips_to_mm(pg_mar.get(f"{_W}right") if pg_mar is not None else None, 1440.0)
    margin_top_mm = _twips_to_mm(pg_mar.get(f"{_W}top") if pg_mar is not None else None, 1440.0)
    margin_bottom_mm = _twips_to_mm(pg_mar.get(f"{_W}bottom") if pg_mar is not None else None, 1440.0)
    gutter_mm = _twips_to_mm(pg_mar.get(f"{_W}gutter") if pg_mar is not None else None, 0.0)
    header_mm = _twips_to_mm(pg_mar.get(f"{_W}header") if pg_mar is not None else None, 720.0)
    footer_mm = _twips_to_mm(pg_mar.get(f"{_W}footer") if pg_mar is not None else None, 720.0)

    text_width_mm = max(0.0, page_w_mm - margin_left_mm - margin_right_mm - gutter_mm)
    text_height_mm = max(0.0, page_h_mm - margin_top_mm - margin_bottom_mm)

    num_cols = 1
    col_space_mm = 0.0
    equal_width = True
    explicit_col_widths_mm: list[float] = []

    if cols_el is not None:
        raw_num = cols_el.get(f"{_W}num")
        if raw_num is not None and raw_num.strip():
            num_cols = max(1, int(raw_num))
        raw_eq = cols_el.get(f"{_W}equalWidth")
        if raw_eq is not None:
            equal_width = raw_eq.strip().lower() not in ("0", "false", "off")
        raw_space = cols_el.get(f"{_W}space")
        if num_cols > 1:
            col_space_mm = _twips_to_mm(raw_space, 720.0)
        elif raw_space is not None and raw_space.strip():
            col_space_mm = _twips_to_mm(raw_space, 0.0)

        col_children = cols_el.findall(f"{_W}col")
        if col_children and not equal_width:
            for col in col_children:
                w_attr = col.get(f"{_W}w")
                if w_attr is not None and w_attr.strip():
                    explicit_col_widths_mm.append(round(_twips_to_mm(w_attr, 0.0), 4))
            if explicit_col_widths_mm:
                num_cols = len(explicit_col_widths_mm)

    if explicit_col_widths_mm:
        column_width_mm = min(explicit_col_widths_mm)
    elif num_cols > 1:
        column_width_mm = max(0.0, (text_width_mm - (num_cols - 1) * col_space_mm) / num_cols)
    else:
        column_width_mm = text_width_mm

    return {
        "section_index": index,
        "orientation": orient,
        "page_width_mm": round(page_w_mm, 4),
        "page_height_mm": round(page_h_mm, 4),
        "margin_left_mm": round(margin_left_mm, 4),
        "margin_right_mm": round(margin_right_mm, 4),
        "margin_top_mm": round(margin_top_mm, 4),
        "margin_bottom_mm": round(margin_bottom_mm, 4),
        "gutter_mm": round(gutter_mm, 4),
        "header_mm": round(header_mm, 4),
        "footer_mm": round(footer_mm, 4),
        "columns": int(num_cols),
        "equal_width": bool(equal_width),
        "column_spacing_mm": round(col_space_mm, 4),
        "column_widths_mm": explicit_col_widths_mm or [round(column_width_mm, 4)] * int(num_cols),
        "text_width_mm": round(text_width_mm, 4),
        "text_height_mm": round(text_height_mm, 4),
        "column_width_mm": round(column_width_mm, 4),
    }


def read_docx_layout(docx_path: str | Path) -> dict[str, Any]:
    """Read page size, margins, columns, and exact text/column widths from a DOCX.

    Uses pure-stdlib ``zipfile`` + ``xml.etree.ElementTree`` on ``word/document.xml``
    with zero external dependencies.
    """
    path = Path(docx_path)
    if not path.is_file():
        raise FileNotFoundError(f"DOCX file not found: {path}")
    try:
        with zipfile.ZipFile(path, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError(f"Invalid DOCX archive (missing word/document.xml): {path}")
            xml_bytes = zf.read("word/document.xml")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Not a valid DOCX zip archive: {path}") from exc

    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Malformed word/document.xml in {path}: {exc}") from exc

    body = root.find(f"{_W}body")
    if body is None:
        raise ValueError(f"Missing w:body element in word/document.xml: {path}")

    sect_prs: list[ElementTree.Element] = []
    # Paragraph-level section breaks appear in document order; body-level sectPr is the final section.
    for p in body.findall(f"{_W}p"):
        ppr = p.find(f"{_W}pPr")
        if ppr is not None:
            sp = ppr.find(f"{_W}sectPr")
            if sp is not None:
                sect_prs.append(sp)
    body_sect_pr = body.find(f"{_W}sectPr")
    if body_sect_pr is not None:
        sect_prs.append(body_sect_pr)

    if not sect_prs:
        # Synthesize default section if document omitted w:sectPr completely.
        sections = [_parse_sect_pr(ElementTree.Element(f"{_W}sectPr"), 1)]
    else:
        sections = [_parse_sect_pr(sp, idx) for idx, sp in enumerate(sect_prs, 1)]

    primary = sections[-1]
    return {
        "path": str(path.resolve()),
        "section_count": len(sections),
        "orientation": primary["orientation"],
        "page_width_mm": primary["page_width_mm"],
        "page_height_mm": primary["page_height_mm"],
        "margin_left_mm": primary["margin_left_mm"],
        "margin_right_mm": primary["margin_right_mm"],
        "margin_top_mm": primary["margin_top_mm"],
        "margin_bottom_mm": primary["margin_bottom_mm"],
        "gutter_mm": primary["gutter_mm"],
        "columns": primary["columns"],
        "column_spacing_mm": primary["column_spacing_mm"],
        "text_width_mm": primary["text_width_mm"],
        "text_height_mm": primary["text_height_mm"],
        "column_width_mm": primary["column_width_mm"],
        "sections": sections,
    }


_LATEX_REL_RE = re.compile(
    r"^\s*(?:(?P<factor>(?:\d+(?:\.\d*)?|\.\d+))\s*\*?\s*)?\\(?P<macro>linewidth|columnwidth|textwidth|hsize)\s*$"
)
_LATEX_ABS_RE = re.compile(
    r"^\s*(?P<value>(?:\d+(?:\.\d*)?|\.\d+))\s*(?P<unit>mm|cm|in|pt|bp|pc|sp)\s*$",
    re.IGNORECASE,
)

_ABS_UNIT_TO_MM: dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "in": MM_PER_INCH,
    "pt": MM_PER_INCH / TEX_PT_PER_INCH,          # TeX point: 1 in = 72.27 pt
    "bp": MM_PER_INCH / PS_BP_PER_INCH,           # PostScript big point: 1 in = 72 bp
    "pc": 12.0 * MM_PER_INCH / TEX_PT_PER_INCH,   # TeX pica: 12 TeX pt
    "sp": MM_PER_INCH / (TEX_PT_PER_INCH * 65536.0),
}


def resolve_latex_width(
    expr: str,
    *,
    textwidth_mm: float = 146.5,
    columnwidth_mm: float = 88.9,
    linewidth_mm: float | None = None,
) -> dict[str, Any]:
    """Parse a LaTeX width expression into exact physical millimetres.

    Supports relative macros (``0.95\\linewidth``, ``\\columnwidth``,
    ``0.48\\textwidth``, ``\\hsize``) and absolute TeX lengths
    (``146.5mm``, ``14.65cm``, ``3.5in``, ``252pt``, ``252bp``, ``10pc``).
    Uses exact TeX point conversion (1 pt = 1/72.27 in).
    """
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("LaTeX width expression must be a non-empty string.")
    for name, val in (("textwidth_mm", textwidth_mm), ("columnwidth_mm", columnwidth_mm)):
        if not isfinite(float(val)) or float(val) <= 0:
            raise ValueError(f"{name} must be finite and positive.")
    if linewidth_mm is not None and (not isfinite(float(linewidth_mm)) or float(linewidth_mm) <= 0):
        raise ValueError("linewidth_mm must be finite and positive when provided.")

    cleaned = expr.strip()
    m_rel = _LATEX_REL_RE.match(cleaned)
    if m_rel:
        factor = float(m_rel.group("factor")) if m_rel.group("factor") is not None else 1.0
        macro = m_rel.group("macro")
        if not isfinite(factor) or factor <= 0:
            raise ValueError(f"Width multiplier must be positive, got {factor!r}.")
        eff_linewidth = float(linewidth_mm) if linewidth_mm is not None else float(textwidth_mm)
        ref_map = {
            "textwidth": float(textwidth_mm),
            "columnwidth": float(columnwidth_mm),
            "linewidth": eff_linewidth,
            "hsize": eff_linewidth,
        }
        ref_mm = ref_map[macro]
        target_mm = factor * ref_mm
        return {
            "expr": cleaned,
            "kind": "relative",
            "macro": f"\\{macro}",
            "factor": factor,
            "reference_mm": round(ref_mm, 4),
            "unit": "mm",
            "target_width_mm": round(target_mm, 4),
        }

    m_abs = _LATEX_ABS_RE.match(cleaned)
    if m_abs:
        value = float(m_abs.group("value"))
        unit = m_abs.group("unit").lower()
        if not isfinite(value) or value <= 0:
            raise ValueError(f"LaTeX length must be positive, got {value!r}.")
        target_mm = value * _ABS_UNIT_TO_MM[unit]
        return {
            "expr": cleaned,
            "kind": "absolute",
            "macro": None,
            "value": value,
            "unit": unit,
            "factor": 1.0,
            "reference_mm": round(target_mm, 4),
            "target_width_mm": round(target_mm, 4),
        }

    raise ValueError(
        f"Unsupported LaTeX width expression {expr!r}. Expected e.g. "
        r"'0.95\linewidth', '\columnwidth', '0.48\textwidth', '146.5mm', '3.5in', or '252pt'."
    )


def _scaling_issue(code: str, severity: str, message: str, *, measured: float | None = None,
                   threshold: float | None = None) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "measured": round(measured, 4) if measured is not None else None,
        "threshold": round(threshold, 4) if threshold is not None else None,
    }


def compute_placement_scaling(
    *,
    source_width_mm: float,
    target_width_mm: float,
    source_min_font_pt: float | None = None,
    source_min_stroke_pt: float | None = None,
    source_min_marker_pt: float | None = None,
    profile: str | None = None,
) -> dict[str, Any]:
    """Compute exact physical rescaling factor and resulting typography/stroke sizes."""
    src_w = float(source_width_mm)
    tgt_w = float(target_width_mm)
    if not isfinite(src_w) or src_w <= 0:
        raise ValueError("source_width_mm must be finite and positive.")
    if not isfinite(tgt_w) or tgt_w <= 0:
        raise ValueError("target_width_mm must be finite and positive.")

    profile_cfg: dict[str, Any] | None = None
    if profile is not None:
        if profile not in PLACEMENT_PROFILES:
            raise ValueError(
                f"Unknown placement profile {profile!r}. Choose from {sorted(PLACEMENT_PROFILES)}."
            )
        profile_cfg = PLACEMENT_PROFILES[profile]

    for name, val in (
        ("source_min_font_pt", source_min_font_pt),
        ("source_min_stroke_pt", source_min_stroke_pt),
        ("source_min_marker_pt", source_min_marker_pt),
    ):
        if val is not None:
            fv = float(val)
            if not isfinite(fv) or fv <= 0:
                raise ValueError(f"{name} must be finite and positive.")

    scale = tgt_w / src_w
    eff_font = float(source_min_font_pt) * scale if source_min_font_pt is not None else None
    eff_stroke = float(source_min_stroke_pt) * scale if source_min_stroke_pt is not None else None
    eff_marker = float(source_min_marker_pt) * scale if source_min_marker_pt is not None else None

    issues: list[dict[str, Any]] = []
    min_stroke_floor = float(profile_cfg.get("min_stroke_pt", 0.25)) if profile_cfg else 0.25
    profile_min_font = float(profile_cfg["min_font_pt"]) if profile_cfg else None

    if eff_font is not None:
        if eff_font < 5.0:
            issues.append(_scaling_issue(
                "effective_font_below_5pt",
                "error",
                f"Effective minimum font shrinks to {eff_font:.2f} pt (< 5.0 pt legible floor) "
                f"when scaling {src_w:.1f} mm -> {tgt_w:.1f} mm (s={scale:.3f}). "
                "Regenerate the figure natively at the target width.",
                measured=eff_font,
                threshold=5.0,
            ))
        elif profile_min_font is not None and eff_font < profile_min_font:
            issues.append(_scaling_issue(
                "effective_font_below_profile_min",
                "warning",
                f"Effective minimum font is {eff_font:.2f} pt, below profile {profile!r} "
                f"minimum ({profile_min_font:.1f} pt).",
                measured=eff_font,
                threshold=profile_min_font,
            ))
        elif eff_font < 6.5:
            issues.append(_scaling_issue(
                "effective_font_below_recommended",
                "warning",
                f"Effective minimum font is {eff_font:.2f} pt (< 6.5 pt recommended print floor). "
                "Verify legibility at 100% print scale.",
                measured=eff_font,
                threshold=6.5,
            ))

    if eff_stroke is not None and eff_stroke < min_stroke_floor:
        issues.append(_scaling_issue(
            "effective_stroke_too_thin",
            "warning",
            f"Effective minimum stroke is {eff_stroke:.3f} pt (< {min_stroke_floor:.2f} pt). "
            "Hairlines may break or fade in print.",
            measured=eff_stroke,
            threshold=min_stroke_floor,
        ))

    if eff_marker is not None and eff_marker < 2.0:
        issues.append(_scaling_issue(
            "effective_marker_too_small",
            "warning",
            f"Effective marker size is {eff_marker:.2f} pt (< 2.0 pt). "
            "Markers may become indistinguishable at print size.",
            measured=eff_marker,
            threshold=2.0,
        ))

    if scale < 0.75 or scale > 1.35:
        issues.append(_scaling_issue(
            "large_placement_rescaling",
            "warning",
            f"Figure is rescaled by factor {scale:.3f} ({src_w:.1f} mm -> {tgt_w:.1f} mm). "
            "Render directly at target width to preserve typography and stroke hierarchy.",
            measured=scale,
            threshold=1.0,
        ))

    has_error = any(item["severity"] == "error" for item in issues)
    return {
        "source_width_mm": round(src_w, 4),
        "target_width_mm": round(tgt_w, 4),
        "scale_factor": round(scale, 6),
        "source_min_font_pt": round(float(source_min_font_pt), 4) if source_min_font_pt is not None else None,
        "source_min_stroke_pt": round(float(source_min_stroke_pt), 4) if source_min_stroke_pt is not None else None,
        "source_min_marker_pt": round(float(source_min_marker_pt), 4) if source_min_marker_pt is not None else None,
        "effective_font_pt": round(eff_font, 4) if eff_font is not None else None,
        "effective_stroke_pt": round(eff_stroke, 4) if eff_stroke is not None else None,
        "effective_marker_pt": round(eff_marker, 4) if eff_marker is not None else None,
        "profile": profile,
        "passed": not has_error,
        "issues": issues,
    }


def _check_svg_word_risks(svg_path: Path) -> list[dict[str, Any]]:
    warnings_list: list[dict[str, Any]] = []
    try:
        root = ElementTree.parse(svg_path).getroot()
    except Exception:
        return warnings_list
    has_live_text = False
    has_partial_alpha = False
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("text", "tspan", "textPath"):
            if (el.text or "").strip() or any((c.tail or "").strip() for c in el):
                has_live_text = True
        props = dict(el.attrib)
        for part in props.get("style", "").split(";"):
            if ":" in part:
                k, v = part.split(":", 1)
                props[k.strip()] = v.strip()
        for key in ("opacity", "fill-opacity", "stroke-opacity"):
            raw = props.get(key)
            if raw is None:
                continue
            try:
                alpha = float(raw.rstrip("%")) / (100.0 if raw.endswith("%") else 1.0)
                if 0.0 < alpha < 1.0:
                    has_partial_alpha = True
            except ValueError:
                pass
    if has_partial_alpha:
        warnings_list.append({
            "code": "word_svg_alpha_risk",
            "severity": "warning",
            "message": (
                "SVG contains partial transparency (0 < opacity < 1). Microsoft Word 2024 "
                "can rasterize semi-transparent SVGs at ~96 ppi on PDF export; export opaque "
                "outlined SVG (framealpha=1.0, no alpha fills) or verify the exported Word PDF."
            ),
        })
    if has_live_text:
        warnings_list.append({
            "code": "word_svg_live_text_risk",
            "severity": "warning",
            "message": (
                "SVG contains live <text> elements that Word may remap or substitute. "
                "Prefer outlined.svg (svg.fonttype='path') for Word embedding."
            ),
        })
    return warnings_list


def audit_placement(
    artifact_path: str | Path,
    *,
    target_width_mm: float | None = None,
    profile: str | None = None,
    docx_path: str | Path | None = None,
    latex_expr: str | None = None,
) -> dict[str, Any]:
    """Audit a figure artifact against resolved manuscript placement dimensions.

    Resolves target width from ``target_width_mm``, ``latex_expr``, ``docx_path``,
    or ``profile``, runs :func:`scifig_workflow.audit.inspect_file`, adds scaling
    and Word-rasterization/font warnings, and reports an honest pre-manuscript
    ``verification_status`` (never claiming ``"manuscript_verified"`` from a
    standalone figure file).
    """
    path = Path(artifact_path)
    if not path.is_file():
        raise FileNotFoundError(f"Artifact file not found: {path}")

    profile_cfg = None
    if profile is not None:
        if profile not in PLACEMENT_PROFILES:
            raise ValueError(
                f"Unknown placement profile {profile!r}. Choose from {sorted(PLACEMENT_PROFILES)}."
            )
        profile_cfg = deepcopy(PLACEMENT_PROFILES[profile])

    docx_layout = read_docx_layout(docx_path) if docx_path is not None else None
    latex_info = None

    resolved_width_mm: float | None = None
    target_source = "artifact_intrinsic"

    if target_width_mm is not None:
        resolved_width_mm = float(target_width_mm)
        if not isfinite(resolved_width_mm) or resolved_width_mm <= 0:
            raise ValueError("target_width_mm must be finite and positive.")
        target_source = "explicit_target_width_mm"
    elif latex_expr is not None:
        tw = (
            docx_layout["text_width_mm"]
            if docx_layout is not None
            else (profile_cfg["textwidth_mm"] if profile_cfg else 146.5)
        )
        cw = (
            docx_layout["column_width_mm"]
            if docx_layout is not None
            else (profile_cfg["columnwidth_mm"] if profile_cfg else 88.9)
        )
        lw = cw if (profile_cfg and profile_cfg.get("columns") == 2 and profile and "single" in profile) else tw
        latex_info = resolve_latex_width(latex_expr, textwidth_mm=tw, columnwidth_mm=cw, linewidth_mm=lw)
        resolved_width_mm = latex_info["target_width_mm"]
        target_source = "latex_expr"
    elif docx_layout is not None:
        resolved_width_mm = (
            docx_layout["column_width_mm"] if docx_layout["columns"] > 1 else docx_layout["text_width_mm"]
        )
        target_source = "docx_layout"
    elif profile_cfg is not None:
        resolved_width_mm = float(profile_cfg["width_mm"])
        target_source = f"profile:{profile}"

    inspect_report = inspect_file(path, resolved_width_mm)
    fmt = inspect_report["format"]
    source_width_mm = inspect_report.get("width_mm")
    final_target_mm = inspect_report.get("target_width_mm") or resolved_width_mm

    scaling: dict[str, Any] | None = None
    if source_width_mm and final_target_mm:
        scale_ratio = final_target_mm / source_width_mm
        # inspect_file already scales min_text_pt and min_stroke_pt to final_target_mm.
        eff_text = inspect_report.get("min_text_pt")
        eff_stroke = inspect_report.get("min_stroke_pt")
        src_text = (eff_text / scale_ratio) if (eff_text is not None and scale_ratio > 0) else None
        src_stroke = (eff_stroke / scale_ratio) if (eff_stroke is not None and scale_ratio > 0) else None
        scaling = compute_placement_scaling(
            source_width_mm=source_width_mm,
            target_width_mm=final_target_mm,
            source_min_font_pt=src_text,
            source_min_stroke_pt=src_stroke,
            profile=profile,
        )

    fonts = inspect_report.get("fonts", [])
    unembedded_fonts = [f["name"] for f in fonts if not f.get("embedded")]
    type3_fonts = [f["name"] for f in fonts if f.get("subtype") == "Type3"]
    font_audit = {
        "total_fonts": len(fonts),
        "unembedded_fonts": unembedded_fonts,
        "type3_fonts": type3_fonts,
        "all_embedded": len(unembedded_fonts) == 0,
        "has_type3": len(type3_fonts) > 0,
    }

    word_warnings: list[dict[str, Any]] = []
    if fmt == "svg":
        word_warnings.extend(_check_svg_word_risks(path))
    elif fmt == "png":
        word_warnings.append({
            "code": "word_png_downsampling_risk",
            "severity": "warning",
            "message": (
                "Standalone PNG cannot guarantee print sharpness after Word PDF export: "
                "Word 2024 can silently downsample even 600 DPI PNGs to ~200 ppi. "
                "Prefer opaque outlined SVG/EMF or verify the exported Word PDF."
            ),
        })
    elif fmt == "pdf":
        for issue in inspect_report.get("issues", []):
            if issue.get("code") in ("word_svg_rasterized", "word_png_downsampled"):
                word_warnings.append({
                    "code": issue["code"],
                    "severity": issue["severity"],
                    "message": issue["message"],
                })

    # Honest pre-manuscript verification status — standalone files are NEVER manuscript_verified.
    if fmt == "pdf":
        verification_status = "pdf_inspected_pre_manuscript"
    elif fmt == "svg":
        verification_status = "svg_inspected_pre_manuscript"
    else:
        verification_status = "raster_inspected_pre_manuscript"

    combined_issues: list[dict[str, Any]] = list(inspect_report.get("issues", []))
    if scaling is not None:
        combined_issues.extend(scaling["issues"])
    combined_issues.extend(word_warnings)

    has_error = any(item.get("severity") == "error" for item in combined_issues)
    return {
        "artifact_path": str(path.resolve()),
        "format": fmt,
        "target_width_mm": round(float(final_target_mm), 4) if final_target_mm is not None else None,
        "target_width_source": target_source,
        "profile": profile,
        "profile_config": profile_cfg,
        "docx_layout": docx_layout,
        "latex_width": latex_info,
        "scaling": scaling,
        "font_audit": font_audit,
        "word_rasterization_warnings": word_warnings,
        "verification_status": verification_status,
        "manuscript_verified": False,
        "passed": not has_error,
        "issues": combined_issues,
        "inspect": inspect_report,
    }
