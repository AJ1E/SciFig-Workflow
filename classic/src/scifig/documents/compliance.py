"""SciFig v3.1 — Document compliance checking and safe auto-fix.

Two entry points:

* :func:`check_document_compliance` — checks **every** rule expressed by a
  formatting profile against a real ``.docx`` (and an optional rendered
  ``.pdf``), emitting one structured record per rule.
* :func:`autofix_docx_compliance` — applies formatting-only repairs to a
  **copy** of the document (never the source), re-verifies, and proves content
  integrity with :mod:`scifig.documents.doc_diff`.

Check record contract
---------------------
``rule_id``, ``requirement``, ``actual``, ``status``, ``page_or_location``,
``evidence``, ``suggested_fix``, ``recheck_status``.

``status`` is one of ``auto_pass`` / ``visual_pass`` / ``fail`` /
``cannot_auto_verify`` / ``needs_user_confirm``.

Academic-integrity rules
------------------------
* The auto-fixer **never** overwrites the source document.
* It only touches formatting (styles, page setup, paragraph/run formatting,
  ``keepNext``, table widths, redundant empty paragraphs).
* Text, numbers, tables, equations, images, comments, bookmarks and
  Zotero/EndNote fields are never edited; the returned report includes a
  content-integrity diff proving it.
"""

from __future__ import annotations

import datetime as _dt
import logging
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from lxml import etree

from . import profile_schema as _ps
from . import template_extractor as _te

LOGGER = logging.getLogger("scifig.documents.compliance")

__all__ = [
    "check_document_compliance",
    "autofix_docx_compliance",
    "CHECK_STATUSES",
    "MAX_CONSECUTIVE_EMPTY_PARAGRAPHS",
]

CHECK_STATUSES = (
    "auto_pass",
    "visual_pass",
    "fail",
    "cannot_auto_verify",
    "needs_user_confirm",
)

MAX_CONSECUTIVE_EMPTY_PARAGRAPHS = 1

_W = _te.W
_M = _te.M


def _q(tag: str) -> str:
    return _te._q(tag)


def _record(
    rule_id: str,
    requirement: Any,
    actual: Any,
    status: str,
    *,
    location: str | None = None,
    evidence: str | None = None,
    fix: str | None = None,
) -> dict[str, Any]:
    if status not in CHECK_STATUSES:
        raise ValueError(f"invalid status {status!r}")
    return {
        "rule_id": rule_id,
        "requirement": requirement,
        "actual": actual,
        "status": status,
        "page_or_location": location,
        "evidence": evidence,
        "suggested_fix": fix,
        "recheck_status": None,
    }


def _tolerances(profile: Mapping[str, Any]) -> dict[str, float]:
    raw = profile.get("tolerances") or {}
    return {
        "margin_mm": float(raw.get("margin_mm", 1.0) or 1.0),
        "page_size_mm": float(raw.get("page_size_mm", 1.0) or 1.0),
        "font_size_pt": float(raw.get("font_size_pt", 0.26) or 0.26),
        "line_spacing": float(raw.get("line_spacing", 0.06) or 0.06),
        "indent_chars": float(raw.get("indent_chars", 0.3) or 0.3),
        "table_width_mm": float(raw.get("table_width_mm", 1.0) or 1.0),
    }


def _norm_font(name: str | None) -> str | None:
    if not name:
        return None
    return re.sub(r"[\s\-_]", "", str(name)).lower()


def _fonts_match(actual: str | None, expected: str | None) -> bool:
    if expected is None:
        return True
    if actual is None:
        return False
    return _norm_font(actual) == _norm_font(expected)


def _close(a: float | None, b: float | None, tol: float) -> bool:
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= tol


# --------------------------------------------------------------------------- #
# Evidence helpers (textual evidence only — never sample indices)
# --------------------------------------------------------------------------- #

_MATH_TAGS = {f"{{{_M}}}oMath", f"{{{_M}}}oMathPara"}

# "附录A …", "附录 核心算法代码", "Appendix B …" — note that ``_te._RE_APPENDIX``
# requires a word boundary and therefore misses "附录A" (CJK + Latin letter).
_RE_APPENDIX_HEADING = re.compile(r"^\s*(?:附\s*录|appendi(?:x|ces))(?:\s+|[A-Z]\b|\d|$)", re.I)

# Sentence punctuation: a heading never ends with it and never contains a
# Chinese full stop, while body numbered-list items ("2. 归约项。均方误差…") do.
_SENTENCE_TAIL = "。；，：;:"

# Digits / punctuation / whitespace left over in a cell that only holds an
# equation and its number.
_NON_MATH_NOISE = re.compile(r"[\s\d\.\-—–()（）\[\]【】、,，;；:：]+")

# Word renders decimal (arabic) page numbers when ``w:pgNumType/@w:fmt`` is absent.
IMPLICIT_PAGE_NUMBER_FORMAT = "arabic"

# Appendix-numbered captions: "表A.1 …", "Table A.2 …", "图A.1 …".
_RE_FIG_CAPTION_APPENDIX = re.compile(r"^\s*(?:图|fig\.?|figure)\s*[A-Z]\s*[.．]?\s*\d", re.I)
_RE_TBL_CAPTION_APPENDIX = re.compile(r"^\s*(?:表|tab\.?|table)\s*[A-Z]\s*[.．]?\s*\d", re.I)


def _looks_like_body_sentence(text: str) -> bool:
    """True when *text* reads as a sentence rather than a heading."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    if stripped[-1] in _SENTENCE_TAIL:
        return True
    return "。" in stripped


def _font_verdict(
    pairs: Sequence[tuple[Any, float]],
    expected: str | None,
) -> tuple[Any, str, str]:
    """Return ``(actual, status, evidence)`` for a font rule over weighted pairs.

    Three evidence-based outcomes replace the previous "empty scope == fail":

    * no run in scope carries characters of that script → the rule is not
      applicable to this document (``cannot_auto_verify``);
    * such text exists but the OOXML inheritance chain specifies no font for
      the majority of it → REVIEW (``needs_user_confirm``);
    * a font is specified and differs from the profile → definite ``fail``.
    """
    if not pairs:
        return (
            None,
            "cannot_auto_verify",
            "no run in scope carries characters of this script; the font rule is not applicable",
        )
    actual = _te._weighted_mode(pairs)
    if actual is None:
        total = sum(weight for _, weight in pairs) or 1.0
        specified = sum(weight for value, weight in pairs if value)
        return (
            None,
            "needs_user_confirm",
            "characters of this script are present but only "
            f"{specified / total:.0%} of them specify a font in the OOXML "
            "inheritance chain; the rest inherit from the theme",
        )
    offenders = sorted({f for f, _ in pairs if not _fonts_match(f, expected)})
    ok = _fonts_match(actual, expected)
    return (
        actual,
        "auto_pass" if ok else "fail",
        f"char-weighted mode; non-conforming fonts: {offenders or 'none'}",
    )


# --------------------------------------------------------------------------- #
# Checker
# --------------------------------------------------------------------------- #


class _ComplianceChecker:
    def __init__(
        self,
        docx_path: Path,
        profile: Mapping[str, Any],
        pdf_path: Path | None = None,
    ) -> None:
        self.docx_path = docx_path
        self.pdf_path = pdf_path
        self.profile = _ps.normalize_profile(profile)
        self.tol = _tolerances(self.profile)
        self.model = _te.analyze_docx(docx_path)
        self.checks: list[dict[str, Any]] = []
        self.skipped: list[str] = []
        self._pdf_cache: dict[str, Any] | None = None

    # -- helpers ---------------------------------------------------------- #

    def _layout_table_indices(self) -> set[int]:
        """Indices of cover/info-form/comment tables that need no caption."""
        if getattr(self, "_layout_tables", None) is None:
            indices: set[int] = set()
            placeholders = self.model.find_placeholders()
            for entry in placeholders.get("info_form_table", []):
                indices.add(entry["table_index"])
            for entry in placeholders.get("comment_table", []):
                indices.add(entry["table_index"])
            for table in self.model.tables:
                if self._table_zone(table["element"]) == "cover":
                    indices.add(table["index"])
            self._layout_tables = indices
        return self._layout_tables

    def _first_content_block_index(self) -> int | None:
        """Index of the first body block that marks the end of the cover."""
        if getattr(self, "_first_content", "unset") != "unset":
            return self._first_content
        result: int | None = None
        for index, child in enumerate(self._body_blocks()):
            if child.tag != _q("w:p"):
                continue
            text = _te._norm_ws(_te._text_of(child))
            if not text:
                continue
            ppr = child.find(_q("w:pPr"))
            pstyle = ppr.find(_q("w:pStyle")) if ppr is not None else None
            style_id = pstyle.get(_q("w:val")) if pstyle is not None else None
            style_name = self.model.style_names.get(style_id or "", "") or ""
            if (
                _te._RE_TOC_STYLE.match(style_name)
                or _te._RE_ABSTRACT_ZH.match(text)
                or _te._RE_ABSTRACT_EN.match(text)
                or _te._RE_H1_CN.match(text)
                or _te._RE_H1_NUM.match(text)
            ):
                result = index
                break
        self._first_content = result
        return result

    def _table_zone(self, table_el: etree._Element) -> str:
        """Return ``cover`` or ``body`` depending on where the table sits."""
        blocks = self._body_blocks()
        try:
            position = blocks.index(table_el)
        except ValueError:
            return "body"
        first_content = self._first_content_block_index()
        if first_content is None:
            return "body"
        return "cover" if position < first_content else "body"

    def _block_is_cover(self, index: int) -> bool:
        first_content = self._first_content_block_index()
        return first_content is not None and index < first_content

    def _equation_layout_table_indices(self) -> set[int]:
        """Indices of equation layout tables (版式表) that only position OMML formulas.

        Such a table carries no data: every row holds at least one OMML element
        and no cell contains meaningful non-math text (only digits, punctuation
        and whitespace, i.e. equation numbers).  They are excluded from the
        data-table rules (caption above, three-line borders, width) and reported
        separately for human confirmation.
        """
        if getattr(self, "_equation_tables", None) is None:
            indices: set[int] = set()
            for table in self.model.tables:
                element = table["element"]
                rows = element.findall(_q("w:tr"))
                if not rows or not all(self._row_has_math(row) for row in rows):
                    continue
                if any(self._cell_plain_text(cell) for row in rows for cell in row.findall(_q("w:tc"))):
                    continue
                indices.add(table["index"])
            self._equation_tables = indices
        return self._equation_tables

    @staticmethod
    def _row_has_math(row: etree._Element) -> bool:
        return (
            row.find(f".//{{{_M}}}oMath") is not None
            or row.find(f".//{{{_M}}}oMathPara") is not None
        )

    @staticmethod
    def _cell_plain_text(cell: etree._Element) -> str:
        """Non-math text of *cell* with digits / punctuation / whitespace removed."""
        parts: list[str] = []
        for node in cell.iter(_q("w:t")):
            if any(ancestor.tag in _MATH_TAGS for ancestor in node.iterancestors()):
                continue
            parts.append(node.text or "")
        return _NON_MATH_NOISE.sub("", "".join(parts))

    def _data_tables(self) -> list[dict[str, Any]]:
        excluded = self._layout_table_indices() | self._equation_layout_table_indices()
        return [
            table
            for table in self.model.tables
            if table["index"] not in excluded and table["rows"] >= 2 and table["cols"] >= 2
        ]

    # -- textual evidence helpers ------------------------------------------ #

    @staticmethod
    def _is_appendix_heading(rec: Mapping[str, Any]) -> bool:
        """True for appendix-scoped headings ("附录A …", "Appendix B …")."""
        if _RE_APPENDIX_HEADING.match(rec.get("normalized_text") or ""):
            return True
        return str(rec.get("zone") or "") == "appendix_heading"

    @staticmethod
    def _looks_like_body_list_item(rec: Mapping[str, Any]) -> bool:
        """True for a body numbered-list paragraph mistaken for a heading.

        Only paragraphs *without* a heading style and *without* an outline
        level are considered, and the decision rests on textual evidence
        (sentence punctuation), never on a sample index.
        """
        style_name = rec.get("style_name") or ""
        if _te._RE_HEADING_STYLE.match(style_name) or _te._RE_HEADING_STYLE_ALT.match(style_name):
            return False
        if isinstance((rec.get("props") or {}).get("outline_level"), int):
            return False
        return _looks_like_body_sentence(rec.get("normalized_text") or "")

    def _default_paragraph_style_id(self) -> str | None:
        """Style id of the default paragraph style (``w:style[@w:default="1"]``)."""
        if getattr(self, "_default_pstyle", "unset") == "unset":
            found: str | None = None
            for style_el in self.model.styles_el.findall(_q("w:style")):
                if style_el.get(_q("w:type")) != "paragraph":
                    continue
                if str(style_el.get(_q("w:default")) or "").strip().lower() in {"1", "true", "on"}:
                    found = style_el.get(_q("w:styleId"))
                    break
            self._default_pstyle = found
        return self._default_pstyle

    def _line_spacing_props(self, rec: Mapping[str, Any]) -> dict[str, Any]:
        """Line-spacing properties, resolving the implicit default paragraph style.

        ``python-docx`` (and Word itself) omits ``w:pStyle`` for paragraphs that
        use the default paragraph style, so ``DocxModel`` resolves such
        paragraphs against ``docDefaults`` only.  Re-resolving them against the
        default paragraph style keeps the implicit ``Normal`` inheritance.
        """
        props = rec.get("props") or {}
        if rec.get("style_id") is not None:
            return props
        default_id = self._default_paragraph_style_id()
        if not default_id:
            return props
        return self.model.effective_paragraph_props(rec["element"], default_id)

    def _profile_uncertainty(self, path: str) -> str | None:
        """Note recorded by the profile itself for *path*, if any."""
        meta = self.profile.get("extraction_metadata") or {}
        for item in meta.get("uncertainties") or []:
            if isinstance(item, Mapping) and str(item.get("path") or "") == path:
                return str(item.get("note") or "profile marks this field as uncertain")
        return None

    def _field_is_user_explicit(self, path: str) -> bool:
        """True when the profile records *path* as an explicit user requirement."""
        if _ps.profile_tier(self.profile) == "user_explicit":
            return True
        meta = self.profile.get("extraction_metadata") or {}
        entry = (meta.get("field_sources") or {}).get(path)
        if isinstance(entry, Mapping):
            return str(entry.get("source") or "") == "user_explicit"
        return False

    def add(self, record: dict[str, Any]) -> None:
        self.checks.append(record)

    def _page(self) -> Mapping[str, Any]:
        return self.profile.get("page") or {}

    def _body(self) -> Mapping[str, Any]:
        return (self.profile.get("typography") or {}).get("body") or {}

    def _headings(self) -> Mapping[str, Any]:
        return (self.profile.get("typography") or {}).get("headings") or {}

    def _elements(self) -> Mapping[str, Any]:
        return self.profile.get("elements") or {}

    def _sections(self) -> Mapping[str, Any]:
        return self.profile.get("sections") or {}

    def _primary_section(self) -> Mapping[str, Any]:
        sections = self.model.sections
        return sections[0] if sections else {}

    def _printable_width_mm(self, section: Mapping[str, Any] | None = None) -> float | None:
        section = section or self._primary_section()
        width = section.get("width_mm")
        margins = section.get("margins_mm") or {}
        left = margins.get("left") or 0
        right = margins.get("right") or 0
        gutter = margins.get("gutter") or 0
        if width is None:
            return None
        return float(width) - float(left) - float(right) - float(gutter)

    # -- page setup ------------------------------------------------------- #

    def check_page(self) -> None:
        page = self._page()
        sections = self.model.sections
        if not sections:
            self.add(_record("PAGE-000", "document has at least one section", 0, "fail",
                             fix="Add a section to the document."))
            return
        primary = sections[0]
        location = "section 0"

        expected_size = page.get("paper_size")
        if expected_size:
            actual_size = primary["paper_size"]
            ok = actual_size == expected_size or (
                expected_size == "Custom" and actual_size == "Custom"
            )
            self.add(
                _record(
                    "PAGE-001",
                    f"paper size = {expected_size}",
                    actual_size,
                    "auto_pass" if ok else "fail",
                    location=location,
                    evidence=f"w:pgSz {primary['width_mm']} x {primary['height_mm']} mm",
                    fix=None if ok else f"Set page size to {expected_size}.",
                )
            )
        for key, rule in (("width_mm", "PAGE-002"), ("height_mm", "PAGE-003")):
            expected = page.get(key)
            if expected is None:
                self.skipped.append(f"page.{key}")
                continue
            actual = primary.get(key)
            ok = _close(actual, expected, self.tol["page_size_mm"])
            self.add(
                _record(rule, f"{key} = {expected} mm", actual, "auto_pass" if ok else "fail",
                        location=location,
                        evidence=f"w:pgSz @{key.split('_')[0]}",
                        fix=None if ok else f"Set {key} to {expected} mm.")
            )

        expected_margins = page.get("margins_mm") or {}
        actual_margins = primary.get("margins_mm") or {}
        for edge, rule in (("top", "PAGE-010"), ("bottom", "PAGE-011"), ("left", "PAGE-012"), ("right", "PAGE-013")):
            expected = expected_margins.get(edge)
            if expected is None:
                self.skipped.append(f"page.margins_mm.{edge}")
                continue
            actual = actual_margins.get(edge)
            ok = _close(actual, expected, self.tol["margin_mm"])
            self.add(
                _record(rule, f"{edge} margin = {expected} mm", actual,
                        "auto_pass" if ok else "fail", location=location,
                        evidence="w:pgMar",
                        fix=None if ok else f"Set the {edge} margin to {expected} mm.")
            )

        expected_gutter = page.get("gutter_mm")
        if expected_gutter is not None:
            actual = (primary.get("margins_mm") or {}).get("gutter")
            ok = _close(actual, expected_gutter, self.tol["margin_mm"])
            self.add(_record("PAGE-014", f"gutter = {expected_gutter} mm", actual,
                             "auto_pass" if ok else "fail", location=location,
                             evidence="w:pgMar/@w:gutter",
                             fix=None if ok else "Set the binding gutter."))

        expected_orient = page.get("orientation")
        if expected_orient:
            actual = primary["orientation"]
            ok = actual == expected_orient
            self.add(_record("PAGE-015", f"orientation = {expected_orient}", actual,
                             "auto_pass" if ok else "fail", location=location,
                             evidence="w:pgSz/@w:orient",
                             fix=None if ok else f"Set orientation to {expected_orient}."))

        for key, rule in (("header_distance_mm", "PAGE-016"), ("footer_distance_mm", "PAGE-017")):
            expected = page.get(key)
            if expected is None:
                self.skipped.append(f"page.{key}")
                continue
            actual = (primary.get("margins_mm") or {}).get("header" if "header" in key else "footer")
            ok = _close(actual, expected, self.tol["margin_mm"])
            self.add(_record(rule, f"{key} = {expected} mm", actual,
                             "auto_pass" if ok else "fail", location=location,
                             evidence="w:pgMar",
                             fix=None if ok else f"Set {key} to {expected} mm."))

        grid = page.get("doc_grid") or {}
        expected_grid_type = grid.get("type")
        if expected_grid_type:
            actual = (primary.get("doc_grid") or {}).get("type")
            ok = actual == expected_grid_type
            self.add(_record("PAGE-020", f"docGrid type = {expected_grid_type}", actual,
                             "auto_pass" if ok else "fail", location=location,
                             evidence="w:docGrid/@w:type",
                             fix=None if ok else f"Set the document grid type to {expected_grid_type}."))
        expected_lpp = grid.get("lines_per_page")
        if expected_lpp:
            actual = (primary.get("doc_grid") or {}).get("lines_per_page")
            ok = actual is not None and abs(int(actual) - int(expected_lpp)) <= 1
            self.add(_record("PAGE-021", f"lines per page = {expected_lpp}", actual,
                             "auto_pass" if ok else "fail", location=location,
                             evidence="derived from w:docGrid/@w:linePitch and text height",
                             fix=None if ok else "Adjust w:docGrid linePitch to match the required lines/page."))

        if len(sections) > 1:
            distinct = {
                (
                    s["paper_size"],
                    tuple(sorted((s["margins_mm"] or {}).items())),
                )
                for s in sections
            }
            self.add(
                _record(
                    "PAGE-030",
                    "multi-section page setup differences are intentional and reviewed",
                    {"section_count": len(sections), "distinct_setups": len(distinct)},
                    "needs_user_confirm",
                    location="all sections",
                    evidence="; ".join(
                        f"s{s['index']}: {s['paper_size']} "
                        f"top={s['margins_mm'].get('top')} left={s['margins_mm'].get('left')}"
                        for s in sections
                    ),
                    fix="Confirm that each section intentionally uses its own page setup.",
                )
            )

    # -- typography ------------------------------------------------------- #

    def _body_records(self) -> list[dict[str, Any]]:
        return [
            rec
            for rec in self.model.paragraphs
            if not rec["in_table"]
            and rec["zone"] in {"body", "abstract_zh", "abstract_en", "appendix"}
            and len(rec["normalized_text"]) >= 20
        ]

    def check_typography(self) -> None:
        body = self._body()
        records = self._body_records()
        if not records:
            self.add(_record("TYPO-000", "document has body paragraphs", 0, "fail",
                             fix="The document appears to contain no body text."))
            return

        zh_pairs: list[tuple[Any, float]] = []
        en_pairs: list[tuple[Any, float]] = []
        size_pairs: list[tuple[Any, float]] = []
        for rec in records:
            for run in rec["runs"]:
                text = run.get("text") or ""
                if not text:
                    continue
                weight = float(len(text))
                if _te._CJK_RE.search(text):
                    zh_pairs.append((run["font_zh"], weight))
                if _te._LATIN_RE.search(text):
                    en_pairs.append((run["font_en"], weight))
                size_pairs.append((run["size_pt"], weight))

        expected_zh = body.get("font_zh")
        if expected_zh:
            actual_zh, status_zh, evidence_zh = _font_verdict(zh_pairs, expected_zh)
            self.add(
                _record(
                    "TYPO-001",
                    f"body Chinese font = {expected_zh}",
                    actual_zh,
                    status_zh,
                    location=f"{len(records)} body paragraph(s)",
                    evidence=evidence_zh,
                    fix=f"Set the body East-Asian font to {expected_zh}." if status_zh == "fail" else None,
                )
            )
        expected_en = body.get("font_en")
        if expected_en:
            actual_en, status_en, evidence_en = _font_verdict(en_pairs, expected_en)
            self.add(
                _record(
                    "TYPO-002",
                    f"body Latin font = {expected_en}",
                    actual_en,
                    status_en,
                    location=f"{len(records)} body paragraph(s)",
                    evidence=evidence_en,
                    fix=f"Set the body Latin font to {expected_en}." if status_en == "fail" else None,
                )
            )
        expected_size = body.get("size_pt")
        if expected_size:
            actual_size = _te._weighted_mode(size_pairs)
            sized_total = sum(w for s, w in size_pairs if s is not None)
            conforming_w = sum(
                w
                for s, w in size_pairs
                if s is not None and _close(s, expected_size, self.tol["font_size_pt"])
            )
            conforming_ratio = (conforming_w / sized_total) if sized_total > 0 else 0.0
            mode_ok = _close(actual_size, expected_size, self.tol["font_size_pt"])
            uniform_ok = conforming_ratio >= 0.90
            ok = mode_ok and uniform_ok
            non_conforming: dict[float, float] = {}
            for s, w in size_pairs:
                if s is not None and not _close(s, expected_size, self.tol["font_size_pt"]):
                    key = round(float(s), 2)
                    non_conforming[key] = non_conforming.get(key, 0.0) + w
            evidence = (
                f"char-weighted mode={actual_size} pt over {sized_total:.0f} sized characters "
                f"(conforming={conforming_ratio * 100:.1f}%)"
            )
            if non_conforming and not uniform_ok:
                breakdown = ", ".join(
                    f"{sz} pt ({w / sized_total * 100:.1f}%)"
                    for sz, w in sorted(non_conforming.items(), key=lambda kv: -kv[1])[:4]
                )
                evidence += f"; mixed/non-conforming body sizes detected: {breakdown}"
            self.add(
                _record(
                    "TYPO-003",
                    f"body font size = {expected_size} pt",
                    actual_size,
                    "auto_pass" if ok else "fail",
                    location=f"{len(records)} body paragraph(s)",
                    evidence=evidence,
                    fix=None if ok else f"Unify all body paragraph run sizes to {expected_size} pt.",
                )
            )

        expected_multiple = body.get("line_spacing_multiple")
        expected_pt = body.get("line_spacing_pt")
        if expected_multiple is not None or expected_pt is not None:
            spacing_props = [self._line_spacing_props(r) for r in records]
            implicit_count = sum(1 for r in records if r.get("style_id") is None)
            multiples = [
                (props["line_spacing_multiple"], float(len(r["normalized_text"])))
                for props, r in zip(spacing_props, records)
            ]
            pts = [
                (props["line_spacing_pt"], float(len(r["normalized_text"])))
                for props, r in zip(spacing_props, records)
            ]
            actual_multiple = _te._weighted_mode(multiples)
            actual_pt = _te._weighted_mode(pts)
            implicit_note = (
                f"; {implicit_count} paragraph(s) without w:pStyle resolved through the "
                "implicit default paragraph style"
                if implicit_count
                else ""
            )
            if expected_multiple is not None:
                ok = actual_multiple is not None and abs(actual_multiple - expected_multiple) <= self.tol["line_spacing"]
                self.add(
                    _record(
                        "TYPO-004",
                        f"body line spacing = {expected_multiple} x",
                        actual_multiple,
                        "auto_pass" if ok else "fail",
                        location=f"{len(records)} body paragraph(s)",
                        evidence=f"weighted mode; {actual_pt} pt exact/atLeast where specified{implicit_note}",
                        fix=None if ok else f"Set body line spacing to {expected_multiple} lines.",
                    )
                )
            else:
                ok = actual_pt is not None and abs(actual_pt - expected_pt) <= 0.5
                self.add(
                    _record(
                        "TYPO-004",
                        f"body line spacing = {expected_pt} pt",
                        actual_pt,
                        "auto_pass" if ok else "fail",
                        location=f"{len(records)} body paragraph(s)",
                        evidence=f"weighted mode of w:spacing/@w:line (exact/atLeast){implicit_note}",
                        fix=None if ok else f"Set body line spacing to {expected_pt} pt.",
                    )
                )

        expected_chars = body.get("first_line_indent_chars")
        expected_indent_pt = body.get("first_line_indent_pt")
        if expected_chars is not None or expected_indent_pt is not None:
            char_pairs = [(r["props"]["first_line_indent_chars"], float(len(r["normalized_text"]))) for r in records]
            pt_pairs = [(r["props"]["first_line_indent_pt"], float(len(r["normalized_text"]))) for r in records]
            actual_chars = _te._weighted_mode(char_pairs)
            actual_pt = _te._weighted_mode(pt_pairs)
            if expected_chars is not None:
                if actual_chars is None and actual_pt is not None and expected_size:
                    actual_chars = round(actual_pt / expected_size, 2)
                ok = actual_chars is not None and abs(actual_chars - expected_chars) <= self.tol["indent_chars"]
                self.add(
                    _record(
                        "TYPO-005",
                        f"first-line indent = {expected_chars} characters",
                        actual_chars,
                        "auto_pass" if ok else "fail",
                        location=f"{len(records)} body paragraph(s)",
                        evidence=f"weighted mode; raw firstLine = {actual_pt} pt",
                        fix=None if ok else f"Set the first-line indent to {expected_chars} characters.",
                    )
                )
            else:
                ok = _close(actual_pt, expected_indent_pt, 1.0)
                self.add(
                    _record(
                        "TYPO-005",
                        f"first-line indent = {expected_indent_pt} pt",
                        actual_pt,
                        "auto_pass" if ok else "fail",
                        location=f"{len(records)} body paragraph(s)",
                        evidence="weighted mode of w:ind/@w:firstLine",
                        fix=None if ok else f"Set the first-line indent to {expected_indent_pt} pt.",
                    )
                )

        expected_align = body.get("alignment")
        if expected_align:
            align_pairs = [(r["props"]["alignment"], float(len(r["normalized_text"]))) for r in records]
            actual_align = _te._weighted_mode(align_pairs)
            ok = actual_align == expected_align
            self.add(
                _record(
                    "TYPO-006",
                    f"body alignment = {expected_align}",
                    actual_align,
                    "auto_pass" if ok else "fail",
                    location=f"{len(records)} body paragraph(s)",
                    evidence="weighted mode of w:jc",
                    fix=None if ok else f"Set body alignment to {expected_align}.",
                )
            )

        for key, rule in (("space_before_pt", "TYPO-007"), ("space_after_pt", "TYPO-008")):
            expected = body.get(key)
            if expected is None:
                self.skipped.append(f"typography.body.{key}")
                continue
            pairs = [(r["props"][key], float(len(r["normalized_text"]))) for r in records]
            actual = _te._weighted_mode(pairs)
            ok = _close(actual, expected, 0.5)
            self.add(_record(rule, f"body {key} = {expected} pt", actual,
                             "auto_pass" if ok else "fail",
                             location=f"{len(records)} body paragraph(s)",
                             evidence="weighted mode of w:spacing",
                             fix=None if ok else f"Set body {key} to {expected} pt."))

        zh_distinct = Counter(f for f, _ in zh_pairs if f)
        if len(zh_distinct) > 1:
            self.add(
                _record(
                    "TYPO-009",
                    "body text uses a single Chinese font family",
                    dict(zh_distinct),
                    "fail",
                    location="body paragraphs",
                    evidence=f"{len(zh_distinct)} distinct East-Asian fonts detected",
                    fix="Normalise the body East-Asian font.",
                )
            )
        else:
            self.add(
                _record(
                    "TYPO-009",
                    "body text uses a single Chinese font family",
                    dict(zh_distinct) or None,
                    "auto_pass",
                    location="body paragraphs",
                    evidence="exactly one East-Asian font in body runs",
                )
            )

    # -- headings --------------------------------------------------------- #

    def check_headings(self) -> None:
        profile_headings = self._headings()
        buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
        excluded_body_items: list[str] = []
        for rec in self.model.paragraphs:
            if rec["in_table"]:
                continue
            level = self.model.heading_level(rec)
            if level is None or level > 4:
                continue
            if rec["zone"] and rec["zone"].startswith("heading_h"):
                if self._looks_like_body_list_item(rec):
                    # Text-only detection of a body numbered-list paragraph
                    # ("2. 归约项。均方误差…"); it is not a heading.
                    excluded_body_items.append(rec["normalized_text"][:40])
                    continue
                buckets[level].append(rec)
        self._excluded_body_items = excluded_body_items

        for level in range(1, 5):
            key = f"h{level}"
            spec = profile_headings.get(key) or {}
            recs = buckets.get(level, [])
            if not any(value is not None for value in spec.values()):
                self.skipped.append(f"typography.headings.{key}")
                continue
            chapter_recs = [r for r in recs if not self._is_appendix_heading(r)]
            appendix_recs = [r for r in recs if self._is_appendix_heading(r)]
            if not recs:
                self.add(
                    _record(
                        f"HEAD-{level}00",
                        f"document contains level-{level} headings",
                        0,
                        "needs_user_confirm",
                        evidence=(
                            f"profile defines {key} formatting but the document uses no level-{level} "
                            "heading; the profile does not mandate the presence of this level"
                        ),
                        fix="Confirm whether this heading level is required for this document.",
                    )
                )
                continue
            if not chapter_recs:
                self.add(
                    _record(
                        f"HEAD-{level}00",
                        f"document contains level-{level} headings",
                        {"chapter_headings": 0, "appendix_headings": len(appendix_recs)},
                        "needs_user_confirm",
                        evidence=(
                            f"only appendix-scoped level-{level} headings were found "
                            f"({'; '.join(r['normalized_text'][:40] for r in appendix_recs[:3])}); "
                            "appendix headings are out of scope for chapter-level rules"
                        ),
                        fix="Confirm whether chapter-level headings of this level are required.",
                    )
                )
            location = f"{len(recs)} level-{level} heading(s)"
            zh_pairs: list[tuple[Any, float]] = []
            en_pairs: list[tuple[Any, float]] = []
            size_pairs: list[tuple[Any, float]] = []
            bold_pairs: list[tuple[Any, float]] = []
            for rec in recs:
                for run in rec["runs"]:
                    text = run.get("text") or ""
                    if not text:
                        continue
                    weight = float(len(text))
                    if _te._CJK_RE.search(text):
                        zh_pairs.append((run["font_zh"], weight))
                    if _te._LATIN_RE.search(text):
                        en_pairs.append((run["font_en"], weight))
                    size_pairs.append((run["size_pt"], weight))
                    bold_pairs.append((run["bold"], weight))

            if spec.get("font_zh"):
                actual, status, evidence = _font_verdict(zh_pairs, spec["font_zh"])
                self.add(_record(f"HEAD-{level}01", f"{key} Chinese font = {spec['font_zh']}", actual, status,
                                 location=location,
                                 evidence=f"{evidence} (heading runs)",
                                 fix=f"Set {key} East-Asian font to {spec['font_zh']}." if status == "fail" else None))
            if spec.get("font_en"):
                actual, status, evidence = _font_verdict(en_pairs, spec["font_en"])
                self.add(_record(f"HEAD-{level}02", f"{key} Latin font = {spec['font_en']}", actual, status,
                                 location=location,
                                 evidence=f"{evidence} (heading runs)",
                                 fix=f"Set {key} Latin font to {spec['font_en']}." if status == "fail" else None))
            if spec.get("size_pt"):
                actual = _te._weighted_mode(size_pairs)
                ok = _close(actual, spec["size_pt"], self.tol["font_size_pt"])
                self.add(_record(f"HEAD-{level}03", f"{key} size = {spec['size_pt']} pt", actual,
                                 "auto_pass" if ok else "fail", location=location,
                                 evidence="char-weighted mode over heading runs",
                                 fix=None if ok else f"Set {key} size to {spec['size_pt']} pt."))
            if spec.get("bold") is not None:
                actual = _te._weighted_mode(bold_pairs)
                ok = actual == spec["bold"]
                self.add(_record(f"HEAD-{level}04", f"{key} bold = {spec['bold']}", actual,
                                 "auto_pass" if ok else "fail", location=location,
                                 evidence="char-weighted mode over heading runs",
                                 fix=None if ok else f"Set {key} bold to {spec['bold']}."))
            if spec.get("alignment"):
                actual = _te._weighted_mode(
                    [(r["props"]["alignment"], float(max(len(r["normalized_text"]), 1))) for r in recs]
                )
                ok = actual == spec["alignment"]
                self.add(_record(f"HEAD-{level}05", f"{key} alignment = {spec['alignment']}", actual,
                                 "auto_pass" if ok else "fail", location=location,
                                 evidence="weighted mode of w:jc",
                                 fix=None if ok else f"Set {key} alignment to {spec['alignment']}."))
            if spec.get("numbering_pattern"):
                pattern = spec["numbering_pattern"]
                compiled = re.compile(pattern)
                path = f"typography.headings.{key}.numbering_pattern"
                if not chapter_recs:
                    self.add(
                        _record(
                            f"HEAD-{level}06",
                            f"{key} numbering matches {pattern}",
                            {"matched": 0, "total": 0},
                            "cannot_auto_verify",
                            location=location,
                            evidence=(
                                "no chapter-scoped heading of this level; appendix-scoped headings are "
                                f"excluded ({'; '.join(r['normalized_text'][:40] for r in appendix_recs[:3]) or 'none'})"
                            ),
                            fix=None,
                        )
                    )
                else:
                    matched = sum(1 for r in chapter_recs if compiled.match(r["normalized_text"]))
                    ok = matched == len(chapter_recs)
                    status = "auto_pass" if ok else "fail"
                    evidence = "; ".join(r["normalized_text"][:40] for r in chapter_recs[:3])
                    if appendix_recs:
                        evidence += (
                            f" | appendix-scoped headings excluded: "
                            f"{'; '.join(r['normalized_text'][:40] for r in appendix_recs[:3])}"
                        )
                    uncertainty = self._profile_uncertainty(path)
                    if not ok and uncertainty and not self._field_is_user_explicit(path):
                        status = "needs_user_confirm"
                        evidence += f" | profile records an uncertainty for {path}: {uncertainty}"
                    self.add(
                        _record(
                            f"HEAD-{level}06",
                            f"{key} numbering matches {pattern}",
                            {"matched": matched, "total": len(chapter_recs)},
                            status,
                            location=location,
                            evidence=evidence,
                            fix=None if ok else f"Renumber {key} headings to match {pattern}.",
                        )
                    )
            expected_keep = spec.get("keep_with_next")
            if expected_keep is not None:
                missing = [r["normalized_text"][:40] for r in recs if r["props"]["keep_with_next"] is not True]
                ok = not missing if expected_keep else True
                self.add(
                    _record(
                        f"HEAD-{level}07",
                        f"{key} keep_with_next = {expected_keep}",
                        {"missing": missing[:5], "missing_count": len(missing)},
                        "auto_pass" if ok else "fail",
                        location=location,
                        evidence="w:keepNext on heading paragraphs",
                        fix=None if ok else "Enable 'Keep with next' on all headings to avoid orphan headings.",
                    )
                )
            expected_break = spec.get("page_break_before")
            if expected_break is not None:
                actual = _te._weighted_mode(
                    [(r["props"]["page_break_before"], float(max(len(r["normalized_text"]), 1))) for r in recs]
                )
                ok = actual == expected_break
                self.add(
                    _record(
                        f"HEAD-{level}08",
                        f"{key} page_break_before = {expected_break}",
                        actual,
                        "auto_pass" if ok else "fail",
                        location=location,
                        evidence="w:pageBreakBefore",
                        fix=None if ok else f"Set page-break-before to {expected_break} for {key}.",
                    )
                )

            unstyled = [
                r for r in recs
                if not (r["style_name"] and re.match(r"^(heading|标题|h)\s*\d", r["style_name"], re.I))
                and (r["props"]["outline_level"] is None)
            ]
            self.add(
                _record(
                    f"HEAD-{level}09",
                    f"{key} paragraphs use a real heading style or outline level",
                    {"unstyled": [r["normalized_text"][:40] for r in unstyled[:5]], "count": len(unstyled)},
                    "auto_pass" if not unstyled else "fail",
                    location=location,
                    evidence="w:pStyle / w:outlineLvl",
                    fix=None if not unstyled else f"Apply the Heading {level} style (or set outline level {level - 1}).",
                )
            )

        # Isolated heading at the bottom of a page — requires a rendered PDF.
        if self.pdf_path is None:
            self.add(
                _record(
                    "HEAD-900",
                    "no heading is stranded at the bottom of a page",
                    None,
                    "cannot_auto_verify",
                    evidence="no PDF supplied; layout-dependent check",
                    fix="Export a PDF and re-run the check to verify heading placement.",
                )
            )
        else:
            isolated = self._find_isolated_headings()
            skipped = getattr(self, "_isolated_skipped", [])
            body_items = getattr(self, "_excluded_body_items", [])
            evidence = f"checked {self._pdf_meta()['page_count']} page(s)"
            if skipped:
                evidence += (
                    " | excluded on textual evidence: "
                    + "; ".join(f"p{item['page']} {item['reason']}: {item['text'][:30]}" for item in skipped[:3])
                )
            if body_items:
                evidence += f" | {len(body_items)} body numbered-list paragraph(s) not treated as headings"
            self.add(
                _record(
                    "HEAD-900",
                    "no heading is stranded at the bottom of a page",
                    isolated,
                    "auto_pass" if not isolated else "fail",
                    location="pdf pages",
                    evidence=evidence,
                    fix=None if not isolated else "Enable 'Keep with next' on the flagged headings.",
                )
            )

    # -- captions / figures / tables -------------------------------------- #

    @staticmethod
    def _is_caption_text(text: str, kind: str) -> bool:
        if not text or len(text) > 120:
            return False
        if text[-1] in "。；，":
            return False
        pattern = _te._RE_FIG_CAPTION if kind == "figure" else _te._RE_TBL_CAPTION
        if pattern.match(text):
            return True
        # Appendix-numbered captions ("表A.1 …", "Table A.2 …") are legitimate
        # captions; the base patterns require a digit directly after 表/图/Table.
        appendix_pattern = _RE_FIG_CAPTION_APPENDIX if kind == "figure" else _RE_TBL_CAPTION_APPENDIX
        return bool(appendix_pattern.match(text))

    def _body_blocks(self) -> list[etree._Element]:
        return [
            child
            for child in self.model.body.iterchildren()
            if child.tag in (_q("w:p"), _q("w:tbl"))
        ]

    @staticmethod
    def _block_text(block: etree._Element) -> str:
        return _te._norm_ws(_te._text_of(block))

    @staticmethod
    def _block_has_figure(block: etree._Element) -> bool:
        return (
            block.find(f".//{_q('w:drawing')}") is not None
            or block.find(f".//{_q('w:pict')}") is not None
        )

    def _block_has_content(self, block: etree._Element) -> bool:
        return bool(self._block_text(block)) or self._block_has_figure(block)

    def _next_non_empty_block(self, blocks: Sequence[etree._Element], index: int) -> etree._Element | None:
        for candidate in blocks[index + 1: index + 6]:
            if self._block_has_content(candidate):
                return candidate
        return None

    def _prev_non_empty_block(self, blocks: Sequence[etree._Element], index: int) -> etree._Element | None:
        for candidate in reversed(blocks[max(0, index - 5): index]):
            if self._block_has_content(candidate):
                return candidate
        return None

    def check_captions(self) -> None:
        elements = self._elements()
        fig_spec = elements.get("figure_caption") or {}
        tbl_spec = elements.get("table_caption") or {}

        paragraphs = [r for r in self.model.paragraphs if not r["in_table"]]
        caption_fig = [r for r in paragraphs if r["zone"] == "caption_figure"]
        caption_tbl = [r for r in paragraphs if r["zone"] == "caption_table"]
        blocks = self._body_blocks()

        figure_blocks = [b for b in blocks if self._block_has_figure(b)]
        if fig_spec or figure_blocks:
            missing: list[str] = []
            for index, block in enumerate(blocks):
                if not self._block_has_figure(block):
                    continue
                if self._block_is_cover(index):
                    continue  # cover artwork needs no caption
                following = self._next_non_empty_block(blocks, index)
                if following is None or following.tag != _q("w:p"):
                    missing.append(self._block_text(block)[:40] or f"block {index}")
                    continue
                if not self._is_caption_text(self._block_text(following), "figure"):
                    missing.append(self._block_text(following)[:40] or f"block {index}")
            self.add(
                _record(
                    "CAP-FIG-001",
                    "every figure is followed by a figure caption",
                    {
                        "figure_blocks": len(figure_blocks),
                        "captions": len(caption_fig),
                        "missing": missing[:5],
                    },
                    "auto_pass" if not missing else "fail",
                    location=f"{len(figure_blocks)} figure block(s)",
                    evidence="body-block walk (blank paragraphs skipped, figures inside tables included)",
                    fix=None if not missing else "Add a figure caption directly below each figure.",
                )
            )
            expected_pos = fig_spec.get("position") or "below"
            if expected_pos == "below":
                above = []
                for index, block in enumerate(blocks):
                    if block.tag != _q("w:p"):
                        continue
                    text = self._block_text(block)
                    if not self._is_caption_text(text, "figure"):
                        continue
                    # Walk back over consecutive (bilingual) caption paragraphs.
                    cursor = index
                    previous = None
                    while cursor > 0:
                        candidate = self._prev_non_empty_block(blocks, cursor)
                        if candidate is None:
                            break
                        cand_text = self._block_text(candidate)
                        if candidate.tag == _q("w:p") and self._is_caption_text(cand_text, "figure"):
                            cursor = blocks.index(candidate)
                            continue
                        previous = candidate
                        break
                    if previous is None or not self._block_has_figure(previous):
                        above.append(text[:40])
                self.add(
                    _record(
                        "CAP-FIG-002",
                        "figure captions are placed below the figure",
                        {"not_below": above[:5], "count": len(above)},
                        "auto_pass" if not above else "fail",
                        location=f"{len(caption_fig)} figure caption(s)",
                        evidence="the preceding non-empty block must contain a drawing",
                        fix=None if not above else "Move the caption below its figure.",
                    )
                )
            expected_keep = fig_spec.get("figure_keep_with_next")
            if expected_keep:
                bad: list[int] = []
                for index, block in enumerate(blocks):
                    if not self._block_has_figure(block) or self._block_is_cover(index):
                        continue
                    if block.tag != _q("w:p"):
                        continue
                    ppr = block.find(_q("w:pPr"))
                    keep = ppr.find(_q("w:keepNext")) if ppr is not None else None
                    if keep is None or str(keep.get(_q("w:val")) or "1").lower() in {"0", "false", "off"}:
                        bad.append(index)
                self.add(
                    _record(
                        "CAP-FIG-003",
                        "figure paragraphs keep with the following caption",
                        {"missing": bad[:10], "count": len(bad)},
                        "auto_pass" if not bad else "fail",
                        location=f"{len(figure_blocks)} figure block(s)",
                        evidence="w:keepNext on the drawing paragraph (cover artwork excluded)",
                        fix=None if not bad else "Set 'Keep with next' on every figure paragraph.",
                    )
                )
            for key, rule in (("font_zh", "CAP-FIG-010"), ("font_en", "CAP-FIG-011"), ("size_pt", "CAP-FIG-012")):
                expected = fig_spec.get(key)
                if not expected or not caption_fig:
                    continue
                pairs: list[tuple[Any, float]] = []
                for rec in caption_fig:
                    for run in rec["runs"]:
                        text = run.get("text") or ""
                        if not text:
                            continue
                        if key == "font_zh" and not _te._CJK_RE.search(text):
                            continue
                        if key == "font_en" and not _te._LATIN_RE.search(text):
                            continue
                        value = run["font_zh"] if key == "font_zh" else (run["font_en"] if key == "font_en" else run["size_pt"])
                        pairs.append((value, float(len(text))))
                actual = _te._weighted_mode(pairs)
                if key.startswith("font"):
                    actual, status, evidence = _font_verdict(pairs, expected)
                    self.add(_record(rule, f"figure caption {key} = {expected}", actual, status,
                                     location=f"{len(caption_fig)} figure caption(s)",
                                     evidence=f"{evidence} (caption runs)",
                                     fix=f"Set figure caption {key} to {expected}." if status == "fail" else None))
                    continue
                ok = _close(actual, expected, self.tol["font_size_pt"])
                self.add(_record(rule, f"figure caption {key} = {expected}", actual,
                                 "auto_pass" if ok else "fail",
                                 location=f"{len(caption_fig)} figure caption(s)",
                                 evidence="char-weighted mode over caption runs",
                                 fix=None if ok else f"Set figure caption {key} to {expected}."))

        data_tables = self._data_tables()
        if tbl_spec or data_tables:
            missing_tbl: list[int] = []
            for table in data_tables:
                if not self._table_has_caption_above(table["element"]):
                    missing_tbl.append(table["index"])
            self.add(
                _record(
                    "CAP-TBL-001",
                    "every data table has a caption above it",
                    {
                        "data_tables": len(data_tables),
                        "all_tables": len(self.model.tables),
                        "captions": len(caption_tbl),
                        "missing": missing_tbl[:10],
                    },
                    "auto_pass" if not missing_tbl else "fail",
                    location=f"{len(data_tables)} data table(s)",
                    evidence=(
                        "cover / info-form / comment tables and equation layout tables "
                        f"({sorted(self._equation_layout_table_indices()) or 'none'}) are excluded; "
                        "caption detection accepts 表/Table + number and appendix numbering (表A.1 / Table A.1)"
                    ),
                    fix=None if not missing_tbl else "Add a table caption directly above each data table.",
                )
            )
            expected_keep = tbl_spec.get("keep_with_next")
            if expected_keep:
                bad = [r["normalized_text"][:30] for r in caption_tbl if r["props"]["keep_with_next"] is not True]
                self.add(
                    _record(
                        "CAP-TBL-002",
                        "table captions keep with the following table",
                        {"missing": bad[:5], "count": len(bad)},
                        "auto_pass" if not bad else "fail",
                        location=f"{len(caption_tbl)} table caption(s)",
                        evidence="w:keepNext on the caption paragraph",
                        fix=None if not bad else "Set 'Keep with next' on every table caption.",
                    )
                )

    def _table_has_caption_above(self, table_el: etree._Element) -> bool:
        blocks = self._body_blocks()
        try:
            index = blocks.index(table_el)
        except ValueError:
            return False
        for candidate in reversed(blocks[max(0, index - 5): index]):
            if candidate.tag != _q("w:p"):
                continue
            text = self._block_text(candidate)
            if not text and not self._block_has_figure(candidate):
                continue
            return self._is_caption_text(text, "table")
        return False

    def check_tables(self) -> None:
        spec = (self._elements().get("table_style") or {})
        layout_equation = self._equation_layout_table_indices()
        if layout_equation:
            self.add(
                _record(
                    "TBL-004",
                    "equation layout tables are excluded from the data-table rules",
                    {"tables": sorted(layout_equation), "count": len(layout_equation)},
                    "needs_user_confirm",
                    location=f"{len(layout_equation)} layout table(s)",
                    evidence=(
                        "every row contains OMML math and no cell carries non-math text beyond "
                        "equation numbers; such 版式表 position formulas instead of holding data"
                    ),
                    fix="Confirm that these tables only lay out equations and carry no data.",
                )
            )
        tables = self._data_tables()
        if not tables:
            self.skipped.append("elements.table_style")
            return
        printable = self._printable_width_mm()
        overflow: list[dict[str, Any]] = []
        for table in tables:
            grid_mm = [w for w in table["grid_width_mm"] if w]
            total = sum(grid_mm) if grid_mm else None
            declared = table["declared_width"]
            declared_mm = None
            if declared and declared.get("type") == "dxa" and str(declared.get("value", "")).isdigit():
                declared_mm = _te.twips_to_mm(int(declared["value"]))
            effective = total if total else declared_mm
            if printable and effective and effective > printable + self.tol["table_width_mm"]:
                overflow.append(
                    {
                        "table_index": table["index"],
                        "width_mm": round(effective, 2),
                        "printable_mm": round(printable, 2),
                        "overflow_mm": round(effective - printable, 2),
                    }
                )
        self.add(
            _record(
                "TBL-001",
                f"table width <= printable width ({round(printable, 2) if printable else 'n/a'} mm)",
                {"overflowing": overflow[:10], "count": len(overflow), "tables_checked": len(tables)},
                "auto_pass" if not overflow else "fail",
                location=f"{len(tables)} data table(s)",
                evidence="sum of w:tblGrid/w:gridCol widths vs page width - margins - gutter",
                fix=None if not overflow else "Auto-fit the table to the printable width.",
            )
        )

        three_line = spec.get("three_line")
        if three_line:
            violations = []
            for table in tables:
                borders = table["borders"]
                if three_line and (borders["has_vertical"] or not (borders["has_top"] and borders["has_bottom"])):
                    violations.append(
                        {
                            "table_index": table["index"],
                            "has_top": borders["has_top"],
                            "has_bottom": borders["has_bottom"],
                            "has_vertical": borders["has_vertical"],
                        }
                    )
            self.add(
                _record(
                    "TBL-002",
                    "tables use the three-line style (top + bottom rule, no vertical rules)",
                    {"violations": violations[:10], "count": len(violations)},
                    "auto_pass" if not violations else "fail",
                    location=f"{len(tables)} table(s)",
                    evidence="w:tblBorders / w:tcBorders inspection",
                    fix=None if not violations else "Remove vertical borders and keep only the top/bottom rules.",
                )
            )
        if spec.get("vertical_borders") is False:
            with_vertical = [t["index"] for t in tables if t["borders"]["has_vertical"]]
            self.add(
                _record(
                    "TBL-003",
                    "tables have no vertical borders",
                    {"tables_with_vertical": with_vertical[:10], "count": len(with_vertical)},
                    "auto_pass" if not with_vertical else "fail",
                    location=f"{len(tables)} table(s)",
                    evidence="w:tblBorders/w:tcBorders",
                    fix=None if not with_vertical else "Remove all vertical table borders.",
                )
            )

    # -- equations -------------------------------------------------------- #

    def check_equations(self) -> None:
        spec = self._elements().get("equation_numbering") or {}
        eq_paras = [r for r in self.model.paragraphs if r["has_omath"]]
        expected = spec.get("enabled")
        if expected:
            self.add(
                _record(
                    "EQ-001",
                    "document contains OMML equations",
                    len(eq_paras),
                    "auto_pass" if eq_paras else "fail",
                    location="body",
                    evidence="m:oMath / m:oMathPara elements",
                    fix=None if eq_paras else "Insert equations with the Word equation editor.",
                )
            )
        if spec.get("pattern") and eq_paras:
            numbered = [r for r in eq_paras if _te._RE_EQ_NUMBER.search(r["normalized_text"])]
            self.add(
                _record(
                    "EQ-002",
                    f"equations carry a right-aligned number matching {spec['pattern']}",
                    {"equations": len(eq_paras), "numbered": len(numbered)},
                    "auto_pass" if numbered else "needs_user_confirm",
                    location="body",
                    evidence="equation number pattern detection (（章-序）)",
                    fix=None if numbered else "Confirm whether equation numbers are required and add them.",
                )
            )

    # -- headers / footers / page numbers --------------------------------- #

    def check_headers_footers(self) -> None:
        sections = self._sections()
        doc_sections = self.model.sections
        body_spec = sections.get("body") or {}
        cover_spec = sections.get("cover") or {}

        for name, spec, rule_prefix in (("body", body_spec, "HDR"), ("cover", cover_spec, "COV")):
            header_spec = spec.get("header") or {}
            footer_spec = spec.get("footer") or {}
            # The cover lives in the first section, the body in the last one.
            scope = doc_sections[:1] if name == "cover" else doc_sections[-1:]
            single_section = len(doc_sections) < 2
            ambiguity_note = (
                "document has a single section, so cover and body share it and cover-scoped "
                "expectations cannot be verified separately"
            )

            def _verdict(ok: bool, _name: str = name, _single: bool = single_section) -> str:
                if ok:
                    return "auto_pass"
                if _name == "cover" and _single:
                    return "needs_user_confirm"
                return "fail"

            if header_spec.get("enabled") is not None:
                actual_headers = []
                for section in scope:
                    for ref_type, info in (section["header_footer"]["header"] or {}).items():
                        if info.get("text") or info.get("has_page_field"):
                            actual_headers.append({"section": section["index"], "type": ref_type, "text": info.get("text")})
                expected = bool(header_spec.get("enabled"))
                actual = bool(actual_headers)
                status = _verdict(actual == expected)
                evidence = "w:headerReference + header part text"
                if status == "needs_user_confirm":
                    evidence += f"; {ambiguity_note}"
                self.add(
                    _record(
                        f"{rule_prefix}-001",
                        f"{name} header enabled = {expected}",
                        {"present": actual, "headers": actual_headers[:4]},
                        status,
                        location=f"{name} section(s)",
                        evidence=evidence,
                        fix=None if actual == expected else ("Add a header." if expected else "Remove the header."),
                    )
                )
            if footer_spec.get("enabled") is not None:
                actual_footers = []
                for section in scope:
                    for ref_type, info in (section["header_footer"]["footer"] or {}).items():
                        if info.get("text") or info.get("has_page_field"):
                            actual_footers.append({"section": section["index"], "type": ref_type, "text": info.get("text")})
                expected = bool(footer_spec.get("enabled"))
                actual = bool(actual_footers)
                status = _verdict(actual == expected)
                evidence = "w:footerReference + footer part text"
                if status == "needs_user_confirm":
                    evidence += f"; {ambiguity_note}"
                self.add(
                    _record(
                        f"{rule_prefix}-002",
                        f"{name} footer enabled = {expected}",
                        {"present": actual, "footers": actual_footers[:4]},
                        status,
                        location=f"{name} section(s)",
                        evidence=evidence,
                        fix=None if actual == expected else ("Add a footer." if expected else "Remove the footer."),
                    )
                )
            expected_fmt = spec.get("page_numbering")
            if expected_fmt:
                observed = [
                    {
                        "section": section["index"],
                        "format": section["page_number_format"] or IMPLICIT_PAGE_NUMBER_FORMAT,
                        "explicit": section["page_number_format"] is not None,
                        "raw": section["page_number_format_raw"],
                    }
                    for section in scope
                ]
                explicit_formats = [item["format"] for item in observed if item["explicit"]]
                if expected_fmt == "none":
                    ok = not explicit_formats
                else:
                    ok = expected_fmt in [item["format"] for item in observed]
                status = _verdict(ok)
                evidence = "w:pgNumType/@w:fmt"
                implicit_sections = [item["section"] for item in observed if not item["explicit"]]
                if implicit_sections:
                    evidence += (
                        f"; no w:pgNumType in section(s) {implicit_sections} — Word renders "
                        f"{IMPLICIT_PAGE_NUMBER_FORMAT} (decimal) page numbers by default"
                    )
                if status == "needs_user_confirm":
                    evidence += f"; {ambiguity_note}"
                self.add(
                    _record(
                        f"{rule_prefix}-003",
                        f"{name} page-number format = {expected_fmt}",
                        observed,
                        status,
                        location=f"{name} section(s)",
                        evidence=evidence,
                        fix=None if ok else f"Set the page-number format to {expected_fmt}.",
                    )
                )

        # continuity requires the rendered PDF
        if self.pdf_path is None:
            self.add(
                _record(
                    "PGNUM-001",
                    "page numbering is continuous and correctly formatted",
                    None,
                    "cannot_auto_verify",
                    evidence="no PDF supplied",
                    fix="Export a PDF and re-run to verify page-number continuity.",
                )
            )
        else:
            numbers = self._pdf_page_numbers()
            gaps = []
            values = [n for n in numbers if n is not None]
            for prev, curr in zip(values, values[1:]):
                if curr != prev + 1:
                    gaps.append({"after": prev, "found": curr})
            self.add(
                _record(
                    "PGNUM-001",
                    "page numbering is continuous and correctly formatted",
                    {"detected": numbers[:40], "gaps": gaps[:5]},
                    "auto_pass" if not gaps else "fail",
                    location="pdf pages",
                    evidence="footer-band numeric extraction",
                    fix=None if not gaps else "Fix the page-number field / section restart.",
                )
            )

    # -- blanks & misc ---------------------------------------------------- #

    def check_blanks(self) -> None:
        runs: list[list[dict[str, Any]]] = []
        current: list[dict[str, Any]] = []
        for rec in self.model.paragraphs:
            if rec["in_table"]:
                if current:
                    runs.append(current)
                    current = []
                continue
            if rec["zone"] == "empty" and not rec["has_drawing"] and not rec["has_field"]:
                current.append(rec)
            else:
                if current:
                    runs.append(current)
                current = []
        if current:
            runs.append(current)
        excessive = [
            {"start_index": run[0]["index"], "length": len(run)}
            for run in runs
            if len(run) > MAX_CONSECUTIVE_EMPTY_PARAGRAPHS
        ]
        self.add(
            _record(
                "BLANK-001",
                f"no more than {MAX_CONSECUTIVE_EMPTY_PARAGRAPHS} consecutive empty paragraph(s)",
                {"excessive_runs": excessive[:10], "count": len(excessive)},
                "auto_pass" if not excessive else "fail",
                location="body",
                evidence="consecutive w:p without text/drawing/field",
                fix=None if not excessive else "Delete the redundant empty paragraphs.",
            )
        )

        if self.pdf_path is None:
            self.add(
                _record(
                    "BLANK-002",
                    "document contains no blank pages",
                    None,
                    "cannot_auto_verify",
                    evidence="no PDF supplied",
                    fix="Export a PDF and re-run to detect blank pages.",
                )
            )
        else:
            blank_pages = self._pdf_blank_pages()
            self.add(
                _record(
                    "BLANK-002",
                    "document contains no blank pages",
                    {"blank_pages": blank_pages[:20], "count": len(blank_pages)},
                    "auto_pass" if not blank_pages else "fail",
                    location="pdf pages",
                    evidence="pages with neither text nor images",
                    fix=None if not blank_pages else "Remove the empty page breaks causing blank pages.",
                )
            )

    def check_citations(self) -> None:
        expected = self._elements().get("citation_style")
        if not expected:
            self.skipped.append("elements.citation_style")
            return
        refs = [r["normalized_text"] for r in self.model.paragraphs if r["zone"] == "references"]
        blob = " ".join(refs)
        detected = None
        if re.search(r"\[\d+\]", blob):
            detected = "ieee" if re.search(r"[A-Z][a-z]+,\s*[A-Z]\.", blob) is None else "gbt7714"
        elif re.search(r"\(\d{4}\)", blob):
            detected = "apa"
        status = "needs_user_confirm" if detected != expected else "auto_pass"
        self.add(
            _record(
                "CITE-001",
                f"citation style = {expected}",
                detected,
                status,
                location=f"{len(refs)} reference paragraph(s)",
                evidence="reference-entry punctuation heuristic",
                fix=None if status == "auto_pass" else "Confirm the citation style against the target venue.",
            )
        )

    # -- PDF helpers ------------------------------------------------------ #

    def _pdf_meta(self) -> dict[str, Any]:
        if self._pdf_cache is None:
            if self.pdf_path is None:
                raise RuntimeError("no PDF supplied")
            lines, spans, width_pt, height_pt, page_count = _te._collect_pdf_lines(self.pdf_path)
            self._pdf_cache = {
                "lines": lines,
                "spans": spans,
                "width_pt": width_pt,
                "height_pt": height_pt,
                "page_count": page_count,
            }
        return self._pdf_cache

    def _find_isolated_headings(self) -> list[dict[str, Any]]:
        meta = self._pdf_meta()
        by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for line in meta["lines"]:
            if line["band"] == "body":
                by_page[line["page"]].append(line)
        isolated: list[dict[str, Any]] = []
        self._isolated_skipped: list[dict[str, Any]] = []
        for page, page_lines in by_page.items():
            ordered = sorted(page_lines, key=lambda item: item["bbox"][1])
            if not ordered:
                continue
            last = ordered[-1]
            text = last["text"].strip()
            if not text or len(text) > 40 or last.get("is_toc_like"):
                continue
            level, _ = _te._pdf_heading_level(text)
            if level is None:
                continue
            # Textual evidence only: a body numbered-list sentence and an
            # appendix-scoped heading are not chapter headings stranded at the
            # bottom of a page.
            if _looks_like_body_sentence(text):
                self._isolated_skipped.append({"page": page + 1, "text": text[:50], "reason": "body sentence"})
                continue
            if _RE_APPENDIX_HEADING.match(text):
                self._isolated_skipped.append({"page": page + 1, "text": text[:50], "reason": "appendix heading"})
                continue
            isolated.append({"page": page + 1, "text": text[:50], "level": level})
        return isolated

    def _pdf_page_numbers(self) -> list[int | None]:
        meta = self._pdf_meta()
        by_page: dict[int, list[str]] = defaultdict(list)
        for line in meta["lines"]:
            if line["band"] == "footer":
                by_page[line["page"]].append(line["text"].strip())
        out: list[int | None] = []
        for page in range(meta["page_count"]):
            joined = " ".join(by_page.get(page, []))
            match = re.search(r"\d{1,4}", joined)
            out.append(int(match.group(0)) if match else None)
        return out

    def _pdf_blank_pages(self) -> list[int]:
        import pymupdf  # noqa: PLC0415

        doc = pymupdf.open(str(self.pdf_path))
        blank: list[int] = []
        try:
            for index in range(doc.page_count):
                page = doc[index]
                text = page.get_text("text").strip()
                images = page.get_images(full=True)
                drawings = page.get_drawings()
                if not text and not images and not drawings:
                    blank.append(index + 1)
        finally:
            doc.close()
        return blank

    # -- run -------------------------------------------------------------- #

    def run(self) -> dict[str, Any]:
        self.check_page()
        self.check_typography()
        self.check_headings()
        self.check_captions()
        self.check_tables()
        self.check_equations()
        self.check_headers_footers()
        self.check_blanks()
        self.check_citations()
        return self._result()

    def _result(self) -> dict[str, Any]:
        summary = Counter(record["status"] for record in self.checks)
        failures = [r for r in self.checks if r["status"] == "fail"]
        return {
            "docx_path": str(self.docx_path),
            "pdf_path": str(self.pdf_path) if self.pdf_path else None,
            "profile_id": self.profile.get("profile_id"),
            "profile_name": self.profile.get("name"),
            "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
            "tolerances": self.tol,
            "checks": self.checks,
            "summary": {
                "total": len(self.checks),
                "auto_pass": summary.get("auto_pass", 0),
                "visual_pass": summary.get("visual_pass", 0),
                "fail": summary.get("fail", 0),
                "cannot_auto_verify": summary.get("cannot_auto_verify", 0),
                "needs_user_confirm": summary.get("needs_user_confirm", 0),
            },
            "failures": failures,
            "unspecified_profile_fields": sorted(set(self.skipped)),
            "passed": not failures,
        }


def check_document_compliance(
    docx_path: str | Path,
    profile: Mapping[str, Any] | str | Path,
    pdf_path: str | Path | None = None,
) -> dict[str, Any]:
    """Check ``docx_path`` against ``profile`` and return structured records.

    ``profile`` may be a mapping, a profile id, or a path to a YAML profile.
    """
    docx = Path(docx_path)
    if not docx.is_file():
        raise FileNotFoundError(docx)
    if isinstance(profile, (str, Path)):
        resolved = _ps.load_profile(profile)
    else:
        resolved = _ps.normalize_profile(profile)
    pdf = Path(pdf_path) if pdf_path else None
    if pdf is not None and not pdf.is_file():
        raise FileNotFoundError(pdf)
    return _ComplianceChecker(docx, resolved, pdf).run()


# --------------------------------------------------------------------------- #
# Auto-fix (formatting only, on a copy)
# --------------------------------------------------------------------------- #


def _find_style(doc: Any, names: Sequence[str]) -> Any | None:
    lowered = {n.lower() for n in names}
    for style in doc.styles:
        try:
            if style.name and style.name.lower() in lowered:
                return style
        except Exception:  # pragma: no cover - defensive
            continue
    return None


def _ensure_style(doc: Any, names: Sequence[str], style_type: int = 1) -> Any:
    style = _find_style(doc, names)
    if style is not None:
        return style
    from docx.enum.style import WD_STYLE_TYPE  # noqa: PLC0415

    return doc.styles.add_style(names[0], WD_STYLE_TYPE.PARAGRAPH)


def _set_rfonts(rpr: etree._Element, font_zh: str | None, font_en: str | None) -> None:
    rfonts = rpr.find(_q("w:rFonts"))
    if rfonts is None:
        rfonts = etree.SubElement(rpr, _q("w:rFonts"))
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(_q(attr)) is not None:
            del rfonts.attrib[_q(attr)]
    if font_en:
        rfonts.set(_q("w:ascii"), font_en)
        rfonts.set(_q("w:hAnsi"), font_en)
    if font_zh:
        rfonts.set(_q("w:eastAsia"), font_zh)
        rfonts.set(_q("w:cs"), font_en or font_zh)


def _set_size(rpr: etree._Element, size_pt: float | None) -> None:
    if size_pt is None:
        return
    half = str(int(round(float(size_pt) * 2)))
    for tag in ("w:sz", "w:szCs"):
        el = rpr.find(_q(tag))
        if el is None:
            el = etree.SubElement(rpr, _q(tag))
        el.set(_q("w:val"), half)


def _ensure_rpr(parent: etree._Element) -> etree._Element:
    rpr = parent.find(_q("w:rPr"))
    if rpr is None:
        rpr = etree.Element(_q("w:rPr"))
        parent.insert(0, rpr)
    return rpr


def _set_bool(rpr: etree._Element, tag: str, value: bool | None) -> None:
    if value is None:
        return
    el = rpr.find(_q(tag))
    if el is None:
        el = etree.SubElement(rpr, _q(tag))
    el.set(_q("w:val"), "1" if value else "0")


def _ensure_ppr(paragraph_el: etree._Element) -> etree._Element:
    ppr = paragraph_el.find(_q("w:pPr"))
    if ppr is None:
        ppr = etree.Element(_q("w:pPr"))
        paragraph_el.insert(0, ppr)
    return ppr


_ALIGN_TO_W = {
    "left": "left",
    "center": "center",
    "right": "right",
    "justify": "both",
    "distribute": "distribute",
}


def _set_paragraph_format(
    paragraph_el: etree._Element,
    *,
    alignment: str | None = None,
    line_multiple: float | None = None,
    line_pt: float | None = None,
    space_before_pt: float | None = None,
    space_after_pt: float | None = None,
    indent_chars: float | None = None,
    indent_pt: float | None = None,
    keep_with_next: bool | None = None,
    page_break_before: bool | None = None,
    outline_level: int | None = None,
) -> list[str]:
    changes: list[str] = []
    ppr = _ensure_ppr(paragraph_el)
    if alignment:
        jc = ppr.find(_q("w:jc"))
        if jc is None:
            jc = etree.SubElement(ppr, _q("w:jc"))
        jc.set(_q("w:val"), _ALIGN_TO_W.get(alignment, alignment))
        changes.append(f"alignment={alignment}")
    spacing = ppr.find(_q("w:spacing"))
    if line_multiple is not None or line_pt is not None or space_before_pt is not None or space_after_pt is not None:
        if spacing is None:
            spacing = etree.SubElement(ppr, _q("w:spacing"))
        if line_multiple is not None:
            spacing.set(_q("w:line"), str(int(round(line_multiple * 240))))
            spacing.set(_q("w:lineRule"), "auto")
            changes.append(f"line_spacing={line_multiple}x")
        elif line_pt is not None:
            spacing.set(_q("w:line"), str(int(round(line_pt * 20))))
            spacing.set(_q("w:lineRule"), "exact")
            changes.append(f"line_spacing={line_pt}pt")
        if space_before_pt is not None:
            spacing.set(_q("w:before"), str(int(round(space_before_pt * 20))))
            changes.append(f"space_before={space_before_pt}pt")
        if space_after_pt is not None:
            spacing.set(_q("w:after"), str(int(round(space_after_pt * 20))))
            changes.append(f"space_after={space_after_pt}pt")
    if indent_chars is not None or indent_pt is not None:
        ind = ppr.find(_q("w:ind"))
        if ind is None:
            ind = etree.SubElement(ppr, _q("w:ind"))
        if indent_chars is not None:
            ind.set(_q("w:firstLineChars"), str(int(round(indent_chars * 100))))
            changes.append(f"first_line_indent={indent_chars}chars")
        if indent_pt is not None:
            ind.set(_q("w:firstLine"), str(int(round(indent_pt * 20))))
            changes.append(f"first_line_indent={indent_pt}pt")
        if ind.get(_q("w:hanging")) is not None:
            del ind.attrib[_q("w:hanging")]
    if keep_with_next is not None:
        el = ppr.find(_q("w:keepNext"))
        if el is None:
            el = etree.SubElement(ppr, _q("w:keepNext"))
        el.set(_q("w:val"), "1" if keep_with_next else "0")
        changes.append(f"keep_with_next={keep_with_next}")
    if page_break_before is not None:
        el = ppr.find(_q("w:pageBreakBefore"))
        if el is None:
            el = etree.SubElement(ppr, _q("w:pageBreakBefore"))
        el.set(_q("w:val"), "1" if page_break_before else "0")
        changes.append(f"page_break_before={page_break_before}")
    if outline_level is not None:
        el = ppr.find(_q("w:outlineLvl"))
        if el is None:
            el = etree.SubElement(ppr, _q("w:outlineLvl"))
        el.set(_q("w:val"), str(outline_level))
        changes.append(f"outline_level={outline_level}")
    return changes


def _is_removable_empty_paragraph(p_el: etree._Element) -> bool:
    """True only for paragraphs with no content of any kind."""
    if p_el.find(_q("w:pPr")) is not None:
        ppr = p_el.find(_q("w:pPr"))
        if ppr.find(_q("w:sectPr")) is not None:
            return False
        if ppr.find(_q("w:numPr")) is not None:
            return False
    if _te._text_of(p_el).strip():
        return False
    for tag in ("w:drawing", "w:pict", "w:br", "w:tab", "w:fldChar", "w:fldSimple",
                "w:bookmarkStart", "w:bookmarkEnd", "w:commentRangeStart",
                "w:commentRangeEnd", "w:hyperlink", "w:sdt"):
        if p_el.find(f".//{_q(tag)}") is not None:
            return False
    if p_el.find(f".//{{{_M}}}oMath") is not None or p_el.find(f".//{{{_M}}}oMathPara") is not None:
        return False
    if p_el.find(f".//{_q('w:ins')}") is not None or p_el.find(f".//{_q('w:del')}") is not None:
        return False
    return True


def _apply_fixes(docx_path: Path, profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Apply one round of formatting-only fixes to ``docx_path`` (in place)."""
    from docx import Document  # noqa: PLC0415
    from docx.shared import Mm, Pt  # noqa: PLC0415

    applied: list[dict[str, Any]] = []
    doc = Document(str(docx_path))
    # Analyse the *same* in-memory tree so element edits survive doc.save().
    model = _te.analyze_docx(docx_path, document=doc)

    page = profile.get("page") or {}
    body = (profile.get("typography") or {}).get("body") or {}
    headings = (profile.get("typography") or {}).get("headings") or {}
    elements = profile.get("elements") or {}

    # --- 1. page setup ---------------------------------------------------- #
    margins = page.get("margins_mm") or {}
    for s_index, section in enumerate(doc.sections):
        sect_pr = section._sectPr
        changes: list[str] = []
        if page.get("width_mm"):
            section.page_width = Mm(float(page["width_mm"]))
            changes.append(f"page_width={page['width_mm']}mm")
        if page.get("height_mm"):
            section.page_height = Mm(float(page["height_mm"]))
            changes.append(f"page_height={page['height_mm']}mm")
        for attr, key in (("top_margin", "top"), ("bottom_margin", "bottom"),
                          ("left_margin", "left"), ("right_margin", "right")):
            value = margins.get(key)
            if value is not None:
                setattr(section, attr, Mm(float(value)))
                changes.append(f"{key}_margin={value}mm")
        if page.get("gutter_mm") is not None:
            section.gutter = Mm(float(page["gutter_mm"]))
            changes.append(f"gutter={page['gutter_mm']}mm")
        if page.get("header_distance_mm") is not None:
            section.header_distance = Mm(float(page["header_distance_mm"]))
            changes.append(f"header_distance={page['header_distance_mm']}mm")
        if page.get("footer_distance_mm") is not None:
            section.footer_distance = Mm(float(page["footer_distance_mm"]))
            changes.append(f"footer_distance={page['footer_distance_mm']}mm")
        grid = page.get("doc_grid") or {}
        if grid.get("lines_per_page") or grid.get("line_pitch_pt"):
            doc_grid = sect_pr.find(_q("w:docGrid"))
            if doc_grid is None:
                doc_grid = etree.SubElement(sect_pr, _q("w:docGrid"))
            if grid.get("lines_per_page"):
                text_height_tw = (
                    int(section.page_height.twips)
                    - int(section.top_margin.twips)
                    - int(section.bottom_margin.twips)
                )
                if text_height_tw > 0:
                    pitch = int(round(text_height_tw / float(grid["lines_per_page"])))
                    doc_grid.set(_q("w:linePitch"), str(pitch))
                    changes.append(
                        f"docGrid.linePitch={pitch} twips (for {grid['lines_per_page']} lines/page)"
                    )
            elif grid.get("line_pitch_pt"):
                doc_grid.set(_q("w:linePitch"), str(int(round(float(grid["line_pitch_pt"]) * 20))))
                changes.append(f"docGrid.linePitch={grid['line_pitch_pt']}pt")
            if grid.get("type"):
                doc_grid.set(_q("w:type"), grid["type"])
        if changes:
            applied.append({"target": "section", "section_index": s_index, "changes": changes})

    # --- 2. styles -------------------------------------------------------- #
    normal = _find_style(doc, ["Normal", "正文"])
    if normal is not None and body:
        rpr = _ensure_rpr(normal.element)
        _set_rfonts(rpr, body.get("font_zh"), body.get("font_en"))
        _set_size(rpr, body.get("size_pt"))
        _set_bool(rpr, "w:b", body.get("bold"))
        changes = ["style:Normal fonts/size"]
        changes += _set_paragraph_format(
            normal.element,
            alignment=body.get("alignment"),
            line_multiple=body.get("line_spacing_multiple"),
            line_pt=body.get("line_spacing_pt"),
            space_before_pt=body.get("space_before_pt"),
            space_after_pt=body.get("space_after_pt"),
            indent_chars=body.get("first_line_indent_chars"),
            indent_pt=body.get("first_line_indent_pt"),
        )
        applied.append({"target": "style", "style": normal.name, "changes": changes})

    for level in range(1, 5):
        spec = headings.get(f"h{level}") or {}
        if not spec:
            continue
        style = _find_style(doc, [f"Heading {level}", f"heading {level}", f"标题 {level}", f"标题{level}"])
        if style is None:
            continue
        rpr = _ensure_rpr(style.element)
        _set_rfonts(rpr, spec.get("font_zh"), spec.get("font_en"))
        _set_size(rpr, spec.get("size_pt"))
        _set_bool(rpr, "w:b", spec.get("bold"))
        changes = [f"style:Heading {level} fonts/size"]
        changes += _set_paragraph_format(
            style.element,
            alignment=spec.get("alignment"),
            space_before_pt=spec.get("space_before_pt"),
            space_after_pt=spec.get("space_after_pt"),
            keep_with_next=spec.get("keep_with_next"),
            page_break_before=spec.get("page_break_before"),
            outline_level=level - 1,
        )
        applied.append({"target": "style", "style": style.name, "changes": changes})

    # --- 3. paragraph / run formatting ------------------------------------ #
    for rec in model.paragraphs:
        if rec["in_table"]:
            continue
        p_el = rec["element"]
        zone = rec["zone"]
        changes: list[str] = []
        if zone in {"body", "abstract_zh", "abstract_en", "appendix"} and len(rec["normalized_text"]) >= 20:
            for run_el in model._iter_runs(p_el):
                rpr = _ensure_rpr(run_el)
                if body.get("font_zh") or body.get("font_en"):
                    _set_rfonts(rpr, body.get("font_zh"), body.get("font_en"))
                _set_size(rpr, body.get("size_pt"))
            changes += _set_paragraph_format(
                p_el,
                alignment=body.get("alignment"),
                line_multiple=body.get("line_spacing_multiple"),
                line_pt=body.get("line_spacing_pt"),
                space_before_pt=body.get("space_before_pt"),
                space_after_pt=body.get("space_after_pt"),
                indent_chars=body.get("first_line_indent_chars"),
                indent_pt=body.get("first_line_indent_pt"),
            )
        elif zone and zone.startswith("heading_h"):
            level = int(zone[-1])
            spec = headings.get(f"h{level}") or {}
            for run_el in model._iter_runs(p_el):
                rpr = _ensure_rpr(run_el)
                if spec.get("font_zh") or spec.get("font_en"):
                    _set_rfonts(rpr, spec.get("font_zh"), spec.get("font_en"))
                _set_size(rpr, spec.get("size_pt"))
                _set_bool(rpr, "w:b", spec.get("bold"))
            changes += _set_paragraph_format(
                p_el,
                alignment=spec.get("alignment"),
                space_before_pt=spec.get("space_before_pt"),
                space_after_pt=spec.get("space_after_pt"),
                keep_with_next=spec.get("keep_with_next") if spec.get("keep_with_next") is not None else True,
                page_break_before=spec.get("page_break_before"),
                outline_level=level - 1,
            )
            # Attach a real heading style when the paragraph has none.
            if not (rec["style_name"] and re.match(r"^(heading|标题|h)\s*\d", rec["style_name"], re.I)):
                style = _find_style(doc, [f"Heading {level}", f"heading {level}", f"标题 {level}"])
                if style is not None:
                    ppr = _ensure_ppr(p_el)
                    pstyle = ppr.find(_q("w:pStyle"))
                    if pstyle is None:
                        pstyle = etree.SubElement(ppr, _q("w:pStyle"))
                        ppr.insert(0, pstyle)
                    pstyle.set(_q("w:val"), style.style_id)
                    changes.append(f"pStyle={style.name}")
        elif zone == "caption_figure" or zone == "caption_table":
            cap_spec = elements.get("figure_caption" if zone == "caption_figure" else "table_caption") or {}
            for run_el in model._iter_runs(p_el):
                rpr = _ensure_rpr(run_el)
                if cap_spec.get("font_zh") or cap_spec.get("font_en"):
                    _set_rfonts(rpr, cap_spec.get("font_zh"), cap_spec.get("font_en"))
                _set_size(rpr, cap_spec.get("size_pt"))
            changes += _set_paragraph_format(
                p_el,
                alignment=cap_spec.get("alignment"),
                keep_with_next=cap_spec.get("keep_with_next"),
            )
        if rec["has_drawing"]:
            fig_spec = elements.get("figure_caption") or {}
            if fig_spec.get("figure_keep_with_next", True):
                changes += _set_paragraph_format(p_el, keep_with_next=True)
        if changes:
            applied.append({"target": "paragraph", "index": rec["index"], "zone": zone, "changes": changes})

    # --- 4. tables -------------------------------------------------------- #
    printable_mm = None
    if doc.sections:
        section0 = doc.sections[0]
        printable_mm = (
            float(section0.page_width.mm)
            - float(section0.left_margin.mm)
            - float(section0.right_margin.mm)
            - float(section0.gutter.mm)
        )
    if printable_mm:
        printable_twips = int(round(printable_mm * _te.TWIPS_PER_MM))
        for tbl in model.tables:
            tbl_el = tbl["element"]
            grid_cols = tbl_el.findall(f"{_q('w:tblGrid')}/{_q('w:gridCol')}")
            widths = [int(c.get(_q("w:w")) or 0) for c in grid_cols]
            total = sum(widths)
            changes = []
            if total > printable_twips and total > 0:
                scale = printable_twips / total
                for col, width in zip(grid_cols, widths):
                    col.set(_q("w:w"), str(int(width * scale)))
                changes.append(f"grid scaled {total} -> {printable_twips} twips")
            tbl_pr = tbl_el.find(_q("w:tblPr"))
            if tbl_pr is not None:
                tbl_w = tbl_pr.find(_q("w:tblW"))
                if tbl_w is None:
                    tbl_w = etree.SubElement(tbl_pr, _q("w:tblW"))
                tbl_w.set(_q("w:type"), "dxa")
                tbl_w.set(_q("w:w"), str(printable_twips))
                changes.append(f"tblW={printable_twips} twips")
                layout = tbl_pr.find(_q("w:tblLayout"))
                if layout is None:
                    layout = etree.SubElement(tbl_pr, _q("w:tblLayout"))
                layout.set(_q("w:type"), "fixed")
                changes.append("tblLayout=fixed")
            if changes:
                applied.append({"target": "table", "index": tbl["index"], "changes": changes})

    # --- 5. redundant empty paragraphs ------------------------------------ #
    body_el = model.body
    children = list(body_el.iterchildren())
    removed = 0
    run_start = 0
    index = 0
    while index < len(children):
        child = children[index]
        if child.tag == _q("w:p") and _is_removable_empty_paragraph(child):
            run_start = index
            run_end = index
            while run_end + 1 < len(children) and children[run_end + 1].tag == _q("w:p") and _is_removable_empty_paragraph(children[run_end + 1]):
                run_end += 1
            run_length = run_end - run_start + 1
            if run_length > MAX_CONSECUTIVE_EMPTY_PARAGRAPHS:
                keep = MAX_CONSECUTIVE_EMPTY_PARAGRAPHS
                for extra in children[run_start + keep: run_end + 1]:
                    if extra.getparent() is not None:
                        extra.getparent().remove(extra)
                        removed += 1
            index = run_end + 1
        else:
            index += 1
    if removed:
        applied.append({"target": "body", "changes": [f"removed {removed} redundant empty paragraph(s)"]})

    doc.save(str(docx_path))
    return applied


def autofix_docx_compliance(
    docx_path: str | Path,
    profile: Mapping[str, Any] | str | Path,
    out_docx: str | Path,
    max_rounds: int = 2,
) -> dict[str, Any]:
    """Apply formatting-only repairs to a **copy** and re-verify.

    The source document is never modified.  Returns before/after compliance
    summaries, the list of applied changes, and a content-integrity diff.
    """
    src = Path(docx_path)
    dst = Path(out_docx)
    if not src.is_file():
        raise FileNotFoundError(src)
    if src.resolve() == dst.resolve():
        raise ValueError("out_docx must be a different path than the source document")
    if max_rounds < 1:
        raise ValueError("max_rounds must be >= 1")

    if isinstance(profile, (str, Path)):
        resolved = _ps.load_profile(profile)
    else:
        resolved = _ps.normalize_profile(profile)

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

    before = check_document_compliance(dst, resolved)
    rounds: list[dict[str, Any]] = []
    current = before
    for round_index in range(1, max_rounds + 1):
        applied = _apply_fixes(dst, resolved)
        after = check_document_compliance(dst, resolved)
        rounds.append(
            {
                "round": round_index,
                "applied_changes": applied,
                "change_count": len(applied),
                "failures_before": current["summary"]["fail"],
                "failures_after": after["summary"]["fail"],
                "improved": after["summary"]["fail"] < current["summary"]["fail"],
            }
        )
        improved = after["summary"]["fail"] < current["summary"]["fail"]
        current = after
        if not applied or not improved:
            break

    from . import doc_diff as _doc_diff  # local import avoids a cycle

    integrity = _doc_diff.diff_documents(src, dst)

    delta = {
        "fail": current["summary"]["fail"] - before["summary"]["fail"],
        "auto_pass": current["summary"]["auto_pass"] - before["summary"]["auto_pass"],
        "cannot_auto_verify": current["summary"]["cannot_auto_verify"] - before["summary"]["cannot_auto_verify"],
        "needs_user_confirm": current["summary"]["needs_user_confirm"] - before["summary"]["needs_user_confirm"],
    }

    return {
        "source_docx": str(src),
        "output_docx": str(dst),
        "profile_id": resolved.get("profile_id"),
        "max_rounds": max_rounds,
        "rounds": rounds,
        "before": before,
        "after": current,
        "delta": delta,
        "content_integrity": integrity,
        "content_preserved": bool(integrity.get("content_preserved")),
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
    }
