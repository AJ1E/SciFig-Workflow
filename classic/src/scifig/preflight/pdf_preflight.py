"""Deterministic PDF quality preflight using PyMuPDF and optional Poppler.

Audits both single-figure PDFs and full multi-page manuscript PDFs for:
- Physical page dimensions in millimetres (plus optional expected-width check)
- True effective PPI of every embedded raster image (``source_px / displayed_in``)
- Vector drawing count vs raster image count per page (unexpected rasterization)
- Font embedding (``emb=yes``), Type 3 prohibition, CJK missing glyphs (``\\ufffd``),
  and text searchability.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

__all__ = ["find_poppler_tool", "preflight_pdf"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")


def _finding(
    fid: str,
    severity: str,
    message: str,
    *,
    location: Optional[dict[str, Any]] = None,
    metrics: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    sev = str(severity).upper()
    if sev not in SEVERITIES:
        raise ValueError(f"Invalid severity {severity!r}")
    return {
        "id": fid,
        "severity": sev,
        "source": "pdf_preflight",
        "message": message,
        "location": location or {},
        "metrics": metrics or {},
    }


def find_poppler_tool(name: str) -> Optional[str]:
    """Locate a Poppler CLI binary (``pdffonts`` or ``pdfimages``) on PATH or WinGet."""
    for cand_name in (name, f"{name}.exe"):
        found = shutil.which(cand_name)
        if found:
            return found
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        pkg_root = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if pkg_root.is_dir():
            for pkg in pkg_root.glob("oschwartz10612.Poppler*"):
                for exe in pkg.rglob(f"{name}.exe"):
                    if exe.is_file():
                        return str(exe)
    return None


def _run_pdffonts(pdf_path: Path) -> dict[str, Any]:
    exe = find_poppler_tool("pdffonts")
    out: dict[str, Any] = {"available": bool(exe), "path": exe, "ok": False, "fonts": [], "error": None}
    if not exe:
        return out
    try:
        proc = subprocess.run(
            [exe, str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        out["ok"] = proc.returncode == 0
        raw = proc.stdout or ""
        pattern = re.compile(
            r"^\s*(?P<name>.+?)\s+"
            r"(?P<type>Type 3|Type 1C \(OT\)|Type 1C|Type 1|TrueType|CID TrueType|CID Type 0C|CID Type 0|Type 0)\s+"
            r"(?P<enc>\S+)\s+"
            r"(?P<emb>yes|no)\s+"
            r"(?P<sub>yes|no)\s+"
            r"(?P<uni>yes|no)\s+"
            r"(?P<obj>\d+)"
        )
        fonts: list[dict[str, Any]] = []
        for line in raw.splitlines():
            m = pattern.match(line)
            if m:
                fonts.append(
                    {
                        "name": m.group("name").strip(),
                        "type": m.group("type"),
                        "encoding": m.group("enc"),
                        "embedded": m.group("emb") == "yes",
                        "subset": m.group("sub") == "yes",
                        "unicode": m.group("uni") == "yes",
                        "is_type3": m.group("type") == "Type 3",
                    }
                )
        out["fonts"] = fonts
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def _run_pdfimages_list(pdf_path: Path) -> dict[str, Any]:
    exe = find_poppler_tool("pdfimages")
    out: dict[str, Any] = {"available": bool(exe), "path": exe, "ok": False, "images": [], "error": None}
    if not exe:
        return out
    try:
        proc = subprocess.run(
            [exe, "-list", str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        out["ok"] = proc.returncode == 0
        rows: list[dict[str, Any]] = []
        for line in (proc.stdout or "").splitlines():
            parts = line.split()
            # page num type width height color comp bpc enc interp object ID x-ppi y-ppi size ratio
            if len(parts) >= 14 and parts[0].isdigit() and parts[1].isdigit():
                try:
                    rows.append(
                        {
                            "page": int(parts[0]),
                            "num": int(parts[1]),
                            "type": parts[2],
                            "width_px": int(parts[3]),
                            "height_px": int(parts[4]),
                            "color": parts[5],
                            "comp": int(parts[6]),
                            "bpc": int(parts[7]),
                            "enc": parts[8],
                            "x_ppi": float(parts[12]),
                            "y_ppi": float(parts[13]),
                        }
                    )
                except ValueError:
                    continue
        out["images"] = rows
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def preflight_pdf(
    pdf_path: str | Path,
    *,
    min_ppi_photo: float = 300.0,
    min_ppi_lineart: float = 600.0,
    expected_width_mm: Optional[float] = None,
    width_tolerance_mm: float = 2.0,
) -> dict[str, Any]:
    """Audit a single-figure or multi-page PDF via PyMuPDF + optional Poppler."""
    path = Path(pdf_path)
    findings: list[dict[str, Any]] = []

    if not path.is_file():
        findings.append(_finding("pdf.not_found", "ERROR", f"PDF file not found: {path}"))
        return _summarize(path, findings)

    size_bytes = path.stat().st_size
    if size_bytes == 0:
        findings.append(_finding("pdf.empty", "ERROR", f"PDF file is empty (0 bytes): {path}"))
        return _summarize(path, findings)

    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore

    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        findings.append(_finding("pdf.open_failed", "ERROR", f"Failed to open PDF: {type(exc).__name__}: {exc}"))
        return _summarize(path, findings)

    pages_report: list[dict[str, Any]] = []
    images_report: list[dict[str, Any]] = []
    fitz_fonts: list[dict[str, Any]] = []
    seen_font_keys: set[tuple[Any, ...]] = set()
    total_drawings = 0
    total_text_chars = 0
    replacement_glyph_pages: list[int] = []

    try:
        page_count = int(doc.page_count)
        if page_count < 1:
            findings.append(_finding("pdf.no_pages", "ERROR", "PDF contains 0 pages"))
            return _summarize(path, findings)

        metadata = dict(doc.metadata or {})

        for pno in range(page_count):
            page = doc[pno]
            rect = page.rect
            w_pt = float(rect.width)
            h_pt = float(rect.height)
            w_mm = round(w_pt / 72.0 * 25.4, 2)
            h_mm = round(h_pt / 72.0 * 25.4, 2)

            if pno == 0 and expected_width_mm is not None:
                diff_mm = abs(w_mm - float(expected_width_mm))
                if diff_mm > float(width_tolerance_mm):
                    findings.append(
                        _finding(
                            "pdf.width_mismatch",
                            "ERROR",
                            f"PDF page 1 width {w_mm:.2f} mm differs from expected {float(expected_width_mm):.2f} mm (±{width_tolerance_mm:.2f} mm)",
                            location={"page": 1},
                            metrics={"measured_mm": w_mm, "expected_mm": float(expected_width_mm), "diff_mm": round(diff_mm, 2)},
                        )
                    )

            drawings = page.get_drawings()
            drawing_count = len(drawings)
            total_drawings += drawing_count

            page_text = page.get_text("text") or ""
            stripped_text = page_text.strip()
            text_chars = len(stripped_text)
            total_text_chars += text_chars

            bad_glyphs = page_text.count("\ufffd")
            if bad_glyphs > 0:
                replacement_glyph_pages.append(pno + 1)
                findings.append(
                    _finding(
                        "pdf.replacement_glyph",
                        "ERROR",
                        f"Page {pno + 1} contains {bad_glyphs} Unicode replacement glyph(s) (U+FFFD), indicating broken/missing font encoding",
                        location={"page": pno + 1},
                        metrics={"count": bad_glyphs},
                    )
                )

            # Embedded raster images & TRUE effective PPI
            raw_infos = page.get_image_info(xrefs=True)
            seen_img_placements: set[tuple[int, float, float, float, float]] = set()
            page_images: list[dict[str, Any]] = []
            for info in raw_infos:
                xref = int(info.get("xref") or 0)
                bbox = info.get("bbox") or (0, 0, 0, 0)
                placement_key = (
                    xref,
                    round(float(bbox[0]), 2),
                    round(float(bbox[1]), 2),
                    round(float(bbox[2]), 2),
                    round(float(bbox[3]), 2),
                )
                if placement_key in seen_img_placements:
                    continue
                seen_img_placements.add(placement_key)

                src_w = int(info.get("width") or 0)
                src_h = int(info.get("height") or 0)
                disp_w_pt = max(float(bbox[2]) - float(bbox[0]), 0.0)
                disp_h_pt = max(float(bbox[3]) - float(bbox[1]), 0.0)
                disp_w_mm = round(disp_w_pt / 72.0 * 25.4, 2)
                disp_h_mm = round(disp_h_pt / 72.0 * 25.4, 2)
                disp_w_in = disp_w_pt / 72.0
                disp_h_in = disp_h_pt / 72.0

                ppi_x = (src_w / disp_w_in) if disp_w_in > 1e-6 else 0.0
                ppi_y = (src_h / disp_h_in) if disp_h_in > 1e-6 else 0.0
                effective_ppi = min(ppi_x, ppi_y) if (ppi_x > 0 and ppi_y > 0) else 0.0

                img_ext = None
                img_bytes = None
                if xref > 0:
                    try:
                        extracted = doc.extract_image(xref)
                        if isinstance(extracted, dict):
                            img_ext = extracted.get("ext")
                            raw_b = extracted.get("image")
                            img_bytes = len(raw_b) if raw_b is not None else None
                    except Exception:
                        pass

                cs_name = info.get("cs-name") or ""
                bpc = info.get("bpc")
                img_rec = {
                    "page": pno + 1,
                    "xref": xref,
                    "source_px": [src_w, src_h],
                    "displayed_mm": [disp_w_mm, disp_h_mm],
                    "displayed_pt": [round(disp_w_pt, 2), round(disp_h_pt, 2)],
                    "ppi_x": round(ppi_x, 1),
                    "ppi_y": round(ppi_y, 1),
                    "effective_ppi": round(effective_ppi, 1),
                    "colorspace": cs_name,
                    "bpc": bpc,
                    "ext": img_ext,
                    "bytes": img_bytes,
                }
                page_images.append(img_rec)
                images_report.append(img_rec)

                # Evaluate effective PPI (only ignore tiny 1-2 mm decorative spacer pixels)
                if disp_w_mm >= 5.0 and disp_h_mm >= 5.0:
                    if effective_ppi < min_ppi_photo:
                        findings.append(
                            _finding(
                                "pdf.low_effective_ppi",
                                "ERROR",
                                f"Page {pno + 1} image (xref={xref}, {disp_w_mm}x{disp_h_mm} mm) effective PPI is {effective_ppi:.1f} (< {min_ppi_photo:.0f} photo floor; source={src_w}x{src_h} px)",
                                location={"page": pno + 1, "xref": xref},
                                metrics={"effective_ppi": round(effective_ppi, 1), "min_ppi_photo": min_ppi_photo, "source_px": [src_w, src_h], "displayed_mm": [disp_w_mm, disp_h_mm]},
                            )
                        )
                    elif effective_ppi < min_ppi_lineart:
                        findings.append(
                            _finding(
                                "pdf.below_lineart_ppi",
                                "WARNING",
                                f"Page {pno + 1} image (xref={xref}, {disp_w_mm}x{disp_h_mm} mm) effective PPI is {effective_ppi:.1f} (< {min_ppi_lineart:.0f} line-art floor; acceptable only if photo)",
                                location={"page": pno + 1, "xref": xref},
                                metrics={"effective_ppi": round(effective_ppi, 1), "min_ppi_lineart": min_ppi_lineart, "source_px": [src_w, src_h], "displayed_mm": [disp_w_mm, disp_h_mm]},
                            )
                        )

                    if ppi_x > 0 and ppi_y > 0:
                        aspect_ratio_distortion = max(ppi_x / ppi_y, ppi_y / ppi_x)
                        if aspect_ratio_distortion > 1.05:
                            findings.append(
                                _finding(
                                    "pdf.image_stretched",
                                    "WARNING",
                                    f"Page {pno + 1} image (xref={xref}) has non-uniform aspect scaling (ppi_x={ppi_x:.1f} vs ppi_y={ppi_y:.1f})",
                                    location={"page": pno + 1, "xref": xref},
                                    metrics={"ppi_x": round(ppi_x, 1), "ppi_y": round(ppi_y, 1), "distortion": round(aspect_ratio_distortion, 3)},
                                )
                            )

                    if img_ext and img_ext.lower() in ("jpg", "jpeg"):
                        findings.append(
                            _finding(
                                "pdf.lossy_jpeg_image",
                                "WARNING",
                                f"Page {pno + 1} image (xref={xref}) uses lossy JPEG compression; use lossless PNG/Flate or vector PDF/SVG for plots",
                                location={"page": pno + 1, "xref": xref},
                                metrics={"ext": img_ext},
                            )
                        )

            # Vector vs raster ratio check per page
            if page_count == 1 and page_images and drawing_count <= 2 and text_chars == 0:
                findings.append(
                    _finding(
                        "pdf.unexpected_rasterization",
                        "WARNING",
                        f"Single-figure PDF contains {len(page_images)} raster image(s) with {drawing_count} vector drawings and 0 searchable text chars (plot appears rasterized)",
                        location={"page": 1},
                        metrics={"image_count": len(page_images), "drawing_count": drawing_count, "text_chars": text_chars},
                    )
                )
            elif page_count > 1:
                large_imgs = [im for im in page_images if im["displayed_mm"][0] >= 50.0 and im["displayed_mm"][1] >= 35.0]
                if large_imgs and drawing_count <= 5:
                    findings.append(
                        _finding(
                            "pdf.page_rasterized_figures",
                            "REVIEW",
                            f"Page {pno + 1} embeds {len(large_imgs)} figure-sized raster image(s) with minimal vector drawings ({drawing_count}); verify whether plots should be vector",
                            location={"page": pno + 1},
                            metrics={"large_image_count": len(large_imgs), "drawing_count": drawing_count},
                        )
                    )

            # Fonts on page
            for f in page.get_fonts(full=True):
                xref = f[0] if len(f) > 0 else 0
                ext = f[1] if len(f) > 1 else ""
                ftype = f[2] if len(f) > 2 else ""
                basefont = f[3] if len(f) > 3 else ""
                name = f[4] if len(f) > 4 else ""
                encoding = f[5] if len(f) > 5 else ""
                key = (xref, basefont, ftype)
                if key in seen_font_keys:
                    continue
                seen_font_keys.add(key)
                is_type3 = str(ftype).replace(" ", "").lower() == "type3"
                embedded = (not is_type3) and str(ext).lower() not in ("", "n/a") and xref not in (0, None)
                fitz_fonts.append(
                    {
                        "xref": xref,
                        "ext": ext,
                        "type": ftype,
                        "basefont": basefont,
                        "name": name,
                        "encoding": encoding,
                        "embedded": bool(embedded),
                        "is_type3": bool(is_type3),
                    }
                )

            pages_report.append(
                {
                    "page": pno + 1,
                    "width_pt": round(w_pt, 2),
                    "height_pt": round(h_pt, 2),
                    "width_mm": w_mm,
                    "height_mm": h_mm,
                    "drawing_count": drawing_count,
                    "image_count": len(page_images),
                    "text_chars": text_chars,
                }
            )
    finally:
        try:
            doc.close()
        except Exception:
            pass

    # Cross-check fonts with Poppler pdffonts when available
    pdffonts_res = _run_pdffonts(path)
    pdfimages_res = _run_pdfimages_list(path)

    fonts_to_audit = pdffonts_res["fonts"] if (pdffonts_res["available"] and pdffonts_res["ok"] and pdffonts_res["fonts"]) else fitz_fonts
    type3_names: list[str] = []
    non_emb_names: list[str] = []
    no_unicode_names: list[str] = []
    for f in fonts_to_audit:
        fname = f.get("name") or f.get("basefont") or "unknown"
        if f.get("is_type3"):
            type3_names.append(fname)
        elif not f.get("embedded"):
            non_emb_names.append(fname)
        if f.get("unicode") is False:
            no_unicode_names.append(fname)

    if type3_names:
        findings.append(
            _finding(
                "pdf.type3_fonts",
                "ERROR",
                f"PDF contains forbidden Type 3 bitmap font(s): {sorted(set(type3_names))}",
                metrics={"type3_fonts": sorted(set(type3_names))},
            )
        )
    if non_emb_names:
        findings.append(
            _finding(
                "pdf.unembedded_fonts",
                "ERROR",
                f"PDF contains non-embedded font(s): {sorted(set(non_emb_names))}",
                metrics={"unembedded_fonts": sorted(set(non_emb_names))},
            )
        )
    if no_unicode_names and total_text_chars > 0:
        # Only a REVIEW note if some WinAnsi/custom fonts lack ToUnicode maps
        findings.append(
            _finding(
                "pdf.font_missing_tounicode",
                "REVIEW",
                f"{len(set(no_unicode_names))} font(s) lack ToUnicode CMap (e.g. {sorted(set(no_unicode_names))[:3]}); verify copy-paste/searchability if needed",
                metrics={"fonts": sorted(set(no_unicode_names))},
            )
        )

    if total_text_chars == 0 and fitz_fonts == [] and images_report:
        findings.append(
            _finding(
                "pdf.not_searchable",
                "REVIEW",
                "PDF has 0 extractable text characters (text is outlined or rasterized)",
                metrics={"total_text_chars": 0},
            )
        )

    return _summarize(
        path,
        findings,
        extra={
            "bytes": size_bytes,
            "page_count": len(pages_report),
            "metadata": metadata,
            "pages": pages_report,
            "images": images_report,
            "image_count": len(images_report),
            "total_drawings": total_drawings,
            "total_text_chars": total_text_chars,
            "fonts": fonts_to_audit,
            "fitz_fonts": fitz_fonts,
            "pdffonts": pdffonts_res,
            "pdfimages": pdfimages_res,
            "replacement_glyph_pages": replacement_glyph_pages,
        },
    )


def _summarize(path: Path, findings: list[dict[str, Any]], *, extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    out: dict[str, Any] = {
        "check": "pdf_preflight",
        "path": str(path),
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "findings": findings,
    }
    if extra:
        out.update(extra)
    return out
