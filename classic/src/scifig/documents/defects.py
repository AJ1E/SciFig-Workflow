"""Independent defect detectors for the SciFig v3.1 negative-sample suite.

These detectors complement :mod:`scifig.documents.compliance`,
:mod:`scifig.documents.pdf_review`, :mod:`scifig.documents.doc_diff`,
:mod:`scifig.documents.equations` and :mod:`scifig.documents.citations` for
defect classes that the existing modules do not reliably catch:

* :func:`detect_table_cross_page` -- a table that continues at the top of the
  next page without repeating its header row (``defect.table_cross_page_header_missing``).
* :func:`detect_missing_cjk_font` -- a PDF page whose text was drawn with a
  non-CJK font, silently turning CJK source text into long runs of ``?``
  (``defect.missing_cjk_font``).

Both functions are read-only, deterministic and return structured findings in
the same shape as :func:`scifig.documents.pdf_review.audit_pdf_layout`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

__all__ = ["detect_table_cross_page", "detect_missing_cjk_font"]


def _import_pymupdf():
    try:  # pragma: no cover - import style depends on environment
        import pymupdf as fitz  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore  # noqa: PLC0415
    return fitz


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).replace("\xa0", " ")).strip()


def _finding(
    rule_id: str,
    severity: str,
    page: int | None,
    message: str,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "rule_id": rule_id,
        "severity": severity,
        "page": page,
        "message": message,
        "evidence": evidence or {},
    }


# --------------------------------------------------------------------------- #
# PDF geometry helpers
# --------------------------------------------------------------------------- #


def _horizontal_table_lines(page: Any) -> list[tuple[float, float, float, float]]:
    """Return horizontal drawing segments that can be table rules."""
    out: list[tuple[float, float, float, float]] = []
    try:
        drawings = page.get_drawings() or []
    except Exception:
        return out
    for item in drawings:
        rect = item.get("rect")
        if rect is None:
            continue
        x0, y0, x1, y1 = float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1)
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        width = x1 - x0
        height = y1 - y0
        # A rule is much wider than it is tall. Diagonal/path bboxes are skipped.
        if width >= 40.0 and height <= 2.5:
            out.append((x0, y0, x1, y1))
    return out


def _cluster_table_bands(
    segments: Sequence[tuple[float, float, float, float]],
) -> list[dict[str, float]]:
    """Cluster horizontal rules into table-like bands (>=3 aligned rules)."""
    bands: list[dict[str, float]] = []
    for x0, y0, x1, y1 in sorted(segments, key=lambda s: (s[1], s[0])):
        width = x1 - x0
        if width <= 0:
            continue
        placed = False
        for band in bands:
            overlap = min(x1, band["x1"]) - max(x0, band["x0"])
            min_width = min(width, band["x1"] - band["x0"])
            vertical_gap = max(0.0, y0 - band["y1"], band["y0"] - y1)
            if min_width > 0 and overlap >= 0.55 * min_width and vertical_gap <= 36.0:
                band["x0"] = min(band["x0"], x0)
                band["x1"] = max(band["x1"], x1)
                band["y0"] = min(band["y0"], y0)
                band["y1"] = max(band["y1"], y1)
                band["rule_count"] += 1
                placed = True
                break
        if not placed:
            bands.append(
                {
                    "x0": x0,
                    "y0": y0,
                    "x1": x1,
                    "y1": y1,
                    "rule_count": 1.0,
                }
            )
    return [
        band
        for band in bands
        if band["rule_count"] >= 3 and (band["x1"] - band["x0"]) >= 80.0
    ]


def _band_text_rows(page: Any, band: dict[str, float]) -> list[dict[str, Any]]:
    """Return text rows (top to bottom) that fall inside a table band."""
    try:
        words = page.get_text("words") or []
    except Exception:
        words = []
    selected: list[dict[str, Any]] = []
    for word in words:
        if len(word) < 5:
            continue
        x0, y0, x1, y1, text = float(word[0]), float(word[1]), float(word[2]), float(word[3]), str(word[4])
        if not text.strip():
            continue
        xc = (x0 + x1) / 2.0
        yc = (y0 + y1) / 2.0
        if not (band["x0"] - 4.0 <= xc <= band["x1"] + 4.0):
            continue
        if not (band["y0"] - 1.0 <= yc <= band["y1"] + 1.0):
            continue
        selected.append({"x0": x0, "xc": xc, "yc": yc, "text": text})
    selected.sort(key=lambda item: (item["yc"], item["x0"]))
    rows: list[dict[str, Any]] = []
    for word in selected:
        if rows and abs(word["yc"] - rows[-1]["yc"]) <= 4.0:
            rows[-1]["words"].append(word)
            rows[-1]["yc"] = sum(w["yc"] for w in rows[-1]["words"]) / len(rows[-1]["words"])
        else:
            rows.append({"yc": word["yc"], "words": [word]})
    out: list[dict[str, Any]] = []
    for row in rows:
        words_sorted = sorted(row["words"], key=lambda w: w["x0"])
        out.append(
            {
                "yc": round(row["yc"], 1),
                "text": _norm_text(" ".join(w["text"] for w in words_sorted)),
            }
        )
    out.sort(key=lambda item: item["yc"])
    return out


def _tokens(text: str) -> list[str]:
    return [tok.lower() for tok in re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", text)]


def _header_repeated(header: str, continuation_first_row: str) -> bool:
    header_norm = _norm_text(header).lower()
    cont_norm = _norm_text(continuation_first_row).lower()
    if not header_norm or not cont_norm:
        return False
    if header_norm == cont_norm:
        return True
    header_tokens = _tokens(header)
    cont_tokens = set(_tokens(continuation_first_row))
    if not header_tokens or not cont_tokens:
        return False
    return set(header_tokens).issubset(cont_tokens)


# --------------------------------------------------------------------------- #
# Public detector: table crossing a page boundary without a repeated header
# --------------------------------------------------------------------------- #


def detect_table_cross_page(pdf_path: str | Path) -> dict[str, Any]:
    """Detect tables that cross a page boundary without repeating the header row.

    Heuristic: a table-like cluster of >=3 horizontal rules on page *p* ends in
    the bottom 22% of the page, and a similarly-wide table cluster starts in the
    top 22% of page *p+1*. The first text row of the page-*p* band is treated as
    the header; if it is absent from the first text row of the continuation
    band, the continuation is reported as missing its repeated header.

    Known limitations: two unrelated tables that happen to sit at the bottom of
    one page and the top of the next with matching horizontal extents can be
    mistaken for a split table; vertically ruled-only tables without horizontal
    rules are not detected. This is documented as a heuristic in the v3.1
    defect report, not a proof of Word's runtime pagination.
    """
    path = Path(pdf_path)
    result: dict[str, Any] = {
        "check": "defect_table_cross_page",
        "path": str(path),
        "passed": True,
        "counts": {"critical": 0, "warning": 0},
        "findings": [],
        "summary": {
            "pages_scanned": 0,
            "table_bands": 0,
            "split_tables_without_repeated_header": 0,
        },
    }
    if not path.is_file():
        finding = _finding("defect.pdf_not_found", "critical", None, f"PDF not found: {path}")
        result["findings"].append(finding)
        result["counts"]["critical"] += 1
        result["passed"] = False
        return result
    fitz = _import_pymupdf()
    try:
        doc = fitz.open(str(path))
    except Exception as exc:  # pragma: no cover - defensive
        finding = _finding(
            "defect.pdf_open_failed",
            "critical",
            None,
            f"Could not open PDF: {type(exc).__name__}: {exc}",
        )
        result["findings"].append(finding)
        result["counts"]["critical"] += 1
        result["passed"] = False
        return result

    try:
        pages: list[dict[str, Any]] = []
        for index in range(doc.page_count):
            page = doc[index]
            bands = _cluster_table_bands(_horizontal_table_lines(page))
            for band in bands:
                band["rows"] = _band_text_rows(page, band)
            pages.append(
                {
                    "page": index + 1,
                    "width": float(page.rect.width),
                    "height": float(page.rect.height),
                    "bands": bands,
                }
            )
        result["summary"]["pages_scanned"] = len(pages)
        result["summary"]["table_bands"] = sum(len(p["bands"]) for p in pages)

        for current, nxt in zip(pages, pages[1:]):
            height = current["height"]
            next_height = nxt["height"]
            for band in current["bands"]:
                if band["y1"] < 0.78 * height:
                    continue
                for next_band in nxt["bands"]:
                    if next_band["y0"] > 0.22 * next_height:
                        continue
                    if abs(next_band["x0"] - band["x0"]) > 25.0:
                        continue
                    if abs(next_band["x1"] - band["x1"]) > 25.0:
                        continue
                    rows = band.get("rows") or []
                    next_rows = next_band.get("rows") or []
                    header = rows[0]["text"] if rows else ""
                    cont_first = next_rows[0]["text"] if next_rows else ""
                    if _header_repeated(header, cont_first):
                        continue
                    result["summary"]["split_tables_without_repeated_header"] += 1
                    result["findings"].append(
                        _finding(
                            "defect.table_cross_page_header_missing",
                            "warning",
                            current["page"],
                            (
                                f"Table on page {current['page']} continues at the top of page "
                                f"{nxt['page']} without repeating its header row"
                            ),
                            {
                                "page": current["page"],
                                "continuation_page": nxt["page"],
                                "header_row": header,
                                "continuation_first_row": cont_first,
                                "page_band_bottom_ratio": round(band["y1"] / height, 3),
                                "continuation_top_ratio": round(next_band["y0"] / next_height, 3),
                                "column_extent_pt": [round(band["x0"], 1), round(band["x1"], 1)],
                                "rows_on_origin_page": len(rows),
                                "rows_on_continuation_page": len(next_rows),
                            },
                        )
                    )
                    result["counts"]["warning"] += 1
    finally:
        try:
            doc.close()
        except Exception:
            pass

    result["passed"] = not result["findings"]
    return result


# --------------------------------------------------------------------------- #
# Public detector: missing CJK font rendered as question-mark runs
# --------------------------------------------------------------------------- #

_QMARK_RUN_RE = re.compile(r"[?？]{4,}")
_REPLACEMENT_RUN_RE = re.compile(r"\ufffd+")
_NUL_RUN_RE = re.compile(r"\x00{4,}")
_TOFU_RUN_RE = re.compile(r"[\u25a1\u25a0\u2610]{3,}")


def detect_missing_cjk_font(pdf_path: str | Path) -> dict[str, Any]:
    """Detect missing CJK font by long runs of ``?`` / replacement glyphs.

    When CJK text is drawn with an embedded Latin-only font (for example Arial
    or Times New Roman), PDF text extraction commonly yields ``?`` for every
    missing glyph. The existing pdf_review checks catch U+FFFD and glyph-id 0
    (.notdef), but an embedded Latin font encoding every missing character as
    U+003F passes silently. This detector flags contiguous runs of >=4 ``?``
    (also U+FFFD or tofu boxes), with page font names as supporting evidence.

    Known limitation: a legitimate English question/placeholder string such as
    ``?????`` can also match; the finding is therefore a deterministic heuristic
    requiring human confirmation when the source text is not known.
    """
    path = Path(pdf_path)
    result: dict[str, Any] = {
        "check": "defect_missing_cjk_font",
        "path": str(path),
        "passed": True,
        "counts": {"critical": 0, "warning": 0},
        "findings": [],
        "summary": {"pages_scanned": 0, "suspicious_runs": 0},
    }
    if not path.is_file():
        result["findings"].append(_finding("defect.pdf_not_found", "critical", None, f"PDF not found: {path}"))
        result["counts"]["critical"] += 1
        result["passed"] = False
        return result
    fitz = _import_pymupdf()
    try:
        doc = fitz.open(str(path))
    except Exception as exc:  # pragma: no cover - defensive
        result["findings"].append(
            _finding("defect.pdf_open_failed", "critical", None, f"Could not open PDF: {type(exc).__name__}: {exc}")
        )
        result["counts"]["critical"] += 1
        result["passed"] = False
        return result

    try:
        result["summary"]["pages_scanned"] = doc.page_count
        for index in range(doc.page_count):
            page = doc[index]
            try:
                raw = page.get_text("text") or ""
            except Exception:
                raw = ""
            try:
                font_names = sorted(
                    {
                        str(font[3])
                        for font in (page.get_fonts(full=True) or [])
                        if len(font) > 3 and font[3]
                    }
                )
            except Exception:
                font_names = []
            for regex, kind in (
                (_QMARK_RUN_RE, "question_mark_run"),
                (_REPLACEMENT_RUN_RE, "replacement_char_run"),
                (_NUL_RUN_RE, "null_char_run"),
                (_TOFU_RUN_RE, "tofu_box_run"),
            ):
                for match in regex.finditer(raw):
                    sample = match.group(0)
                    start = max(0, match.start() - 18)
                    end = min(len(raw), match.end() + 18)
                    context = _norm_text(raw[start:end])
                    preview = (
                        repr(sample[:80])
                        if kind == "null_char_run"
                        else sample[:80]
                    )
                    result["summary"]["suspicious_runs"] += 1
                    result["findings"].append(
                        _finding(
                            "defect.missing_cjk_font",
                            "critical",
                            index + 1,
                            (
                                f"Page {index + 1}: {kind} of length {len(sample)} suggests missing "
                                f"CJK glyphs/font substitution in embedded font(s) {font_names or ['unknown']}"
                            ),
                            {
                                "page": index + 1,
                                "kind": kind,
                                "run_length": len(sample),
                                "sample": preview,
                                "context": context,
                                "page_fonts": font_names,
                            },
                        )
                    )
                    result["counts"]["critical"] += 1

            # Some PDF writers encode missing glyphs as U+FFFD or glyph id 0
            # (.notdef) without leaving a literal run in extracted text.
            bad_glyphs = 0
            try:
                for span in page.get_texttrace() or []:
                    for ch in span.get("chars", ()) or ():
                        if len(ch) >= 2 and (int(ch[1] or 0) == 0 or int(ch[0]) == 0xFFFD):
                            bad_glyphs += 1
            except Exception:
                bad_glyphs = 0
            if bad_glyphs >= 4 and not any(
                f["page"] == index + 1 for f in result["findings"]
            ):
                result["summary"]["suspicious_runs"] += 1
                result["findings"].append(
                    _finding(
                        "defect.missing_cjk_font",
                        "critical",
                        index + 1,
                        (
                            f"Page {index + 1}: {bad_glyphs} character(s) map to glyph id 0 / U+FFFD "
                            f"in embedded font(s) {font_names or ['unknown']}; CJK glyphs are missing"
                        ),
                        {
                            "page": index + 1,
                            "kind": "notdef_glyph_trace",
                            "run_length": bad_glyphs,
                            "sample": "",
                            "context": "",
                            "page_fonts": font_names,
                        },
                    )
                )
                result["counts"]["critical"] += 1
    finally:
        try:
            doc.close()
        except Exception:
            pass

    result["passed"] = not result["findings"]
    return result
