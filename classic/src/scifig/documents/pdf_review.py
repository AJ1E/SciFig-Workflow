"""Page-by-page PDF renderer and programmatic layout auditor (SciFig v3.1).

This module powers the PDF layout review stage of the SciFig document engine.
It renders every page of a scholarly PDF to PNG (for subsequent multimodal
visual inspection) and performs deterministic, page-by-page layout and print
quality checks across the whole document:

- Blank / near-blank page detection (0 text + 0 images + 0 drawings, or
  near-empty pages whose vertical fill is anomalous).
- Margin overflow / content clipping detection (content outside page bounds or
  intruding into an edge safety zone, plus optional expected-margin checks
  with configurable tolerance).
- Page number extraction and continuity checks (footer/header Arabic numbers,
  ``第 N 页 / 共 M 页`` / ``Page N of M`` patterns, Roman front-matter numerals
  such as ``I, II, III``, gaps, duplicates, out-of-sequence and stated-total
  mismatches).
- Orphan heading detection (heading-like bold/large line in the bottom 12% of
  a page with no following body text on the same page).
- Widow / orphan single-line checks (isolated last line of a paragraph at the
  top of a page; paragraph-opening line left alone at the bottom of a page).
- Figure-caption split detection (figure image at the bottom of page *p* with
  its ``图 X`` / ``Fig. X`` caption at the top of page *p+1*, or vice versa).
- Text overlap / collision detection (pairwise text-span bbox intersections
  with sub/superscript, math-font and full-width punctuation safeguards).
- Image resolution and vectorisation audit, integrating
  :func:`scifig.preflight.pdf_preflight.preflight_pdf`: true effective PPI of
  every embedded raster image, aspect-ratio distortion
  ``abs(ppi_x - ppi_y) / max(ppi_x, ppi_y) > 0.08`` (stretched images),
  lossy JPEG detection and vector drawing count per page.
- Font embedding, substitution, Type 3 and CJK missing-glyph checks
  (``U+FFFD`` replacement characters, glyph id 0 / ``.notdef`` tofu glyphs,
  tofu box runs, unembedded/Type 3 fonts and missing ToUnicode maps).
- Searchability check (confirms the PDF carries a real extractable text
  layer rather than being a rasterised scan).
- Abnormal whitespace / excessive vertical gap and excessive trailing
  whitespace detection.

Rule IDs and severity policy
----------------------------
``ERROR``   Content is unreadable, corrupt, or guaranteed to fail print/
            submission requirements (blank page, clipped content, overlapping
            text, low effective PPI, Type 3/unembedded fonts, replacement or
            missing glyphs, non-searchable document).
``WARNING`` Layout or typographic defects that should be fixed before
            delivery (margin overflow, page-number gaps/duplicates/missing,
            orphan heading, widow/orphan line, figure-caption split, excessive
            vertical gap, stretched image, below-line-art PPI, lossy JPEG).
``REVIEW``  Items requiring human/multimodal confirmation (near-blank page,
            rasterised figure candidate, font lacking ToUnicode, sparse text
            layer on an individual page, CJK font substitution suspicion,
            excessive trailing whitespace, unnumbered front matter).

Public API
----------
- :func:`render_pdf_pages` -- render all (or selected 1-indexed) pages to PNG
  via PyMuPDF, falling back to Poppler ``pdftoppm`` if needed.
- :func:`audit_pdf_layout` -- comprehensive programmatic layout audit that
  returns structured per-page summaries, overall ``passed`` flag, severity
  counts, structured findings (``rule_id``, ``severity``, ``page``,
  ``message``, ``evidence``, ``suggested_fix``), integrated preflight image/
  font metrics and rendered PNG paths for visual inspection.
"""

from __future__ import annotations

import re
import statistics
import struct
import subprocess
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

try:  # pragma: no cover - import style depends on how the module is loaded
    from ..preflight.pdf_preflight import find_poppler_tool, preflight_pdf
except ImportError:  # pragma: no cover
    from scifig.preflight.pdf_preflight import find_poppler_tool, preflight_pdf

__all__ = ["render_pdf_pages", "audit_pdf_layout"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")
_SEVERITY_RANK = {"ERROR": 0, "WARNING": 1, "REVIEW": 2}

PT_PER_MM = 72.0 / 25.4
MM_PER_PT = 25.4 / 72.0

# Ratio thresholds used by the layout heuristics (documented for auditability)
ASPECT_DISTORTION_THRESHOLD = 0.08  # abs(ppi_x - ppi_y) / max(ppi_x, ppi_y)
EDGE_SAFETY_MM = 5.0
DEFAULT_MARGIN_TOLERANCE_MM = 2.0
CLIP_TOLERANCE_PT = 1.0
MIN_FIGURE_W_MM = 35.0
MIN_FIGURE_H_MM = 25.0
BOTTOM_ZONE_FRACTION = 0.12  # bottom 12% -> orphan heading zone
TOP_ZONE_FRACTION = 0.14  # header zone
FOOTER_ZONE_FRACTION = 0.86  # footer zone starts here

# ---------------------------------------------------------------------------
# Rule catalogue & suggested fixes
# ---------------------------------------------------------------------------

_DEFAULT_FIXES: dict[str, str] = {
    "pdf.not_found": "Verify the PDF path exists and retry the audit.",
    "pdf.empty": "Regenerate the PDF; the file is 0 bytes.",
    "pdf.open_failed": "Re-export the PDF with a compliant writer (Word 2024 / TeX Live / Typst).",
    "pdf.no_pages": "Regenerate the PDF; it contains no pages.",
    "pdf.page_size_inconsistent": "Apply one uniform page size (e.g. A4 210x297 mm) to all sections and re-export.",
    "pdf.blank_page": "Remove the unintended blank page or add its missing content, then re-export.",
    "pdf.near_blank_page": "Fill the near-empty page or delete it; check for stray page breaks or missing sections.",
    "pdf.content_clipped": "Move/resize the offending text, image or table inside the page area; check negative indents, oversized floats and table widths.",
    "pdf.margin_overflow": "Increase the offending element's distance from the page edge to at least the required binding/print safety margin.",
    "pdf.margin_violation": "Adjust section margins or element indentation so all body content stays inside the expected margin box (headers/footers excepted).",
    "pdf.page_numbers_missing": "Add printed page numbers in the header or footer (Arabic body numbers, Roman front matter).",
    "pdf.page_number_missing": "Restore the missing page number on this page (check section breaks and 'different first page' header/footer settings).",
    "pdf.page_number_duplicate": "Fix the duplicated page number (check restarted numbering or manually typed footer text).",
    "pdf.page_number_sequence_gap": "Repair the page-number sequence; check for deleted pages, hidden sections or restarted numbering.",
    "pdf.page_number_out_of_sequence": "Repair the page-number sequence so numbering increases monotonically within each numbering style.",
    "pdf.page_number_total_mismatch": "Update the stated total page count ('共 M 页' / 'Page X of M') to match the actual PDF page count.",
    "pdf.page_number_mismatch": "Make the printed page label match the physical page index or move the Roman front matter before Arabic page 1.",
    "pdf.front_page_unnumbered": "Add Roman numerals to front-matter pages (cover page may remain unnumbered).",
    "pdf.page_number_style_switch": "Verify appended Roman/Roman-style pagination belongs in this position.",
    "pdf.orphan_heading": "Insert a page break before the heading or keep it with the following paragraph (keep-with-next / widow control).",
    "pdf.widow_line_top": "Enable widow/orphan control or adjust text/figures so the paragraph's final line is not isolated at the top of the page.",
    "pdf.orphan_line_bottom": "Enable widow/orphan control or adjust spacing/figures so the paragraph's first line is not stranded at the bottom of the page.",
    "pdf.figure_caption_split": "Keep the figure and its caption together (set 'keep with next' on the figure paragraph or move the figure), so the caption is on the same page as the figure.",
    "pdf.figure_caption_missing": "Add a numbered caption (图 X / Fig. X) directly below or above the figure on the same page.",
    "pdf.text_overlap": "Remove overlapping text boxes/runs or fix line spacing/indentation so spans do not collide.",
    "pdf.excessive_vertical_gap": "Remove stray empty paragraphs/page breaks or tighten spacing to eliminate the abnormal vertical gap.",
    "pdf.excessive_whitespace": "Rebalance figures/text or remove unintended page breaks that leave most of the page empty.",
    "pdf.font_replacement_glyph": "Fix the broken font encoding and embed a complete CJK/Latin font; re-export the PDF.",
    "pdf.font_missing_glyph": "Switch to a font with full glyph coverage for these characters (e.g. SimSun/SimHei/Noto CJK) and re-export with embedded fonts.",
    "pdf.font_type3": "Replace Type 3 bitmap fonts with properly embedded TrueType/OpenType fonts and re-export.",
    "pdf.font_unembedded": "Embed all fonts when exporting the PDF (Word: 'Embed fonts in the file'; LaTeX: keep pdfTeX/XeLaTeX embedding enabled).",
    "pdf.font_missing_tounicode": "Ensure fonts include ToUnicode CMaps so text stays searchable and copyable.",
    "pdf.cjk_font_substitution": "Verify the CJK font is installed and embedded (SimSun/SimHei/Noto CJK); silent fallback fonts often corrupt layout and glyphs.",
    "pdf.not_searchable": "Export a text-based PDF with embedded fonts instead of rasterising/scanned images; verify the text layer is selectable.",
    "pdf.page_not_searchable": "Verify whether this page should carry a real text layer instead of a raster image.",
    "pdf.low_effective_ppi": "Re-export figures at >=300 ppi (photo) / >=600 ppi (line-art) at final display size, or deliver as vector PDF/SVG; Word 2024 silently downsamples 600 DPI PNG to ~200 ppi, so use opaque outlined SVG/EMF or Typst/LaTeX for vector delivery.",
    "pdf.below_lineart_ppi": "Raise line-art/chart raster resolution to >=600 ppi at final display size or export as vector.",
    "pdf.image_stretched": "Restore the image's original aspect ratio (lock aspect ratio / re-embed without stretching).",
    "pdf.lossy_jpeg_image": "Replace lossy JPEG artwork with lossless PNG/Flate or vector PDF/SVG.",
    "pdf.rasterized_page": "Re-export the figure as vector graphics (PDF/SVG) rather than a single raster image.",
    "pdf.rasterized_figure_candidate": "Verify whether the figure on this page should be a vector plot (PDF/SVG) rather than a raster image.",
    "pdf.render_failed": "Check PyMuPDF/Poppler installation and re-run rendering; verify the output directory is writable.",
    "pdf.width_mismatch": "Set the page size to the required physical width and re-export.",
    "pdf.preflight_failed": "Re-run scifig preflight on the PDF; check PyMuPDF/Poppler installation.",
}


def _finding(
    rule_id: str,
    severity: str,
    page: Optional[int],
    message: str,
    evidence: Optional[dict[str, Any]] = None,
    suggested_fix: Optional[str] = None,
) -> dict[str, Any]:
    sev = str(severity).upper()
    if sev not in SEVERITIES:
        raise ValueError(f"Invalid severity {severity!r}")
    return {
        "rule_id": rule_id,
        "severity": sev,
        "page": page,
        "message": message,
        "evidence": evidence or {},
        "suggested_fix": suggested_fix or _DEFAULT_FIXES.get(rule_id, "Inspect the page and re-export with corrected layout/typesetting."),
    }


def _add(
    findings: list[dict[str, Any]],
    rule_id: str,
    severity: str,
    page: Optional[int],
    message: str,
    evidence: Optional[dict[str, Any]] = None,
    suggested_fix: Optional[str] = None,
) -> None:
    findings.append(_finding(rule_id, severity, page, message, evidence, suggested_fix))


def _import_pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore
        return fitz


def _bbox_mm(bbox: Sequence[float]) -> list[float]:
    return [round(float(v) * MM_PER_PT, 1) for v in bbox]


def _bbox_pt(bbox: Sequence[float]) -> list[float]:
    return [round(float(v), 1) for v in bbox]


def _union_bbox(boxes: Sequence[Sequence[float]]) -> Optional[tuple[float, float, float, float]]:
    xs: list[float] = []
    ys: list[float] = []
    for b in boxes:
        if b is None or len(b) < 4:
            continue
        x0, y0, x1, y1 = (float(v) for v in b[:4])
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        if x1 - x0 <= 0 and y1 - y0 <= 0:
            continue
        xs.extend((x0, x1))
        ys.extend((y0, y1))
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def _png_size(path: Path) -> tuple[int, int]:
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {path}")
    width, height = struct.unpack(">II", head[16:24])
    return int(width), int(height)


# ---------------------------------------------------------------------------
# Public: page rendering
# ---------------------------------------------------------------------------


def render_pdf_pages(
    pdf_path: str | Path,
    out_dir: str | Path,
    dpi: int = 150,
    pages: Optional[Sequence[int]] = None,
) -> list[dict[str, Any]]:
    """Render every page (or selected 1-indexed ``pages``) of a PDF to PNG.

    Parameters
    ----------
    pdf_path:
        Path to the source PDF.
    out_dir:
        Directory for the generated PNG files (created if absent). Files are
        named ``<pdf_stem>_page_<NNN>.png``.
    dpi:
        Rasterisation resolution in dots per inch (default 150).
    pages:
        Optional 1-indexed page numbers to render. ``None`` renders all pages.

    Returns
    -------
    list[dict]
        One record per rendered page with keys ``page`` (1-indexed),
        ``png_path`` (absolute path), ``width_mm``, ``height_mm``,
        ``pixel_width``, ``pixel_height``, ``dpi`` and ``method``
        (``"pymupdf"`` or ``"pdftoppm"`` fallback).
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")
    try:
        dpi_val = float(dpi)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid dpi: {dpi!r}") from exc
    if dpi_val <= 0:
        raise ValueError(f"dpi must be positive, got {dpi!r}")
    dpi_int = int(round(dpi_val))

    pymupdf = _import_pymupdf()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(str(path))
    try:
        page_count = int(doc.page_count)
        if page_count < 1:
            return []
        if pages is None:
            targets = list(range(1, page_count + 1))
        else:
            targets = []
            for raw in pages:
                pno = int(raw)
                if pno < 1 or pno > page_count:
                    raise ValueError(f"Page {pno} out of range 1..{page_count}")
                if pno not in targets:
                    targets.append(pno)
            targets.sort()

        safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", path.stem).strip("._") or "document"
        results: list[dict[str, Any]] = []

        for pno in targets:
            page = doc[pno - 1]
            rect = page.rect
            width_mm = round(float(rect.width) * MM_PER_PT, 2)
            height_mm = round(float(rect.height) * MM_PER_PT, 2)
            png_path = (out / f"{safe_stem}_page_{pno:03d}.png").resolve()
            px_w = px_h = None
            method = "pymupdf"
            render_error: Optional[str] = None

            try:
                pix = page.get_pixmap(dpi=dpi_int, alpha=False)
                pix.save(str(png_path))
                px_w, px_h = int(pix.width), int(pix.height)
            except Exception as exc:  # pragma: no cover - fallback path
                render_error = f"{type(exc).__name__}: {exc}"
                try:
                    if png_path.exists():
                        png_path.unlink()
                except OSError:
                    pass

            if px_w is None:  # pragma: no cover - Poppler fallback
                exe = find_poppler_tool("pdftoppm")
                if not exe:
                    raise RuntimeError(
                        f"PyMuPDF failed to render page {pno} ({render_error}) and pdftoppm is not available"
                    )
                prefix = out / f"{safe_stem}_page_{pno:03d}_poppler"
                for stale in out.glob(prefix.name + "*.png"):
                    try:
                        stale.unlink()
                    except OSError:
                        pass
                proc = subprocess.run(
                    [
                        exe,
                        "-png",
                        "-r",
                        str(dpi_int),
                        "-f",
                        str(pno),
                        "-l",
                        str(pno),
                        "-singlefile",
                        str(path),
                        str(prefix),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                produced: Optional[Path] = None
                exact = prefix.with_suffix(".png")
                if exact.is_file():
                    produced = exact
                else:
                    candidates = sorted(out.glob(prefix.name + "*.png"))
                    if len(candidates) == 1:
                        produced = candidates[0]
                if proc.returncode != 0 or produced is None or not produced.is_file():
                    stderr = (proc.stderr or "").strip()[:300]
                    raise RuntimeError(
                        f"pdftoppm fallback failed for page {pno} (rc={proc.returncode}, PyMuPDF error: {render_error}): {stderr}"
                    )
                if produced != png_path:
                    try:
                        if png_path.exists():
                            png_path.unlink()
                        produced.replace(png_path)
                    except OSError:
                        png_path = produced.resolve()
                px_w, px_h = _png_size(png_path)
                method = "pdftoppm"

            results.append(
                {
                    "page": pno,
                    "png_path": str(png_path),
                    "width_mm": width_mm,
                    "height_mm": height_mm,
                    "pixel_width": int(px_w),
                    "pixel_height": int(px_h),
                    "dpi": dpi_int,
                    "method": method,
                }
            )
        return results
    finally:
        try:
            doc.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Low-level page extraction
# ---------------------------------------------------------------------------

_BOLD_FONT_RE = re.compile(r"(bold|black|heavy|semibold|demibold|simhei|heiti|hei\b)", re.IGNORECASE)
_MATH_FONT_RE = re.compile(r"(math|symbol|stix|mt\s*extra|cambria|asana|latinmodern)", re.IGNORECASE)
_MONO_FONT_RE = re.compile(r"(consolas|courier|menlo|monaco|mono\b)", re.IGNORECASE)
_CJK_FONT_RE = re.compile(
    r"(simsun|simhei|fangsong|kaiti|songti|stsong|stkaiti|stheiti|nsimsun|microsoft yahei|yahei|dengxian|"
    r"noto.*(?:cjk|sc|tc|jp|kr)|source\s*han|sourcehan|pingfang|hiragino|wenquanyi|lxgw|"
    r"mingliu|pmingliu|ms\s*mincho|ms\s*gothic|yu\s*gothic|meiryo|malgun|arial\s*unicode|"
    r"simsun-ext|simsun-extb|song\b|hei\b|fang\b)",
    re.IGNORECASE,
)
_CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_DOT_LEADER_RE = re.compile(r"\.{4,}\s*\d*\s*$|[.·]{5,}|…{2,}\s*\d*\s*$")
_TOFU_BOX_RUN_RE = re.compile(r"[\u25a1\u25a2\u25af\u25a0]{2,}")

_FULLWIDTH_PUNCT = set("，。、；：？！（）【】〔〕《》〈〉“”‘’「」『』—…·～")
_COMBINING_IGNORE = set("‾¯_^~`´¨ˆ˜˙°'\"\u2001\u2002\u2003\u2009\u200b\ufe0f")


def _is_ignorable_span_text(text: str) -> bool:
    s = text.strip()
    if not s:
        return True
    return all((unicodedata.category(ch) in ("Mn", "Me", "Cf") or ch in _COMBINING_IGNORE) for ch in s)


def _extract_page_lines(page: Any, pno: int) -> list[dict[str, Any]]:
    """Extract visual text lines (spans grouped by baseline) for one page."""
    data = page.get_text("dict") or {}
    spans: list[dict[str, Any]] = []
    for block in data.get("blocks", []) or []:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []) or []:
            for sp in line.get("spans", []) or []:
                txt = sp.get("text") or ""
                if not txt or not txt.strip():
                    continue
                bbox = sp.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                x0, y0, x1, y1 = (float(v) for v in bbox[:4])
                if x1 < x0:
                    x0, x1 = x1, x0
                if y1 < y0:
                    y0, y1 = y1, y0
                spans.append(
                    {
                        "text": txt,
                        "x0": x0,
                        "y0": y0,
                        "x1": x1,
                        "y1": y1,
                        "size": round(float(sp.get("size") or 0.0), 2),
                        "font": str(sp.get("font") or ""),
                        "flags": int(sp.get("flags") or 0),
                    }
                )

    spans.sort(key=lambda s: ((s["y0"] + s["y1"]) / 2.0, s["x0"]))
    groups: list[dict[str, Any]] = []
    for s in spans:
        yc = (s["y0"] + s["y1"]) / 2.0
        target = None
        for g in groups:
            if abs(g["yc"] - yc) <= 3.0:
                target = g
                break
        if target is None:
            target = {"yc": yc, "spans": []}
            groups.append(target)
        target["spans"].append(s)

    lines: list[dict[str, Any]] = []
    for g in groups:
        sps = sorted(g["spans"], key=lambda s: s["x0"])
        text = "".join(s["text"] for s in sps).strip()
        if not text:
            continue
        x0 = min(s["x0"] for s in sps)
        y0 = min(s["y0"] for s in sps)
        x1 = max(s["x1"] for s in sps)
        y1 = max(s["y1"] for s in sps)
        dominant = max(sps, key=lambda s: len(s["text"].strip()))
        size = max(s["size"] for s in sps)
        is_bold = any(
            ((s["flags"] & 16) != 0) or bool(_BOLD_FONT_RE.search(s["font"]))
            for s in sps
            if s["text"].strip()
        )
        lines.append(
            {
                "text": text,
                "spans": sps,
                "bbox": (x0, y0, x1, y1),
                "x0": x0,
                "y0": y0,
                "x1": x1,
                "y1": y1,
                "w": x1 - x0,
                "h": y1 - y0,
                "yc": (y0 + y1) / 2.0,
                "size": round(size, 2),
                "font": dominant["font"],
                "flags": dominant["flags"],
                "bold": bool(is_bold),
                "is_pagenum": False,
                "page": pno,
            }
        )
    lines.sort(key=lambda L: (L["y0"], L["x0"]))
    return lines


def _extract_page_images(page: Any) -> list[dict[str, Any]]:
    """Extract deduplicated placed raster images for one page."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    try:
        infos = page.get_image_info(xrefs=True) or []
    except Exception:
        infos = []
    for info in infos:
        bbox = info.get("bbox") or (0.0, 0.0, 0.0, 0.0)
        x0, y0, x1, y1 = (float(v) for v in bbox[:4])
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        if (x1 - x0) <= 0.1 or (y1 - y0) <= 0.1:
            continue
        xref = int(info.get("xref") or 0)
        key = (xref, round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2))
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "xref": xref,
                "bbox": (x0, y0, x1, y1),
                "width_px": int(info.get("width") or 0),
                "height_px": int(info.get("height") or 0),
            }
        )
    return out


def _extract_page_drawings(page: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        drawings = page.get_drawings() or []
    except Exception:
        drawings = []
    for rec in drawings:
        rect = rec.get("rect")
        if rect is None:
            continue
        x0, y0, x1, y1 = float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1)
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        fill = rec.get("fill")
        out.append(
            {
                "bbox": (x0, y0, x1, y1),
                "fill": tuple(float(c) for c in fill) if isinstance(fill, (tuple, list)) else None,
                "color": rec.get("color"),
                "width": rec.get("width"),
            }
        )
    return out


def _extract_glyph_issues(page: Any) -> dict[str, Any]:
    """Detect glyphs mapped to glyph id 0 (.notdef / tofu) via texttrace."""
    issues: dict[str, Any] = {"missing_glyph_count": 0, "missing_glyph_samples": []}
    try:
        trace = page.get_texttrace() or []
    except Exception:
        return issues
    seen: set[str] = set()
    for span in trace:
        for ch in span.get("chars", []) or []:
            if not ch or len(ch) < 2:
                continue
            uni, gid = ch[0], ch[1]
            if not isinstance(uni, int) or uni < 0 or uni > 0x10FFFF:
                continue
            c = chr(uni)
            if not c.strip() or c == "\ufffd":
                continue
            if int(gid or 0) == 0:
                issues["missing_glyph_count"] += 1
                if len(issues["missing_glyph_samples"]) < 8 and c not in seen:
                    seen.add(c)
                    issues["missing_glyph_samples"].append(c)
    return issues


# ---------------------------------------------------------------------------
# Table-region detection & page-number extraction
# ---------------------------------------------------------------------------


def _table_regions(drawings: Sequence[dict[str, Any]]) -> list[tuple[float, float, float, float]]:
    """Cluster drawing rects into table-like regions (>=4 rules, >=80x15 pt)."""
    if len(drawings) < 4:
        return []
    rects: list[tuple[float, float, float, float]] = []
    for d in drawings:
        x0, y0, x1, y1 = d["bbox"]
        if (x1 - x0) < 0.3 and (y1 - y0) < 0.3:
            continue
        rects.append((x0, y0, x1, y1))
    if len(rects) < 4:
        return []

    clusters: list[list[float]] = []  # [x0, y0, x1, y1, count]
    for r in sorted(rects, key=lambda b: (b[1], b[0])):
        merged = False
        for c in clusters:
            if r[0] <= c[2] + 30.0 and r[2] >= c[0] - 30.0 and r[1] <= c[3] + 28.0 and r[3] >= c[1] - 28.0:
                c[0] = min(c[0], r[0])
                c[1] = min(c[1], r[1])
                c[2] = max(c[2], r[2])
                c[3] = max(c[3], r[3])
                c[4] += 1
                merged = True
                break
        if not merged:
            clusters.append([r[0], r[1], r[2], r[3], 1])

    changed = True
    while changed:
        changed = False
        merged_clusters: list[list[float]] = []
        for c in clusters:
            for o in merged_clusters:
                if c[0] <= o[2] + 30.0 and c[2] >= o[0] - 30.0 and c[1] <= o[3] + 28.0 and c[3] >= o[1] - 28.0:
                    o[0] = min(o[0], c[0])
                    o[1] = min(o[1], c[1])
                    o[2] = max(o[2], c[2])
                    o[3] = max(o[3], c[3])
                    o[4] += c[4]
                    changed = True
                    break
            else:
                merged_clusters.append(c)
        clusters = merged_clusters

    regions: list[tuple[float, float, float, float]] = []
    for c in clusters:
        w = c[2] - c[0]
        h = c[3] - c[1]
        if c[4] >= 4 and w >= 80.0 and h >= 15.0:
            regions.append((c[0], c[1], c[2], c[3]))
    return regions


def _point_in_regions(line: dict[str, Any], regions: Sequence[Sequence[float]]) -> bool:
    if not regions:
        return False
    xc = (line["x0"] + line["x1"]) / 2.0
    yc = line["yc"]
    for x0, y0, x1, y1 in regions:
        if (x0 - 5.0) <= xc <= (x1 + 5.0) and (y0 - 2.0) <= yc <= (y1 + 2.0):
            return True
    return False


_PN_STRONG: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("zh_total", re.compile(r"^第\s*(\d{1,4})\s*页\s*[/／|｜]\s*共\s*(\d{1,4})\s*页$")),
    ("en_total", re.compile(r"^(?:page|p\.)\s*(\d{1,4})\s*(?:of|/)\s*(\d{1,4})$", re.IGNORECASE)),
    ("fraction", re.compile(r"^(\d{1,4})\s*[/／|｜]\s*(\d{1,4})$")),
    ("zh", re.compile(r"^第\s*(\d{1,4})\s*页$")),
    ("en", re.compile(r"^(?:page|p\.)\s*(\d{1,4})$", re.IGNORECASE)),
    ("dash", re.compile(r"^[-–—~]\s*(\d{1,4})\s*[-–—~]$")),
)
_PN_BARE_ARABIC = re.compile(r"^(\d{1,4})$")
_ROMAN_CANON = re.compile(r"^M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")


def _roman_to_int(text: str) -> Optional[int]:
    s = text.strip().upper()
    if not s or len(s) > 10 or not _ROMAN_CANON.match(s):
        return None
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    prev = 0
    for ch in reversed(s):
        v = values[ch]
        if v < prev:
            total -= v
        else:
            total += v
            prev = v
    return total if total > 0 else None


def _extract_page_number(
    lines: Sequence[dict[str, Any]],
    width_pt: float,
    height_pt: float,
    table_regions: Sequence[Sequence[float]],
) -> Optional[dict[str, Any]]:
    """Find a header/footer page number token on a page (if any)."""
    top_limit = height_pt * TOP_ZONE_FRACTION
    footer_limit = height_pt * FOOTER_ZONE_FRACTION
    zone_lines = [
        (idx, L)
        for idx, L in enumerate(lines)
        if L["text"].strip() and (L["y1"] <= top_limit or L["y0"] >= footer_limit)
    ]
    if not zone_lines:
        return None

    def _zone_of(L: dict[str, Any]) -> str:
        return "footer" if L["y0"] >= footer_limit else "header"

    def _make(entry: dict[str, Any], L: dict[str, Any], line_index: int, kind: str, value: int, total: Optional[int]) -> dict[str, Any]:
        return {
            "label": L["text"].strip(),
            "kind": kind,
            "value": int(value),
            "total": int(total) if total is not None else None,
            "zone": _zone_of(L),
            "bbox_pt": _bbox_pt(L["bbox"]),
            "line_index": line_index,
            "font_size_pt": round(float(L["size"]), 1),
            "entry": entry,
        }

    # Prefer footer over header, then strong page-number patterns
    ordered = sorted(zone_lines, key=lambda item: (0 if _zone_of(item[1]) == "footer" else 1, -item[1]["y0"]))
    for line_index, L in ordered:
        text = L["text"].strip()
        if len(text) > 40:
            continue
        if _point_in_regions(L, table_regions):
            continue
        for pat_name, rx in _PN_STRONG:
            m = rx.match(text)
            if not m:
                continue
            groups = m.groups()
            if pat_name in ("zh_total", "en_total", "fraction"):
                value = int(groups[0])
                total = int(groups[1])
            else:
                value = int(groups[0])
                total = None
            return _make(pat_name, L, line_index, "arabic", value, total)

    # Bare token (Arabic or Roman numerals) requires footer/header isolation
    for line_index, L in ordered:
        text = L["text"].strip()
        if len(text) > 12:
            continue
        if _point_in_regions(L, table_regions):
            continue
        kind: Optional[str] = None
        value: Optional[int] = None
        m = _PN_BARE_ARABIC.match(text)
        if m:
            kind = "arabic"
            value = int(m.group(1))
            pat_name = "bare_arabic"
        else:
            roman_val = _roman_to_int(text) if re.fullmatch(r"[IVXLCDMivxlcdm]{1,8}", text) else None
            if roman_val is not None:
                kind = "roman"
                value = roman_val
                pat_name = "roman"
        if kind is None or value is None:
            continue
        band_others = [
            M
            for _, M in zone_lines
            if M is not L and abs(M["yc"] - L["yc"]) <= 4.0
        ]
        isolated = len(band_others) == 0
        if not isolated:
            # tolerate a centered page number that sits beside non-overlapping footer text
            xc = (L["x0"] + L["x1"]) / 2.0
            centered = (width_pt * 0.30) <= xc <= (width_pt * 0.70)
            overlapping = any(
                min(L["x1"], M["x1"]) - max(L["x0"], M["x0"]) > 2.0 for M in band_others
            )
            if not (centered and not overlapping):
                continue
        return _make(pat_name, L, line_index, kind, value, None)
    return None


def _evaluate_page_numbers(pages: Sequence[dict[str, Any]], findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate extracted page numbers across the whole document."""
    total_pages = len(pages)
    entries = [p["page_number"] for p in pages]
    detected = [(i + 1, e) for i, e in enumerate(entries) if e]
    sequences: list[dict[str, Any]] = []
    gap_count = 0
    duplicate_count = 0
    oos_count = 0
    missing_count = 0
    total_mismatch_count = 0

    if not detected:
        if total_pages >= 2:
            _add(
                findings,
                "pdf.page_numbers_missing",
                "REVIEW",
                None,
                f"No header/footer page numbers detected across {total_pages} pages",
                {"page_count": total_pages},
            )
        return {
            "detected": False,
            "continuous": True,
            "gap_count": 0,
            "duplicate_count": 0,
            "out_of_sequence_count": 0,
            "missing_count": 0,
            "total_mismatch_count": 0,
            "first_numbered_page": None,
            "last_numbered_page": None,
            "sequences": [],
            "pages": [{"page": p["page"], "label": None, "kind": None, "value": None, "total": None, "zone": None} for p in pages],
        }

    prev: Optional[tuple[str, int, int, str]] = None  # kind, value, page, label
    for page_no in range(1, total_pages + 1):
        e = entries[page_no - 1]
        if not e:
            continue
        kind = e["kind"]
        val = int(e["value"])
        if prev is not None:
            p_kind, p_val, p_page, p_label = prev
            if kind == p_kind:
                if val == p_val:
                    duplicate_count += 1
                    _add(
                        findings,
                        "pdf.page_number_duplicate",
                        "WARNING",
                        page_no,
                        f"Page {page_no} repeats page number {e['label']!r} already used on page {p_page}",
                        {
                            "page": page_no,
                            "label": e["label"],
                            "previous_page": p_page,
                            "previous_label": p_label,
                        },
                    )
                elif val == p_val + 1:
                    pass
                elif val > p_val + 1:
                    gap_count += 1
                    missing_values = list(range(p_val + 1, val))
                    _add(
                        findings,
                        "pdf.page_number_sequence_gap",
                        "WARNING",
                        page_no,
                        f"Page {page_no} is labeled {e['label']!r} immediately after {p_label!r} (page {p_page}); missing page number(s): {missing_values}",
                        {
                            "page": page_no,
                            "label": e["label"],
                            "previous_page": p_page,
                            "previous_label": p_label,
                            "missing_values": missing_values,
                        },
                    )
                else:  # val < p_val
                    if kind == "arabic" and val == 1:
                        _add(
                            findings,
                            "pdf.page_number_out_of_sequence",
                            "REVIEW",
                            page_no,
                            f"Arabic pagination restarts at 1 on page {page_no} after {p_label!r} on page {p_page} (section restart)",
                            {
                                "page": page_no,
                                "label": e["label"],
                                "previous_page": p_page,
                                "previous_label": p_label,
                                "restart": True,
                            },
                        )
                    else:
                        oos_count += 1
                        _add(
                            findings,
                            "pdf.page_number_out_of_sequence",
                            "WARNING",
                            page_no,
                            f"Page {page_no} is labeled {e['label']!r} after {p_label!r} on page {p_page}; numbering goes backwards",
                            {
                                "page": page_no,
                                "label": e["label"],
                                "previous_page": p_page,
                                "previous_label": p_label,
                            },
                        )
            else:
                # style switch between Roman and Arabic
                if p_kind == "roman" and kind == "arabic":
                    if val != 1:
                        _add(
                            findings,
                            "pdf.page_number_out_of_sequence",
                            "REVIEW",
                            page_no,
                            f"Arabic pagination starts at {val} on page {page_no} after Roman numerals ending with {p_label!r}",
                            {
                                "page": page_no,
                                "label": e["label"],
                                "previous_page": p_page,
                                "previous_label": p_label,
                                "restart": True,
                            },
                        )
                elif p_kind == "arabic" and kind == "roman":
                    _add(
                        findings,
                        "pdf.page_number_style_switch",
                        "REVIEW",
                        page_no,
                        f"Page {page_no} switches from Arabic ({p_label!r}) to Roman numeral ({e['label']!r}); verify appended pagination",
                        {
                            "page": page_no,
                            "label": e["label"],
                            "previous_page": p_page,
                            "previous_label": p_label,
                        },
                    )
        prev = (kind, val, page_no, e["label"])

    first_detected_page = detected[0][0]
    last_detected_page = detected[-1][0]

    # Unnumbered pages before the first numbered page (cover page tolerated)
    unnumbered_front: list[int] = []
    for page_no in range(1, first_detected_page):
        p = pages[page_no - 1]
        if p["body_text_chars"] == 0 and p["image_count"] == 0 and p["drawing_count"] == 0:
            continue
        unnumbered_front.append(page_no)
    if len(unnumbered_front) > 1 or (len(unnumbered_front) == 1 and unnumbered_front[0] != 1):
        missing_count += len(unnumbered_front)
        _add(
            findings,
            "pdf.front_page_unnumbered",
            "REVIEW",
            None,
            f"{len(unnumbered_front)} front-matter page(s) before the first page number carry no printed page number: {unnumbered_front}",
            {"pages": unnumbered_front, "first_numbered_page": first_detected_page},
        )

    # Missing page numbers between/after numbered pages
    for page_no in range(first_detected_page, total_pages + 1):
        if entries[page_no - 1]:
            continue
        p = pages[page_no - 1]
        if p["body_text_chars"] == 0 and p["image_count"] == 0 and p["drawing_count"] == 0:
            continue
        missing_count += 1
        prev_num = next((d[1]["label"] for d in reversed(detected) if d[0] < page_no), None)
        next_num = next((d[1]["label"] for d in detected if d[0] > page_no), None)
        _add(
            findings,
            "pdf.page_number_missing",
            "WARNING",
            page_no,
            f"Page {page_no} has content but no detectable page number in its header/footer",
            {
                "page": page_no,
                "text_chars": p["text_chars"],
                "body_text_chars": p["body_text_chars"],
                "previous_numbered_label": prev_num,
                "next_numbered_label": next_num,
            },
        )

    # Stated totals & physical index checks
    total_entries = [(page_no, e) for page_no, e in detected if e.get("total") is not None]
    for page_no, e in total_entries:
        if int(e["total"]) != total_pages:
            total_mismatch_count += 1
            _add(
                findings,
                "pdf.page_number_total_mismatch",
                "WARNING",
                page_no,
                f"Page {page_no} states a total of {e['total']} pages, but the PDF contains {total_pages} pages",
                {
                    "page": page_no,
                    "label": e["label"],
                    "stated_total": e["total"],
                    "actual_pages": total_pages,
                },
            )
    starts_at_physical_one = bool(
        total_entries and total_entries[0][0] == 1 and int(total_entries[0][1]["value"]) == 1
    )
    if starts_at_physical_one:
        for page_no, e in detected:
            if e.get("total") is not None and e["kind"] == "arabic" and int(e["value"]) != page_no:
                _add(
                    findings,
                    "pdf.page_number_mismatch",
                    "WARNING",
                    page_no,
                    f"Page {page_no} is labeled {e['label']!r}, but its stated page index is {e['value']}",
                    {"page": page_no, "label": e["label"], "stated_index": e["value"], "physical_page": page_no},
                )

    # Build contiguous sequence summary
    for page_no, e in detected:
        val = int(e["value"])
        if sequences and sequences[-1]["_kind"] == e["kind"] and sequences[-1]["_next"] == val:
            seq = sequences[-1]
            seq["end_page"] = page_no
            seq["last_value"] = val
            seq["last_label"] = e["label"]
            seq["count"] += 1
            seq["_next"] = val + 1
        else:
            sequences.append(
                {
                    "_kind": e["kind"],
                    "_next": val + 1,
                    "kind": e["kind"],
                    "start_page": page_no,
                    "end_page": page_no,
                    "first_value": val,
                    "last_value": val,
                    "first_label": e["label"],
                    "last_label": e["label"],
                    "count": 1,
                }
            )
    clean_sequences: list[dict[str, Any]] = []
    for seq in sequences:
        seq.pop("_kind", None)
        seq.pop("_next", None)
        seq["continuous"] = bool(seq["count"] == seq["last_value"] - seq["first_value"] + 1)
        clean_sequences.append(seq)

    continuous = bool(gap_count == 0 and duplicate_count == 0 and oos_count == 0 and missing_count == 0 and total_mismatch_count == 0)
    page_info = []
    for page_no, e in zip(range(1, total_pages + 1), entries):
        if e:
            page_info.append(
                {
                    "page": page_no,
                    "label": e["label"],
                    "kind": e["kind"],
                    "value": e["value"],
                    "total": e.get("total"),
                    "zone": e["zone"],
                }
            )
        else:
            page_info.append({"page": page_no, "label": None, "kind": None, "value": None, "total": None, "zone": None})

    return {
        "detected": True,
        "continuous": continuous,
        "gap_count": gap_count,
        "duplicate_count": duplicate_count,
        "out_of_sequence_count": oos_count,
        "missing_count": missing_count,
        "total_mismatch_count": total_mismatch_count,
        "first_numbered_page": first_detected_page,
        "last_numbered_page": last_detected_page,
        "sequences": clean_sequences,
        "pages": page_info,
    }


# ---------------------------------------------------------------------------
# Document profile & text helpers
# ---------------------------------------------------------------------------


def _analyze_profile(pages: Sequence[dict[str, Any]]) -> dict[str, Any]:
    size_counter: Counter[float] = Counter()
    for p in pages:
        for L in p["lines"]:
            if L["is_pagenum"]:
                continue
            for sp in L["spans"]:
                t = sp["text"].strip()
                if t:
                    size_counter[round(sp["size"], 1)] += len(t)
    body_size = float(size_counter.most_common(1)[0][0]) if size_counter else 12.0

    x0_counter: Counter[int] = Counter()
    x1_counter: Counter[int] = Counter()
    font_counter: Counter[str] = Counter()
    for p in pages:
        W = p["width_pt"]
        for L in p["lines"]:
            if L["is_pagenum"]:
                continue
            if abs(L["size"] - body_size) > 0.7:
                continue
            if L["h"] > 1.7 * body_size or L["h"] < 0.5 * body_size:
                continue
            if 0 < L["x0"] < W * 0.35:
                x0_counter[int(round(L["x0"]))] += 1
            if W * 0.65 < L["x1"] < W * 0.95:
                x1_counter[int(round(L["x1"]))] += 1

    body_left = float(x0_counter.most_common(1)[0][0]) if x0_counter else 72.0
    body_right = float(x1_counter.most_common(1)[0][0]) if x1_counter else None

    for p in pages:
        W = p["width_pt"]
        for L in p["lines"]:
            if L["is_pagenum"]:
                continue
            if abs(L["size"] - body_size) > 0.7:
                continue
            if abs(L["x0"] - body_left) <= 12.0 and not _MATH_FONT_RE.search(L["font"]):
                font_counter[L["font"]] += 1
        if body_right is None:
            rights = [L["x1"] for L in p["lines"] if abs(L["size"] - body_size) <= 0.7 and L["x1"] > W * 0.5]
            if rights:
                body_right = float(statistics.median(rights))
    if body_right is None:
        avg_w = statistics.median([p["width_pt"] for p in pages]) if pages else 595.3
        body_right = avg_w * 0.88

    spacings: list[float] = []
    for p in pages:
        prose = [L for L in p["lines"] if (not L["is_pagenum"]) and abs(L["size"] - body_size) <= 0.7]
        for a, b in zip(prose, prose[1:]):
            dy = b["y0"] - a["y0"]
            if 6.0 < dy < 45.0:
                spacings.append(dy)
    body_line_height = float(statistics.median(spacings)) if spacings else round(body_size * 1.9, 2)

    return {
        "body_size_pt": round(body_size, 2),
        "body_line_height_pt": round(body_line_height, 2),
        "body_left_pt": round(body_left, 2),
        "body_right_pt": round(body_right, 2),
        "body_font": font_counter.most_common(1)[0][0] if font_counter else "",
    }


def _is_toc_page(lines: Sequence[dict[str, Any]]) -> bool:
    leaders = sum(1 for L in lines if _DOT_LEADER_RE.search(L["text"].strip()))
    return leaders >= 3


def _is_cover_like(p: dict[str, Any], profile: dict[str, Any], total_pages: int) -> bool:
    if p["page"] != 1 or total_pages < 2:
        return False
    if p["body_text_chars"] > 800:
        return False
    max_size = max((L["size"] for L in p["lines"] if not L["is_pagenum"]), default=0.0)
    return max_size >= profile["body_size_pt"] * 1.4


_CAPTION_RE = re.compile(
    r"^(?P<kind>图|表|Fig\.?|Figure|Table)\s*(?P<num>[A-Za-z]?\d+(?:[.\-–—]\d+)*)(?P<rest>.*)$",
    re.IGNORECASE,
)


def _caption_info(L: dict[str, Any], profile: dict[str, Any]) -> Optional[dict[str, Any]]:
    text = L["text"].strip()
    m = _CAPTION_RE.match(text)
    if not m:
        return None
    kind_raw = m.group("kind")
    kind = "figure" if kind_raw in ("图",) or kind_raw.lower().startswith("fig") else "table"
    rest = m.group("rest") or ""
    double_space = bool(re.match(r"^[\s\u3000]{2,}", rest))
    size_small = L["size"] <= profile["body_size_pt"] - 0.5
    style_bold = bool(L["bold"])
    return {
        "kind": kind,
        "number": m.group("num"),
        "rest": rest.strip()[:100],
        "double_space": double_space,
        "style_small": bool(size_small),
        "style_bold": style_bold,
        "is_caption": bool(size_small or double_space or style_bold),
    }


def _is_heading_line(L: dict[str, Any], profile: dict[str, Any]) -> bool:
    if L["is_pagenum"]:
        return False
    text = L["text"].strip()
    if not text:
        return False
    if _caption_info(L, profile) is not None:
        return False
    if _DOT_LEADER_RE.search(text):
        return False
    if len(text) > 60:
        return False
    if re.search(r"[。；，,;:]$", text):
        return False
    body_size = profile["body_size_pt"]
    large = L["size"] >= body_size + 1.5
    short_bold = bool(L["bold"]) and L["size"] >= body_size - 0.5 and len(text) <= 40
    return bool(large or short_bold)


def _is_figure_image(im: dict[str, Any], page_w_pt: float, page_h_pt: float) -> bool:
    x0, y0, x1, y1 = im["bbox"]
    w_mm = (x1 - x0) * MM_PER_PT
    h_mm = (y1 - y0) * MM_PER_PT
    return w_mm >= MIN_FIGURE_W_MM and h_mm >= MIN_FIGURE_H_MM


def _is_ignorable_drawing(dr: dict[str, Any], page_w_pt: float, page_h_pt: float) -> bool:
    x0, y0, x1, y1 = dr["bbox"]
    w = x1 - x0
    h = y1 - y0
    if w < 0.2 and h < 0.2:
        return True
    if w >= page_w_pt * 0.985 and h >= page_h_pt * 0.985:
        fill = dr.get("fill")
        if fill is None or (len(fill) >= 3 and all(float(c) >= 0.97 for c in fill[:3])):
            return True
    return False


def _content_items(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Text spans (excluding page-number lines), images and drawings on a page."""
    items: list[dict[str, Any]] = []
    for L in p["lines"]:
        if L["is_pagenum"]:
            continue
        for sp in L["spans"]:
            t = sp["text"].strip()
            if not t:
                continue
            items.append(
                {
                    "kind": "text",
                    "bbox": (sp["x0"], sp["y0"], sp["x1"], sp["y1"]),
                    "text": t[:40],
                }
            )
    for im in p["images"]:
        items.append({"kind": "image", "bbox": im["bbox"], "text": f"xref={im['xref']}"})
    for dr in p["drawings"]:
        if _is_ignorable_drawing(dr, p["width_pt"], p["height_pt"]):
            continue
        items.append({"kind": "drawing", "bbox": dr["bbox"], "text": ""})
    return items


def _prose_lines(p: dict[str, Any], profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Body-prose lines suitable for widow/orphan analysis (no tables/captions)."""
    bs = profile["body_size_pt"]
    left = profile["body_left_pt"]
    right = profile["body_right_pt"]
    out: list[dict[str, Any]] = []
    for L in p["lines"]:
        if L["is_pagenum"]:
            continue
        if _point_in_regions(L, p["table_regions"]):
            continue
        if _DOT_LEADER_RE.search(L["text"].strip()):
            continue
        if _is_heading_line(L, profile):
            continue
        ci = _caption_info(L, profile)
        if ci is not None and ci["is_caption"]:
            continue
        if abs(L["size"] - bs) > 0.7:
            continue
        if L["h"] > 1.75 * L["size"] or L["h"] < 0.55 * L["size"]:
            continue
        if _MATH_FONT_RE.search(L["font"]) or _MONO_FONT_RE.search(L["font"]):
            continue
        if L["x0"] < left - 4.0:
            continue
        if L["x0"] > left + 2.8 * bs:
            continue
        if L["x1"] > right + 3.0 * bs:
            continue
        out.append(L)
    out.sort(key=lambda L: (L["y0"], L["x0"]))
    return out


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def _content_bbox(p: dict[str, Any]) -> Optional[tuple[float, float, float, float]]:
    boxes: list[Sequence[float]] = []
    for L in p["lines"]:
        if L["is_pagenum"]:
            continue
        boxes.append(L["bbox"])
    for im in p["images"]:
        boxes.append(im["bbox"])
    for dr in p["drawings"]:
        if _is_ignorable_drawing(dr, p["width_pt"], p["height_pt"]):
            continue
        boxes.append(dr["bbox"])
    return _union_bbox(boxes)


def _check_blank_pages(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> None:
    for p, s in zip(pages, summaries):
        body_chars = p["body_text_chars"]
        n_imgs = p["image_count"]
        n_draw = p["drawing_count"]
        cbox = _content_bbox(p)
        fill = ((cbox[3] - cbox[1]) / p["height_pt"]) if cbox else 0.0
        s["content_bbox_mm"] = _bbox_mm(cbox) if cbox else None
        s["fill_ratio"] = round(fill, 3)

        if body_chars == 0 and n_imgs == 0 and n_draw == 0:
            p["blank"] = True
            s["blank"] = True
            _add(
                findings,
                "pdf.blank_page",
                "ERROR",
                p["page"],
                f"Page {p['page']} is blank (0 body text chars, 0 images, 0 vector drawings)",
                {
                    "page": p["page"],
                    "raw_text_chars": p["text_chars"],
                    "body_text_chars": body_chars,
                    "image_count": n_imgs,
                    "drawing_count": n_draw,
                },
            )
            continue

        near = bool(
            (body_chars < 20 and n_imgs == 0 and n_draw <= 2)
            or (fill < 0.12 and body_chars < 80 and n_imgs == 0)
        )
        if near:
            p["near_blank"] = True
            s["near_blank"] = True
            _add(
                findings,
                "pdf.near_blank_page",
                "WARNING",
                p["page"],
                f"Page {p['page']} appears near-blank (body_text_chars={body_chars}, images={n_imgs}, drawings={n_draw}, vertical fill={fill * 100:.1f}%)",
                {
                    "page": p["page"],
                    "body_text_chars": body_chars,
                    "image_count": n_imgs,
                    "drawing_count": n_draw,
                    "vertical_fill_ratio": round(fill, 3),
                    "content_bbox_mm": s["content_bbox_mm"],
                },
            )


def _normalize_expected_margins(
    expected_margins_mm: Optional[dict[str, Any] | Sequence[float]],
) -> Optional[dict[str, Any]]:
    if expected_margins_mm is None:
        return None
    tol: Optional[float] = None
    if isinstance(expected_margins_mm, dict):
        vals: dict[str, float] = {}
        for key in ("top", "bottom", "left", "right"):
            if key not in expected_margins_mm:
                raise ValueError(f"expected_margins_mm dict must contain {key!r}")
            vals[key] = float(expected_margins_mm[key])
        for key in ("tolerance_mm", "margin_tolerance_mm", "tolerance"):
            if expected_margins_mm.get(key) is not None:
                tol = float(expected_margins_mm[key])
                break
    else:
        seq = list(expected_margins_mm)
        if len(seq) != 4:
            raise ValueError("expected_margins_mm sequence must be (top, bottom, left, right) in mm")
        vals = dict(zip(("top", "bottom", "left", "right"), (float(v) for v in seq)))
    if any(v < 0 for v in vals.values()):
        raise ValueError("expected_margins_mm values must be non-negative")
    return {
        "top": vals["top"],
        "bottom": vals["bottom"],
        "left": vals["left"],
        "right": vals["right"],
        "tolerance_mm": tol,
    }


def _check_margins(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    expected_margins_mm: Optional[dict[str, Any] | Sequence[float]],
    edge_safety_mm: float,
    margin_tolerance_mm: float,
) -> None:
    exp = _normalize_expected_margins(expected_margins_mm)
    tol_mm = (exp["tolerance_mm"] if (exp and exp["tolerance_mm"] is not None) else float(margin_tolerance_mm))
    tol_pt = tol_mm * PT_PER_MM

    for p, s in zip(pages, summaries):
        W = p["width_pt"]
        H = p["height_pt"]
        items = _content_items(p)
        clipped: list[dict[str, Any]] = []
        edge: list[dict[str, Any]] = []
        margin_viol: list[dict[str, Any]] = []

        expected_rect: Optional[tuple[float, float, float, float]] = None
        if exp is not None:
            expected_rect = (
                exp["left"] * PT_PER_MM,
                exp["top"] * PT_PER_MM,
                W - exp["right"] * PT_PER_MM,
                H - exp["bottom"] * PT_PER_MM,
            )

        for it in items:
            x0, y0, x1, y1 = it["bbox"]
            if (
                x0 < -CLIP_TOLERANCE_PT
                or y0 < -CLIP_TOLERANCE_PT
                or x1 > W + CLIP_TOLERANCE_PT
                or y1 > H + CLIP_TOLERANCE_PT
            ):
                clipped.append(
                    {
                        "kind": it["kind"],
                        "text": it["text"],
                        "bbox_pt": _bbox_pt((x0, y0, x1, y1)),
                        "bbox_mm": _bbox_mm((x0, y0, x1, y1)),
                    }
                )
                continue
            if edge_safety_mm > 0:
                dist_mm = min(x0, y0, W - x1, H - y1) * MM_PER_PT
                if dist_mm < edge_safety_mm:
                    edge.append(
                        {
                            "kind": it["kind"],
                            "text": it["text"],
                            "edge_distance_mm": round(dist_mm, 2),
                            "bbox_pt": _bbox_pt((x0, y0, x1, y1)),
                            "bbox_mm": _bbox_mm((x0, y0, x1, y1)),
                        }
                    )
            if expected_rect is not None:
                ex0, ey0, ex1, ey1 = expected_rect
                sides: list[str] = []
                if x0 < ex0 - tol_pt:
                    sides.append("left")
                if x1 > ex1 + tol_pt:
                    sides.append("right")
                if y0 < ey0 - tol_pt:
                    sides.append("top")
                if y1 > ey1 + tol_pt:
                    sides.append("bottom")
                if sides:
                    margin_viol.append(
                        {
                            "kind": it["kind"],
                            "text": it["text"],
                            "sides": sides,
                            "bbox_mm": _bbox_mm((x0, y0, x1, y1)),
                            "bbox_pt": _bbox_pt((x0, y0, x1, y1)),
                        }
                    )

        s["clipped_count"] = len(clipped)
        s["margin_overflow_count"] = len(edge)
        s["margin_violation_count"] = len(margin_viol)

        if clipped:
            _add(
                findings,
                "pdf.content_clipped",
                "ERROR",
                p["page"],
                f"Page {p['page']} has {len(clipped)} content item(s) extending outside the page bounds",
                {
                    "count": len(clipped),
                    "clip_tolerance_pt": CLIP_TOLERANCE_PT,
                    "page_size_pt": [round(W, 2), round(H, 2)],
                    "samples": clipped[:6],
                },
            )
        if edge:
            _add(
                findings,
                "pdf.margin_overflow",
                "WARNING",
                p["page"],
                f"Page {p['page']} has {len(edge)} content item(s) intruding within {edge_safety_mm:.1f} mm of the page edge",
                {
                    "count": len(edge),
                    "edge_safety_mm": round(float(edge_safety_mm), 2),
                    "min_edge_distance_mm": min(e["edge_distance_mm"] for e in edge),
                    "samples": edge[:6],
                },
            )
        if margin_viol and exp is not None:
            _add(
                findings,
                "pdf.margin_violation",
                "WARNING",
                p["page"],
                f"Page {p['page']} has {len(margin_viol)} content item(s) outside the expected margins "
                f"(top={exp['top']}, bottom={exp['bottom']}, left={exp['left']}, right={exp['right']} mm, tolerance={tol_mm} mm)",
                {
                    "count": len(margin_viol),
                    "expected_margins_mm": {k: exp[k] for k in ("top", "bottom", "left", "right")},
                    "tolerance_mm": tol_mm,
                    "samples": margin_viol[:6],
                },
            )


def _check_text_overlap(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> None:
    for p, s in zip(pages, summaries):
        spans: list[dict[str, Any]] = []
        for L in p["lines"]:
            if L["is_pagenum"]:
                continue
            for sp in L["spans"]:
                if sp["text"].strip():
                    spans.append(sp)
        spans.sort(key=lambda sp: sp["x0"])
        collisions: list[dict[str, Any]] = []
        n = len(spans)
        for i in range(n):
            a = spans[i]
            aw = a["x1"] - a["x0"]
            ah = a["y1"] - a["y0"]
            if aw <= 0.5 or ah <= 0.5:
                continue
            for j in range(i + 1, n):
                b = spans[j]
                if b["x0"] >= a["x1"] - 0.5:
                    break
                iy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
                if iy <= 1.5:
                    continue
                ix = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
                if ix <= 1.5:
                    continue
                if _is_ignorable_span_text(a["text"]) or _is_ignorable_span_text(b["text"]):
                    continue
                bw = b["x1"] - b["x0"]
                bh = b["y1"] - b["y0"]
                if bw <= 0.5 or bh <= 0.5:
                    continue
                sa, sb = float(a["size"]), float(b["size"])
                if min(sa, sb) < 0.82 * max(sa, sb):
                    continue  # superscript / subscript pair
                if _MATH_FONT_RE.search(a["font"]) or _MATH_FONT_RE.search(b["font"]):
                    continue  # math layout scripts/fractions legitimately share boxes
                min_w = min(aw, bw)
                min_h = min(ah, bh)
                if ix < max(2.5, 0.50 * min_w):
                    continue
                if iy < max(2.0, 0.45 * min_h):
                    continue
                same_line = abs(((a["y0"] + a["y1"]) / 2.0) - ((b["y0"] + b["y1"]) / 2.0)) <= 2.5
                # benign bbox overlap at full-width CJK punctuation boundaries
                left, right = (a, b) if a["x0"] <= b["x0"] else (b, a)
                lt = left["text"].strip()
                rt = right["text"].strip()
                if lt and lt[-1] in _FULLWIDTH_PUNCT:
                    continue
                if rt and rt[0] in _FULLWIDTH_PUNCT:
                    continue
                collision_area = ix * iy
                min_area = min(aw * ah, bw * bh)
                collisions.append(
                    {
                        "a_text": a["text"][:60],
                        "b_text": b["text"][:60],
                        "a_font": a["font"],
                        "b_font": b["font"],
                        "a_size_pt": round(sa, 1),
                        "b_size_pt": round(sb, 1),
                        "overlap_pt": [round(ix, 1), round(iy, 1)],
                        "overlap_ratio_to_smaller": round(collision_area / min_area, 3) if min_area > 0 else 0.0,
                        "same_line": bool(same_line),
                        "a_bbox_pt": _bbox_pt((a["x0"], a["y0"], a["x1"], a["y1"])),
                        "b_bbox_pt": _bbox_pt((b["x0"], b["y0"], b["x1"], b["y1"])),
                    }
                )
        s["text_overlap_count"] = len(collisions)
        if collisions:
            _add(
                findings,
                "pdf.text_overlap",
                "ERROR",
                p["page"],
                f"Page {p['page']}: {len(collisions)} pair(s) of overlapping text spans detected",
                {"count": len(collisions), "samples": collisions[:8]},
            )


def _check_headings(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    profile: dict[str, Any],
) -> None:
    bottom_zone = BOTTOM_ZONE_FRACTION
    for p, s in zip(pages, summaries):
        headings: list[dict[str, Any]] = []
        if not p["is_cover_like"] and not p["is_toc"]:
            for L in p["lines"]:
                if L["is_pagenum"]:
                    continue
                if _point_in_regions(L, p["table_regions"]):
                    continue
                if _is_heading_line(L, profile):
                    headings.append(L)
        s["heading_count"] = len(headings)
        if p["is_cover_like"] or p["is_toc"]:
            continue
        for hd in headings:
            if hd["y0"] < (1.0 - bottom_zone) * p["height_pt"]:
                continue
            following = [
                L
                for L in p["lines"]
                if (not L["is_pagenum"])
                and L is not hd
                and L["text"].strip()
                and L["y0"] >= hd["y1"] - 1.0
                and abs(L["yc"] - hd["yc"]) > 4.0
            ]
            if not following:
                s["orphan_heading"] = True
                _add(
                    findings,
                    "pdf.orphan_heading",
                    "WARNING",
                    p["page"],
                    f"Page {p['page']}: heading-like line {hd['text'][:60]!r} sits in the bottom 12% of the page with no body text following it on the same page",
                    {
                        "text": hd["text"][:160],
                        "bbox_pt": _bbox_pt(hd["bbox"]),
                        "y0_pt": round(hd["y0"], 1),
                        "page_height_pt": round(p["height_pt"], 1),
                        "y0_ratio": round(hd["y0"] / p["height_pt"], 3),
                        "font_size_pt": hd["size"],
                        "bold": hd["bold"],
                        "zone": "bottom_12pct",
                    },
                )


def _check_widow_orphan(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    profile: dict[str, Any],
) -> None:
    bs = profile["body_size_pt"]
    left = profile["body_left_pt"]
    right = profile["body_right_pt"]
    line_height = max(profile["body_line_height_pt"], bs * 1.2)
    indent_min = left + 0.6 * bs
    short_right = right - 3.0 * bs
    full_right = right - 1.2 * bs

    prose_by_page: dict[int, list[dict[str, Any]]] = {}

    def _prose_for(page: dict[str, Any]) -> list[dict[str, Any]]:
        key = page["page"]
        if key not in prose_by_page:
            if page["is_toc"] or page["is_cover_like"]:
                prose_by_page[key] = []
            else:
                prose_by_page[key] = _prose_lines(page, profile)
        return prose_by_page[key]

    for idx, p in enumerate(pages):
        s = summaries[idx]
        if p["is_toc"] or p["is_cover_like"]:
            continue

        # --- Widow: isolated last line of a paragraph at the top of the page ---
        if idx > 0:
            prose = _prose_for(p)
            if len(prose) >= 2:
                L1, L2 = prose[0], prose[1]
                if L1["x0"] < indent_min and L1["x1"] <= short_right:
                    prev_prose = _prose_for(pages[idx - 1])
                    prev_open = True
                    if prev_prose:
                        prev_last = prev_prose[-1]
                        if prev_last["x0"] >= indent_min and prev_last["x1"] <= short_right:
                            prev_open = False  # previous page already ended its paragraph
                    if prev_open:
                        boundary_after = bool(
                            L2["x0"] >= indent_min
                            or (L2["y0"] - L1["y1"]) > 1.9 * line_height
                        )
                        if boundary_after:
                            s["widow_top"] = True
                            _add(
                                findings,
                                "pdf.widow_line_top",
                                "WARNING",
                                p["page"],
                                f"Page {p['page']}: isolated final line of a paragraph at the top of the page: {L1['text'][:70]!r}",
                                {
                                    "text": L1["text"][:160],
                                    "bbox_pt": _bbox_pt(L1["bbox"]),
                                    "ends_pt": round(L1["x1"], 1),
                                    "body_right_pt": round(right, 2),
                                    "short_by_pt": round(right - L1["x1"], 1),
                                    "next_line_text": L2["text"][:120],
                                    "next_line_indented": bool(L2["x0"] >= indent_min),
                                    "previous_page_last_text": (prev_prose[-1]["text"][:120] if prev_prose else None),
                                },
                            )

        # --- Orphan: paragraph-opening line stranded at the bottom of the page ---
        if idx + 1 < len(pages):
            prose = _prose_for(p)
            nxt = pages[idx + 1]
            if prose and not nxt["is_toc"] and not nxt["is_cover_like"]:
                Ln = prose[-1]
                if Ln["x0"] >= indent_min and Ln["x1"] >= full_right:
                    # do not flag when a figure is placed below this line on the same page
                    has_image_below = any(im["bbox"][1] > Ln["y1"] for im in p["images"])
                    nxt_prose = _prose_for(nxt)
                    if not has_image_below and nxt_prose and nxt_prose[0]["x0"] < indent_min:
                        s["orphan_bottom"] = True
                        _add(
                            findings,
                            "pdf.orphan_line_bottom",
                            "WARNING",
                            p["page"],
                            f"Page {p['page']}: paragraph-opening line {Ln['text'][:70]!r} is stranded alone at the bottom of the page (continues on page {nxt['page']})",
                            {
                                "text": Ln["text"][:160],
                                "bbox_pt": _bbox_pt(Ln["bbox"]),
                                "ends_pt": round(Ln["x1"], 1),
                                "body_right_pt": round(right, 2),
                                "next_page": nxt["page"],
                                "next_page_first_line": nxt_prose[0]["text"][:120],
                            },
                        )


def _figure_caption_lines(
    p: dict[str, Any],
    profile: dict[str, Any],
    *,
    include_top_fallback: bool = False,
) -> list[dict[str, Any]]:
    caps: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for L in p["lines"]:
        if L["is_pagenum"]:
            continue
        ci = _caption_info(L, profile)
        if ci is not None and ci["kind"] == "figure" and ci["is_caption"]:
            caps.append({"line": L, **ci, "paired": False, "used": False})
            seen_ids.add(id(L))
    if include_top_fallback:
        for L in p["lines"]:
            if L["is_pagenum"] or id(L) in seen_ids:
                continue
            if L["y0"] > 0.24 * p["height_pt"]:
                continue
            ci = _caption_info(L, profile)
            if ci is not None and ci["kind"] == "figure":
                caps.append({"line": L, **ci, "is_caption": False, "paired": False, "used": False, "top_fallback": True})
                seen_ids.add(id(L))
    caps.sort(key=lambda c: (c["line"]["y0"], c["line"]["x0"]))
    return caps


def _check_figures(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    profile: dict[str, Any],
) -> None:
    def _horiz_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
        return min(a[2], b[2]) - max(a[0], b[0]) > 1.0

    # 1) Same-page pairing of figure images and captions
    captions_by_page: dict[int, list[dict[str, Any]]] = {}
    for p, s in zip(pages, summaries):
        figs = p["figure_images"]
        s["figure_count"] = len(figs)
        caps = _figure_caption_lines(p, profile)
        # proximity captions: figure-prefixed line immediately below/above a figure image
        for L in p["lines"]:
            if L["is_pagenum"] or any(c["line"] is L for c in caps):
                continue
            ci = _caption_info(L, profile)
            if not (ci is not None and ci["kind"] == "figure"):
                continue
            for im in figs:
                if not _horiz_overlap(L["bbox"], im["bbox"]):
                    continue
                gap_below = L["y0"] - im["bbox"][3]
                gap_above = im["bbox"][1] - L["y1"]
                if (-4.0 <= gap_below <= 12.0) or (-4.0 <= gap_above <= 6.0):
                    caps.append({"line": L, **ci, "is_caption": True, "paired": False, "used": False})
                    break
        caps.sort(key=lambda c: (c["line"]["y0"], c["line"]["x0"]))
        captions_by_page[p["page"]] = caps

        for im in figs:
            best_cap: Optional[dict[str, Any]] = None
            best_score: Optional[float] = None
            for cap in caps:
                if cap["paired"]:
                    continue
                L = cap["line"]
                if not _horiz_overlap(L["bbox"], im["bbox"]):
                    continue
                gap_below = L["y0"] - im["bbox"][3]
                gap_above = im["bbox"][1] - L["y1"]
                score: Optional[float] = None
                if -4.0 <= gap_below <= 65.0:
                    score = max(0.0, gap_below)
                elif -4.0 <= gap_above <= 45.0:
                    score = max(0.0, gap_above) + 5.0
                if score is None:
                    continue
                if not cap["is_caption"] and score > 12.0:
                    continue
                if best_score is None or score < best_score:
                    best_score = score
                    best_cap = cap
            if best_cap is not None:
                best_cap["paired"] = True
                im["paired"] = True
                im["caption"] = {
                    "text": best_cap["line"]["text"][:160],
                    "page": p["page"],
                    "number": best_cap["number"],
                    "bbox_pt": _bbox_pt(best_cap["line"]["bbox"]),
                    "gap_pt": round(best_score or 0.0, 1),
                }
            else:
                im["paired"] = False
                im["caption"] = None

    # 2) Cross-page split detection: figure image at bottom of p, caption at top of p+1
    split_pairs: set[tuple[int, int, str]] = set()
    for idx, p in enumerate(pages):
        if idx + 1 >= len(pages):
            continue
        nxt = pages[idx + 1]
        top_caps = _figure_caption_lines(nxt, profile, include_top_fallback=True)
        for im in p["figure_images"]:
            if im.get("paired") or im.get("split_caption"):
                continue
            for cap in top_caps:
                if cap["used"] or cap["line"]["y0"] > 0.24 * nxt["height_pt"]:
                    continue
                key = (p["page"], nxt["page"], cap["line"]["text"][:160])
                if key in split_pairs:
                    continue
                split_pairs.add(key)
                cap["used"] = True
                im["split_caption"] = True
                _add(
                    findings,
                    "pdf.figure_caption_split",
                    "WARNING",
                    p["page"],
                    f"Figure image on page {p['page']} is separated from its caption at the top of page {nxt['page']}: {cap['line']['text'][:70]!r}",
                    {
                        "image_page": p["page"],
                        "caption_page": nxt["page"],
                        "image_bbox_mm": _bbox_mm(im["bbox"]),
                        "image_bottom_ratio": round(im["bbox"][3] / p["height_pt"], 3),
                        "caption_text": cap["line"]["text"][:160],
                        "caption_y0_ratio": round(cap["line"]["y0"] / nxt["height_pt"], 3),
                        "caption_bbox_pt": _bbox_pt(cap["line"]["bbox"]),
                    },
                )
                break

    # 3) Reverse split: figure caption at the bottom of p, figure image at top of p+1
    for idx, p in enumerate(pages[:-1]):
        nxt = pages[idx + 1]
        top_figs = [im for im in nxt["figure_images"] if im["bbox"][1] <= 0.25 * nxt["height_pt"] and not im.get("paired")]
        if not top_figs:
            continue
        for cap in captions_by_page.get(p["page"], []):
            if cap.get("paired") or cap.get("used"):
                continue
            if cap["line"]["y0"] < 0.78 * p["height_pt"]:
                continue
            im = top_figs[0]
            key = (nxt["page"], p["page"], cap["line"]["text"][:160])
            if key in split_pairs:
                continue
            split_pairs.add(key)
            cap["used"] = True
            im["split_caption"] = True
            _add(
                findings,
                "pdf.figure_caption_split",
                "WARNING",
                p["page"],
                f"Figure caption at the bottom of page {p['page']} is separated from the figure image at the top of page {nxt['page']}: {cap['line']['text'][:70]!r}",
                {
                    "image_page": nxt["page"],
                    "caption_page": p["page"],
                    "image_bbox_mm": _bbox_mm(im["bbox"]),
                    "caption_text": cap["line"]["text"][:160],
                    "caption_y0_ratio": round(cap["line"]["y0"] / p["height_pt"], 3),
                    "caption_bbox_pt": _bbox_pt(cap["line"]["bbox"]),
                },
            )

    # 4) Remaining figures with no caption anywhere nearby
    for p, s in zip(pages, summaries):
        split_here = any(
            f["rule_id"] == "pdf.figure_caption_split" and f.get("page") == p["page"]
            for f in findings
        )
        s["figure_caption_split"] = bool(split_here)
        for im in p["figure_images"]:
            if im.get("paired") or im.get("split_caption"):
                continue
            _add(
                findings,
                "pdf.figure_caption_missing",
                "REVIEW",
                p["page"],
                f"Figure image on page {p['page']} ({_bbox_mm(im['bbox'])[2]:.0f}x{_bbox_mm(im['bbox'])[3]:.0f} mm) has no figure caption detected on the same or adjacent page",
                {
                    "image_page": p["page"],
                    "image_bbox_mm": _bbox_mm(im["bbox"]),
                    "image_bbox_pt": _bbox_pt(im["bbox"]),
                },
            )


def _band_text_near(
    lines: Sequence[dict[str, Any]],
    y_pt: float,
    *,
    above: bool,
) -> str:
    best: Optional[dict[str, Any]] = None
    best_dist = 1e9
    for L in lines:
        if L["is_pagenum"] or not L["text"].strip():
            continue
        if above and L["y1"] <= y_pt + 2.0:
            dist = abs(y_pt - L["y1"])
        elif (not above) and L["y0"] >= y_pt - 2.0:
            dist = abs(L["y0"] - y_pt)
        else:
            continue
        if dist < best_dist:
            best_dist = dist
            best = L
    return best["text"][:80] if best is not None else ""


def _check_whitespace(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    profile: dict[str, Any],
    gap_threshold_pt: Optional[float],
) -> None:
    threshold = (
        float(gap_threshold_pt)
        if gap_threshold_pt is not None
        else max(54.0, 3.0 * float(profile["body_line_height_pt"]))
    )
    for p, s in zip(pages, summaries):
        if p["is_cover_like"]:
            continue
        W = p["width_pt"]
        H = p["height_pt"]
        intervals: list[tuple[float, float]] = []
        for L in p["lines"]:
            if L["is_pagenum"] or not L["text"].strip():
                continue
            intervals.append((L["y0"], L["y1"]))
        for im in p["images"]:
            intervals.append((im["bbox"][1], im["bbox"][3]))
        for dr in p["drawings"]:
            if _is_ignorable_drawing(dr, W, H):
                continue
            intervals.append((dr["bbox"][1], dr["bbox"][3]))
        intervals = [(a, b) for a, b in intervals if b - a > 0.1]
        intervals.sort()
        bands: list[list[float]] = []
        for y0, y1 in intervals:
            if bands and y0 <= bands[-1][1] + 2.0:
                bands[-1][1] = max(bands[-1][1], y1)
            else:
                bands.append([y0, y1])

        max_gap = 0.0
        gaps: list[dict[str, Any]] = []
        for i in range(len(bands) - 1):
            gap = bands[i + 1][0] - bands[i][1]
            if gap > max_gap:
                max_gap = gap
            if gap > threshold:
                gaps.append(
                    {
                        "gap_pt": round(gap, 1),
                        "gap_mm": round(gap * MM_PER_PT, 1),
                        "above_y1_pt": round(bands[i][1], 1),
                        "below_y0_pt": round(bands[i + 1][0], 1),
                        "text_above": _band_text_near(p["lines"], bands[i][1], above=True),
                        "text_below": _band_text_near(p["lines"], bands[i + 1][0], above=False),
                    }
                )
        s["max_gap_pt"] = round(max_gap, 1)
        if gaps:
            s["excessive_gap"] = True
            _add(
                findings,
                "pdf.excessive_vertical_gap",
                "WARNING",
                p["page"],
                f"Page {p['page']} has {len(gaps)} abnormal vertical gap(s) exceeding {threshold:.0f} pt (max {max_gap:.0f} pt) between consecutive content bands",
                {"threshold_pt": round(threshold, 1), "max_gap_pt": round(max_gap, 1), "gaps": gaps[:6]},
            )

        if bands and not p["is_toc"] and not p["is_cover_like"] and p["body_text_chars"] >= 100:
            last_y1 = bands[-1][1]
            empty_bottom_ratio = (H - last_y1) / H
            is_last_page = p["page"] == len(pages)
            starts_new_section = (not is_last_page) and _next_page_starts_new_section(pages, p["page"], profile)
            if empty_bottom_ratio > 0.55 and not is_last_page and not starts_new_section:
                s["excessive_whitespace"] = True
                _add(
                    findings,
                    "pdf.excessive_whitespace",
                    "REVIEW",
                    p["page"],
                    f"Page {p['page']} leaves {empty_bottom_ratio * 100:.1f}% of the page empty below its last content (content ends at {last_y1 / H * 100:.1f}% of page height)",
                    {
                        "last_content_y1_pt": round(last_y1, 1),
                        "page_height_pt": round(H, 1),
                        "empty_bottom_ratio": round(empty_bottom_ratio, 3),
                        "body_text_chars": p["body_text_chars"],
                        "next_page_starts_new_section": False,
                    },
                )


_SECTION_TITLE_RE = re.compile(
    r"^(?:第\s*\d+\s*章|参考文献|致\s*谢|附\s*录|摘\s*要|目\s*录|"
    r"references?|appendix|acknowledg(?:e)?ments?|abstract|contents|conclusions?)\b",
    re.IGNORECASE,
)


def _next_page_starts_new_section(
    pages: Sequence[dict[str, Any]],
    page_no: int,
    profile: dict[str, Any],
) -> bool:
    """True when the following page opens with a chapter/back-matter heading.

    Chapter starts, appendix pages and back-matter sections (references,
    acknowledgements) legitimately begin on a new page, so trailing whitespace
    at the end of the previous page is not an anomaly.
    """
    if page_no >= len(pages):
        return False
    nxt = pages[page_no]  # pages are 0-indexed; page_no is 1-indexed -> next page
    bs = float(profile["body_size_pt"])
    top_lines = [
        L
        for L in nxt["lines"]
        if (not L["is_pagenum"]) and L["y0"] <= 0.30 * nxt["height_pt"] and L["text"].strip()
    ]
    for L in top_lines[:6]:
        text = L["text"].strip()
        if _SECTION_TITLE_RE.match(text):
            return True
        if _is_heading_line(L, profile) and L["size"] >= bs + 1.5:
            return True
    return False


_PREFLIGHT_RULE_MAP: dict[str, tuple[str, str, Optional[str]]] = {
    "pdf.low_effective_ppi": ("pdf.low_effective_ppi", "ERROR", _DEFAULT_FIXES["pdf.low_effective_ppi"]),
    "pdf.below_lineart_ppi": ("pdf.below_lineart_ppi", "WARNING", _DEFAULT_FIXES["pdf.below_lineart_ppi"]),
    "pdf.lossy_jpeg_image": ("pdf.lossy_jpeg_image", "WARNING", _DEFAULT_FIXES["pdf.lossy_jpeg_image"]),
    "pdf.page_rasterized_figures": (
        "pdf.rasterized_figure_candidate",
        "REVIEW",
        _DEFAULT_FIXES["pdf.rasterized_figure_candidate"],
    ),
    "pdf.unexpected_rasterization": ("pdf.rasterized_page", "WARNING", _DEFAULT_FIXES["pdf.rasterized_page"]),
    "pdf.type3_fonts": ("pdf.font_type3", "ERROR", _DEFAULT_FIXES["pdf.font_type3"]),
    "pdf.unembedded_fonts": ("pdf.font_unembedded", "ERROR", _DEFAULT_FIXES["pdf.font_unembedded"]),
    "pdf.font_missing_tounicode": ("pdf.font_missing_tounicode", "REVIEW", _DEFAULT_FIXES["pdf.font_missing_tounicode"]),
    "pdf.width_mismatch": ("pdf.width_mismatch", "ERROR", _DEFAULT_FIXES["pdf.width_mismatch"]),
}
_PREFLIGHT_SKIP_IDS = {"pdf.image_stretched", "pdf.replacement_glyph", "pdf.not_searchable"}


def _integrate_preflight(
    preflight: dict[str, Any],
    findings: list[dict[str, Any]],
    min_ppi_photo: float,
    min_ppi_lineart: float,
) -> dict[str, Any]:
    images: list[dict[str, Any]] = []
    low_ppi_count = 0
    below_lineart_count = 0
    stretched_count = 0
    for raw in preflight.get("images", []) or []:
        rec = dict(raw)
        ppi_x = float(rec.get("ppi_x") or 0.0)
        ppi_y = float(rec.get("ppi_y") or 0.0)
        mx = max(ppi_x, ppi_y)
        distortion = abs(ppi_x - ppi_y) / mx if mx > 0 else 0.0
        rec["aspect_distortion"] = round(distortion, 4)
        rec["stretched"] = bool(distortion > ASPECT_DISTORTION_THRESHOLD)
        disp = rec.get("displayed_mm") or [0.0, 0.0]
        eff = float(rec.get("effective_ppi") or 0.0)
        if min(float(disp[0]), float(disp[1])) >= 5.0:
            if eff < float(min_ppi_photo):
                low_ppi_count += 1
            elif eff < float(min_ppi_lineart):
                below_lineart_count += 1
        images.append(rec)

        if rec["stretched"]:
            stretched_count += 1
            _add(
                findings,
                "pdf.image_stretched",
                "WARNING",
                int(rec.get("page") or 0) or None,
                f"Page {rec.get('page')} image (xref={rec.get('xref')}, displayed {disp[0]}x{disp[1]} mm) has non-uniform aspect scaling: "
                f"ppi_x={ppi_x:.1f}, ppi_y={ppi_y:.1f}, relative distortion={distortion * 100:.1f}% (> {ASPECT_DISTORTION_THRESHOLD * 100:.0f}%)",
                {
                    "page": rec.get("page"),
                    "xref": rec.get("xref"),
                    "ppi_x": round(ppi_x, 1),
                    "ppi_y": round(ppi_y, 1),
                    "aspect_distortion": round(distortion, 4),
                    "threshold": ASPECT_DISTORTION_THRESHOLD,
                    "source_px": rec.get("source_px"),
                    "displayed_mm": disp,
                    "effective_ppi": rec.get("effective_ppi"),
                },
            )

    fonts = list(preflight.get("fonts", []) or [])
    font_names = [str(f.get("name") or f.get("basefont") or "unknown") for f in fonts]
    fonts_summary = {
        "total": len(fonts),
        "embedded": sum(1 for f in fonts if f.get("embedded")),
        "not_embedded": sorted({str(f.get("name") or f.get("basefont") or "unknown") for f in fonts if not f.get("embedded") and not f.get("is_type3")}),
        "type3": sorted({str(f.get("name") or f.get("basefont") or "unknown") for f in fonts if f.get("is_type3")}),
        "no_unicode": sorted({str(f.get("name") or f.get("basefont") or "unknown") for f in fonts if f.get("unicode") is False}),
        "names": font_names,
    }

    for pf in preflight.get("findings", []) or []:
        pid = str(pf.get("id") or "")
        if pid in _PREFLIGHT_SKIP_IDS:
            continue
        rule, sev, fix = _PREFLIGHT_RULE_MAP.get(pid, (pid, str(pf.get("severity") or "WARNING"), None))
        loc = pf.get("location") or {}
        metrics = pf.get("metrics") or {}
        page = loc.get("page")
        evidence: dict[str, Any] = {"source": "preflight_pdf", "preflight_rule": pid}
        if metrics:
            evidence.update(metrics)
        if loc:
            evidence["location"] = loc
        _add(findings, rule, sev, page if isinstance(page, int) else None, str(pf.get("message") or pid), evidence, fix)

    rasterized_pages = sorted(
        {
            int(f["page"])
            for f in findings
            if f["rule_id"] in ("pdf.rasterized_figure_candidate", "pdf.rasterized_page") and isinstance(f.get("page"), int)
        }
    )
    return {
        "images": images,
        "fonts": fonts,
        "fonts_summary": fonts_summary,
        "low_ppi_image_count": low_ppi_count,
        "below_lineart_image_count": below_lineart_count,
        "stretched_image_count": stretched_count,
        "vector_drawings_total": int(preflight.get("total_drawings") or 0),
        "rasterized_pages": rasterized_pages,
        "preflight_passed": bool(preflight.get("passed")),
        "preflight_counts": dict(preflight.get("counts") or {}),
    }


def _check_fonts_glyphs_searchability(
    pages: Sequence[dict[str, Any]],
    summaries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    fonts: Sequence[dict[str, Any]],
    total_images: int,
    total_drawings: int,
) -> dict[str, Any]:
    total_pages = len(pages)
    total_text_chars = 0
    cjk_chars = 0
    pages_with_text = 0
    replacement_pages: list[int] = []
    missing_glyph_pages: list[int] = []

    for p, s in zip(pages, summaries):
        raw = p["raw_text"]
        rep = raw.count("\ufffd")
        miss = int(p["glyph_issues"]["missing_glyph_count"])
        box_runs = p["box_runs"]
        s["replacement_glyphs"] = rep
        s["missing_glyphs"] = miss
        total_text_chars += p["text_chars"]
        cjk_chars += len(_CJK_CHAR_RE.findall(raw))
        if p["text_chars"] > 0:
            pages_with_text += 1
        if rep > 0:
            replacement_pages.append(p["page"])
            _add(
                findings,
                "pdf.font_replacement_glyph",
                "ERROR",
                p["page"],
                f"Page {p['page']} contains {rep} Unicode replacement character(s) (U+FFFD), indicating broken/missing font encoding",
                {"count": rep, "page": p["page"], "sample_context": _context_around(raw, "\ufffd")},
            )
        if miss > 0 or box_runs > 0:
            missing_glyph_pages.append(p["page"])
            _add(
                findings,
                "pdf.font_missing_glyph",
                "ERROR",
                p["page"],
                f"Page {p['page']} contains {miss} character(s) mapped to glyph id 0 (.notdef/tofu) and {box_runs} tofu box run(s)",
                {
                    "missing_glyph_count": miss,
                    "tofu_box_runs": box_runs,
                    "sample_chars": p["glyph_issues"]["missing_glyph_samples"],
                    "page": p["page"],
                },
            )

    # CJK font substitution suspicion
    cjk_fonts = [str(f.get("name") or f.get("basefont") or "") for f in fonts if _CJK_FONT_RE.search(str(f.get("name") or f.get("basefont") or ""))]
    if cjk_chars >= 20 and fonts and not cjk_fonts:
        _add(
            findings,
            "pdf.cjk_font_substitution",
            "REVIEW",
            None,
            f"Document contains {cjk_chars} CJK characters but no recognizable embedded CJK font was found "
            f"(fonts: {[str(f.get('name') or f.get('basefont') or '?') for f in fonts][:8]}); silent font substitution likely",
            {
                "cjk_chars": cjk_chars,
                "fonts": [str(f.get("name") or f.get("basefont") or "unknown") for f in fonts],
            },
        )

    # Searchability
    coverage = round(pages_with_text / total_pages, 3) if total_pages else 0.0
    searchable = bool(total_text_chars >= max(20, 2 * total_pages) and coverage >= 0.5)
    if total_text_chars == 0:
        _add(
            findings,
            "pdf.not_searchable",
            "ERROR" if (total_pages >= 2 or total_images > 0) else "REVIEW",
            None,
            f"PDF has 0 extractable text characters ({total_pages} pages, {total_images} images, {total_drawings} drawings) — appears rasterized/scanned",
            {
                "total_text_chars": 0,
                "page_count": total_pages,
                "image_count": total_images,
                "drawing_count": total_drawings,
            },
        )
    elif not searchable:
        _add(
            findings,
            "pdf.not_searchable",
            "WARNING",
            None,
            f"PDF text layer is sparse/unreliable: {total_text_chars} extractable text chars over {total_pages} pages "
            f"(text-bearing pages={pages_with_text}/{total_pages})",
            {
                "total_text_chars": total_text_chars,
                "page_count": total_pages,
                "text_layer_coverage": coverage,
                "text_chars_threshold": max(20, 2 * total_pages),
            },
        )
    if searchable:
        for p, s in zip(pages, summaries):
            if p["text_chars"] == 0 and (p["image_count"] > 0 or p["drawing_count"] > 0):
                _add(
                    findings,
                    "pdf.page_not_searchable",
                    "REVIEW",
                    p["page"],
                    f"Page {p['page']} has 0 extractable text characters but contains {p['image_count']} image(s) / {p['drawing_count']} drawing(s)",
                    {
                        "page": p["page"],
                        "image_count": p["image_count"],
                        "drawing_count": p["drawing_count"],
                    },
                )

    return {
        "searchable": searchable,
        "text_layer_coverage": coverage,
        "total_text_chars": total_text_chars,
        "cjk_chars": cjk_chars,
        "replacement_glyph_pages": sorted(set(replacement_pages)),
        "missing_glyph_pages": sorted(set(missing_glyph_pages)),
    }


def _context_around(text: str, needle: str, radius: int = 20) -> str:
    idx = text.find(needle)
    if idx < 0:
        return ""
    return text[max(0, idx - radius): idx + radius + len(needle)].replace("\n", " ")


# ---------------------------------------------------------------------------
# Result assembly
# ---------------------------------------------------------------------------


def _finalize(
    path: Path,
    findings: list[dict[str, Any]],
    t0: float,
    *,
    page_summaries: Optional[list[dict[str, Any]]] = None,
    pn_info: Optional[dict[str, Any]] = None,
    preflight_info: Optional[dict[str, Any]] = None,
    preflight_raw: Optional[dict[str, Any]] = None,
    search_info: Optional[dict[str, Any]] = None,
    profile: Optional[dict[str, Any]] = None,
    rendered: Optional[list[dict[str, Any]]] = None,
    metadata: Optional[dict[str, Any]] = None,
    page_size_info: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    pages_summaries = page_summaries or []
    rendered_list = rendered or []
    pn = pn_info or {"detected": False, "continuous": True, "sequences": [], "pages": [], "gap_count": 0, "duplicate_count": 0, "out_of_sequence_count": 0, "missing_count": 0, "total_mismatch_count": 0}
    pf_info = preflight_info or {
        "images": [],
        "fonts": [],
        "fonts_summary": {"total": 0, "embedded": 0, "not_embedded": [], "type3": [], "no_unicode": [], "names": []},
        "low_ppi_image_count": 0,
        "below_lineart_image_count": 0,
        "stretched_image_count": 0,
        "vector_drawings_total": 0,
        "rasterized_pages": [],
        "preflight_passed": None,
        "preflight_counts": {},
    }
    search = search_info or {
        "searchable": False,
        "text_layer_coverage": 0.0,
        "total_text_chars": 0,
        "cjk_chars": 0,
        "replacement_glyph_pages": [],
        "missing_glyph_pages": [],
    }
    prof = profile or {"body_size_pt": None, "body_line_height_pt": None, "body_left_pt": None, "body_right_pt": None, "body_font": ""}

    findings.sort(
        key=lambda f: (
            f["page"] if isinstance(f.get("page"), int) else 0,
            _SEVERITY_RANK.get(f["severity"], 9),
            str(f["rule_id"]),
            str(f["message"]),
        )
    )
    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    rule_counts = dict(sorted(Counter(f["rule_id"] for f in findings).items()))

    png_by_page = {int(r["page"]): r["png_path"] for r in rendered_list if isinstance(r.get("page"), int)}
    for s in pages_summaries:
        s.setdefault("severity_counts", {"ERROR": 0, "WARNING": 0, "REVIEW": 0})
        s.setdefault("findings_count", 0)
        s["rendered_png"] = png_by_page.get(int(s["page"]))
    for f in findings:
        pg = f.get("page")
        if isinstance(pg, int) and 1 <= pg <= len(pages_summaries):
            s = pages_summaries[pg - 1]
            s["severity_counts"][f["severity"]] += 1
            s["findings_count"] += 1
    for s in pages_summaries:
        s["passed"] = bool(s["severity_counts"]["ERROR"] == 0)

    def _pages_with(rule_id: str) -> list[int]:
        return sorted({int(f["page"]) for f in findings if f["rule_id"] == rule_id and isinstance(f.get("page"), int)})

    total_text_chars = int(search.get("total_text_chars") or 0)
    if pages_summaries:
        total_images = sum(int(s.get("image_count") or 0) for s in pages_summaries)
    else:
        total_images = int((preflight_raw or {}).get("image_count") or 0)
    total_drawings = int(pf_info.get("vector_drawings_total") or 0)

    summary = {
        "blank_pages": _pages_with("pdf.blank_page"),
        "near_blank_pages": _pages_with("pdf.near_blank_page"),
        "clipped_pages": _pages_with("pdf.content_clipped"),
        "margin_overflow_pages": _pages_with("pdf.margin_overflow"),
        "margin_violation_pages": _pages_with("pdf.margin_violation"),
        "page_number_continuous": bool(pn.get("continuous")),
        "page_number_gap_count": int(pn.get("gap_count") or 0),
        "page_number_duplicate_count": int(pn.get("duplicate_count") or 0),
        "page_number_missing_count": int(pn.get("missing_count") or 0),
        "page_number_out_of_sequence_count": int(pn.get("out_of_sequence_count") or 0),
        "page_number_total_mismatch_count": int(pn.get("total_mismatch_count") or 0),
        "page_number_sequences": pn.get("sequences", []),
        "orphan_heading_pages": _pages_with("pdf.orphan_heading"),
        "widow_top_pages": _pages_with("pdf.widow_line_top"),
        "orphan_bottom_pages": _pages_with("pdf.orphan_line_bottom"),
        "figure_caption_split_pages": _pages_with("pdf.figure_caption_split"),
        "figure_caption_missing_pages": _pages_with("pdf.figure_caption_missing"),
        "text_overlap_pages": _pages_with("pdf.text_overlap"),
        "text_overlap_pairs": int(sum(int(s.get("text_overlap_count") or 0) for s in pages_summaries)),
        "excessive_gap_pages": _pages_with("pdf.excessive_vertical_gap"),
        "excessive_whitespace_pages": _pages_with("pdf.excessive_whitespace"),
        "low_ppi_image_count": int(pf_info.get("low_ppi_image_count") or 0),
        "below_lineart_image_count": int(pf_info.get("below_lineart_image_count") or 0),
        "stretched_image_count": int(pf_info.get("stretched_image_count") or 0),
        "rasterized_pages": pf_info.get("rasterized_pages", []),
        "replacement_glyph_pages": search.get("replacement_glyph_pages", []),
        "missing_glyph_pages": search.get("missing_glyph_pages", []),
    }

    ps_info = page_size_info or {"width_mm": None, "height_mm": None, "consistent": True}

    result: dict[str, Any] = {
        "check": "pdf_layout_audit",
        "schema_version": "1.0",
        "path": str(path),
        "passed": bool(counts["ERROR"] == 0),
        "counts": counts,
        "rule_counts": rule_counts,
        "elapsed_seconds": round(time.perf_counter() - t0, 3),
        "page_count": len(pages_summaries),
        "page_size_mm": ps_info,
        "searchable": bool(search.get("searchable")),
        "text_layer_coverage": float(search.get("text_layer_coverage") or 0.0),
        "total_text_chars": total_text_chars,
        "total_images": int(total_images),
        "total_drawings": int(total_drawings),
        "total_figures": int(sum(int(s.get("figure_count") or 0) for s in pages_summaries)),
        "low_ppi_image_count": int(summary["low_ppi_image_count"]),
        "stretched_image_count": int(summary["stretched_image_count"]),
        "layout_profile": prof,
        "summary": summary,
        "findings": findings,
        "pages": pages_summaries,
        "images": pf_info.get("images", []),
        "fonts": pf_info.get("fonts", []),
        "fonts_summary": pf_info.get("fonts_summary", {}),
        "page_numbers": pn,
        "rendered_pages": rendered_list,
        "metadata": metadata or {},
    }
    if preflight_raw is not None:
        result["preflight"] = preflight_raw
    return result


# ---------------------------------------------------------------------------
# Public: comprehensive layout audit
# ---------------------------------------------------------------------------


def audit_pdf_layout(
    pdf_path: str | Path,
    render_dir: Optional[str | Path] = None,
    dpi: int = 150,
    min_ppi_photo: float = 300.0,
    min_ppi_lineart: float = 600.0,
    expected_margins_mm: Optional[dict[str, Any] | Sequence[float]] = None,
    *,
    edge_safety_mm: float = EDGE_SAFETY_MM,
    margin_tolerance_mm: float = DEFAULT_MARGIN_TOLERANCE_MM,
    gap_threshold_pt: Optional[float] = None,
    render_pages: Optional[Sequence[int]] = None,
) -> dict[str, Any]:
    """Run the complete page-by-page layout and print-quality audit on a PDF.

    Parameters
    ----------
    pdf_path:
        Source PDF path.
    render_dir:
        If provided, every page (or ``render_pages`` when given) is rendered to
        PNG inside this directory and the paths are returned in
        ``rendered_pages`` and per-page ``rendered_png`` fields for subsequent
        multimodal visual inspection.
    dpi:
        Rasterisation DPI used when ``render_dir`` is set (default 150).
    min_ppi_photo:
        Minimum acceptable effective PPI for photo-like raster images
        (default 300).
    min_ppi_lineart:
        Minimum acceptable effective PPI for line-art/chart raster images
        (default 600).
    expected_margins_mm:
        Optional expected content margins in millimetres, either a dict with
        ``top``/``bottom``/``left``/``right`` (and optional ``tolerance_mm``)
        or a 4-sequence ``(top, bottom, left, right)``. When omitted, only
        page-bound clipping and a 5 mm edge safety zone are checked.
    edge_safety_mm:
        Content intruding closer than this distance (mm) to any page edge is
        flagged as ``pdf.margin_overflow`` (default 5.0).
    margin_tolerance_mm:
        Default tolerance (mm) applied to ``expected_margins_mm`` checks
        (default 2.0).
    gap_threshold_pt:
        Optional override for the abnormal vertical gap threshold in points
        (default ``max(54, 3 * body_line_height)``).
    render_pages:
        Optional subset of 1-indexed pages to render when ``render_dir`` is
        given (used by the smoke test to avoid dumping every page). ``None``
        renders all pages.

    Returns
    -------
    dict
        Structured audit result with ``passed``, ``counts`` (ERROR/WARNING/
        REVIEW), ``findings`` (each with ``rule_id``, ``severity``, ``page``,
        ``message``, ``evidence``, ``suggested_fix``), per-page ``pages``
        summaries, ``images`` (effective PPI + aspect distortion), ``fonts``,
        ``page_numbers``, ``summary`` metrics, ``rendered_pages`` PNG paths and
        the integrated ``preflight`` report.
    """
    t0 = time.perf_counter()
    path = Path(pdf_path)
    findings: list[dict[str, Any]] = []
    rendered: list[dict[str, Any]] = []

    if not path.is_file():
        _add(findings, "pdf.not_found", "ERROR", None, f"PDF file not found: {path}", {"path": str(path)})
        return _finalize(path, findings, t0)
    try:
        size_bytes = int(path.stat().st_size)
    except OSError:
        size_bytes = 0
    if size_bytes == 0:
        _add(findings, "pdf.empty", "ERROR", None, f"PDF file is empty (0 bytes): {path}", {"path": str(path), "bytes": 0})
        return _finalize(path, findings, t0)

    pymupdf = _import_pymupdf()
    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:
        _add(
            findings,
            "pdf.open_failed",
            "ERROR",
            None,
            f"Failed to open PDF: {type(exc).__name__}: {exc}",
            {"path": str(path), "error": f"{type(exc).__name__}: {exc}"},
        )
        return _finalize(path, findings, t0)

    pages: list[dict[str, Any]] = []
    metadata: dict[str, Any] = {}
    page_size_info: dict[str, Any] = {"width_mm": None, "height_mm": None, "consistent": True}
    try:
        metadata = {str(k): v for k, v in (doc.metadata or {}).items() if isinstance(k, str)}
        page_count = int(doc.page_count)
        if page_count < 1:
            _add(findings, "pdf.no_pages", "ERROR", None, "PDF contains 0 pages", {"page_count": 0})
            return _finalize(path, findings, t0, metadata=metadata)
        for idx in range(page_count):
            page = doc[idx]
            pno = idx + 1
            W = float(page.rect.width)
            H = float(page.rect.height)
            lines = _extract_page_lines(page, pno)
            images = _extract_page_images(page)
            drawings = _extract_page_drawings(page)
            try:
                raw_text = page.get_text("text") or ""
            except Exception:
                raw_text = ""
            glyph_issues = _extract_glyph_issues(page)
            table_regions = _table_regions(drawings)
            pn = _extract_page_number(lines, W, H, table_regions)
            if pn is not None:
                line_index = pn.get("line_index")
                if isinstance(line_index, int) and 0 <= line_index < len(lines):
                    lines[line_index]["is_pagenum"] = True
            pages.append(
                {
                    "page": pno,
                    "width_pt": W,
                    "height_pt": H,
                    "width_mm": round(W * MM_PER_PT, 2),
                    "height_mm": round(H * MM_PER_PT, 2),
                    "lines": lines,
                    "images": images,
                    "image_count": len(images),
                    "drawings": drawings,
                    "drawing_count": len(drawings),
                    "table_regions": table_regions,
                    "raw_text": raw_text,
                    "text_chars": len(raw_text.strip()),
                    "glyph_issues": glyph_issues,
                    "box_runs": len(_TOFU_BOX_RUN_RE.findall(raw_text)),
                    "page_number": pn,
                    "blank": False,
                    "near_blank": False,
                    "is_toc": False,
                    "is_cover_like": False,
                    "figure_images": [],
                }
            )
    finally:
        try:
            doc.close()
        except Exception:
            pass

    # Page-size consistency
    if pages:
        base_w = pages[0]["width_mm"]
        base_h = pages[0]["height_mm"]
        consistent = True
        for p in pages[1:]:
            if abs(p["width_mm"] - base_w) > 0.5 or abs(p["height_mm"] - base_h) > 0.5:
                consistent = False
                _add(
                    findings,
                    "pdf.page_size_inconsistent",
                    "WARNING",
                    p["page"],
                    f"Page {p['page']} size {p['width_mm']}x{p['height_mm']} mm differs from page 1 size {base_w}x{base_h} mm",
                    {
                        "page": p["page"],
                        "width_mm": p["width_mm"],
                        "height_mm": p["height_mm"],
                        "reference_width_mm": base_w,
                        "reference_height_mm": base_h,
                    },
                )
        page_size_info = {"width_mm": base_w, "height_mm": base_h, "consistent": consistent}

    profile = _analyze_profile(pages)
    for p in pages:
        p["body_text_chars"] = sum(len(L["text"].strip()) for L in p["lines"] if not L["is_pagenum"])
        p["is_toc"] = _is_toc_page(p["lines"])
        p["is_cover_like"] = _is_cover_like(p, profile, len(pages))
        p["figure_images"] = [im for im in p["images"] if _is_figure_image(im, p["width_pt"], p["height_pt"])]

    # Per-page summary skeleton
    page_summaries: list[dict[str, Any]] = []
    for p in pages:
        pn = p["page_number"]
        page_summaries.append(
            {
                "page": p["page"],
                "width_mm": p["width_mm"],
                "height_mm": p["height_mm"],
                "text_chars": p["text_chars"],
                "body_text_chars": p["body_text_chars"],
                "image_count": p["image_count"],
                "drawing_count": p["drawing_count"],
                "figure_count": len(p["figure_images"]),
                "content_bbox_mm": None,
                "fill_ratio": 0.0,
                "page_number": pn["label"] if pn else None,
                "page_number_kind": pn["kind"] if pn else None,
                "page_number_value": pn["value"] if pn else None,
                "page_number_total": pn.get("total") if pn else None,
                "page_number_zone": pn["zone"] if pn else None,
                "heading_count": 0,
                "orphan_heading": False,
                "widow_top": False,
                "orphan_bottom": False,
                "figure_caption_split": False,
                "text_overlap_count": 0,
                "max_gap_pt": 0.0,
                "excessive_gap": False,
                "excessive_whitespace": False,
                "blank": False,
                "near_blank": False,
                "clipped_count": 0,
                "margin_overflow_count": 0,
                "margin_violation_count": 0,
                "replacement_glyphs": 0,
                "missing_glyphs": 0,
                "is_toc": p["is_toc"],
                "is_cover_like": p["is_cover_like"],
                "rendered_png": None,
                "severity_counts": {"ERROR": 0, "WARNING": 0, "REVIEW": 0},
                "findings_count": 0,
            }
        )

    # Integrate preflight_pdf (images PPI, fonts, rasterization)
    preflight_raw: Optional[dict[str, Any]] = None
    try:
        preflight_raw = preflight_pdf(path, min_ppi_photo=float(min_ppi_photo), min_ppi_lineart=float(min_ppi_lineart))
        preflight_info = _integrate_preflight(preflight_raw, findings, float(min_ppi_photo), float(min_ppi_lineart))
    except Exception as exc:  # pragma: no cover - defensive
        _add(
            findings,
            "pdf.preflight_failed",
            "WARNING",
            None,
            f"Integrated preflight_pdf failed: {type(exc).__name__}: {exc}",
            {"error": f"{type(exc).__name__}: {exc}"},
        )
        preflight_info = {
            "images": [],
            "fonts": [],
            "fonts_summary": {"total": 0, "embedded": 0, "not_embedded": [], "type3": [], "no_unicode": [], "names": []},
            "low_ppi_image_count": 0,
            "below_lineart_image_count": 0,
            "stretched_image_count": 0,
            "vector_drawings_total": sum(p["drawing_count"] for p in pages),
            "rasterized_pages": [],
            "preflight_passed": False,
            "preflight_counts": {},
        }

    # Run page-level checks
    _check_blank_pages(pages, page_summaries, findings)
    _check_margins(pages, page_summaries, findings, expected_margins_mm, float(edge_safety_mm), float(margin_tolerance_mm))
    pn_info = _evaluate_page_numbers(pages, findings)
    _check_headings(pages, page_summaries, findings, profile)
    _check_widow_orphan(pages, page_summaries, findings, profile)
    _check_figures(pages, page_summaries, findings, profile)
    _check_text_overlap(pages, page_summaries, findings)
    _check_whitespace(pages, page_summaries, findings, profile, gap_threshold_pt)
    search_info = _check_fonts_glyphs_searchability(
        pages,
        page_summaries,
        findings,
        preflight_info.get("fonts", []),
        total_images=sum(p["image_count"] for p in pages),
        total_drawings=sum(p["drawing_count"] for p in pages),
    )

    # Optional page rendering for multimodal visual inspection
    if render_dir is not None:
        try:
            rendered = render_pdf_pages(path, render_dir, dpi=dpi, pages=render_pages)
        except Exception as exc:
            rendered = []
            _add(
                findings,
                "pdf.render_failed",
                "WARNING",
                None,
                f"Failed to render PDF pages to PNG: {type(exc).__name__}: {exc}",
                {"render_dir": str(render_dir), "dpi": dpi, "error": f"{type(exc).__name__}: {exc}"},
            )

    return _finalize(
        path,
        findings,
        t0,
        page_summaries=page_summaries,
        pn_info=pn_info,
        preflight_info=preflight_info,
        preflight_raw=preflight_raw,
        search_info=search_info,
        profile=profile,
        rendered=rendered,
        metadata=metadata,
        page_size_info=page_size_info,
    )
