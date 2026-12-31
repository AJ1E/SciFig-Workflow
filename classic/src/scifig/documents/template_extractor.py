"""SciFig v3.1 — Template extraction (OOXML ``.docx`` and heuristic ``.pdf``).

Two entry points:

* :func:`extract_docx_profile` — deep OOXML parsing (``styles.xml``,
  ``document.xml``, ``theme/theme1.xml``, ``numbering.xml``, ``header*.xml``,
  ``footer*.xml``, ``settings.xml``) with **style-inheritance resolution**
  (``basedOn`` chain + ``docDefaults`` + theme major/minor fonts) and an explicit
  distinction between *style* formatting and *direct* formatting.
* :func:`extract_pdf_profile` — geometric/typographic estimation with PyMuPDF.
  **Every** inferred field is tagged ``source: "pdf_heuristic"`` and carries an
  ``uncertainty`` note; PDF estimation is never presented as exact OOXML truth.

Both return a profile dictionary conforming to
:mod:`scifig.documents.profile_schema`.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import logging
import re
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from lxml import etree

from . import profile_schema as _ps

LOGGER = logging.getLogger("scifig.documents.template_extractor")

__all__ = [
    "DocxModel",
    "analyze_docx",
    "extract_docx_profile",
    "extract_pdf_profile",
    "extract_profile",
    "TWIPS_PER_MM",
    "TWIPS_PER_PT",
]

TOOL_VERSION = "3.1.0"

# --------------------------------------------------------------------------- #
# Namespaces & unit helpers
# --------------------------------------------------------------------------- #

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

NS = {"w": W, "m": M, "r": R, "a": A, "wp": WP, "mc": MC}


def _q(tag: str) -> str:
    """Return a Clark-notation qualified name, e.g. ``w:pPr`` -> ``{ns}pPr``."""
    prefix, _, local = tag.partition(":")
    return f"{{{NS[prefix]}}}{local}"


TWIPS_PER_MM = 1440.0 / 25.4
TWIPS_PER_PT = 20.0
EMU_PER_MM = 36000.0


def twips_to_mm(value: float | None) -> float | None:
    return None if value is None else round(value / TWIPS_PER_MM, 3)


def twips_to_pt(value: float | None) -> float | None:
    return None if value is None else round(value / TWIPS_PER_PT, 3)


def half_points_to_pt(value: float | None) -> float | None:
    return None if value is None else round(value / 2.0, 3)


def _bool_attr(el: etree._Element | None) -> bool | None:
    """Interpret a Word on/off element (``w:b``, ``w:keepNext`` ...)."""
    if el is None:
        return None
    val = el.get(_q("w:val"))
    if val is None:
        return True
    return str(val).strip().lower() not in {"0", "false", "off", "no"}


_ALIGNMENT_MAP = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
    "both": "justify",
    "distribute": "distribute",
    "justify": "justify",
}

_PGNUM_FMT_MAP = {
    "decimal": "arabic",
    "decimalZero": "arabic",
    "upperRoman": "roman_upper",
    "lowerRoman": "roman_lower",
    "upperLetter": "letter_upper",
    "lowerLetter": "letter_lower",
    "chineseCounting": "arabic",
    "chineseCountingThousand": "arabic",
    "numberInDash": "arabic",
}

_PAPER_PRESETS = {
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
    "A5": (148.0, 210.0),
    "A3": (297.0, 420.0),
    "B5": (176.0, 250.0),
}

_CJK_RE = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
_LATIN_RE = re.compile(r"[A-Za-z]")

# --------------------------------------------------------------------------- #
# Zone detection regexes
# --------------------------------------------------------------------------- #

_RE_TOC_STYLE = re.compile(r"^(toc|目录|table of figures)", re.I)
_RE_ABSTRACT_ZH = re.compile(r"^\s*(摘\s*要|内容摘要|中文摘要)\s*[:：]?\s*$|^\s*(摘\s*要|内容摘要)\s*[:：]", re.I)
_RE_ABSTRACT_EN = re.compile(r"^\s*abstract\s*[:：]?\s*$|^\s*abstract\s*[:：]", re.I)
_RE_KEYWORDS = re.compile(r"^\s*(关\s*键\s*词|关键字|key\s*words?|keywords?)\s*[:：]", re.I)
_RE_REFERENCES = re.compile(r"^\s*(参\s*考\s*文\s*献|references?|bibliography)\s*$", re.I)
_RE_ACK = re.compile(r"^\s*(致\s*谢|acknowledg(e)?ments?)\s*$", re.I)
_RE_APPENDIX = re.compile(r"^\s*(附\s*录|appendix|appendices)\b", re.I)
_RE_FIG_CAPTION = re.compile(r"^\s*(图|fig\.?|figure)\s*[0-9一二三四五六七八九十]", re.I)
_RE_TBL_CAPTION = re.compile(r"^\s*(表|tab\.?|table)\s*[0-9一二三四五六七八九十]", re.I)
_RE_EQ_NUMBER = re.compile(r"[（(]\s*\d+\s*[-—.]\s*\d+\s*[)）]\s*$")

_RE_H1_CN = re.compile(r"^\s*第\s*[0-9一二三四五六七八九十百]+\s*[章部分篇]")
_RE_H1_NUM = re.compile(r"^\s*(\d{1,2})[\s、．.]\s*\S")
_RE_H2_NUM = re.compile(r"^\s*(\d{1,2}\.\d{1,2})[\s、．.]\s*\S")
_RE_H3_NUM = re.compile(r"^\s*(\d{1,2}\.\d{1,2}\.\d{1,2})[\s、．.]\s*\S")
_RE_H4_NUM = re.compile(r"^\s*(\d{1,2}\.\d{1,2}\.\d{1,2}\.\d{1,2})[\s、．.]\s*\S")

_RE_HEADING_STYLE = re.compile(r"^(heading|标题)\s*([1-9])", re.I)
_RE_HEADING_STYLE_ALT = re.compile(r"^h([1-9])$", re.I)

_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bracket_zh", re.compile(r"【[^】]{1,60}】")),
    ("bracket_en", re.compile(r"\[[^\]\[]{1,60}\]")),
    ("underscore", re.compile(r"[_＿]{3,}")),
    ("xxx", re.compile(r"[xX×]{3,}")),
    ("todo", re.compile(r"(待填|请填写|此处填写|待补充|TODO|TBD)")),
    ("format_note", re.compile(r"[（(][^）)]{0,80}(居中|黑体|宋体|仿宋|楷体|号|行距|加粗|顶格|缩进)[^）)]{0,80}[）)]")),
)

_INFO_FORM_KEYWORDS = (
    "姓名", "example", "指导教师", "指导老师", "专业", "example", "example", "院系",
    "成绩", "评语", "评阅", "签名", "日期", "example", "邮箱", "E-mail",
    "name", "student id", "advisor", "supervisor", "grade", "comment",
)


def _text_of(el: etree._Element | None) -> str:
    """Concatenate all ``w:t`` / ``m:t`` descendants of ``el``."""
    if el is None:
        return ""
    parts: list[str] = []
    for node in el.iter():
        tag = node.tag
        if tag == _q("w:t") or tag == _q("m:t") or tag == _q("w:delText"):
            if node.text:
                parts.append(node.text)
        elif tag == _q("w:tab"):
            parts.append("\t")
        elif tag in (_q("w:br"), _q("w:cr")):
            parts.append("\n")
        elif tag == _q("w:noBreakHyphen"):
            parts.append("-")
    return "".join(parts)


def _norm_ws(text: str) -> str:
    return re.sub(r"[ \t\u00a0\u3000]+", " ", text).strip()


def _looks_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


# --------------------------------------------------------------------------- #
# DocxModel — the shared OOXML analysis object
# --------------------------------------------------------------------------- #


class DocxModel:
    """Deep OOXML reader with style-inheritance resolution.

    The model is intentionally read-only; :mod:`scifig.documents.compliance`
    reuses it for checks, and the auto-fixer uses :class:`docx.document.Document`
    separately for writing.
    """

    def __init__(self, path: str | Path, document: Any | None = None) -> None:
        from docx import Document  # local import keeps module import cheap

        self.path = Path(path)
        if document is None:
            if not self.path.is_file():
                raise FileNotFoundError(self.path)
            self.doc = Document(str(self.path))
        else:
            self.doc = document
            if not self.path.is_file():
                raise FileNotFoundError(self.path)
        self.document_el: etree._Element = self.doc.element
        self.body: etree._Element = self.document_el.find(_q("w:body"))
        self.styles_el: etree._Element = self.doc.styles.element
        self._part_by_name: dict[str, Any] = {}
        for part in self.doc.part.package.parts:
            self._part_by_name[str(part.partname)] = part

        self.styles: dict[str, etree._Element] = {}
        self.style_names: dict[str, str] = {}
        self.style_by_name: dict[str, str] = {}
        for style_el in self.styles_el.findall(_q("w:style")):
            sid = style_el.get(_q("w:styleId"))
            if not sid:
                continue
            self.styles[sid] = style_el
            name_el = style_el.find(_q("w:name"))
            name = name_el.get(_q("w:val")) if name_el is not None else None
            if name:
                self.style_names[sid] = name
                self.style_by_name.setdefault(name, sid)
                self.style_by_name.setdefault(name.lower(), sid)

        self.doc_defaults = self.styles_el.find(_q("w:docDefaults"))
        self.theme_fonts = self._read_theme_fonts()
        self.numbering = self._read_numbering()
        self.settings = self._read_settings()
        self.sections = self._read_sections()
        self.header_footer_parts = self._read_header_footer_parts()
        self.paragraphs = self._read_paragraphs()
        self.tables = self._read_tables()
        self._assign_sections()

    # -- theme ------------------------------------------------------------- #

    def _read_theme_fonts(self) -> dict[str, Any]:
        out: dict[str, Any] = {"major": {}, "minor": {}, "available": False}
        part = None
        for name, candidate in self._part_by_name.items():
            if name.endswith("theme1.xml") or "/theme/" in name:
                part = candidate
                break
        if part is None:
            return out
        try:
            root = etree.fromstring(part.blob)
        except Exception:  # pragma: no cover - malformed theme
            return out
        out["available"] = True
        for key, tag in (("major", "majorFont"), ("minor", "minorFont")):
            node = root.find(f".//{{{A}}}{tag}")
            if node is None:
                continue
            entry: dict[str, Any] = {"scripts": {}}
            for attr, el_name in (("latin", "latin"), ("ea", "ea"), ("cs", "cs")):
                el = node.find(f"{{{A}}}{el_name}")
                entry[attr] = el.get("typeface") if el is not None else None
            for font_el in node.findall(f"{{{A}}}font"):
                script = font_el.get("script")
                if script:
                    entry["scripts"][script] = font_el.get("typeface")
            out[key] = entry
        return out

    def _theme_font(self, token: str) -> tuple[str | None, str]:
        """Resolve a theme token like ``majorEastAsia`` -> (typeface, source)."""
        if not token:
            return None, "none"
        token = token.strip()
        major = token.lower().startswith("major")
        base = "major" if major else "minor"
        entry = self.theme_fonts.get(base) or {}
        lower = token.lower()
        if "eastasia" in lower:
            face = entry.get("ea") or entry.get("scripts", {}).get("Hans")
            return face, f"theme:{token}"
        if "bidi" in lower or lower.endswith("cs"):
            face = entry.get("cs") or entry.get("scripts", {}).get("Arab")
            return face, f"theme:{token}"
        face = entry.get("latin")
        if not face:
            face = entry.get("scripts", {}).get("Latn")
        return face, f"theme:{token}"

    # -- numbering --------------------------------------------------------- #

    def _read_numbering(self) -> dict[str, Any]:
        info: dict[str, Any] = {"available": False, "abstract": {}, "num_to_abstract": {}, "patterns": {}}
        part = self._part_by_name.get("/word/numbering.xml")
        if part is None:
            try:
                numbering_part = self.doc.part.numbering_part  # type: ignore[attr-defined]
            except Exception:
                return info
            try:
                root = numbering_part.element
            except Exception:  # pragma: no cover
                return info
        else:
            try:
                root = etree.fromstring(part.blob)
            except Exception:  # pragma: no cover
                return info
        info["available"] = True
        for abstract in root.findall(_q("w:abstractNum")):
            aid = abstract.get(_q("w:abstractNumId"))
            levels: dict[str, dict[str, Any]] = {}
            for lvl in abstract.findall(_q("w:lvl")):
                ilvl = lvl.get(_q("w:ilvl")) or "0"
                fmt_el = lvl.find(_q("w:numFmt"))
                text_el = lvl.find(_q("w:lvlText"))
                start_el = lvl.find(_q("w:start"))
                pstyle_el = lvl.find(_q("w:pStyle"))
                levels[ilvl] = {
                    "numFmt": fmt_el.get(_q("w:val")) if fmt_el is not None else None,
                    "lvlText": text_el.get(_q("w:val")) if text_el is not None else None,
                    "start": start_el.get(_q("w:val")) if start_el is not None else None,
                    "pStyle": pstyle_el.get(_q("w:val")) if pstyle_el is not None else None,
                }
            info["abstract"][aid] = levels
            for ilvl, data in levels.items():
                if data.get("lvlText"):
                    info["patterns"][(aid, ilvl)] = data["lvlText"]
        for num in root.findall(_q("w:num")):
            num_id = num.get(_q("w:numId"))
            abstract_ref = num.find(_q("w:abstractNumId"))
            if num_id and abstract_ref is not None:
                info["num_to_abstract"][num_id] = abstract_ref.get(_q("w:val"))
        return info

    def numbering_pattern(self, num_id: str | None, ilvl: str | None) -> str | None:
        """Return the ``lvlText`` pattern for a ``numId``/``ilvl`` pair."""
        if not num_id:
            return None
        abstract = self.numbering["num_to_abstract"].get(str(num_id))
        if abstract is None:
            return None
        levels = self.numbering["abstract"].get(abstract) or {}
        entry = levels.get(str(ilvl or "0"))
        if not entry:
            return None
        return entry.get("lvlText")

    # -- settings ---------------------------------------------------------- #

    def _read_settings(self) -> dict[str, Any]:
        out: dict[str, Any] = {"available": False, "evenAndOddHeaders": False, "mirrorMargins": False}
        part = self._part_by_name.get("/word/settings.xml")
        if part is None:
            return out
        try:
            root = etree.fromstring(part.blob)
        except Exception:  # pragma: no cover
            return out
        out["available"] = True
        out["evenAndOddHeaders"] = root.find(_q("w:evenAndOddHeaders")) is not None
        out["mirrorMargins"] = root.find(_q("w:mirrorMargins")) is not None
        compat = root.find(_q("w:compat"))
        if compat is not None:
            for setting in compat.findall(_q("w:compatSetting")):
                if setting.get(_q("w:name")) == "compatibilityMode":
                    out["compatibilityMode"] = setting.get(_q("w:val"))
        return out

    # -- sections ---------------------------------------------------------- #

    def _read_sections(self) -> list[dict[str, Any]]:
        sections: list[dict[str, Any]] = []
        sect_elements: list[etree._Element] = []
        for child in self.body:
            if child.tag == _q("w:p"):
                ppr = child.find(_q("w:pPr"))
                if ppr is not None:
                    sect = ppr.find(_q("w:sectPr"))
                    if sect is not None:
                        sect_elements.append(sect)
            elif child.tag == _q("w:sectPr"):
                sect_elements.append(child)
        for idx, sect in enumerate(sect_elements):
            sections.append(self._parse_sectpr(sect, idx))
        return sections

    def _parse_sectpr(self, sect: etree._Element, index: int) -> dict[str, Any]:
        pg_sz = sect.find(_q("w:pgSz"))
        pg_mar = sect.find(_q("w:pgMar"))
        grid = sect.find(_q("w:docGrid"))
        cols = sect.find(_q("w:cols"))
        pg_num = sect.find(_q("w:pgNumType"))
        sect_type = sect.find(_q("w:type"))
        title_pg = sect.find(_q("w:titlePg"))

        width_tw = int(pg_sz.get(_q("w:w"))) if pg_sz is not None and pg_sz.get(_q("w:w")) else None
        height_tw = int(pg_sz.get(_q("w:h"))) if pg_sz is not None and pg_sz.get(_q("w:h")) else None
        orient = pg_sz.get(_q("w:orient")) if pg_sz is not None else None

        def _mar(attr: str) -> int | None:
            if pg_mar is None:
                return None
            raw = pg_mar.get(_q(f"w:{attr}"))
            try:
                return int(raw) if raw is not None else None
            except (TypeError, ValueError):
                return None

        margins = {name: _mar(name) for name in ("top", "bottom", "left", "right", "header", "footer", "gutter")}
        width_mm = twips_to_mm(width_tw)
        height_mm = twips_to_mm(height_tw)
        paper = self._paper_name(width_mm, height_mm)

        grid_type = grid.get(_q("w:type")) if grid is not None else None
        line_pitch = grid.get(_q("w:linePitch")) if grid is not None else None
        char_space = grid.get(_q("w:charSpace")) if grid is not None else None
        try:
            line_pitch_tw = int(line_pitch) if line_pitch else None
        except (TypeError, ValueError):
            line_pitch_tw = None
        lines_per_page = None
        if line_pitch_tw and margins.get("top") is not None and margins.get("bottom") is not None and height_tw:
            text_height_tw = height_tw - (margins["top"] or 0) - (margins["bottom"] or 0)
            if text_height_tw > 0:
                lines_per_page = int(round(text_height_tw / line_pitch_tw))

        col_num = None
        col_space = None
        if cols is not None:
            try:
                col_num = int(cols.get(_q("w:num")) or 1)
            except (TypeError, ValueError):
                col_num = 1
            raw_space = cols.get(_q("w:space"))
            try:
                col_space = int(raw_space) if raw_space else None
            except (TypeError, ValueError):
                col_space = None

        pg_fmt_raw = pg_num.get(_q("w:fmt")) if pg_num is not None else None
        pg_start_raw = pg_num.get(_q("w:start")) if pg_num is not None else None
        if pg_num is not None and not pg_fmt_raw:
            pg_fmt_raw = "decimal"  # Word's implicit default when w:pgNumType omits w:fmt

        header_refs: dict[str, str] = {}
        footer_refs: dict[str, str] = {}
        for ref in sect.findall(_q("w:headerReference")):
            header_refs[ref.get(_q("w:type")) or "default"] = ref.get(_q("r:id")) or ""
        for ref in sect.findall(_q("w:footerReference")):
            footer_refs[ref.get(_q("w:type")) or "default"] = ref.get(_q("r:id")) or ""

        return {
            "index": index,
            "paper_size": paper,
            "width_twips": width_tw,
            "height_twips": height_tw,
            "width_mm": width_mm,
            "height_mm": height_mm,
            "orientation": "landscape" if orient == "landscape" else "portrait",
            "orient_attr": orient,
            "margins_twips": margins,
            "margins_mm": {k: twips_to_mm(v) for k, v in margins.items()},
            "doc_grid": {
                "type": grid_type,
                "line_pitch_twips": line_pitch_tw,
                "line_pitch_pt": twips_to_pt(line_pitch_tw),
                "char_space": int(char_space) if char_space and char_space.lstrip("-").isdigit() else None,
                "lines_per_page": lines_per_page,
            },
            "columns": col_num,
            "column_spacing_twips": col_space,
            "column_spacing_mm": twips_to_mm(col_space),
            "page_number_format": _PGNUM_FMT_MAP.get(pg_fmt_raw or "", pg_fmt_raw),
            "page_number_format_raw": pg_fmt_raw,
            "page_number_start": int(pg_start_raw) if pg_start_raw and pg_start_raw.lstrip("-").isdigit() else None,
            "section_type": sect_type.get(_q("w:val")) if sect_type is not None else None,
            "title_page": title_pg is not None,
            "header_refs": header_refs,
            "footer_refs": footer_refs,
            "header_footer": self._resolve_header_footer(header_refs, footer_refs),
        }

    @staticmethod
    def _paper_name(width_mm: float | None, height_mm: float | None) -> str | None:
        if not width_mm or not height_mm:
            return None
        w, h = sorted((width_mm, height_mm))
        for name, (pw, ph) in _PAPER_PRESETS.items():
            if abs(w - min(pw, ph)) <= 1.5 and abs(h - max(pw, ph)) <= 1.5:
                return name
        return "Custom"

    def _resolve_header_footer(
        self, header_refs: Mapping[str, str], footer_refs: Mapping[str, str]
    ) -> dict[str, Any]:
        out: dict[str, Any] = {"header": {}, "footer": {}}
        for kind, refs in (("header", header_refs), ("footer", footer_refs)):
            for ref_type, r_id in refs.items():
                info = self._read_hf_part(r_id, kind)
                if info:
                    out[kind][ref_type] = info
        return out

    def _read_hf_part(self, r_id: str, kind: str) -> dict[str, Any] | None:
        if not r_id:
            return None
        try:
            rel = self.doc.part.rels[r_id]
        except Exception:
            return None
        target = getattr(rel, "target_part", None)
        if target is None:
            return None
        try:
            root = etree.fromstring(target.blob)
        except Exception:  # pragma: no cover
            return None
        text = _norm_ws(_text_of(root))
        instr = " ".join(
            (node.text or "").strip()
            for node in root.iter(_q("w:instrText"))
            if (node.text or "").strip()
        )
        has_page_field = bool(re.search(r"\bPAGE\b", instr, re.I))
        has_numpages = bool(re.search(r"\bNUMPAGES\b", instr, re.I))
        paragraphs: list[dict[str, Any]] = []
        for p in root.iter(_q("w:p")):
            ppr = p.find(_q("w:pPr"))
            jc = ppr.find(_q("w:jc")) if ppr is not None else None
            paragraphs.append(
                {
                    "text": _norm_ws(_text_of(p)),
                    "alignment": _ALIGNMENT_MAP.get(jc.get(_q("w:val"))) if jc is not None else None,
                    "has_tab": p.find(f".//{_q('w:tab')}") is not None,
                }
            )
        fonts = self._dominant_run_props(root)
        return {
            "part": str(getattr(target, "partname", "")),
            "text": text,
            "instr_text": instr.strip(),
            "has_page_field": has_page_field,
            "has_numpages_field": has_numpages,
            "paragraphs": paragraphs,
            "fonts": fonts,
            "has_border": root.find(f".//{_q('w:pBdr')}") is not None,
        }

    def _read_header_footer_parts(self) -> dict[str, Any]:
        out: dict[str, Any] = {"headers": [], "footers": []}
        for name, part in sorted(self._part_by_name.items()):
            if "/header" in name and name.endswith(".xml"):
                out["headers"].append(name)
            elif "/footer" in name and name.endswith(".xml"):
                out["footers"].append(name)
        return out

    # -- styles ------------------------------------------------------------ #

    def style_chain(self, style_id: str | None) -> list[tuple[str, etree._Element]]:
        """Return ``[(label, style_el), ...]`` from root ancestor to ``style_id``."""
        chain: list[tuple[str, etree._Element]] = []
        seen: set[str] = set()
        current = style_id
        while current and current not in seen:
            seen.add(current)
            el = self.styles.get(current)
            if el is None:
                break
            chain.append((f"style:{self.style_names.get(current, current)}", el))
            based = el.find(_q("w:basedOn"))
            current = based.get(_q("w:val")) if based is not None else None
        chain.reverse()
        return chain

    def linked_style_id(self, style_id: str | None) -> str | None:
        if not style_id:
            return None
        el = self.styles.get(style_id)
        if el is None:
            return None
        link = el.find(_q("w:link"))
        return link.get(_q("w:val")) if link is not None else None

    # -- property resolution ----------------------------------------------- #

    def _resolve_from_chain(
        self,
        chain: Sequence[tuple[str, etree._Element]],
        prop_tag: str,
        container_tag: str,
    ) -> tuple[etree._Element | None, str | None]:
        """Find the highest-precedence ``prop_tag`` inside ``container_tag``."""
        for label, container in reversed(list(chain)):
            if container is None:
                continue
            node = container if container.tag == _q(container_tag) else container.find(_q(container_tag))
            if node is None:
                continue
            prop = node.find(_q(prop_tag))
            if prop is not None:
                return prop, label
        return None, None

    def _ppr_chain(self, paragraph_el: etree._Element, style_id: str | None) -> list[tuple[str, Any]]:
        chain: list[tuple[str, Any]] = []
        if self.doc_defaults is not None:
            ppr_default = self.doc_defaults.find(_q("w:pPrDefault"))
            if ppr_default is not None:
                ppr = ppr_default.find(_q("w:pPr"))
                if ppr is not None:
                    chain.append(("docDefaults", ppr))
        for label, style_el in self.style_chain(style_id):
            ppr = style_el.find(_q("w:pPr"))
            if ppr is not None:
                chain.append((label, ppr))
        direct = paragraph_el.find(_q("w:pPr"))
        if direct is not None:
            chain.append(("direct", direct))
        return chain

    def _rpr_chain(
        self,
        run_el: etree._Element | None,
        paragraph_el: etree._Element | None,
        style_id: str | None,
    ) -> list[tuple[str, Any]]:
        chain: list[tuple[str, Any]] = []
        if self.doc_defaults is not None:
            rpr_default = self.doc_defaults.find(_q("w:rPrDefault"))
            if rpr_default is not None:
                rpr = rpr_default.find(_q("w:rPr"))
                if rpr is not None:
                    chain.append(("docDefaults", rpr))
        for label, style_el in self.style_chain(style_id):
            rpr = style_el.find(_q("w:rPr"))
            if rpr is not None:
                chain.append((label, rpr))
        if paragraph_el is not None:
            ppr = paragraph_el.find(_q("w:pPr"))
            if ppr is not None:
                rpr = ppr.find(_q("w:rPr"))
                if rpr is not None:
                    chain.append(("pPr/rPr", rpr))
        if run_el is not None:
            rstyle = None
            rpr_direct = run_el.find(_q("w:rPr"))
            if rpr_direct is not None:
                rstyle_el = rpr_direct.find(_q("w:rStyle"))
                if rstyle_el is not None:
                    rstyle = rstyle_el.get(_q("w:val"))
            if rstyle:
                for label, style_el in self.style_chain(rstyle):
                    rpr = style_el.find(_q("w:rPr"))
                    if rpr is not None:
                        chain.append((f"run{label}", rpr))
            if rpr_direct is not None:
                chain.append(("direct", rpr_direct))
        return chain

    def resolve_fonts(self, chain: Sequence[tuple[str, Any]]) -> dict[str, Any]:
        """Resolve ``rFonts`` across a run-property chain."""
        result: dict[str, Any] = {
            "font_en": None,
            "font_zh": None,
            "font_cs": None,
            "source_en": None,
            "source_zh": None,
            "ascii_theme": None,
            "east_asia_theme": None,
        }
        for label, rpr in chain:
            rfonts = rpr.find(_q("w:rFonts")) if rpr is not None else None
            if rfonts is None:
                continue
            ascii_theme = rfonts.get(_q("w:asciiTheme"))
            ea_theme = rfonts.get(_q("w:eastAsiaTheme"))
            hansi_theme = rfonts.get(_q("w:hAnsiTheme"))
            ascii_face = rfonts.get(_q("w:ascii"))
            hansi_face = rfonts.get(_q("w:hAnsi"))
            ea_face = rfonts.get(_q("w:eastAsia"))
            cs_face = rfonts.get(_q("w:cs"))

            if ascii_theme or hansi_theme:
                token = ascii_theme or hansi_theme
                face, src = self._theme_font(token or "")
                result["font_en"] = face or ascii_face or hansi_face
                result["source_en"] = src if face else label
                result["ascii_theme"] = token
            elif ascii_face or hansi_face:
                result["font_en"] = ascii_face or hansi_face
                result["source_en"] = label

            if ea_theme:
                face, src = self._theme_font(ea_theme)
                result["font_zh"] = face or ea_face
                result["source_zh"] = src if face else label
                result["east_asia_theme"] = ea_theme
            elif ea_face:
                result["font_zh"] = ea_face
                result["source_zh"] = label

            if cs_face:
                result["font_cs"] = cs_face
        return result

    @staticmethod
    def _resolve_bool(chain: Sequence[tuple[str, Any]], tag: str) -> tuple[bool | None, str | None]:
        for label, rpr in reversed(list(chain)):
            if rpr is None:
                continue
            el = rpr.find(_q(tag))
            if el is not None:
                return _bool_attr(el), label
        return None, None

    @staticmethod
    def _resolve_attr(chain: Sequence[tuple[str, Any]], tag: str, attr: str = "w:val") -> tuple[str | None, str | None]:
        for label, rpr in reversed(list(chain)):
            if rpr is None:
                continue
            el = rpr.find(_q(tag))
            if el is not None and el.get(_q(attr)) is not None:
                return el.get(_q(attr)), label
        return None, None

    def effective_run_props(
        self,
        run_el: etree._Element | None,
        paragraph_el: etree._Element | None,
        style_id: str | None,
    ) -> dict[str, Any]:
        chain = self._rpr_chain(run_el, paragraph_el, style_id)
        fonts = self.resolve_fonts(chain)
        sz_raw, sz_src = self._resolve_attr(chain, "w:sz")
        szcs_raw, _ = self._resolve_attr(chain, "w:szCs")
        bold, bold_src = self._resolve_bool(chain, "w:b")
        italic, _ = self._resolve_bool(chain, "w:i")
        underline, _ = self._resolve_bool(chain, "w:u")
        color, _ = self._resolve_attr(chain, "w:color")
        size_pt = half_points_to_pt(int(sz_raw)) if sz_raw and sz_raw.lstrip("-").isdigit() else None
        size_cs_pt = half_points_to_pt(int(szcs_raw)) if szcs_raw and szcs_raw.lstrip("-").isdigit() else None
        return {
            "font_zh": fonts["font_zh"],
            "font_en": fonts["font_en"],
            "font_cs": fonts["font_cs"],
            "font_zh_source": fonts["source_zh"],
            "font_en_source": fonts["source_en"],
            "ascii_theme": fonts["ascii_theme"],
            "east_asia_theme": fonts["east_asia_theme"],
            "size_pt": size_pt,
            "size_pt_source": sz_src,
            "size_cs_pt": size_cs_pt,
            "bold": bold,
            "bold_source": bold_src,
            "italic": italic,
            "underline": underline,
            "color": color,
            "direct_rpr": bool(run_el is not None and run_el.find(_q("w:rPr")) is not None),
        }

    def effective_paragraph_props(self, paragraph_el: etree._Element, style_id: str | None) -> dict[str, Any]:
        chain = self._ppr_chain(paragraph_el, style_id)

        jc_raw, jc_src = self._resolve_attr(chain, "w:jc")
        alignment = _ALIGNMENT_MAP.get(jc_raw or "", jc_raw)

        spacing: dict[str, Any] = {}
        spacing_src = None
        for label, ppr in reversed(list(chain)):
            if ppr is None:
                continue
            sp = ppr.find(_q("w:spacing"))
            if sp is None:
                continue
            if spacing_src is None:
                spacing_src = label
            for attr in ("before", "after", "line", "lineRule", "beforeLines", "afterLines"):
                raw = sp.get(_q(f"w:{attr}"))
                if raw is not None and attr not in spacing:
                    spacing[attr] = raw
        line_rule = spacing.get("lineRule")
        line_tw = int(spacing["line"]) if str(spacing.get("line", "")).lstrip("-").isdigit() else None
        if line_rule == "auto":
            line_multiple = round(line_tw / 240.0, 4) if line_tw else None
            line_pt = None
        else:
            line_multiple = None
            line_pt = twips_to_pt(line_tw) if line_tw else None

        ind: dict[str, Any] = {}
        ind_src = None
        for label, ppr in reversed(list(chain)):
            if ppr is None:
                continue
            node = ppr.find(_q("w:ind"))
            if node is None:
                continue
            if ind_src is None:
                ind_src = label
            for attr in ("firstLine", "firstLineChars", "left", "right", "hanging", "hangingChars", "leftChars"):
                raw = node.get(_q(f"w:{attr}"))
                if raw is not None and attr not in ind:
                    ind[attr] = raw

        def _int(value: Any) -> int | None:
            try:
                return int(str(value))
            except (TypeError, ValueError):
                return None

        first_line_tw = _int(ind.get("firstLine"))
        first_line_chars_raw = _int(ind.get("firstLineChars"))
        left_tw = _int(ind.get("left")) or _int(ind.get("start"))
        right_tw = _int(ind.get("right")) or _int(ind.get("end"))
        hanging_tw = _int(ind.get("hanging"))

        keep_next, keep_next_src = self._resolve_bool(chain, "w:keepNext")
        keep_lines, _ = self._resolve_bool(chain, "w:keepLines")
        page_break, page_break_src = self._resolve_bool(chain, "w:pageBreakBefore")
        widow, _ = self._resolve_bool(chain, "w:widowControl")
        outline_raw, outline_src = self._resolve_attr(chain, "w:outlineLvl")

        num_pr: dict[str, Any] | None = None
        for label, ppr in reversed(list(chain)):
            if ppr is None:
                continue
            node = ppr.find(_q("w:numPr"))
            if node is not None:
                ilvl = node.find(_q("w:ilvl"))
                num_id = node.find(_q("w:numId"))
                num_pr = {
                    "ilvl": ilvl.get(_q("w:val")) if ilvl is not None else "0",
                    "num_id": num_id.get(_q("w:val")) if num_id is not None else None,
                    "source": label,
                }
                break

        direct_ppr = paragraph_el.find(_q("w:pPr")) is not None
        return {
            "alignment": alignment,
            "alignment_source": jc_src,
            "space_before_pt": twips_to_pt(_int(spacing.get("before"))),
            "space_after_pt": twips_to_pt(_int(spacing.get("after"))),
            "line_spacing_rule": line_rule,
            "line_spacing_multiple": line_multiple,
            "line_spacing_pt": line_pt,
            "spacing_source": spacing_src,
            "first_line_indent_pt": twips_to_pt(first_line_tw),
            "first_line_indent_chars": round(first_line_chars_raw / 100.0, 3) if first_line_chars_raw is not None else None,
            "left_indent_pt": twips_to_pt(left_tw),
            "right_indent_pt": twips_to_pt(right_tw),
            "hanging_indent_pt": twips_to_pt(hanging_tw),
            "indent_source": ind_src,
            "keep_with_next": keep_next,
            "keep_with_next_source": keep_next_src,
            "keep_lines": keep_lines,
            "page_break_before": page_break,
            "page_break_before_source": page_break_src,
            "widow_control": widow,
            "outline_level": _int(outline_raw),
            "outline_source": outline_src,
            "num_pr": num_pr,
            "direct_ppr": direct_ppr,
        }

    # -- document walk ------------------------------------------------------ #

    def _read_paragraphs(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        index = 0
        for child in self.body.iterchildren():
            tag = etree.QName(child).localname
            if tag == "p":
                records.append(self._paragraph_record(child, index, in_table=False))
                index += 1
            elif tag == "tbl":
                for row in child.findall(_q("w:tr")):
                    for cell in row.findall(_q("w:tc")):
                        for cell_p in cell.findall(_q("w:p")):
                            records.append(self._paragraph_record(cell_p, index, in_table=True, table_el=child))
                            index += 1
        return records

    @staticmethod
    def _iter_runs(p_el: etree._Element) -> list[etree._Element]:
        """Return every prose ``w:r`` under ``p_el`` (incl. ``w:sdt``/``w:hyperlink``).

        Runs nested inside a text box (``w:txbxContent``) or inside OMML math
        blocks (``m:oMath`` / ``m:oMathPara``) are excluded so floating-shape
        text and inline math internals are not attributed to host prose runs.
        """
        out: list[etree._Element] = []
        omath_tags = (f"{{{M}}}oMath", f"{{{M}}}oMathPara")
        for run in p_el.iter(_q("w:r")):
            node = run.getparent()
            skip = False
            while node is not None and node is not p_el:
                if node.tag == _q("w:txbxContent") or node.tag in omath_tags:
                    skip = True
                    break
                node = node.getparent()
            if not skip:
                out.append(run)
        return out

    def _paragraph_record(
        self,
        p_el: etree._Element,
        index: int,
        *,
        in_table: bool,
        table_el: etree._Element | None = None,
    ) -> dict[str, Any]:
        ppr = p_el.find(_q("w:pPr"))
        style_id = None
        if ppr is not None:
            pstyle = ppr.find(_q("w:pStyle"))
            if pstyle is not None:
                style_id = pstyle.get(_q("w:val"))
        style_name = self.style_names.get(style_id or "", style_id)
        text = _text_of(p_el)
        runs: list[dict[str, Any]] = []
        for r_el in self._iter_runs(p_el):
            run_text = _text_of(r_el)
            props = self.effective_run_props(r_el, p_el, style_id)
            props["text"] = run_text
            props["has_drawing"] = r_el.find(f".//{_q('w:drawing')}") is not None or r_el.find(
                f".//{{http://schemas.openxmlformats.org/markup-compatibility/2006}}AlternateContent"
            ) is not None
            runs.append(props)
        if not runs:
            props = self.effective_run_props(None, p_el, style_id)
            props["text"] = ""
            props["has_drawing"] = False
            runs.append(props)

        has_omath_para = p_el.find(f".//{{{M}}}oMathPara") is not None
        has_omath = has_omath_para or (p_el.find(f".//{{{M}}}oMath") is not None)
        non_math_text = _norm_ws("".join(r.get("text") or "" for r in runs))
        prose_outside_math = re.sub(
            r"[\(（]\s*\d+(?:[.\-—]\d+)*\s*[\)）]", "", non_math_text
        ).strip()
        is_display_equation = bool(has_omath and len(prose_outside_math) <= 12)
        has_drawing = p_el.find(f".//{_q('w:drawing')}") is not None or p_el.find(
            f".//{{http://schemas.openxmlformats.org/markup-compatibility/2006}}AlternateContent"
        ) is not None
        has_pict = p_el.find(f".//{_q('w:pict')}") is not None
        has_field = p_el.find(f".//{_q('w:fldChar')}") is not None or p_el.find(f".//{_q('w:fldSimple')}") is not None
        instr_text = " ".join(
            (n.text or "").strip() for n in p_el.iter(_q("w:instrText")) if (n.text or "").strip()
        )
        has_sectpr = ppr is not None and ppr.find(_q("w:sectPr")) is not None
        has_break = p_el.find(f".//{_q('w:br')}") is not None

        return {
            "index": index,
            "element": p_el,
            "in_table": in_table,
            "table_element": table_el,
            "style_id": style_id,
            "style_name": style_name,
            "text": text,
            "normalized_text": _norm_ws(text),
            "runs": runs,
            "props": self.effective_paragraph_props(p_el, style_id),
            "has_omath": has_omath,
            "has_omath_para": has_omath_para,
            "is_display_equation": is_display_equation,
            "has_drawing": has_drawing or has_pict,
            "has_field": has_field,
            "instr_text": instr_text,
            "has_sectpr": has_sectpr,
            "has_break": has_break,
            "has_bookmark": p_el.find(f".//{_q('w:bookmarkStart')}") is not None,
            "section_index": None,
            "zone": None,
        }

    def _read_tables(self) -> list[dict[str, Any]]:
        tables: list[dict[str, Any]] = []
        for idx, tbl in enumerate(self.body.findall(_q("w:tbl"))):
            rows = tbl.findall(_q("w:tr"))
            grid = tbl.find(_q("w:tblGrid"))
            grid_cols = grid.findall(_q("w:gridCol")) if grid is not None else []
            grid_widths = []
            for col in grid_cols:
                raw = col.get(_q("w:w"))
                grid_widths.append(int(raw) if raw and raw.isdigit() else 0)
            tbl_pr = tbl.find(_q("w:tblPr"))
            width_el = tbl_pr.find(_q("w:tblW")) if tbl_pr is not None else None
            layout_el = tbl_pr.find(_q("w:tblLayout")) if tbl_pr is not None else None
            style_el = tbl_pr.find(_q("w:tblStyle")) if tbl_pr is not None else None
            jc_el = tbl_pr.find(_q("w:jc")) if tbl_pr is not None else None
            borders = self._table_borders(tbl, tbl_pr)
            cells: list[list[str]] = []
            for row in rows:
                cells.append([_norm_ws(_text_of(cell)) for cell in row.findall(_q("w:tc"))])
            tables.append(
                {
                    "index": idx,
                    "element": tbl,
                    "rows": len(rows),
                    "cols": len(grid_cols) or (max((len(r) for r in cells), default=0)),
                    "grid_widths_twips": grid_widths,
                    "grid_width_mm": [twips_to_mm(w) for w in grid_widths],
                    "declared_width": (
                        {"type": width_el.get(_q("w:type")), "value": width_el.get(_q("w:w"))}
                        if width_el is not None
                        else None
                    ),
                    "layout": layout_el.get(_q("w:type")) if layout_el is not None else None,
                    "style": style_el.get(_q("w:val")) if style_el is not None else None,
                    "alignment": _ALIGNMENT_MAP.get(jc_el.get(_q("w:val")) or "") if jc_el is not None else None,
                    "borders": borders,
                    "cells": cells,
                }
            )
        return tables

    @staticmethod
    def _table_borders(tbl: etree._Element, tbl_pr: etree._Element | None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "tbl_borders": {},
            "row_borders": [],
            "cell_borders": [],
            "has_vertical": False,
            "has_top": False,
            "has_bottom": False,
            "has_inside_h": False,
        }
        if tbl_pr is not None:
            bdr = tbl_pr.find(_q("w:tblBorders"))
            if bdr is not None:
                for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
                    el = bdr.find(_q(f"w:{edge}"))
                    if el is None:
                        continue
                    out["tbl_borders"][edge] = {
                        "val": el.get(_q("w:val")),
                        "sz": el.get(_q("w:sz")),
                        "color": el.get(_q("w:color")),
                    }
        for row in tbl.findall(_q("w:tr")):
            tr_pr = row.find(_q("w:trPr"))
            if tr_pr is not None:
                bdr = tr_pr.find(_q("w:tblBorders"))
                if bdr is not None:
                    out["row_borders"].append(
                        {edge: bdr.find(_q(f"w:{edge}")).get(_q("w:val")) for edge in ("top", "bottom") if bdr.find(_q(f"w:{edge}")) is not None}
                    )
            for cell in row.findall(_q("w:tc")):
                tc_pr = cell.find(_q("w:tcPr"))
                if tc_pr is None:
                    continue
                bdr = tc_pr.find(_q("w:tcBorders"))
                if bdr is not None:
                    entry = {}
                    for edge in ("top", "left", "bottom", "right"):
                        el = bdr.find(_q(f"w:{edge}"))
                        if el is not None:
                            entry[edge] = el.get(_q("w:val"))
                    if entry:
                        out["cell_borders"].append(entry)
        def _present(val: str | None) -> bool:
            return bool(val) and val not in {"none", "nil"}

        tb = out["tbl_borders"]
        out["has_top"] = _present((tb.get("top") or {}).get("val"))
        out["has_bottom"] = _present((tb.get("bottom") or {}).get("val"))
        out["has_inside_h"] = _present((tb.get("insideH") or {}).get("val"))
        out["has_vertical"] = _present((tb.get("left") or {}).get("val")) or _present(
            (tb.get("right") or {}).get("val")
        ) or _present((tb.get("insideV") or {}).get("val"))
        for entry in out["cell_borders"]:
            if _present(entry.get("left")) or _present(entry.get("right")):
                out["has_vertical"] = True
        return out

    def _assign_sections(self) -> None:
        """Assign each paragraph record to its section index."""
        section_idx = 0
        for rec in self.paragraphs:
            rec["section_index"] = section_idx
            if rec["has_sectpr"]:
                section_idx += 1
        self.section_count = section_idx + 1

    # -- aggregation helpers ------------------------------------------------ #

    def _dominant_run_props(self, container: etree._Element) -> dict[str, Any]:
        """Compute char-weighted dominant run properties under ``container``."""
        weights: Counter[str] = Counter()
        fonts_zh: Counter[str] = Counter()
        fonts_en: Counter[str] = Counter()
        sizes: Counter[str] = Counter()
        bolds: Counter[str] = Counter()
        style_id = None
        for p_el in container.iter(_q("w:p")):
            ppr = p_el.find(_q("w:pPr"))
            if ppr is not None:
                pstyle = ppr.find(_q("w:pStyle"))
                if pstyle is not None:
                    style_id = pstyle.get(_q("w:val"))
            for r_el in p_el.findall(_q("w:r")):
                text = _text_of(r_el)
                if not text:
                    continue
                props = self.effective_run_props(r_el, p_el, style_id)
                weight = len(text)
                weights["chars"] += weight
                if props["font_zh"]:
                    fonts_zh[props["font_zh"]] += weight
                if props["font_en"]:
                    fonts_en[props["font_en"]] += weight
                if props["size_pt"]:
                    sizes[str(props["size_pt"])] += weight
                if props["bold"] is not None:
                    bolds[str(props["bold"])] += weight
        return {
            "font_zh": fonts_zh.most_common(1)[0][0] if fonts_zh else None,
            "font_en": fonts_en.most_common(1)[0][0] if fonts_en else None,
            "size_pt": float(sizes.most_common(1)[0][0]) if sizes else None,
            "bold": (bolds.most_common(1)[0][0] == "True") if bolds else None,
            "distinct_sizes": len(sizes),
            "distinct_fonts_zh": len(fonts_zh),
            "distinct_fonts_en": len(fonts_en),
        }

    # -- zone classification ----------------------------------------------- #

    def classify_zones(self) -> None:
        """Assign a semantic zone to every paragraph record (in place)."""
        state = "cover"
        seen_toc = False
        for rec in self.paragraphs:
            text = rec["normalized_text"]
            style_name = (rec["style_name"] or "")
            rec["state_before"] = state
            if rec["in_table"]:
                rec["zone"] = "table"
                continue
            if _RE_TOC_STYLE.match(style_name) or (
                rec["instr_text"] and re.search(r"\bTOC\b", rec["instr_text"], re.I)
            ):
                rec["zone"] = "toc"
                seen_toc = True
                state = "toc"
                continue
            if not text:
                rec["zone"] = "empty"
                continue
            if rec.get("is_display_equation", rec["has_omath"]):
                rec["zone"] = "equation"
                continue
            if _RE_FIG_CAPTION.match(text) and len(text) <= 120 and text[-1] not in "。；，":
                rec["zone"] = "caption_figure"
                continue
            if _RE_TBL_CAPTION.match(text) and len(text) <= 120 and text[-1] not in "。；，":
                rec["zone"] = "caption_table"
                continue
            if _RE_KEYWORDS.match(text):
                rec["zone"] = "keywords"
                continue
            if _RE_ABSTRACT_ZH.match(text):
                rec["zone"] = "abstract_zh_heading"
                state = "abstract_zh"
                continue
            if _RE_ABSTRACT_EN.match(text):
                rec["zone"] = "abstract_en_heading"
                state = "abstract_en"
                continue
            if _RE_REFERENCES.match(text):
                rec["zone"] = "references_heading"
                state = "references"
                continue
            if _RE_ACK.match(text):
                rec["zone"] = "acknowledgement_heading"
                state = "acknowledgement"
                continue
            if _RE_APPENDIX.match(text) and len(text) <= 40:
                rec["zone"] = "appendix_heading"
                state = "appendix"
                continue
            level = self.heading_level(rec)
            if level is not None:
                rec["zone"] = f"heading_h{level}"
                if state in {"abstract_zh", "abstract_en", "toc"}:
                    state = "body"
                continue
            if state == "cover" and (seen_toc or self._looks_like_body_start(text)):
                state = "body"
            rec["zone"] = state if state != "cover" else "cover"
        for rec in self.paragraphs:
            rec.setdefault("state_before", "cover")

    @staticmethod
    def _looks_like_body_start(text: str) -> bool:
        return bool(_RE_H1_CN.match(text) or _RE_H1_NUM.match(text))

    def heading_level(self, rec: Mapping[str, Any]) -> int | None:
        style_name = rec.get("style_name") or ""
        if _RE_TOC_STYLE.match(style_name):
            return None  # TOC entries mirror headings but are not headings
        match = _RE_HEADING_STYLE.match(style_name) or _RE_HEADING_STYLE_ALT.match(style_name)
        if match:
            try:
                return int(match.group(2) if match.re is _RE_HEADING_STYLE else match.group(1))
            except (ValueError, IndexError):  # pragma: no cover
                pass
        outline = (rec.get("props") or {}).get("outline_level")
        if isinstance(outline, int) and 0 <= outline <= 3:
            return outline + 1
        text = rec.get("normalized_text") or ""
        if not text or len(text) > 80:
            return None
        # Most specific numbering pattern first: "1.1.1" must not match "1".
        if _RE_H4_NUM.match(text):
            return 4
        if _RE_H3_NUM.match(text):
            return 3
        if _RE_H2_NUM.match(text):
            return 2
        if _RE_H1_CN.match(text) or _RE_H1_NUM.match(text):
            return 1
        return None

    # -- placeholders ------------------------------------------------------- #

    def find_placeholders(self) -> dict[str, Any]:
        found: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for rec in self.paragraphs:
            text = rec["text"]
            if not text:
                continue
            for kind, pattern in _PLACEHOLDER_PATTERNS:
                for match in pattern.finditer(text):
                    snippet = match.group(0)
                    if kind == "bracket_en" and re.fullmatch(r"\[\s*\d+\s*\]", snippet):
                        continue  # citation marker, not a placeholder
                    found[kind].append(
                        {"paragraph_index": rec["index"], "zone": rec.get("zone"), "text": snippet}
                    )
        # Content controls
        sdts: list[dict[str, Any]] = []
        sdt_total = 0
        for sdt in self.document_el.iter(_q("w:sdt")):
            sdt_total += 1
            if len(sdts) >= 40:
                continue
            alias = sdt.find(f".//{_q('w:alias')}")
            tag = sdt.find(f".//{_q('w:tag')}")
            sdts.append(
                {
                    "alias": alias.get(_q("w:val")) if alias is not None else None,
                    "tag": tag.get(_q("w:val")) if tag is not None else None,
                    "text": _norm_ws(_text_of(sdt))[:120],
                }
            )
        if sdts:
            found["content_control"] = sdts
            found["content_control_count"] = [{"total": sdt_total}]
        # Fill-in fields
        fill_fields: list[dict[str, Any]] = []
        for instr in self.document_el.iter(_q("w:instrText")):
            value = (instr.text or "").strip()
            if re.search(r"\b(MACROBUTTON|FILLIN|ASK)\b", value, re.I):
                fill_fields.append({"instr": value})
        for fld in self.document_el.iter(_q("w:fldSimple")):
            value = (fld.get(_q("w:instr")) or "").strip()
            if re.search(r"\b(MACROBUTTON|FILLIN|ASK)\b", value, re.I):
                fill_fields.append({"instr": value})
        if fill_fields:
            found["fill_field"] = fill_fields
        # Info / comment tables
        for table in self.tables:
            flat = " ".join(" ".join(row) for row in table["cells"]).lower()
            hits = [kw for kw in _INFO_FORM_KEYWORDS if kw.lower() in flat]
            if hits:
                found["info_form_table"].append(
                    {
                        "table_index": table["index"],
                        "rows": table["rows"],
                        "cols": table["cols"],
                        "keywords": hits,
                        "preview": table["cells"][:3],
                    }
                )
            elif table["rows"] >= 2 and sum(1 for row in table["cells"] for cell in row if not cell) >= 3:
                found["comment_table"].append(
                    {"table_index": table["index"], "rows": table["rows"], "cols": table["cols"]}
                )
        return {k: v for k, v in found.items()}


def analyze_docx(path: str | Path, document: Any | None = None) -> DocxModel:
    """Open ``path`` and return a fully populated :class:`DocxModel`.

    Pass ``document`` (an already-open ``docx.document.Document``) to analyse
    the *same* in-memory tree that is being edited, so that fixes applied to
    model elements are persisted by that document's ``save()``.
    """
    model = DocxModel(path, document=document)
    model.classify_zones()
    return model


# --------------------------------------------------------------------------- #
# Aggregation into a profile
# --------------------------------------------------------------------------- #


def _mode(values: Iterable[Any]) -> Any:
    counter = Counter(v for v in values if v is not None)
    return counter.most_common(1)[0][0] if counter else None


def _weighted_mode(pairs: Iterable[tuple[Any, float]], min_coverage: float = 0.5) -> Any:
    """Return the char-weighted dominant value, honouring *unspecified* weight.

    ``pairs`` may contain ``(None, weight)`` entries meaning "nothing in the
    OOXML inheritance chain specified this property".  If the specified weight
    covers less than ``min_coverage`` of the total, ``None`` is returned so a
    minority formatting fragment never masquerades as the document default.
    """
    specified: Counter[Any] = Counter()
    total = 0.0
    specified_weight = 0.0
    for value, weight in pairs:
        if weight is None:
            continue
        total += float(weight)
        if value is None:
            continue
        specified[value] += float(weight)
        specified_weight += float(weight)
    if not specified or total <= 0:
        return None
    if specified_weight / total < min_coverage:
        return None
    return specified.most_common(1)[0][0]


def _coverage(pairs: Iterable[tuple[Any, float]]) -> float:
    """Return the fraction of total weight that carries a specified value."""
    total = 0.0
    specified_weight = 0.0
    for value, weight in pairs:
        if weight is None:
            continue
        total += float(weight)
        if value is not None:
            specified_weight += float(weight)
    return round(specified_weight / total, 4) if total > 0 else 0.0


def _numbering_candidates(level: int) -> list[str]:
    return {
        1: [
            r"^第\s*[0-9一二三四五六七八九十百]+\s*[章部分篇]",
            r"^\d{1,2}[\s、．.]\s*\S",
            r"^[一二三四五六七八九十]+[、．.]\s*\S",
        ],
        2: [r"^\d{1,2}\.\d{1,2}[\s、．.]?\s*\S", r"^[（(][一二三四五六七八九十]+[)）]"],
        3: [r"^\d{1,2}\.\d{1,2}\.\d{1,2}[\s、．.]?\s*\S"],
        4: [r"^\d{1,2}\.\d{1,2}\.\d{1,2}\.\d{1,2}[\s、．.]?\s*\S"],
    }.get(level, [])


def _numbering_regex(level: int) -> str | None:
    candidates = _numbering_candidates(level)
    return candidates[0] if candidates else None


def _aggregate_body(model: DocxModel) -> dict[str, Any]:
    zh_fonts: list[tuple[Any, float]] = []
    en_fonts: list[tuple[Any, float]] = []
    sizes: list[tuple[Any, float]] = []
    bolds: list[tuple[Any, float]] = []
    line_multiples: list[tuple[Any, float]] = []
    line_pts: list[tuple[Any, float]] = []
    indents_chars: list[tuple[Any, float]] = []
    indents_pt: list[tuple[Any, float]] = []
    alignments: list[tuple[Any, float]] = []
    space_before: list[tuple[Any, float]] = []
    space_after: list[tuple[Any, float]] = []
    samples: list[dict[str, Any]] = []

    for rec in model.paragraphs:
        if rec["in_table"] or rec["zone"] not in {"body", "abstract_zh", "abstract_en"}:
            continue
        text = rec["normalized_text"]
        if len(text) < 20:
            continue
        weight = float(len(text))
        props = rec["props"]
        for run in rec["runs"]:
            run_text = run.get("text") or ""
            if not run_text:
                continue
            run_weight = float(len(run_text))
            if _CJK_RE.search(run_text):
                zh_fonts.append((run["font_zh"], run_weight))
            if _LATIN_RE.search(run_text):
                en_fonts.append((run["font_en"], run_weight))
            sizes.append((run["size_pt"], run_weight))
            bolds.append((run["bold"], run_weight))
        line_multiples.append((props["line_spacing_multiple"], weight))
        line_pts.append((props["line_spacing_pt"], weight))
        if props["first_line_indent_chars"] is not None:
            indents_chars.append((props["first_line_indent_chars"], weight))
        elif props["first_line_indent_pt"] is not None:
            indents_pt.append((props["first_line_indent_pt"], weight))
        else:
            indents_chars.append((None, weight))
        alignments.append((props["alignment"], weight))
        space_before.append((props["space_before_pt"], weight))
        space_after.append((props["space_after_pt"], weight))
        if len(samples) < 5:
            samples.append(
                {
                    "paragraph_index": rec["index"],
                    "text": text[:60],
                    "size_pt": _mode(r["size_pt"] for r in rec["runs"]),
                    "font_zh": _mode(r["font_zh"] for r in rec["runs"]),
                    "alignment": props["alignment"],
                    "line_spacing_multiple": props["line_spacing_multiple"],
                }
            )

    body = {
        "font_zh": _weighted_mode(zh_fonts),
        "font_en": _weighted_mode(en_fonts),
        "size_pt": _weighted_mode(sizes),
        "bold": _weighted_mode(bolds),
        "line_spacing_multiple": _weighted_mode(line_multiples),
        "line_spacing_pt": _weighted_mode(line_pts),
        "line_spacing_rule": "auto" if _weighted_mode(line_multiples) else (
            "exact" if _weighted_mode(line_pts) else None
        ),
        "first_line_indent_chars": _weighted_mode(indents_chars),
        "first_line_indent_pt": _weighted_mode(indents_pt),
        "alignment": _weighted_mode(alignments),
        "space_before_pt": _weighted_mode(space_before),
        "space_after_pt": _weighted_mode(space_after),
    }
    if body["first_line_indent_chars"] is None and body["first_line_indent_pt"] and body["size_pt"]:
        body["first_line_indent_chars"] = round(body["first_line_indent_pt"] / body["size_pt"], 2)
    coverage = {
        "font_zh": _coverage(zh_fonts),
        "font_en": _coverage(en_fonts),
        "size_pt": _coverage(sizes),
        "bold": _coverage(bolds),
        "line_spacing": _coverage(line_multiples) or _coverage(line_pts),
        "first_line_indent": _coverage(indents_chars),
        "alignment": _coverage(alignments),
    }
    return {"body": body, "samples": samples, "coverage": coverage}


def _aggregate_headings(model: DocxModel) -> dict[str, Any]:
    buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    section_headings: list[dict[str, Any]] = []
    for rec in model.paragraphs:
        if rec["in_table"]:
            continue
        zone = rec.get("zone") or ""
        level = model.heading_level(rec)
        if level is None or level > 4:
            continue
        if zone.startswith("heading_h") and rec.get("state_before") in {"body", "abstract_zh", "abstract_en"}:
            buckets[level].append(rec)
        else:
            section_headings.append(
                {
                    "level": level,
                    "zone": zone,
                    "state": rec.get("state_before"),
                    "text": rec["normalized_text"][:50],
                    "size_pt": _mode(r["size_pt"] for r in rec["runs"] if r.get("text")),
                    "font_zh": _mode(r["font_zh"] for r in rec["runs"] if r.get("text")),
                }
            )

    headings: dict[str, Any] = {}
    evidence: dict[str, Any] = {}
    for level in range(1, 5):
        recs = buckets.get(level, [])
        if not recs:
            continue
        zh_fonts: list[tuple[Any, float]] = []
        en_fonts: list[tuple[Any, float]] = []
        sizes: list[tuple[Any, float]] = []
        bolds: list[tuple[Any, float]] = []
        alignments: list[tuple[Any, float]] = []
        keep_next: list[tuple[Any, float]] = []
        page_break: list[tuple[Any, float]] = []
        space_before: list[tuple[Any, float]] = []
        space_after: list[tuple[Any, float]] = []
        numbering: list[str] = []
        for rec in recs:
            text = rec["normalized_text"]
            weight = float(max(len(text), 1))
            props = rec["props"]
            for run in rec["runs"]:
                run_text = run.get("text") or ""
                if not run_text:
                    continue
                run_weight = float(len(run_text))
                if _CJK_RE.search(run_text):
                    zh_fonts.append((run["font_zh"], run_weight))
                if _LATIN_RE.search(run_text):
                    en_fonts.append((run["font_en"], run_weight))
                sizes.append((run["size_pt"], run_weight))
                bolds.append((run["bold"], run_weight))
            alignments.append((props["alignment"], weight))
            keep_next.append((props["keep_with_next"], weight))
            page_break.append((props["page_break_before"], weight))
            space_before.append((props["space_before_pt"], weight))
            space_after.append((props["space_after_pt"], weight))
            num_pr = props.get("num_pr")
            pattern = model.numbering_pattern(
                num_pr.get("num_id") if num_pr else None, num_pr.get("ilvl") if num_pr else None
            )
            if pattern:
                numbering.append(pattern)
            else:
                for candidate in _numbering_candidates(level):
                    if re.match(candidate, text):
                        numbering.append(candidate)
                        break

        headings[f"h{level}"] = {
            "font_zh": _weighted_mode(zh_fonts),
            "font_en": _weighted_mode(en_fonts),
            "size_pt": _weighted_mode(sizes),
            "bold": _weighted_mode(bolds),
            "alignment": _weighted_mode(alignments),
            "keep_with_next": _weighted_mode(keep_next),
            "page_break_before": _weighted_mode(page_break),
            "space_before_pt": _weighted_mode(space_before),
            "space_after_pt": _weighted_mode(space_after),
            "numbering_pattern": _mode(numbering) or _numbering_regex(level),
            "outline_level": level - 1,
        }
        evidence[f"h{level}"] = {
            "count": len(recs),
            "style_ids": sorted({r["style_id"] or "" for r in recs}),
            "style_names": sorted({r["style_name"] or "" for r in recs}),
            "examples": [r["normalized_text"][:50] for r in recs[:4]],
        }
    return {"headings": headings, "evidence": evidence, "section_headings": section_headings}


def _aggregate_captions(model: DocxModel) -> dict[str, Any]:
    out: dict[str, Any] = {"figure_caption": {}, "table_caption": {}}
    for zone, key in (("caption_figure", "figure_caption"), ("caption_table", "table_caption")):
        recs = [r for r in model.paragraphs if r["zone"] == zone and not r["in_table"]]
        if not recs:
            continue
        sizes: list[tuple[Any, float]] = []
        zh_fonts: list[tuple[Any, float]] = []
        en_fonts: list[tuple[Any, float]] = []
        alignments: list[tuple[Any, float]] = []
        keep: list[tuple[Any, float]] = []
        for rec in recs:
            weight = float(max(len(rec["normalized_text"]), 1))
            for run in rec["runs"]:
                text = run.get("text") or ""
                if not text:
                    continue
                run_weight = float(len(text))
                sizes.append((run["size_pt"], run_weight))
                if _CJK_RE.search(text):
                    zh_fonts.append((run["font_zh"], run_weight))
                if _LATIN_RE.search(text):
                    en_fonts.append((run["font_en"], run_weight))
            alignments.append((rec["props"]["alignment"], weight))
            keep.append((rec["props"]["keep_with_next"], weight))
        out[key] = {
            "size_pt": _weighted_mode(sizes),
            "font_zh": _weighted_mode(zh_fonts),
            "font_en": _weighted_mode(en_fonts),
            "alignment": _weighted_mode(alignments),
            "keep_with_next": _weighted_mode(keep),
            "count": len(recs),
            "examples": [r["normalized_text"][:60] for r in recs[:4]],
        }
    return out


def _infer_sections(model: DocxModel) -> dict[str, Any]:
    """Infer per-zone section rules from the real section list."""
    zones = {rec["zone"] for rec in model.paragraphs}
    sections = model.sections
    first = sections[0] if sections else {}
    body_section = sections[-1] if sections else first

    def _hf_summary(section: Mapping[str, Any], kind: str) -> dict[str, Any]:
        entries = ((section.get("header_footer") or {}).get(kind) or {})
        chosen = entries.get("default") or (next(iter(entries.values())) if entries else None)
        if not chosen:
            return {"enabled": False}
        return {
            "enabled": bool(chosen.get("text") or chosen.get("has_page_field")),
            "text": chosen.get("text") or None,
            "alignment": (chosen.get("paragraphs") or [{}])[0].get("alignment"),
            "font_zh": (chosen.get("fonts") or {}).get("font_zh"),
            "font_en": (chosen.get("fonts") or {}).get("font_en"),
            "size_pt": (chosen.get("fonts") or {}).get("size_pt"),
            "show_page_number": chosen.get("has_page_field"),
        }

    def _hf_summary_scoped(section: Mapping[str, Any], kind: str) -> dict[str, Any]:
        """Build a header/footer block restricted to the schema's allowed keys."""
        summary = _hf_summary(section, kind)
        if kind == "header":
            entries = ((section.get("header_footer") or {}).get("header") or {})
            chosen = entries.get("default") or (next(iter(entries.values())) if entries else None)
            if chosen is not None:
                summary["bottom_border"] = chosen.get("has_border")
        else:
            summary.pop("bottom_border", None)
        return summary

    def _block(section: Mapping[str, Any] | None, zone_present: bool, required: bool | None) -> dict[str, Any]:
        section = section or {}
        return {
            "required": required if required is not None else zone_present,
            "page_numbering": section.get("page_number_format"),
            "page_number_restart": section.get("page_number_start"),
            "title_page": section.get("title_page"),
            "odd_even_headers": bool(model.settings.get("evenAndOddHeaders")) or len(
                (section.get("header_refs") or {})
            ) > 1,
            "header": _hf_summary_scoped(section, "header"),
            "footer": _hf_summary_scoped(section, "footer"),
            "notes": None,
        }

    return {
        "cover": _block(first, "cover" in zones, None),
        "abstract_zh": _block(body_section, "abstract_zh_heading" in zones, None),
        "abstract_en": _block(body_section, "abstract_en_heading" in zones, None),
        "toc": _block(first, "toc" in zones, None),
        "body": _block(body_section, True, True),
        "references": _block(body_section, "references_heading" in zones, None),
        "appendix": _block(body_section, "appendix_heading" in zones, None),
    }


def _infer_elements(model: DocxModel, captions: Mapping[str, Any]) -> dict[str, Any]:
    tables = model.tables
    three_line_tables = 0
    bordered_tables = 0
    for table in tables:
        b = table["borders"]
        if b["has_top"] and b["has_bottom"] and not b["has_vertical"]:
            three_line_tables += 1
        elif b["has_top"] or b["has_bottom"] or b["has_vertical"]:
            bordered_tables += 1

    equation_paras = [r for r in model.paragraphs if r["has_omath"]]
    numbered = sum(1 for r in equation_paras if _RE_EQ_NUMBER.search(r["normalized_text"]))

    figure_caption = dict(captions.get("figure_caption") or {})
    table_caption = dict(captions.get("table_caption") or {})
    figure_caption.setdefault("position", "below")
    table_caption.setdefault("position", "above")
    figure_caption["figure_keep_with_next"] = None
    if model.paragraphs:
        fig_keep = [
            r["props"]["keep_with_next"]
            for r in model.paragraphs
            if r["has_drawing"] and r["props"]["keep_with_next"] is not None
        ]
        figure_caption["figure_keep_with_next"] = _mode(fig_keep)

    three_line = bool(three_line_tables and three_line_tables >= bordered_tables)
    # `count` / `examples` are evidence, not profile fields (schema forbids them).
    evidence_only = {"examples", "count"}
    return {
        "figure_caption": {k: v for k, v in figure_caption.items() if k not in evidence_only},
        "table_caption": {k: v for k, v in table_caption.items() if k not in evidence_only},
        "table_style": {
            "type": "three_line" if three_line else ("grid" if bordered_tables else "none"),
            "three_line": three_line,
            "top_border": _mode(t["borders"]["has_top"] for t in tables),
            "bottom_border": _mode(t["borders"]["has_bottom"] for t in tables),
            "header_bottom_border": None,
            "vertical_borders": _mode(t["borders"]["has_vertical"] for t in tables),
            "inside_horizontal_borders": _mode(t["borders"]["has_inside_h"] for t in tables),
            "font_zh": None,
            "font_en": None,
            "size_pt": None,
            "alignment": _mode(t["alignment"] for t in tables),
            "max_width": "printable_width",
        },
        "equation_numbering": {
            "enabled": bool(equation_paras),
            "pattern": r"（章-序）" if numbered else None,
            "alignment": "right" if numbered else None,
            "number_font_en": None,
            "number_size_pt": None,
            "chapter_based": bool(numbered),
        },
        "citation_style": _infer_citation_style(model),
        "references": _infer_reference_block(model),
    }


def _infer_citation_style(model: DocxModel) -> str | None:
    texts = [r["normalized_text"] for r in model.paragraphs if r["zone"] == "references"]
    blob = " ".join(texts)
    if not blob:
        return None
    if re.search(r"\[[A-Z]\]", blob) or re.search(r"\[\d+\]", blob):
        if re.search(r"[A-Z][a-z]+,\s*[A-Z]\.", blob):
            return "gbt7714"
        return "ieee"
    if re.search(r"\(\d{4}\)", blob):
        return "apa"
    return "gbt7714"


def _infer_reference_block(model: DocxModel) -> dict[str, Any]:
    recs = [r for r in model.paragraphs if r["zone"] == "references" and not r["in_table"]]
    sizes: list[tuple[Any, float]] = []
    zh_fonts: list[tuple[Any, float]] = []
    en_fonts: list[tuple[Any, float]] = []
    line_multiples: list[tuple[Any, float]] = []
    hanging: list[tuple[Any, float]] = []
    for rec in recs:
        text = rec["normalized_text"]
        if len(text) < 10:
            continue
        weight = float(len(text))
        for run in rec["runs"]:
            run_text = run.get("text") or ""
            if not run_text:
                continue
            if run["size_pt"]:
                sizes.append((run["size_pt"], len(run_text)))
            if run["font_zh"] and _CJK_RE.search(run_text):
                zh_fonts.append((run["font_zh"], len(run_text)))
            if run["font_en"] and _LATIN_RE.search(run_text):
                en_fonts.append((run["font_en"], len(run_text)))
        if rec["props"]["line_spacing_multiple"] is not None:
            line_multiples.append((rec["props"]["line_spacing_multiple"], weight))
        if rec["props"]["hanging_indent_pt"]:
            hanging.append((True, weight))
    return {
        "font_zh": _weighted_mode(zh_fonts),
        "font_en": _weighted_mode(en_fonts),
        "size_pt": _weighted_mode(sizes),
        "line_spacing_multiple": _weighted_mode(line_multiples),
        "hanging_indent": bool(hanging),
        "numbering": "sequential" if any(re.match(r"^\s*\[\d+\]", r["normalized_text"]) for r in recs) else None,
        "min_count": None,
    }


def _page_block(model: DocxModel) -> tuple[dict[str, Any], dict[str, Any]]:
    sections = model.sections
    if not sections:
        return {}, {"section_count": 0}
    primary = sections[0]
    margins = primary["margins_mm"]
    grid = primary["doc_grid"]
    page = {
        "paper_size": primary["paper_size"],
        "width_mm": primary["width_mm"],
        "height_mm": primary["height_mm"],
        "orientation": primary["orientation"],
        "margins_mm": {
            "top": margins.get("top"),
            "bottom": margins.get("bottom"),
            "left": margins.get("left"),
            "right": margins.get("right"),
        },
        "gutter_mm": margins.get("gutter"),
        "header_distance_mm": margins.get("header"),
        "footer_distance_mm": margins.get("footer"),
        "columns": primary["columns"],
        "column_spacing_mm": primary["column_spacing_mm"],
        "doc_grid": {
            "type": grid["type"],
            "lines_per_page": grid["lines_per_page"],
            "line_pitch_pt": grid["line_pitch_pt"],
            "char_space": grid["char_space"],
        },
    }
    evidence = {
        "section_count": len(sections),
        "sections": [
            {
                "index": s["index"],
                "paper_size": s["paper_size"],
                "width_mm": s["width_mm"],
                "height_mm": s["height_mm"],
                "margins_mm": s["margins_mm"],
                "page_number_format": s["page_number_format"],
                "page_number_start": s["page_number_start"],
                "title_page": s["title_page"],
                "columns": s["columns"],
                "doc_grid": s["doc_grid"],
                "header_refs": s["header_refs"],
                "footer_refs": s["footer_refs"],
                "header_text": {k: v.get("text") for k, v in (s["header_footer"]["header"] or {}).items()},
                "footer_text": {k: v.get("text") for k, v in (s["header_footer"]["footer"] or {}).items()},
                "footer_has_page_field": {
                    k: v.get("has_page_field") for k, v in (s["header_footer"]["footer"] or {}).items()
                },
            }
            for s in sections
        ],
    }
    return page, evidence


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------- #
# Public API — DOCX
# --------------------------------------------------------------------------- #


def extract_docx_profile(
    docx_path: str | Path,
    profile_id: str | None = None,
    out_yaml: str | Path | None = None,
    *,
    include_raw_evidence: bool = True,
) -> dict[str, Any]:
    """Extract a formatting profile from a real ``.docx`` template/document.

    Every value is traced to its OOXML origin in
    ``extraction_metadata.field_sources`` (``docx_style`` / ``docx_direct`` /
    ``docx_theme`` / ``docx_section`` / ``docx_heuristic``).

    ``include_raw_evidence=False`` omits the (potentially large)
    ``extraction_metadata.raw_evidence`` block, which keeps generated YAML
    profiles readable.
    """
    path = Path(docx_path)
    model = analyze_docx(path)

    page, page_evidence = _page_block(model)
    body_agg = _aggregate_body(model)
    heading_agg = _aggregate_headings(model)
    captions = _aggregate_captions(model)
    sections = _infer_sections(model)
    elements = _infer_elements(model, captions)
    placeholders = model.find_placeholders()

    profile = _ps.normalize_profile(
        {
            "profile_id": profile_id or f"extracted_{path.stem}",
            "name": f"Extracted from {path.name}",
            "category": "custom",
            "official_status": "extracted_template",
            "source_url": None,
            "source_year": None,
            "institution": _guess_institution(model),
            "language": _guess_language(model),
            "description": (
                "Machine-extracted OOXML profile. Values marked docx_heuristic were "
                "inferred from paragraph statistics and must be confirmed by a human."
            ),
            "version": TOOL_VERSION,
            "page": page,
            "typography": {"body": body_agg["body"], "headings": heading_agg["headings"]},
            "sections": sections,
            "elements": elements,
        }
    )

    meta = profile["extraction_metadata"]
    meta["source"] = "docx_ooxml"
    meta["source_files"] = [str(path)]
    meta["extracted_at"] = _ps.now_iso()
    meta["tool_version"] = TOOL_VERSION
    meta["confidence"] = "high" if model.styles else "medium"
    meta["notes"] = [
        "Style inheritance resolved through basedOn chains + docDefaults + theme fonts.",
        "Direct paragraph/run formatting is reported separately from style formatting.",
        f"Detected {len(model.sections)} section(s), {len(model.paragraphs)} paragraph record(s), "
        f"{len(model.tables)} top-level table(s).",
    ]
    meta["raw_evidence"] = {
        "sha256": _sha256_file(path),
        "page": page_evidence,
        "body_samples": body_agg["samples"],
        "body_coverage": body_agg.get("coverage"),
        "heading_evidence": heading_agg["evidence"],
        "section_headings": heading_agg.get("section_headings"),
        "caption_evidence": {
            "figure": captions.get("figure_caption", {}).get("examples"),
            "table": captions.get("table_caption", {}).get("examples"),
            "figure_count": captions.get("figure_caption", {}).get("count"),
            "table_count": captions.get("table_caption", {}).get("count"),
        },
        "placeholders": placeholders,
        "styles": [
            {
                "style_id": sid,
                "name": model.style_names.get(sid),
                "type": el.get(_q("w:type")),
                "based_on": (el.find(_q("w:basedOn")).get(_q("w:val")) if el.find(_q("w:basedOn")) is not None else None),
                "has_ppr": el.find(_q("w:pPr")) is not None,
                "has_rpr": el.find(_q("w:rPr")) is not None,
            }
            for sid, el in model.styles.items()
        ],
        "theme_fonts": model.theme_fonts,
        "numbering": {
            "available": model.numbering["available"],
            "abstract_count": len(model.numbering["abstract"]),
            "num_to_abstract": model.numbering["num_to_abstract"],
            "patterns": {f"{k[0]}:{k[1]}": v for k, v in model.numbering["patterns"].items()},
        },
        "settings": model.settings,
        "header_footer_parts": model.header_footer_parts,
        "zone_counts": dict(Counter(r["zone"] for r in model.paragraphs)),
    }

    _annotate_docx_sources(profile, model)

    if not include_raw_evidence:
        meta.pop("raw_evidence", None)

    if out_yaml:
        _ps.dump_profile(profile, out_yaml, validate=False)
    return profile


def _guess_institution(model: DocxModel) -> str | None:
    head = " ".join(r["normalized_text"] for r in model.paragraphs[:40] if r["normalized_text"])
    for keyword in ("西南example", "清华example", "北京example", "浙江example", "上海交通example", "University"):
        if keyword in head:
            return keyword
    return None


def _guess_language(model: DocxModel) -> str | None:
    text = " ".join(r["normalized_text"] for r in model.paragraphs[:200])
    cjk = len(_CJK_RE.findall(text))
    latin = len(_LATIN_RE.findall(text))
    if cjk and latin:
        return "mixed"
    if cjk:
        return "zh"
    if latin:
        return "en"
    return None


def _annotate_docx_sources(profile: dict[str, Any], model: DocxModel) -> None:
    """Attach provenance for every populated leaf."""
    body = profile["typography"]["body"]
    sample_props = None
    for rec in model.paragraphs:
        if rec["zone"] == "body" and len(rec["normalized_text"]) >= 20 and not rec["in_table"]:
            sample_props = rec
            break

    def _src(kind: str, note: str | None = None, confidence: str = "high") -> None:
        _ps.set_field_source(profile, kind, "docx_ooxml", confidence=confidence, uncertainty=note)

    for key in ("paper_size", "width_mm", "height_mm", "orientation", "margins_mm", "gutter_mm",
                "header_distance_mm", "footer_distance_mm", "columns", "doc_grid"):
        _ps.set_field_source(profile, f"page.{key}", "docx_ooxml", confidence="high",
                             evidence="w:sectPr of section 0")
    for key, value in body.items():
        if value is None:
            continue
        source = "docx_style"
        confidence = "high"
        note = None
        if sample_props is not None:
            props = sample_props["props"]
            run = sample_props["runs"][0] if sample_props["runs"] else {}
            if key in {"alignment", "line_spacing_multiple", "line_spacing_pt", "first_line_indent_chars",
                       "first_line_indent_pt", "space_before_pt", "space_after_pt"}:
                source = "docx_direct" if props.get("direct_ppr") else "docx_style"
            elif key in {"font_zh", "font_en", "size_pt", "bold"}:
                source = "docx_direct" if run.get("direct_rpr") else "docx_style"
                if str(run.get("font_zh_source", "")).startswith("theme") or str(
                    run.get("font_en_source", "")
                ).startswith("theme"):
                    source = "docx_theme"
        else:
            confidence = "medium"
            note = "aggregated from paragraph statistics"
        _ps.set_field_source(
            profile,
            f"typography.body.{key}",
            source,
            confidence=confidence,
            uncertainty=note,
            evidence="char-weighted mode over body-zone paragraphs",
        )
    for level_key, block in profile["typography"]["headings"].items():
        for key, value in block.items():
            if value is None:
                continue
            _ps.set_field_source(
                profile,
                f"typography.headings.{level_key}.{key}",
                "docx_heuristic" if key == "numbering_pattern" else "docx_ooxml",
                confidence="medium" if key == "numbering_pattern" else "high",
                uncertainty="inferred from heading text/numbering" if key == "numbering_pattern" else None,
            )
    for group in ("sections", "elements"):
        block = profile.get(group) or {}
        for key, value in block.items():
            if isinstance(value, Mapping):
                for sub_key, sub_value in value.items():
                    if sub_value is None:
                        continue
                    _ps.set_field_source(
                        profile,
                        f"{group}.{key}.{sub_key}",
                        "docx_heuristic",
                        confidence="medium",
                        uncertainty="inferred from document structure / zone classification",
                    )
            elif value is not None:
                _ps.set_field_source(
                    profile,
                    f"{group}.{key}",
                    "docx_heuristic",
                    confidence="medium",
                    uncertainty="inferred from document structure / zone classification",
                )
    if profile["elements"]["citation_style"]:
        _ps.add_uncertainty(
            profile,
            "elements.citation_style",
            "Citation style guessed from reference-entry punctuation; confirm manually.",
            severity="warning",
        )
    if profile["typography"]["body"]["first_line_indent_chars"] is not None:
        _ps.add_uncertainty(
            profile,
            "typography.body.first_line_indent_chars",
            "Converted from w:ind firstLine twips using the body font size when firstLineChars was absent.",
            severity="info",
        )


# --------------------------------------------------------------------------- #
# Public API — PDF (heuristic, explicitly uncertain)
# --------------------------------------------------------------------------- #
# Public API - PDF (heuristic, explicitly uncertain)
# --------------------------------------------------------------------------- #


def extract_pdf_profile(
    pdf_path: str | Path,
    profile_id: str | None = None,
    out_yaml: str | Path | None = None,
) -> dict[str, Any]:
    """Estimate a formatting profile from a rendered ``.pdf``.

    **All** inferred values are tagged ``source: "pdf_heuristic"`` with an
    explicit ``uncertainty`` note.  PDF geometry cannot recover OOXML intent
    (style names, docGrid, theme fonts, numbering definitions), so this function
    never claims exactness.
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    lines, spans, page_width_pt, page_height_pt, page_count = _collect_pdf_lines(path)

    width_mm = round(page_width_pt * 25.4 / 72.0, 2)
    height_mm = round(page_height_pt * 25.4 / 72.0, 2)
    paper = DocxModel._paper_name(width_mm, height_mm)

    body_lines = [ln for ln in lines if ln["band"] == "body"] or lines
    body_spans = [sp for sp in spans if sp["band"] == "body"] or spans

    # --- margins (median across pages) -------------------------------------
    per_page: dict[int, dict[str, float]] = defaultdict(
        lambda: {"x0": 1e9, "x1": -1e9, "y0": 1e9, "y1": -1e9, "pw": 0.0, "ph": 0.0}
    )
    for ln in body_lines:
        rec = per_page[ln["page"]]
        rec["x0"] = min(rec["x0"], ln["bbox"][0])
        rec["x1"] = max(rec["x1"], ln["bbox"][2])
        rec["y0"] = min(rec["y0"], ln["bbox"][1])
        rec["y1"] = max(rec["y1"], ln["bbox"][3])
        rec["pw"] = ln["page_width"]
        rec["ph"] = ln["page_height"]
    margins_mm: dict[str, float | None] = {"top": None, "bottom": None, "left": None, "right": None}
    if per_page:
        margins_mm = {
            "left": round(statistics.median(v["x0"] for v in per_page.values()) * 25.4 / 72.0, 2),
            "right": round(statistics.median(v["pw"] - v["x1"] for v in per_page.values()) * 25.4 / 72.0, 2),
            "top": round(statistics.median(v["y0"] for v in per_page.values()) * 25.4 / 72.0, 2),
            "bottom": round(statistics.median(v["ph"] - v["y1"] for v in per_page.values()) * 25.4 / 72.0, 2),
        }

    # --- body typography (span-level, char weighted) ------------------------
    size_weights: Counter[float] = Counter()
    zh_fonts: Counter[str] = Counter()
    en_fonts: Counter[str] = Counter()
    for span in body_spans:
        weight = len(span["text"])
        size_weights[round(span["size"], 1)] += weight
        if _CJK_RE.search(span["text"]):
            zh_fonts[span["font"]] += weight
        if _LATIN_RE.search(span["text"]):
            en_fonts[span["font"]] += weight
    body_size = size_weights.most_common(1)[0][0] if size_weights else None

    # --- line spacing (consecutive body lines on the same page/column) ------
    line_deltas: list[float] = []
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ln in body_lines:
        by_page[ln["page"]].append(ln)
    for page_lines in by_page.values():
        ordered = sorted(page_lines, key=lambda item: (item["bbox"][1], item["bbox"][0]))
        for prev, curr in zip(ordered, ordered[1:]):
            delta = curr["bbox"][1] - prev["bbox"][1]
            ref_size = max(prev["max_size"], curr["max_size"], 1.0)
            if 0.5 * ref_size <= delta <= 3.2 * ref_size and abs(curr["bbox"][0] - prev["bbox"][0]) < 60:
                line_deltas.append(delta)
    line_spacing_pt = round(statistics.median(line_deltas), 2) if line_deltas else None
    # NOTE: Word's "multiple" line spacing is relative to the font's *natural*
    # line height, not to the point size, so a PDF baseline delta divided by the
    # font size is NOT a Word line-spacing multiple.  Only the point value is
    # reported; the multiple is deliberately left unset.
    line_multiple: float | None = None

    # --- first-line indent (x0 cluster analysis) ----------------------------
    indent_pt: float | None = None
    indent_chars: float | None = None
    text_lines = [
        ln
        for ln in body_lines
        if len(ln["text"].strip()) >= 12
        and body_size
        and abs(ln["max_size"] - body_size) <= body_size * 0.15
    ]
    if text_lines:
        x_hist: Counter[float] = Counter()
        for ln in text_lines:
            x_hist[round(ln["bbox"][0], 0)] += 1
        left_edge = x_hist.most_common(1)[0][0]
        indented = [(x, count) for x, count in x_hist.items() if left_edge + 4 <= x <= left_edge + 80]
        if indented:
            best_x, best_count = max(indented, key=lambda item: item[1])
            if best_count >= max(5, len(text_lines) * 0.05):
                indent_pt = round(best_x - left_edge, 2)
                if body_size:
                    indent_chars = round(indent_pt / body_size, 2)

    # --- headings (line-level numbering regex first, size cluster fallback) --
    headings: dict[str, Any] = {}
    heading_evidence: dict[str, Any] = {}
    # Mark table-like rows: several lines sharing the same baseline band with
    # widely separated left edges are table cells, not headings.
    row_groups: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for ln in lines:
        row_groups[(ln["page"], int(round(ln["bbox"][1] / 2.0)))].append(ln)
    for group in row_groups.values():
        xs = sorted({round(item["bbox"][0], 0) for item in group})
        if len(xs) >= 2 and (xs[-1] - xs[0]) > 40:
            for item in group:
                item["is_table_like"] = True
    median_delta = line_spacing_pt or (body_size * 1.4 if body_size else 18.0)
    gap_before: dict[int, float | None] = {}
    for page_lines in by_page.values():
        ordered = sorted(page_lines, key=lambda item: (item["bbox"][1], item["bbox"][0]))
        prev_y: float | None = None
        for ln in ordered:
            gap_before[id(ln)] = None if prev_y is None else ln["bbox"][1] - prev_y
            prev_y = ln["bbox"][1]

    def _is_heading_candidate(ln: Mapping[str, Any]) -> bool:
        text = ln["text"].strip()
        if not text or len(text) > 40:
            return False
        if ln.get("is_toc_like") or ln.get("is_table_like"):
            return False
        if re.search(r"[。；，、：！？;,.!?]$", text):
            return False
        if len(re.findall(r"[A-Za-z\u4e00-\u9fff]", text)) < 2:
            return False
        if body_size and ln["max_size"] >= body_size * 1.02:
            return True
        gap = gap_before.get(id(ln))
        return gap is not None and gap >= 1.15 * median_delta

    matched_by_level: dict[int, list[tuple[dict[str, Any], str]]] = defaultdict(list)
    for ln in body_lines:
        if not _is_heading_candidate(ln):
            continue
        level, pattern = _pdf_heading_level(ln["text"].strip())
        if level is not None:
            matched_by_level[level].append((ln, pattern))
    for level in sorted(matched_by_level):
        matched = matched_by_level[level]
        size_counter: Counter[float] = Counter()
        zh_counter: Counter[str] = Counter()
        en_counter: Counter[str] = Counter()
        bold_counter: Counter[bool] = Counter()
        pattern_counter: Counter[str] = Counter()
        for ln, regex in matched:
            weight = max(len(ln["text"].strip()), 1)
            size_counter[round(ln["max_size"], 1)] += weight
            bold_counter[ln["bold"]] += weight
            pattern_counter[regex] += 1
            for font, text in ln["fonts"]:
                if _CJK_RE.search(text):
                    zh_counter[font] += len(text)
                if _LATIN_RE.search(text):
                    en_counter[font] += len(text)
        headings[f"h{level}"] = {
            "size_pt": size_counter.most_common(1)[0][0] if size_counter else None,
            "bold": bold_counter.most_common(1)[0][0] if bold_counter else None,
            "alignment": _estimate_line_alignment(matched, page_width_pt, margins_mm),
            "font_zh": zh_counter.most_common(1)[0][0] if zh_counter else None,
            "font_en": en_counter.most_common(1)[0][0] if en_counter else None,
            "numbering_pattern": pattern_counter.most_common(1)[0][0] if pattern_counter else None,
        }
        heading_evidence[f"h{level}"] = {
            "line_count": len(matched),
            "examples": [ln["text"].strip()[:50] for ln, _ in matched[:5]],
            "size_histogram": {str(k): v for k, v in size_counter.most_common(5)},
        }
    if not headings and body_size:
        bigger = [
            ln
            for ln in body_lines
            if ln["max_size"] >= body_size * 1.15
            and 3 <= len(ln["text"].strip()) <= 40
            and not ln.get("is_toc_like")
        ]
        sizes = sorted({round(ln["max_size"], 1) for ln in bigger}, reverse=True)[:4]
        for idx, size in enumerate(sizes, start=1):
            matching = [ln for ln in bigger if round(ln["max_size"], 1) == size]
            headings[f"h{idx}"] = {
                "size_pt": size,
                "bold": Counter(ln["bold"] for ln in matching).most_common(1)[0][0],
                "alignment": None,
                "font_zh": None,
                "font_en": None,
                "numbering_pattern": _numbering_regex(idx),
            }
            heading_evidence[f"h{idx}"] = {
                "line_count": len(matching),
                "examples": [ln["text"].strip()[:50] for ln in matching[:5]],
                "note": "size-cluster fallback (no numbering pattern detected)",
            }

    # --- header / footer / page numbers -------------------------------------
    header_lines = [ln for ln in lines if ln["band"] == "header"]
    footer_lines = [ln for ln in lines if ln["band"] == "footer"]
    header_text = _mode(ln["text"].strip() for ln in header_lines if ln["text"].strip())
    footer_text = _mode(ln["text"].strip() for ln in footer_lines if ln["text"].strip())
    footer_joined = " ".join(ln["text"].strip() for ln in footer_lines)
    page_numbering = None
    if re.search(r"\b[IVXLCDM]{1,6}\b", footer_joined) and not re.search(r"\b\d{1,3}\b", footer_joined):
        page_numbering = "roman_upper"
    elif re.search(r"\b[ivxlcdm]{1,6}\b", footer_joined) and not re.search(r"\b\d{1,3}\b", footer_joined):
        page_numbering = "roman_lower"
    elif re.search(r"\d", footer_joined):
        page_numbering = "arabic"

    profile = _ps.normalize_profile(
        {
            "profile_id": profile_id or f"pdf_extracted_{path.stem}",
            "name": f"PDF-estimated from {path.name}",
            "category": "custom",
            "official_status": "extracted_template",
            "language": "mixed" if (zh_fonts and en_fonts) else ("zh" if zh_fonts else "en"),
            "description": (
                "HEURISTIC profile estimated from rendered PDF geometry. "
                "Every value is an estimate; confirm against the source .docx before enforcing."
            ),
            "version": TOOL_VERSION,
            "page": {
                "paper_size": paper,
                "width_mm": width_mm,
                "height_mm": height_mm,
                "orientation": "landscape" if width_mm > height_mm else "portrait",
                "margins_mm": margins_mm,
                "gutter_mm": None,
                "header_distance_mm": None,
                "footer_distance_mm": None,
                "columns": _estimate_columns(body_lines),
                "column_spacing_mm": None,
                "doc_grid": {
                    "type": None,
                    "lines_per_page": None,
                    "line_pitch_pt": line_spacing_pt,
                    "char_space": None,
                },
            },
            "typography": {
                "body": {
                    "font_zh": zh_fonts.most_common(1)[0][0] if zh_fonts else None,
                    "font_en": en_fonts.most_common(1)[0][0] if en_fonts else None,
                    "size_pt": body_size,
                    "line_spacing_pt": line_spacing_pt,
                    "line_spacing_multiple": line_multiple,
                    "line_spacing_rule": "exact" if line_spacing_pt else None,
                    "first_line_indent_pt": indent_pt,
                    "first_line_indent_chars": indent_chars,
                    "alignment": _estimate_alignment(body_lines, page_width_pt, margins_mm),
                },
                "headings": headings,
            },
            "sections": {
                "body": {
                    "required": True,
                    "page_numbering": page_numbering,
                    "header": {"enabled": bool(header_text), "text": header_text},
                    "footer": {
                        "enabled": bool(footer_text),
                        "text": footer_text,
                        "show_page_number": page_numbering is not None,
                    },
                }
            },
            "elements": {
                "table_style": {"max_width": "printable_width"},
                "citation_style": None,
            },
        }
    )

    meta = profile["extraction_metadata"]
    meta["source"] = "pdf_heuristic"
    meta["source_files"] = [str(path)]
    meta["extracted_at"] = _ps.now_iso()
    meta["tool_version"] = TOOL_VERSION
    meta["confidence"] = "low"
    meta["notes"] = [
        "PDF extraction is geometric/typographic estimation only; it cannot recover "
        "OOXML style names, docGrid, theme fonts, or numbering definitions.",
        f"Analysed {min(page_count, 40)} of {page_count} page(s); "
        f"{len(lines)} text line(s), {len(spans)} span(s).",
    ]
    meta["raw_evidence"] = {
        "sha256": _sha256_file(path),
        "page_count": page_count,
        "line_count": len(lines),
        "span_count": len(spans),
        "body_line_count": len(body_lines),
        "size_histogram": {str(k): v for k, v in size_weights.most_common(12)},
        "font_histogram_zh": dict(zh_fonts.most_common(10)),
        "font_histogram_en": dict(en_fonts.most_common(10)),
        "line_delta_samples": len(line_deltas),
        "indent_candidate_lines": len(text_lines),
        "heading_evidence": heading_evidence,
        "header_band_samples": [ln["text"].strip()[:40] for ln in header_lines[:12]],
        "footer_band_samples": [ln["text"].strip()[:40] for ln in footer_lines[:12]],
    }

    for dotted, value in _ps.iter_leaf_paths(profile):
        if value is None or dotted.startswith("extraction_metadata"):
            continue
        if dotted in {
            "profile_id",
            "name",
            "category",
            "official_status",
            "version",
            "description",
            "language",
        }:
            continue
        _ps.set_field_source(
            profile,
            dotted,
            "pdf_heuristic",
            confidence="low",
            uncertainty="Estimated from rendered PDF geometry; verify against the source document.",
        )
    _ps.add_uncertainty(
        profile,
        "page.margins_mm",
        "Margins derived from the text bounding box, which includes font ascent/descent; "
        "the bottom margin is typically over-estimated by up to one line height.",
        severity="warning",
    )
    _ps.add_uncertainty(
        profile,
        "typography.body.line_spacing_pt",
        "Line spacing derived from median baseline deltas between adjacent body lines; "
        "mixed spacing zones (tables, captions) skew the result.",
        severity="warning",
    )
    _ps.add_uncertainty(
        profile,
        "typography.body.first_line_indent_pt",
        "First-line indent inferred from the second most common left-edge cluster; "
        "list and block-indented paragraphs are not excluded.",
        severity="warning",
    )
    _ps.add_uncertainty(
        profile,
        "typography.body.font_zh",
        "PDF font names are subset/embedded names (e.g. ABCDEF+SimSun) and may need mapping "
        "back to installed font families.",
        severity="warning",
    )
    _ps.add_uncertainty(
        profile,
        "page.columns",
        "Column count estimated from left-edge clustering; single-column documents with "
        "wide tables may be mis-detected.",
        severity="info",
    )

    if out_yaml:
        _ps.dump_profile(profile, out_yaml, validate=False)
    return profile


def _collect_pdf_lines(
    path: Path, max_pages: int = 40
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float, float, int]:
    """Return ``(lines, spans, page_width_pt, page_height_pt, page_count)``."""
    import pymupdf  # noqa: PLC0415 - import pymupdf, never the deprecated fitz alias

    doc = pymupdf.open(str(path))
    lines: list[dict[str, Any]] = []
    spans: list[dict[str, Any]] = []
    page_sizes: list[tuple[float, float]] = []
    try:
        page_count = doc.page_count
        for page_index in range(min(page_count, max_pages)):
            page = doc[page_index]
            rect = page.rect
            page_sizes.append((rect.width, rect.height))
            header_cut = rect.y0 + rect.height * 0.08
            footer_cut = rect.y1 - rect.height * 0.08
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    raw_spans = [s for s in line.get("spans", []) if (s.get("text") or "").strip()]
                    if not raw_spans:
                        continue
                    bbox = tuple(float(v) for v in (line.get("bbox") or (0, 0, 0, 0)))
                    y0, y1 = bbox[1], bbox[3]
                    band = "header" if y1 <= header_cut else ("footer" if y0 >= footer_cut else "body")
                    line_text = "".join(s.get("text") or "" for s in raw_spans)
                    sizes = [float(s.get("size") or 0.0) for s in raw_spans]
                    bold = any(
                        (int(s.get("flags") or 0) & 16) or "bold" in (s.get("font") or "").lower()
                        for s in raw_spans
                    )
                    fonts = [(s.get("font") or "", s.get("text") or "") for s in raw_spans]
                    is_toc_like = False
                    if re.search(r"[.…·]{4,}", line_text):
                        is_toc_like = True
                    elif len(raw_spans) >= 2:
                        last = raw_spans[-1]
                        prev = raw_spans[-2]
                        last_text = (last.get("text") or "").strip()
                        gap = float(last["bbox"][0]) - float(prev["bbox"][2])
                        if gap > 40 and re.fullmatch(r"[\dIVXLCDMivxlcdm]{1,6}", last_text):
                            is_toc_like = True
                    lines.append(
                        {
                            "page": page_index,
                            "bbox": bbox,
                            "text": line_text,
                            "max_size": max(sizes) if sizes else 0.0,
                            "min_size": min(sizes) if sizes else 0.0,
                            "bold": bold,
                            "fonts": fonts,
                            "band": band,
                            "is_toc_like": is_toc_like,
                            "page_width": rect.width,
                            "page_height": rect.height,
                        }
                    )
                    for span in raw_spans:
                        spans.append(
                            {
                                "page": page_index,
                                "text": span.get("text") or "",
                                "size": float(span.get("size") or 0.0),
                                "font": span.get("font") or "",
                                "bbox": tuple(float(v) for v in (span.get("bbox") or (0, 0, 0, 0))),
                                "band": band,
                            }
                        )
    finally:
        doc.close()
    width_pt = statistics.median(w for w, _ in page_sizes) if page_sizes else 595.0
    height_pt = statistics.median(h for _, h in page_sizes) if page_sizes else 842.0
    return lines, spans, width_pt, height_pt, page_count


def _pdf_heading_level(text: str) -> tuple[int | None, str | None]:
    """Classify a PDF text line as a heading level (most specific first)."""
    checks = (
        (4, _RE_H4_NUM.pattern),
        (3, _RE_H3_NUM.pattern),
        (2, _RE_H2_NUM.pattern),
        (1, _RE_H1_CN.pattern),
        (1, _RE_H1_NUM.pattern),
    )
    for level, pattern in checks:
        if re.match(pattern, text):
            return level, pattern
    return None, None


def _estimate_columns(body_lines: Sequence[Mapping[str, Any]]) -> int:
    """Estimate the column count from dominant left-edge clusters."""
    if not body_lines:
        return 1
    hist: Counter[int] = Counter()
    for line in body_lines:
        hist[int(line["bbox"][0] // 20)] += 1
    total = sum(hist.values())
    clusters = sorted(bucket for bucket, count in hist.items() if count >= total * 0.18)
    if len(clusters) < 2:
        return 1
    gaps = [b2 - b1 for b1, b2 in zip(clusters, clusters[1:])]
    wide = [gap for gap in gaps if gap >= 6]
    return 1 + len(wide) if wide else 1


def _estimate_alignment(
    body_lines: Sequence[Mapping[str, Any]],
    page_width_pt: float,
    margins_mm: Mapping[str, float | None],
) -> str | None:
    if not body_lines:
        return None
    left = margins_mm.get("left") or 0
    right = margins_mm.get("right") or 0
    text_left_pt = left * 72.0 / 25.4
    text_right_pt = page_width_pt - right * 72.0 / 25.4
    width = text_right_pt - text_left_pt
    if width <= 0:
        return None
    ratios = [
        (line["bbox"][2] - line["bbox"][0]) / width
        for line in body_lines
        if len(line["text"].strip()) >= 25
    ]
    if not ratios:
        return None
    return "justify" if statistics.median(ratios) > 0.9 else "left"


def _estimate_line_alignment(
    matched: Sequence[tuple[Mapping[str, Any], str]],
    page_width_pt: float,
    margins_mm: Mapping[str, float | None],
) -> str | None:
    if not matched:
        return None
    left = margins_mm.get("left") or 0
    right = margins_mm.get("right") or 0
    text_left_pt = left * 72.0 / 25.4
    text_width = page_width_pt - text_left_pt - right * 72.0 / 25.4
    if text_width <= 0:
        return None
    centres = []
    for line, _ in matched:
        x0, _, x1, _ = line["bbox"]
        centres.append(((x0 + x1) / 2.0 - text_left_pt) / text_width)
    median_centre = statistics.median(centres)
    if 0.4 <= median_centre <= 0.6:
        return "center"
    if median_centre < 0.4:
        return "left"
    return "right"


def extract_profile(
    path: str | Path,
    profile_id: str | None = None,
    out_yaml: str | Path | None = None,
) -> dict[str, Any]:
    """Dispatch to the DOCX or PDF extractor based on the file suffix."""
    candidate = Path(path)
    suffix = candidate.suffix.lower()
    if suffix == ".docx":
        return extract_docx_profile(candidate, profile_id=profile_id, out_yaml=out_yaml)
    if suffix == ".pdf":
        return extract_pdf_profile(candidate, profile_id=profile_id, out_yaml=out_yaml)
    raise ValueError(f"unsupported template file type: {candidate.suffix!r}")
