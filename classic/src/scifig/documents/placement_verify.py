"""Real Word COM & TeX Live LaTeX manuscript placement verification (Core Upgrade 5).

Builds a copy-only realistic manuscript (.docx or .tex) with surrounding body
text and the target figure placed at exact physical width, compiles/exports via
real isolated Word COM or TeX Live (``shell_escape=False``), renders every page
to PNG via PyMuPDF, and audits the resulting manuscript PDF for font embedding,
CJK missing glyphs, rasterization/downsampling, clipping, figure-caption splits,
figure-body balance, and grayscale legibility.

Never fakes a pass when Word COM or TeX Live is unavailable — returns an
explicit ``status="unverified"`` with ``capability_missing``.
"""
from __future__ import annotations

from pathlib import Path
import re
import shutil
from typing import Any
import warnings

from PIL import Image
import numpy as np

from .figure_embed import insert_figure_docx, verify_embedded_figures_in_pdf
from .latex_engine import compile_latex, resolve_tex_tool
from .ooxml_utils import (
    configure_page_setup,
    copy_docx_safely,
    set_header_footer,
    set_paragraph_style_format,
    set_run_fonts,
)
from .pdf_review import audit_pdf_layout, render_pdf_pages
from .word_com import export_pdf_native, word_com_health

__all__ = [
    "verify_figure_in_word",
    "verify_figure_in_latex",
]

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")

_DEFAULT_ZH_BEFORE = (
    "为验证所提出方法在不同实验条件下的特性与稳健性，本文在统一基准测试集上开展了系统对比实验。"
    "下方插图给出了主要指标随关键参数变化的定量结果，实验数据均来源于只读原始记录。"
)
_DEFAULT_ZH_AFTER = (
    "如图所示，在目标正文版心宽度下，各对比系列的线型、标记与坐标刻度保持清晰可辨，"
    "图题与图像主体在同一页面内保持紧凑关联，便于读者直接核验核心结论与边界条件。"
)
_DEFAULT_EN_BEFORE = (
    "To evaluate performance and robustness across operating regimes, we benchmarked all methods under identical "
    "experimental settings on the read-only source measurements. The figure below summarizes the primary quantitative comparison."
)
_DEFAULT_EN_AFTER = (
    "As shown above, the visual hierarchy, axis labels, and legend encodings remain "
    "legible at final print width alongside surrounding body text, with the caption kept together with the figure."
)


def _has_cjk(*texts: str) -> bool:
    return any(_CJK_RE.search(t or "") for t in texts)


def _resolve_word_asset(image_path: str | Path) -> Path:
    path = Path(image_path).resolve()
    if path.is_dir():
        for name in ("outlined.svg", "figure.png", "figure.svg"):
            cand = path / name
            if cand.is_file():
                return cand
        raise FileNotFoundError(f"No outlined.svg or figure.png found in directory: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Figure asset not found: {path}")
    if path.suffix.lower() not in {".svg", ".emf", ".png", ".jpg", ".jpeg"}:
        raise ValueError(
            f"Word placement requires .svg, .emf, .png, or .jpg/.jpeg (got {path.suffix!r}). "
            "Prefer opaque outlined.svg or high-DPI figure.png."
        )
    return path


def _resolve_latex_asset(pdf_or_png_path: str | Path) -> Path:
    path = Path(pdf_or_png_path).resolve()
    if path.is_dir():
        for name in ("figure.pdf", "figure.png"):
            cand = path / name
            if cand.is_file():
                return cand
        raise FileNotFoundError(f"No figure.pdf or figure.png found in directory: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Figure asset not found: {path}")
    if path.suffix.lower() not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise ValueError(
            f"LaTeX \\includegraphics requires .pdf, .png, or .jpg/.jpeg (got {path.suffix!r})."
        )
    return path


def _grayscale_preview_check(page_pngs: list[str], out_dir: Path) -> dict[str, Any]:
    """Generate luminance grayscale preview PNGs and inspect non-white ink contrast."""
    gray_paths: list[str] = []
    page_metrics: list[dict[str, Any]] = []
    all_distinct = True

    for png in page_pngs:
        src = Path(png)
        if not src.is_file():
            continue
        dst = out_dir / (src.stem + "_grayscale.png")
        with Image.open(src) as im:
            gray = im.convert("L")
            gray.save(dst, format="PNG", compress_level=1)
            arr = np.asarray(gray, dtype=np.uint8)
        ink = arr[arr < 245]
        ink_fraction = float(ink.size) / float(arr.size) if arr.size else 0.0
        if ink.size >= 16:
            p10, p50, p90 = [float(v) for v in np.percentile(ink, [10, 50, 90])]
            dynamic_range = float(p90 - p10)
            dark_ink_present = p10 < 160.0
        else:
            p10 = p50 = p90 = 255.0
            dynamic_range = 0.0
            dark_ink_present = False
        if not dark_ink_present:
            all_distinct = False
        gray_paths.append(str(dst.resolve()))
        page_metrics.append({
            "source_png": str(src),
            "grayscale_png": str(dst.resolve()),
            "ink_fraction": round(ink_fraction, 4),
            "ink_p10": round(p10, 1),
            "ink_p50": round(p50, 1),
            "ink_p90": round(p90, 1),
            "ink_dynamic_range": round(dynamic_range, 1),
            "legible_dark_ink": dark_ink_present,
        })

    return {
        "grayscale_pngs": gray_paths,
        "all_pages_have_legible_dark_ink": all_distinct and bool(page_metrics),
        "pages": page_metrics,
    }


def _evaluate_rasterization(effective_ppi: list[float], vector_count: int) -> dict[str, Any]:
    word_96 = [p for p in effective_ppi if 90.0 <= p <= 102.0]
    word_200 = [p for p in effective_ppi if 188.0 <= p <= 212.0]
    below_300 = [p for p in effective_ppi if p < 299.5]
    return {
        "has_raster_images": len(effective_ppi) > 0,
        "min_effective_ppi": round(min(effective_ppi), 2) if effective_ppi else None,
        "effective_ppi": [round(float(p), 2) for p in effective_ppi],
        "vector_count": int(vector_count),
        "pure_vector_delivery": len(effective_ppi) == 0 and vector_count > 0,
        "word_96ppi_svg_rasterized": len(word_96) > 0,
        "word_200ppi_png_downsampled": len(word_200) > 0,
        "below_300ppi_count": len(below_300),
    }


def _compute_figure_body_balance(layout_audit: dict[str, Any]) -> dict[str, Any]:
    pages = layout_audit.get("pages", [])
    total_text = int(layout_audit.get("total_text_chars", 0))
    figure_pages = [
        p["page"]
        for p in pages
        if (p.get("figure_count", 0) > 0 or p.get("drawing_count", 0) >= 10)
    ]
    fills = [float(p.get("fill_ratio", 0.0)) for p in pages]
    return {
        "page_count": len(pages),
        "figure_pages": figure_pages,
        "total_body_text_chars": total_text,
        "has_surrounding_body_text": total_text >= 40,
        "page_fill_ratios": [round(f, 3) for f in fills],
        "balanced_page_fill": bool(fills) and all(0.15 <= f <= 0.96 for f in fills),
    }


def _escape_latex(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(ch, ch) for ch in text)


def verify_figure_in_word(
    image_path: str | Path,
    *,
    out_dir: str | Path,
    width_mm: float = 146.5,
    caption: str = "",
    surrounding_text: str = "",
    docx_template: str | Path | None = None,
    render_dpi: int = 150,
) -> dict[str, Any]:
    """Insert a figure into a real copy-only Word manuscript, export PDF via COM, and audit pages.

    Never mutates ``image_path`` or ``docx_template``. If Microsoft Word COM is
    unavailable on the host, explicitly returns ``status="unverified"`` and
    ``capability_missing="microsoft_word_com"`` (never fakes a pass).
    """
    asset = _resolve_word_asset(image_path)
    w_mm = float(width_mm)
    if not (w_mm == w_mm) or w_mm <= 0 or w_mm > 1000:
        raise ValueError("width_mm must be finite and positive.")

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    health = word_com_health()
    if not health.get("available"):
        return {
            "status": "unverified",
            "verification_status": "unverified",
            "engine": "microsoft_word_com",
            "capability_missing": "microsoft_word_com",
            "error": health.get("error", "Microsoft Word COM unavailable"),
            "passed": False,
            "docx_path": None,
            "pdf_path": None,
            "page_pngs": [],
            "grayscale_pngs": [],
            "effective_ppi": [],
            "vector_count": 0,
            "layout_audit": None,
        }

    from docx import Document

    is_zh = _has_cjk(caption, surrounding_text)
    cap_text = caption.strip() or (
        "实验结果对比与不确定度分析（全幅版心 146.5 mm 放置验证）"
        if is_zh
        else "Experimental comparison with uncertainty intervals (print-width placement verification)."
    )
    if surrounding_text.strip():
        before_text = surrounding_text.strip()
        after_text = _DEFAULT_ZH_AFTER if is_zh else _DEFAULT_EN_AFTER
    else:
        before_text = _DEFAULT_ZH_BEFORE if is_zh else _DEFAULT_EN_BEFORE
        after_text = _DEFAULT_ZH_AFTER if is_zh else _DEFAULT_EN_AFTER

    docx_path = out / "word.docx"
    pdf_path = out / "word.pdf"
    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    if docx_template is not None:
        copy_docx_safely(docx_template, docx_path, overwrite=True)
        doc = Document(docx_path)
    else:
        doc = Document()
        section = doc.sections[0]
        # Exact A4 210x297 mm with 31.75 mm left/right margins -> 146.5 mm text width
        configure_page_setup(
            section,
            paper="A4",
            margin_top_mm=25.4,
            margin_bottom_mm=25.4,
            margin_left_mm=31.75,
            margin_right_mm=31.75,
        )
        set_paragraph_style_format(
            doc.styles["Normal"],
            font_zh="宋体",
            font_en="Times New Roman",
            size_pt=10.5,
            line_spacing_multiple=1.25,
            space_before_pt=0,
            space_after_pt=6,
            first_line_indent_chars=2 if is_zh else 0,
        )
        if "Caption" in doc.styles:
            set_paragraph_style_format(
                doc.styles["Caption"],
                font_zh="宋体",
                font_en="Times New Roman",
                size_pt=9.0,
                line_spacing_multiple=1.15,
                space_before_pt=4,
                space_after_pt=8,
                first_line_indent_chars=0,
                alignment="center",
            )
        set_header_footer(section, header_text=None, footer_page_num=True, page_num_format="decimal")

    p_before = doc.add_paragraph()
    set_run_fonts(p_before.add_run(before_text), east_asia="宋体", ascii_font="Times New Roman")

    captured_warnings: list[str] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = insert_figure_docx(
            doc,
            asset,
            width_mm=float(width_mm),
            caption=cap_text,
            use_com_for_vector=True,
        )
        captured_warnings.extend(str(w.message) for w in caught)

    p_after = doc.add_paragraph()
    set_run_fonts(p_after.add_run(after_text), east_asia="宋体", ascii_font="Times New Roman")
    doc.save(docx_path)

    if pdf_path.exists():
        pdf_path.unlink()
    export_meta = export_pdf_native(docx_path, pdf_path, update_fields=True)

    # Render real full-page PNGs (word_page_001.png, ...) and run full PDF layout audit.
    rendered_pages = render_pdf_pages(pdf_path, pages_dir, dpi=render_dpi)
    layout_audit = audit_pdf_layout(pdf_path, render_dir=None, dpi=render_dpi)
    layout_audit["rendered_pages"] = rendered_pages
    embedded_report = verify_embedded_figures_in_pdf(pdf_path)

    page_pngs = [r["png_path"] for r in rendered_pages]
    gray_check = _grayscale_preview_check(page_pngs, pages_dir)

    effective_ppi = list(embedded_report.get("effective_ppi", []))
    vector_count = int(embedded_report.get("vector_count", 0))
    raster_check = _evaluate_rasterization(effective_ppi, vector_count)
    balance = _compute_figure_body_balance(layout_audit)

    fonts_summary = layout_audit.get("fonts_summary", {})
    summary = layout_audit.get("summary", {})
    font_check = {
        "total_fonts": int(fonts_summary.get("total", 0)),
        "embedded_fonts": int(fonts_summary.get("embedded", 0)),
        "unembedded_fonts": list(fonts_summary.get("not_embedded", [])),
        "type3_fonts": list(fonts_summary.get("type3", [])),
        "passed": not fonts_summary.get("not_embedded") and not fonts_summary.get("type3"),
    }
    glyph_check = {
        "replacement_glyph_pages": list(summary.get("replacement_glyph_pages", [])),
        "missing_glyph_pages": list(summary.get("missing_glyph_pages", [])),
        "passed": not summary.get("replacement_glyph_pages") and not summary.get("missing_glyph_pages"),
    }
    clipping_detected = bool(summary.get("clipped_pages"))
    figure_caption_split = bool(summary.get("figure_caption_split_pages"))

    passed = (
        bool(layout_audit.get("passed"))
        and font_check["passed"]
        and glyph_check["passed"]
        and not clipping_detected
        and not figure_caption_split
        and not raster_check.get("rasterized")
        and gray_check["all_pages_have_legible_dark_ink"]
    )

    return {
        "status": "verified" if passed else "failed",
        "verification_status": "manuscript_verified" if passed else "manuscript_failed",
        "engine": "microsoft_word_com",
        "word_version": health.get("version"),
        "asset_path": str(asset),
        "width_mm": float(width_mm),
        "docx_path": str(docx_path),
        "pdf_path": str(pdf_path),
        "page_count": int(layout_audit.get("page_count", 0)),
        "page_pngs": page_pngs,
        "grayscale_pngs": gray_check["grayscale_pngs"],
        "effective_ppi": effective_ppi,
        "vector_count": vector_count,
        "vector_only_pages": list(embedded_report.get("vector_only_pages", [])),
        "font_check": font_check,
        "glyph_check": glyph_check,
        "rasterization_check": raster_check,
        "clipping_detected": clipping_detected,
        "figure_caption_split": figure_caption_split,
        "figure_body_balance": balance,
        "grayscale_check": gray_check,
        "warnings": captured_warnings,
        "export_meta": {
            "page_count": export_meta.get("page_count"),
            "pdf_size_bytes": export_meta.get("pdf_size_bytes"),
            "elapsed_seconds": export_meta.get("elapsed_seconds"),
        },
        "layout_audit": layout_audit,
        "preflight": embedded_report,
        "passed": passed,
    }


def verify_figure_in_latex(
    pdf_or_png_path: str | Path,
    *,
    out_dir: str | Path,
    width_expr: str = r"\linewidth",
    textwidth_mm: float = 146.5,
    twocolumn: bool = False,
    caption: str = "",
    surrounding_text: str = "",
    engine: str = "xelatex",
    render_dpi: int = 150,
) -> dict[str, Any]:
    """Compile a minimal copy-only LaTeX manuscript embedding the figure and audit rendered pages.

    Always runs ``compile_latex(..., shell_escape=False)`` inside ``out_dir``.
    If TeX Live is unavailable, explicitly returns ``status="unverified"`` and
    ``capability_missing="tex_live"`` (never fakes a pass).
    """
    asset = _resolve_latex_asset(pdf_or_png_path)
    if float(textwidth_mm) <= 0 or float(textwidth_mm) > 205.0:
        raise ValueError("textwidth_mm must be in (0, 205] mm for A4 geometry.")

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    tool = resolve_tex_tool(engine)
    if tool is None:
        return {
            "status": "unverified",
            "verification_status": "unverified",
            "engine": engine,
            "capability_missing": "tex_live",
            "error": f"TeX Live engine unavailable: {engine}",
            "passed": False,
            "tex_path": None,
            "pdf_path": None,
            "page_pngs": [],
            "grayscale_pngs": [],
            "effective_ppi": [],
            "vector_count": 0,
            "layout_audit": None,
        }

    is_zh = _has_cjk(caption, surrounding_text)
    use_ctex = is_zh and engine in ("xelatex", "lualatex")

    cap_text = caption.strip() or (
        "实验结果对比与不确定度分析（LaTeX 版心放置验证）"
        if use_ctex
        else "Experimental comparison with uncertainty intervals (LaTeX placement verification)."
    )
    if surrounding_text.strip():
        before_text = surrounding_text.strip()
        after_text = _DEFAULT_ZH_AFTER if use_ctex else _DEFAULT_EN_AFTER
    else:
        before_text = _DEFAULT_ZH_BEFORE if use_ctex else _DEFAULT_EN_BEFORE
        after_text = _DEFAULT_ZH_AFTER if use_ctex else _DEFAULT_EN_AFTER

    # Copy asset into out_dir with a clean ASCII filename to avoid TeX path/space hazards.
    local_asset = out / ("fig_asset" + asset.suffix.lower())
    if asset.resolve() != local_asset.resolve():
        shutil.copy2(asset, local_asset)

    class_opts = ["a4paper", "10pt"]
    if twocolumn:
        class_opts.append("twocolumn")
    doc_class = "ctexart" if use_ctex else "article"

    cap_clean = re.sub(r"^(?:Figure|Fig\.?|图)\s*\d+\s*[:：.\-]?\s*", "", cap_text, flags=re.IGNORECASE)
    tex_source = "\n".join([
        f"\\documentclass[{','.join(class_opts)}]{{{doc_class}}}",
        f"\\usepackage[a4paper,textwidth={float(textwidth_mm):.2f}mm,top=25.4mm,bottom=25.4mm]{{geometry}}",
        r"\usepackage{graphicx}",
        r"\usepackage{caption}",
        r"\begin{document}",
        "",
        _escape_latex(before_text),
        "",
        r"\begin{figure}[htbp]",
        r"  \centering",
        f"  \\includegraphics[width={width_expr}]{{{local_asset.name}}}",
        f"  \\caption{{{_escape_latex(cap_clean)}}}",
        r"  \label{fig:placement_verify}",
        r"\end{figure}",
        "",
        _escape_latex(after_text),
        "",
        r"\end{document}",
        "",
    ])

    tex_path = out / "latex.tex"
    tex_path.write_text(tex_source, encoding="utf-8", newline="\n")

    compile_result = compile_latex(
        tex_path,
        engine=engine,
        out_dir=out,
        bibliography="none",
        runs=2,
        use_latexmk=False,
        shell_escape=False,
        timeout_s=180,
        clean_aux=False,
    )

    pdf_path = Path(compile_result["pdf_path"])
    if not pdf_path.is_file() or compile_result.get("errors"):
        return {
            "status": "compile_failed",
            "verification_status": "compile_failed",
            "engine": engine,
            "tex_path": str(tex_path),
            "pdf_path": str(pdf_path) if pdf_path.is_file() else None,
            "page_pngs": [],
            "grayscale_pngs": [],
            "effective_ppi": [],
            "vector_count": 0,
            "compile_result": compile_result,
            "layout_audit": None,
            "passed": False,
        }

    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    rendered_pages = render_pdf_pages(pdf_path, pages_dir, dpi=render_dpi)
    layout_audit = audit_pdf_layout(pdf_path, render_dir=None, dpi=render_dpi)
    layout_audit["rendered_pages"] = rendered_pages
    embedded_report = verify_embedded_figures_in_pdf(pdf_path)

    page_pngs = [r["png_path"] for r in rendered_pages]
    gray_check = _grayscale_preview_check(page_pngs, pages_dir)

    effective_ppi = list(embedded_report.get("effective_ppi", []))
    vector_count = int(embedded_report.get("vector_count", 0))
    raster_check = _evaluate_rasterization(effective_ppi, vector_count)
    balance = _compute_figure_body_balance(layout_audit)

    fonts_summary = layout_audit.get("fonts_summary", {})
    summary = layout_audit.get("summary", {})
    font_check = {
        "total_fonts": int(fonts_summary.get("total", 0)),
        "embedded_fonts": int(fonts_summary.get("embedded", 0)),
        "unembedded_fonts": list(fonts_summary.get("not_embedded", [])),
        "type3_fonts": list(fonts_summary.get("type3", [])),
        "passed": not fonts_summary.get("not_embedded") and not fonts_summary.get("type3"),
    }
    glyph_check = {
        "replacement_glyph_pages": list(summary.get("replacement_glyph_pages", [])),
        "missing_glyph_pages": list(summary.get("missing_glyph_pages", [])),
        "passed": not summary.get("replacement_glyph_pages") and not summary.get("missing_glyph_pages"),
    }
    clipping_detected = bool(summary.get("clipped_pages"))
    figure_caption_split = bool(summary.get("figure_caption_split_pages"))

    passed = (
        bool(compile_result.get("passed"))
        and bool(layout_audit.get("passed"))
        and font_check["passed"]
        and glyph_check["passed"]
        and not clipping_detected
        and not figure_caption_split
        and not raster_check.get("rasterized")
        and gray_check["all_pages_have_legible_dark_ink"]
    )

    return {
        "status": "verified" if passed else "failed",
        "verification_status": "manuscript_verified" if passed else "manuscript_failed",
        "engine": engine,
        "asset_path": str(asset),
        "width_expr": width_expr,
        "textwidth_mm": float(textwidth_mm),
        "twocolumn": bool(twocolumn),
        "tex_path": str(tex_path),
        "pdf_path": str(pdf_path),
        "page_count": int(layout_audit.get("page_count", 0)),
        "page_pngs": page_pngs,
        "grayscale_pngs": gray_check["grayscale_pngs"],
        "effective_ppi": effective_ppi,
        "vector_count": vector_count,
        "vector_only_pages": list(embedded_report.get("vector_only_pages", [])),
        "font_check": font_check,
        "glyph_check": glyph_check,
        "rasterization_check": raster_check,
        "clipping_detected": clipping_detected,
        "figure_caption_split": figure_caption_split,
        "figure_body_balance": balance,
        "grayscale_check": gray_check,
        "compile_result": compile_result,
        "layout_audit": layout_audit,
        "preflight": embedded_report,
        "passed": passed,
    }
