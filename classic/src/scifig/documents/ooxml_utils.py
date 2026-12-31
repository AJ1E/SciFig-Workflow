"""Portable Word OOXML helpers; no Word process or global template is required."""
from __future__ import annotations

import math
import re
import shutil
from pathlib import Path

from docx.enum.section import WD_ORIENT, WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

CHINESE_FONT_SIZES = {
    "初号": 42, "小初": 36, "一号": 26, "小一": 24, "二号": 22,
    "小二": 18, "三号": 16, "小三": 15, "四号": 14, "小四": 12,
    "五号": 10.5, "小五": 9, "六号": 7.5,
}
CHINESE_SIZE_MAP = CHINESE_FONT_SIZES


def parse_size_pt(val):
    """Resolve a Chinese size name, numeric points, or a ``12pt`` string."""
    if isinstance(val, bool):
        raise ValueError("A font size must be positive points")
    if isinstance(val, str):
        val = val.strip()
        if val in CHINESE_FONT_SIZES:
            return float(CHINESE_FONT_SIZES[val])
        val = re.sub(r"\s*(?:pt|磅)$", "", val, flags=re.I)
    size = float(val)
    if not math.isfinite(size) or size <= 0:
        raise ValueError("A font size must be positive finite points")
    return size


def _child(parent, tag):
    found = parent.find(qn(tag))
    if found is None:
        found = OxmlElement(tag)
        parent.append(found)
    return found


def set_run_fonts(rPr_or_run, east_asia="宋体", ascii_font="Times New Roman",
                  h_ansi=None, cs_font=None):
    """Set explicit font slots while preserving all unrelated run properties.

    ``None`` for east_asia/ascii_font leaves that slot inherited. hAnsi and cs
    default to ascii_font. Only conflicting theme attributes for set slots go.
    """
    obj = rPr_or_run
    if hasattr(obj, "_r"):
        rpr = obj._r.get_or_add_rPr()
    elif hasattr(obj, "_element") and hasattr(obj._element, "get_or_add_rPr"):
        rpr = obj._element.get_or_add_rPr()
    elif obj.tag == qn("w:r"):
        rpr = obj.get_or_add_rPr()
    else:
        rpr = obj
    fonts = rpr.get_or_add_rFonts() if hasattr(rpr, "get_or_add_rFonts") else _child(rpr, "w:rFonts")
    slots = {"eastAsia": east_asia, "ascii": ascii_font,
             "hAnsi": h_ansi if h_ansi is not None else ascii_font,
             "cs": cs_font if cs_font is not None else ascii_font}
    themes = {"eastAsia": "eastAsiaTheme", "ascii": "asciiTheme",
              "hAnsi": "hAnsiTheme", "cs": "cstheme"}
    for slot, value in slots.items():
        if value is not None:
            fonts.set(qn(f"w:{slot}"), str(value))
            fonts.attrib.pop(qn(f"w:{themes[slot]}"), None)
    return fonts


def set_paragraph_style_format(style, font_zh, font_en, size_pt,
        line_spacing_pt=None, line_spacing_multiple=None, space_before_pt=0,
        space_after_pt=0, first_line_indent_chars=None, alignment=None, bold=None,
        keep_with_next=None, keep_lines_together=None, page_break_before=None):
    if line_spacing_pt is not None and line_spacing_multiple is not None:
        raise ValueError("Choose exact or multiple line spacing")
    size = parse_size_pt(size_pt)
    set_run_fonts(style, font_zh, font_en)
    style.font.size = Pt(size)
    # Complex-script size must agree without overriding unrelated font properties.
    _child(style.element.get_or_add_rPr(), "w:szCs").set(qn("w:val"), str(round(size * 2)))
    if bold is not None:
        style.font.bold = bold
    pf = style.paragraph_format
    pf.space_before, pf.space_after = Pt(space_before_pt), Pt(space_after_pt)
    if line_spacing_pt is not None:
        pf.line_spacing = Pt(line_spacing_pt)
    elif line_spacing_multiple is not None:
        pf.line_spacing = float(line_spacing_multiple)
    if first_line_indent_chars is not None:
        chars = float(first_line_indent_chars)
        if chars < 0:
            raise ValueError("first_line_indent_chars cannot be negative")
        pf.first_line_indent = Pt(chars * size)
        ind = style.element.get_or_add_pPr().get_or_add_ind()
        ind.set(qn("w:firstLineChars"), str(int(chars * 100)))
        for attr in ("hanging", "hangingChars"):
            ind.attrib.pop(qn(f"w:{attr}"), None)
    if alignment is not None:
        if isinstance(alignment, str):
            alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT,
                "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                "distribute": WD_ALIGN_PARAGRAPH.DISTRIBUTE}[alignment.lower()]
        pf.alignment = alignment
    for attr, value in (("keep_with_next", keep_with_next),
            ("keep_together", keep_lines_together), ("page_break_before", page_break_before)):
        if value is not None:
            setattr(pf, attr, value)
    return style


def configure_page_setup(section, paper="A4", margin_top_mm=25.4,
        margin_bottom_mm=25.4, margin_left_mm=31.7, margin_right_mm=31.7,
        gutter_mm=0.0, header_dist_mm=15.0, footer_dist_mm=17.5,
        orientation="portrait", columns=1, different_first_page=False,
        odd_even_headers=False):
    sizes = {"A4": (210, 297), "A3": (297, 420), "A5": (148, 210),
             "LETTER": (215.9, 279.4), "LEGAL": (215.9, 355.6)}
    if orientation not in ("portrait", "landscape"):
        raise ValueError("orientation must be portrait or landscape")
    if isinstance(columns, bool) or int(columns) != columns or columns < 1:
        raise ValueError("columns must be a positive integer")
    width, height = sizes[paper.upper()]
    if orientation == "landscape":
        width, height = height, width
    section.orientation = WD_ORIENT.LANDSCAPE if orientation == "landscape" else WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = Mm(width), Mm(height)
    for attr, val in (("top_margin", margin_top_mm), ("bottom_margin", margin_bottom_mm),
            ("left_margin", margin_left_mm), ("right_margin", margin_right_mm),
            ("gutter", gutter_mm), ("header_distance", header_dist_mm), ("footer_distance", footer_dist_mm)):
        if val < 0:
            raise ValueError(f"{attr} cannot be negative")
        setattr(section, attr, Mm(val))
    cols = _child(section._sectPr, "w:cols")
    for old in list(cols):
        cols.remove(old)
    cols.set(qn("w:num"), str(int(columns)))
    cols.set(qn("w:equalWidth"), "1")
    section.different_first_page_header_footer = different_first_page
    section._document_part.settings.odd_and_even_pages_header_footer = odd_even_headers
    return section


def add_field(paragraph, instr_text, placeholder=""):
    """Append a complete complex field, returning its result run."""
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    paragraph.add_run()._r.append(begin)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instr_text.strip()} "
    paragraph.add_run()._r.append(instr)
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    paragraph.add_run()._r.append(separate)
    result = paragraph.add_run(placeholder)
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    paragraph.add_run()._r.append(end)
    return result


def _bookmark_start(name, bookmark_id):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}", name):
        raise ValueError("Bookmarks need a Word-safe ASCII name (max 40 characters)")
    if int(bookmark_id) < 0:
        raise ValueError("bookmark_id cannot be negative")
    el = OxmlElement("w:bookmarkStart")
    el.set(qn("w:id"), str(int(bookmark_id)))
    el.set(qn("w:name"), name)
    return el


def _bookmark_end(bookmark_id):
    el = OxmlElement("w:bookmarkEnd")
    el.set(qn("w:id"), str(int(bookmark_id)))
    return el


def add_bookmark(paragraph, name, bookmark_id):
    root = paragraph._p.getroottree().getroot()
    if any(el.get(qn("w:name")) == name or el.get(qn("w:id")) == str(bookmark_id)
           for el in root.xpath(".//w:bookmarkStart")):
        raise ValueError("Duplicate bookmark name or id")
    start = _bookmark_start(name, bookmark_id)
    index = 1 if paragraph._p.pPr is not None else 0
    paragraph._p.insert(index, start)
    paragraph._p.append(_bookmark_end(bookmark_id))
    return paragraph


def add_cross_reference(paragraph, bookmark_name, display_text=""):
    _bookmark_start(bookmark_name, 0)  # validate before creating a field instruction
    return add_field(paragraph, f"REF {bookmark_name} \\h", display_text)


def set_header_footer(section, header_text=None, footer_page_num=True,
        page_num_format="decimal", restart_page_num=None, header_bottom_border=True):
    formats = {"decimal", "upperRoman", "lowerRoman", "upperLetter", "lowerLetter"}
    if page_num_format not in formats:
        raise ValueError(f"Unsupported page number format: {page_num_format}")
    pg = _child(section._sectPr, "w:pgNumType")
    pg.set(qn("w:fmt"), page_num_format)
    if restart_page_num is not None:
        if int(restart_page_num) < 1:
            raise ValueError("restart_page_num must be positive")
        pg.set(qn("w:start"), str(int(restart_page_num)))
    else:
        pg.attrib.pop(qn("w:start"), None)
    headers = [section.header]
    footers = [section.footer]
    if section.different_first_page_header_footer:
        headers.append(section.first_page_header)
        footers.append(section.first_page_footer)
    if section._document_part.settings.odd_and_even_pages_header_footer:
        headers.append(section.even_page_header)
        footers.append(section.even_page_footer)
    if header_text is not None:
        for header in headers:
            header.is_linked_to_previous = False
            p = header.paragraphs[0]
            p.clear()
            set_run_fonts(p.add_run(header_text))
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            ppr = p._p.get_or_add_pPr()
            borders = ppr.find(qn("w:pBdr"))
            if header_bottom_border:
                border = _child(_child(ppr, "w:pBdr"), "w:bottom")
                for key, value in {"val": "single", "sz": "4", "space": "1", "color": "auto"}.items():
                    border.set(qn(f"w:{key}"), value)
            elif borders is not None:
                bottom = borders.find(qn("w:bottom"))
                if bottom is not None:
                    borders.remove(bottom)
    for footer in footers:
        footer.is_linked_to_previous = False
        p = footer.paragraphs[0]
        p.clear()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if footer_page_num:
            add_field(p, "PAGE", "1")
    return section


def add_section_break(doc, break_type="new_page"):
    kinds = {"new_page": WD_SECTION_START.NEW_PAGE, "continuous": WD_SECTION_START.CONTINUOUS,
             "odd_page": WD_SECTION_START.ODD_PAGE, "even_page": WD_SECTION_START.EVEN_PAGE,
             "new_column": WD_SECTION_START.NEW_COLUMN}
    return doc.add_section(kinds[break_type])


def add_page_break(doc):
    return doc.add_page_break()


def add_toc_placeholder(doc, title="目录", levels="1-3"):
    if not re.fullmatch(r"[1-9]-[1-9]", levels) or levels[0] > levels[2]:
        raise ValueError("TOC levels must be an ascending range such as 1-3")
    doc.add_paragraph(title, style="TOC Heading")
    p = doc.add_paragraph()
    add_field(p, f'TOC \\o "{levels}" \\h \\z \\u', "右键更新目录 / Update field")
    return p


def add_caption(doc, label="图", seq_name="Figure", text="", bookmark_name=None,
                style_name=None, above=False):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", seq_name):
        raise ValueError("Invalid sequence identifier")
    p = doc.add_paragraph(style=style_name or "Caption")
    p.paragraph_format.keep_together = True
    p.paragraph_format.keep_with_next = bool(above)
    p.add_run(f"{label} ")
    bookmark_id = None
    if bookmark_name:
        root = doc.element
        existing = root.xpath(".//w:bookmarkStart")
        if any(el.get(qn("w:name")) == bookmark_name for el in existing):
            raise ValueError("Duplicate bookmark name")
        bookmark_id = max((int(el.get(qn("w:id"))) for el in existing), default=-1) + 1
        p._p.append(_bookmark_start(bookmark_name, bookmark_id))
    add_field(p, f"SEQ {seq_name} \\* ARABIC", "0")
    if bookmark_id is not None:
        p._p.append(_bookmark_end(bookmark_id))
    p.add_run(f"  {text}" if text else "")
    return p


def copy_docx_safely(src, dst, *, overwrite=False):
    """Copy to a distinct path, refusing existing destinations by default."""
    src, dst = Path(src).resolve(), Path(dst).resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    if src == dst or (dst.exists() and src.samefile(dst)):
        raise ValueError("The working copy must differ from the source")
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation also closes the check/create race for concurrent callers.
    with src.open("rb") as source, dst.open("wb" if overwrite else "xb") as target:
        shutil.copyfileobj(source, target)
    return dst
