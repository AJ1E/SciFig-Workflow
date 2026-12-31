"""Real runnable negative samples for the 20 SciFig v3.1 document defect classes.

The fixtures are generated deterministically into
``documents/validation/defects/`` from ordinary ``.docx`` / ``.pdf`` primitives
(python-docx, PyMuPDF, Pillow); no Word COM, no installs, no network. Every
test invokes an existing SciFig detector on the real artifact. Two classes that
existing modules miss (table continuation without repeated header, embedded
Latin font turning CJK text into missing glyphs/question marks) are caught by
the independent detectors in :mod:`scifig.documents.defects`.
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt
from PIL import Image, ImageDraw
import pymupdf as fitz

from scifig.documents import citations, compliance, defects, doc_diff, equations, profile_schema
from scifig.documents.ooxml_utils import (
    add_cross_reference,
    add_field,
    configure_page_setup,
    set_paragraph_style_format,
    set_run_fonts,
)
from scifig.documents.pdf_review import audit_pdf_layout

import tempfile
REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(tempfile.mkdtemp(prefix="scifig_doc_defects_"))
PROFILE_ID = "zh_academic_paper"

_WINDIR = Path(os.environ.get("WINDIR", r"C:\Windows"))
SIM = _WINDIR / "Fonts" / "simsun.ttc"
TIMES = _WINDIR / "Fonts" / "times.ttf"
ARIAL = _WINDIR / "Fonts" / "arial.ttf"

# 20 defect classes (D01..D20), matching docs/v3.1/defect_results.md.
DEFECT_CLASSES: list[dict[str, Any]] = [
    {"id": "D01", "slug": "font_inconsistent", "title_zh": "字体不统一", "fixture": "d01_font_inconsistent.docx",
     "existing": "compliance", "expected_existing": True},
    {"id": "D02", "slug": "heading_font_size", "title_zh": "标题字号错误", "fixture": "d02_heading_font_size.docx",
     "existing": "compliance", "expected_existing": True},
    {"id": "D03", "slug": "line_spacing", "title_zh": "行距错误", "fixture": "d03_line_spacing.docx",
     "existing": "compliance", "expected_existing": True},
    {"id": "D04", "slug": "first_line_indent", "title_zh": "首行缩进错误", "fixture": "d04_first_line_indent.docx",
     "existing": "compliance", "expected_existing": True},
    {"id": "D05", "slug": "orphan_heading", "title_zh": "标题孤立", "fixture": "d05_orphan_heading.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D06", "slug": "image_cropped", "title_zh": "图片裁切", "fixture": "d06_image_cropped.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D07", "slug": "image_stretched", "title_zh": "图片拉伸", "fixture": "d07_image_stretched.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D08", "slug": "image_lowres", "title_zh": "图片低清", "fixture": "d08_image_lowres.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D09", "slug": "figure_caption_split", "title_zh": "图题分离", "fixture": "d09_figure_caption_split.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D10", "slug": "table_overflow", "title_zh": "表格超宽", "fixture": "d10_table_overflow.docx",
     "existing": "compliance", "expected_existing": True},
    {"id": "D11", "slug": "table_cross_page", "title_zh": "表格错误跨页（续页未重复表头）",
     "fixture": "d11_table_cross_page.pdf", "existing": "pdf_review", "expected_existing": False},
    {"id": "D12", "slug": "page_number_gap", "title_zh": "页码断裂", "fixture": "d12_page_number_gap.pdf",
     "existing": "pdf_review", "expected_existing": True},
    {"id": "D13", "slug": "equation_number_misaligned", "title_zh": "公式编号错位",
     "fixture": "d13_equation_number_misaligned.docx", "existing": "equations", "expected_existing": True},
    {"id": "D14", "slug": "crossref_broken", "title_zh": "交叉引用失效", "fixture": "d14_broken_crossref.docx",
     "existing": "equations", "expected_existing": True},
    {"id": "D15", "slug": "reference_missing", "title_zh": "参考文献漏引", "fixture": "d15_missing_reference.docx",
     "existing": "citations", "expected_existing": True},
    {"id": "D16", "slug": "missing_cjk_font", "title_zh": "中文字体缺失（嵌入拉丁字体）",
     "fixture": "d16_missing_cjk_font.pdf", "existing": "pdf_review", "expected_existing": False},
    {"id": "D17", "slug": "body_text_deleted", "title_zh": "正文删除", "fixture": "d17_body_text_deleted.docx",
     "existing": "doc_diff", "expected_existing": True},
    {"id": "D18", "slug": "number_changed", "title_zh": "数字变化", "fixture": "d18_number_changed.docx",
     "existing": "doc_diff", "expected_existing": True},
    {"id": "D19", "slug": "formula_changed", "title_zh": "公式变化", "fixture": "d19_formula_changed.docx",
     "existing": "doc_diff", "expected_existing": True},
    {"id": "D20", "slug": "blank_page", "title_zh": "空白页", "fixture": "d20_blank_page.pdf",
     "existing": "pdf_review", "expected_existing": True},
]


# --------------------------------------------------------------------------- #
# Font / DOCX helpers
# --------------------------------------------------------------------------- #


def _require_fonts() -> None:
    missing = [p.name for p in (SIM, TIMES, ARIAL) if not p.is_file()]
    if missing:
        pytest.skip(f"required Windows fonts missing: {missing}")


def _set_run(run: Any, zh: str, en: str, size: float, bold: bool = False) -> None:
    set_run_fonts(run, zh, en)
    run.font.size = Pt(size)
    run.font.bold = bold


def _add_grid(section: Any) -> None:
    sect_pr = section._sectPr
    grid = sect_pr.find(qn("w:docGrid"))
    if grid is None:
        grid = OxmlElement("w:docGrid")
        sect_pr.append(grid)
    grid.set(qn("w:type"), "lines")
    grid.set(qn("w:linePitch"), "317")


def _add_body(doc: Any, text: str, zh: str = "宋体", size: float = 10.5, indent: float = 2.0) -> Any:
    p = doc.add_paragraph()
    # Explicit pStyle so the shared DocxModel resolves the Normal style chain
    # (python-docx omits pStyle for the default paragraph style).
    ppr = p._p.get_or_add_pPr()
    pstyle = ppr.find(qn("w:pStyle"))
    if pstyle is None:
        pstyle = OxmlElement("w:pStyle")
        ppr.insert(0, pstyle)
    pstyle.set(qn("w:val"), "Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    ind = p._p.get_or_add_pPr().get_or_add_ind()
    if indent is None:
        ind.set(qn("w:firstLine"), "0")
        ind.set(qn("w:firstLineChars"), "0")
    else:
        pf.first_line_indent = Pt(indent * size)
        ind.set(qn("w:firstLineChars"), str(int(indent * 100)))
        ind.set(qn("w:firstLine"), str(int(round(indent * size * 20))))
    run = p.add_run(text)
    _set_run(run, zh, "Times New Roman", size)
    return p


def _build_clean_docx(path: Path, *, equation_latex: str = "a^2 + b^2 = c^2", pure_chinese: bool = False) -> Path:
    """Build a fully compliant zh_academic_paper DOCX (zero compliance fails)."""
    doc = Document()
    normal = doc.styles["Normal"]
    set_paragraph_style_format(
        normal, "宋体", "Times New Roman", 10.5,
        line_spacing_multiple=1.25, space_before_pt=0, space_after_pt=0,
        first_line_indent_chars=2.0, alignment="justify",
    )
    hcfg = {1: (15.0, "center"), 2: (12.0, "left"), 3: (10.5, "left"), 4: (10.5, "left")}
    hzh = {1: "黑体", 2: "黑体", 3: "黑体", 4: "宋体"}
    for lvl, (sz, al) in hcfg.items():
        st = doc.styles[f"Heading {lvl}"]
        set_paragraph_style_format(
            st, hzh[lvl], "Times New Roman", sz,
            space_before_pt=6, space_after_pt=6, alignment=al, bold=True,
            keep_with_next=True, first_line_indent_chars=0,
        )

    sec = configure_page_setup(
        doc.sections[0], paper="A4", margin_top_mm=25.4, margin_bottom_mm=25.4,
        margin_left_mm=25.4, margin_right_mm=25.4, gutter_mm=0.0,
        header_dist_mm=15.0, footer_dist_mm=17.5,
    )
    _add_grid(sec)

    cover = doc.add_paragraph()
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_run(cover.add_run("测试论文封面"), "黑体", "Times New Roman", 22.0, True)

    body_sec = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_page_setup(
        body_sec, paper="A4", margin_top_mm=25.4, margin_bottom_mm=25.4,
        margin_left_mm=25.4, margin_right_mm=25.4, gutter_mm=0.0,
        header_dist_mm=15.0, footer_dist_mm=17.5,
    )
    _add_grid(body_sec)
    pg = OxmlElement("w:pgNumType")
    pg.set(qn("w:fmt"), "decimal")
    pg.set(qn("w:start"), "1")
    body_sec._sectPr.append(pg)
    body_sec.footer.is_linked_to_previous = False
    fp = body_sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_field(fp, "PAGE", "1")

    abstract_heading = doc.add_paragraph()
    _set_run(abstract_heading.add_run("摘要"), "黑体", "Times New Roman", 15.0, True)
    abstract_text = (
        "本文围绕联邦学习中的通信效率问题展开研究，通过对真实实验结果的系统分析，"
        "提出一种兼顾模型精度与通信开销的自适应策略，并在多个公开数据集上验证了方法的有效性。"
    )
    body1_text = (
        "实验结果表明该方法将通信量降低了 42.5%。本文围绕联邦学习中的通信效率问题展开研究 [1]，"
        "提出一种兼顾模型精度与通信开销的自适应策略，并在多个公开数据集上验证了方法的有效性。"
    )
    if not pure_chinese:
        abstract_text = "Federated Learning " + abstract_text
        body1_text = "Federated Learning " + body1_text
    _add_body(doc, abstract_text)
    kw = doc.add_paragraph()
    _set_run(kw.add_run("关键词：联邦学习；通信优化；自适应调度"), "宋体", "Times New Roman", 10.5)

    def add_heading(text: str, lvl: int) -> None:
        p = doc.add_paragraph(style=f"Heading {lvl}")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if lvl == 1 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.page_break_before = False
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        _set_run(p.add_run(text), hzh[lvl], "Times New Roman", hcfg[lvl][0], True)

    if pure_chinese:
        add_heading("1 绪论", 1)
    else:
        add_heading("1 Introduction 绪论", 1)
    _add_body(doc, body1_text)
    if pure_chinese:
        add_heading("1.1 研究背景", 2)
    else:
        add_heading("1.1 Research Background 研究背景", 2)
    _add_body(doc, "近年来，随着数据隐私保护法规的不断完善，联邦学习作为一种分布式机器学习范式受到广泛关注，其核心思想是在不共享原始数据的前提下协同训练全局模型。")
    if pure_chinese:
        add_heading("1.1.1 国内外研究现状", 3)
    else:
        add_heading("1.1.1 Related Work 国内外研究现状", 3)
    _add_body(doc, "现有研究主要集中在梯度压缩、客户端采样与本地迭代次数优化等方向，但对于异构环境下通信轮次与模型收敛之间的权衡仍然缺乏统一的理论分析框架。")
    if pure_chinese:
        add_heading("1.1.1.1 本文贡献", 4)
    else:
        add_heading("1.1.1.1 Contributions 本文贡献", 4)
    _add_body(doc, "本文的主要贡献包括构建可复现的联邦学习实验基线、提出通信量感知的调度方法，以及公开完整的实验配置与统计分析脚本，便于后续研究者进行对比验证。")

    eq_res = equations.insert_display_equation(
        doc, equation_latex, number="1-1", auto_seq=False, bookmark_name="eq_clean"
    )
    assert eq_res["mode"] == "omml", eq_res["warnings"]

    caption = doc.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.keep_with_next = True
    caption.paragraph_format.line_spacing = 1.0
    ind = caption._p.get_or_add_pPr().get_or_add_ind()
    ind.set(qn("w:firstLineChars"), "0")
    ind.set(qn("w:firstLine"), "0")
    _set_run(caption.add_run("表1 实验参数设置"), "宋体", "Times New Roman", 9.0, False)

    table = doc.add_table(rows=3, cols=3)
    table.alignment = 1
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge, val in (("top", "single"), ("bottom", "single"), ("left", "none"),
                      ("right", "none"), ("insideH", "none"), ("insideV", "none")):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        if val == "single":
            el.set(qn("w:sz"), "8")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), "8505")
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    for gc in table._tbl.tblGrid.findall(qn("w:gridCol")):
        gc.set(qn("w:w"), "2835")
    rows_data = [["参数", "取值", "说明"], ["学习率", "0.01", "Adam"], ["批大小", "64", "本地训练"]]
    for ri, row in enumerate(table.rows):
        for ci, cell in enumerate(row.cells):
            cell.width = Mm(50)
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cind = cp._p.get_or_add_pPr().get_or_add_ind()
            cind.set(qn("w:firstLineChars"), "0")
            cind.set(qn("w:firstLine"), "0")
            _set_run(cp.add_run(rows_data[ri][ci]), "宋体", "Times New Roman", 9.0, ri == 0)

    ref_head = doc.add_paragraph()
    _set_run(ref_head.add_run("参考文献"), "黑体", "Times New Roman", 15.0, True)
    ref_entry = doc.add_paragraph()
    _set_run(
        ref_entry.add_run("[1] 张三. 联邦学习通信优化研究[J]. 计算机学报, 2023, 46(1): 1-12."),
        "宋体", "Times New Roman", 9.0,
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


def _body_paragraphs(doc: Any) -> list[Any]:
    """Body/abstract paragraphs that comply's TYPO rules evaluate (len >= 30)."""
    out = []
    for p in doc.paragraphs:
        text = p.text.strip()
        if p.style.name.lower().startswith("heading"):
            continue
        if len(text) < 30:
            continue
        if text.startswith(("表", "图", "参考文献", "[")):
            continue
        out.append(p)
    return out


def _find_paragraph(doc: Any, needle: str) -> Any:
    for p in doc.paragraphs:
        if needle in p.text:
            return p
    raise AssertionError(f"paragraph containing {needle!r} not found")


def _data_table(doc: Any) -> Any:
    for table in doc.tables:
        if len(table.rows) >= 2:
            return table
    raise AssertionError("data table not found")


def _build_docx_defects(clean_path: Path) -> None:
    # D01: one body paragraph uses 仿宋 instead of 宋体 (minority, font family mix)
    doc = Document(str(clean_path))
    target = _find_paragraph(doc, "实验结果表明")
    for run in target.runs:
        rpr = run._r.get_or_add_rPr()
        rfonts = rpr.get_or_add_rFonts()
        rfonts.set(qn("w:eastAsia"), "仿宋")
    doc.save(str(OUT_DIR / "d01_font_inconsistent.docx"))

    # D02: H1 runs set to 12 pt instead of required 15 pt
    doc = Document(str(clean_path))
    for p in doc.paragraphs:
        if p.style.name.lower() == "heading 1":
            for run in p.runs:
                run.font.size = Pt(12)
    doc.save(str(OUT_DIR / "d02_heading_font_size.docx"))

    # D03: Normal style line spacing 1.5x instead of required 1.25x
    doc = Document(str(clean_path))
    doc.styles["Normal"].paragraph_format.line_spacing = 1.5
    doc.save(str(OUT_DIR / "d03_line_spacing.docx"))

    # D04: all body/abstract paragraphs have first-line indent 0 instead of 2 chars
    doc = Document(str(clean_path))
    for p in _body_paragraphs(doc):
        ind = p._p.get_or_add_pPr().get_or_add_ind()
        ind.set(qn("w:firstLine"), "0")
        ind.set(qn("w:firstLineChars"), "0")
    doc.save(str(OUT_DIR / "d04_first_line_indent.docx"))

    # D10: data table grid is 3 x 100 mm = 300 mm > 159.2 mm printable width
    doc = Document(str(clean_path))
    table = _data_table(doc)
    for gc in table._tbl.tblGrid.findall(qn("w:gridCol")):
        gc.set(qn("w:w"), "5670")
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblW")):
        tbl_pr.remove(old)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), "17010")
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    doc.save(str(OUT_DIR / "d10_table_overflow.docx"))

    # D13: equation number cell is left-aligned instead of right-aligned
    doc = Document(str(clean_path))
    eq_table = next((t for t in doc.tables if len(t.rows) == 1 and len(t.columns) == 3), None)
    assert eq_table is not None, "equation layout table not found"
    eq_table.rows[0].cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    doc.save(str(OUT_DIR / "d13_equation_number_misaligned.docx"))

    # D14: REF field points to a bookmark that does not exist
    doc = Document(str(clean_path))
    p = doc.add_paragraph()
    add_cross_reference(p, "_RefMissing", "1")
    doc.save(str(OUT_DIR / "d14_broken_crossref.docx"))

    # D15: body cites [2] but reference list only contains [1]
    doc = Document(str(clean_path))
    target = _find_paragraph(doc, "实验结果表明")
    target.add_run(" 相关工作见文献[2]。")
    doc.save(str(OUT_DIR / "d15_missing_reference.docx"))

    # D17: delete a body paragraph entirely
    doc = Document(str(clean_path))
    target = _find_paragraph(doc, "现有研究主要集中在")
    el = target._p
    el.getparent().remove(el)
    doc.save(str(OUT_DIR / "d17_body_text_deleted.docx"))

    # D18: change a numeric result from 42.5% to 48.7%
    doc = Document(str(clean_path))
    target = _find_paragraph(doc, "42.5%")
    changed = False
    for run in target.runs:
        if "42.5%" in run.text:
            run.text = run.text.replace("42.5%", "48.7%")
            changed = True
    assert changed, "numeric token 42.5% not found"
    doc.save(str(OUT_DIR / "d18_number_changed.docx"))

    # D19: equation changed (different OMML body)
    _build_clean_docx(OUT_DIR / "d19_formula_changed.docx", equation_latex="a^3 + b^3 = c^3")


# --------------------------------------------------------------------------- #
# PDF / image helpers
# --------------------------------------------------------------------------- #


def _pattern_image(path: Path, width: int, height: int, *, mode: str = "1") -> None:
    if mode == "1":
        image = Image.new("1", (width, height), 1)
        draw = ImageDraw.Draw(image)
        step_x = max(40, width // 16)
        step_y = max(40, height // 10)
        for x in range(0, width, step_x):
            draw.line((x, 0, x, height), fill=0, width=3)
        for y in range(0, height, step_y):
            draw.line((0, y, width, y), fill=0, width=3)
        image.save(path)
    else:
        image = Image.new("RGB", (width, height), (40, 90, 160))
        draw = ImageDraw.Draw(image)
        for i in range(0, width, max(1, width // 12)):
            draw.line((i, 0, i, height), fill=(220, 120, 40), width=2)
        image.save(path)


def _pdf_page(doc: Any) -> Any:
    page = doc.new_page(width=595.28, height=841.89)
    page.insert_font(fontname="simsun", fontfile=str(SIM))
    page.insert_font(fontname="times", fontfile=str(TIMES))
    return page


def _fill_lines(
    page: Any,
    count: int,
    *,
    start_y: float = 72.0,
    step: float = 21.0,
    kind: str = "en",
) -> float:
    y = start_y
    for i in range(count):
        if kind == "zh":
            page.insert_text(
                (72, y),
                f"这是第{i + 1:02d}行正文，用于验证中文字体嵌入、行距与页面布局检查是否能够稳定工作。",
                fontname="simsun", fontsize=10.5,
            )
        else:
            page.insert_text(
                (72, y),
                f"Body paragraph line {i + 1:02d} for layout analysis with stable English metrics {100 + i}.",
                fontname="times", fontsize=11,
            )
        y += step
    return y - step


def _pageno(page: Any, number: int, *, x: float = 290.0) -> None:
    page.insert_text((x, 820), str(number), fontname="times", fontsize=9)


def _save_pdf(doc: Any, path: Path, *, subset: bool = True) -> Path:
    if subset:
        try:
            doc.subset_fonts(fallback=True)
        except Exception:
            try:
                doc.subset_fonts()
            except Exception:
                pass
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path), garbage=4, deflate=True)
    doc.close()
    return path


def _draw_table(page: Any, x0: float, top: float, widths: list[float], rows: list[list[str]],
                *, row_h: float = 24.0, fontsize: float = 9.0) -> float:
    total = sum(widths)
    x1 = x0 + total
    ys = [top + i * row_h for i in range(len(rows) + 1)]
    for y in ys:
        page.draw_line((x0, y), (x1, y), color=(0, 0, 0), width=0.8)
    xx = [x0]
    for w in widths:
        xx.append(xx[-1] + w)
    for x in xx:
        page.draw_line((x, ys[0]), (x, ys[-1]), color=(0, 0, 0), width=0.8)
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row):
            page.insert_text((xx[ci] + 4, ys[ri] + 15), str(cell), fontname="times", fontsize=fontsize)
    return ys[-1]


def _build_pdf_fixtures() -> None:
    for p in (SIM, TIMES, ARIAL):
        if not p.is_file():
            pytest.skip(f"required font missing: {p}")

    img_low = OUT_DIR / "_asset_lowres.png"
    img_hi = OUT_DIR / "_asset_highres.png"
    img_stretch = OUT_DIR / "_asset_stretch.png"
    _pattern_image(img_low, 120, 80, mode="RGB")
    _pattern_image(img_hi, 2400, 1600)
    _pattern_image(img_stretch, 2400, 800)

    # clean.pdf: 3 pages, embedded SimSun/Times, continuous page numbers, no findings
    doc = fitz.open()
    for pn, kind in ((1, "zh"), (2, "en"), (3, "zh")):
        page = _pdf_page(doc)
        _fill_lines(page, 26, kind=kind)
        _pageno(page, pn)
    _save_pdf(doc, OUT_DIR / "clean.pdf")

    # D05: orphan heading in bottom 12% of page 2 with no following body line
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 26)
    _pageno(page, 1)
    page = _pdf_page(doc)
    _fill_lines(page, 32)
    page.insert_text((72, 772), "3 Conclusion", fontname="times", fontsize=16)
    _pageno(page, 2)
    _save_pdf(doc, OUT_DIR / "d05_orphan_heading.pdf")

    # D06: figure image placed partly outside the left page edge (cropped by page)
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 22)
    page.insert_image(fitz.Rect(-60, 530, 220, 720), filename=str(img_hi), keep_proportion=False)
    page.insert_text((100, 745), "Figure 1 Cropped illustration", fontname="times", fontsize=9)
    _pageno(page, 1)
    _save_pdf(doc, OUT_DIR / "d06_image_cropped.pdf")

    # D07: 2400x800 image drawn into 100x30 mm -> ppi_x 610 vs ppi_y 677 (stretched)
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 18)
    page.insert_image(
        fitz.Rect(72, 455, 72 + 100 * 72 / 25.4, 455 + 30 * 72 / 25.4),
        filename=str(img_stretch), keep_proportion=False,
    )
    page.insert_text((72, 560), "Figure 1 Stretched illustration", fontname="times", fontsize=9)
    _pageno(page, 1)
    _save_pdf(doc, OUT_DIR / "d07_image_stretched.pdf")

    # D08: 120x80 px image displayed at 100x66.7 mm -> ~30.5 ppi
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 16)
    page.insert_image(
        fitz.Rect(72, 450, 72 + 100 * 72 / 25.4, 450 + 66.7 * 72 / 25.4),
        filename=str(img_low), keep_proportion=False,
    )
    page.insert_text((72, 665), "Figure 1 Low resolution illustration", fontname="times", fontsize=9)
    _pageno(page, 1)
    _save_pdf(doc, OUT_DIR / "d08_image_lowres.pdf")

    # D09: figure at bottom of page 1, caption at top of page 2
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 22)
    page.insert_image(
        fitz.Rect(100, 525, 100 + 100 * 72 / 25.4, 525 + 66.7 * 72 / 25.4),
        filename=str(img_hi), keep_proportion=False,
    )
    _pageno(page, 1)
    page = _pdf_page(doc)
    page.insert_text((170, 60), "Figure 1 Convergence curve on CIFAR-10", fontname="times", fontsize=9)
    _fill_lines(page, 26, start_y=90)
    _pageno(page, 2)
    _save_pdf(doc, OUT_DIR / "d09_figure_caption_split.pdf")

    # D11: table split across pages without repeated header on continuation
    header = ["Method", "Accuracy", "F1"]
    data = [[f"M{i}", f"0.{900 + i}", f"0.{880 + i}"] for i in range(9)]
    for name, repeat_header in (("d11_table_cross_page.pdf", False),
                                ("clean_table_split_header_repeat.pdf", True)):
        doc = fitz.open()
        page = _pdf_page(doc)
        _fill_lines(page, 20, step=20)
        page.insert_text((72, 510), "Table 1 Hyperparameter and accuracy summary", fontname="times", fontsize=10)
        _draw_table(page, 72, 530, [150, 150, 150], [header] + data[:7])
        _pageno(page, 1)
        page = _pdf_page(doc)
        cont_rows = data[7:] if not repeat_header else [header] + data[7:]
        _draw_table(page, 72, 60, [150, 150, 150], cont_rows)
        _fill_lines(page, 25, start_y=160, step=20)
        _pageno(page, 2)
        _save_pdf(doc, OUT_DIR / name)

    # D12: pages labeled 1, 2, 4 (missing page number 3)
    doc = fitz.open()
    for pn, label in ((1, 1), (2, 2), (3, 4)):
        page = _pdf_page(doc)
        _fill_lines(page, 26)
        _pageno(page, label)
    _save_pdf(doc, OUT_DIR / "d12_page_number_gap.pdf")

    # D16: Chinese text drawn with embedded Arial -> missing CJK glyphs (NUL/'?')
    doc = fitz.open()
    page = doc.new_page(width=595.28, height=841.89)
    page.insert_font(fontname="arial", fontfile=str(ARIAL))
    page.insert_text(
        (72, 100),
        "这是中文文本用于测试缺失中文字体是否能够被检测出来以及最终报告情况。",
        fontname="arial", fontsize=12,
    )
    y = 150
    for i in range(26):
        page.insert_text(
            (72, y),
            f"Body paragraph line {i + 1:02d} with English text and numbers {100 + i}.",
            fontname="arial", fontsize=11,
        )
        y += 21
    page.insert_text((290, 820), "1", fontname="arial", fontsize=9)
    _save_pdf(doc, OUT_DIR / "d16_missing_cjk_font.pdf", subset=False)

    # D20: blank page 2 carrying only its printed page number
    doc = fitz.open()
    page = _pdf_page(doc)
    _fill_lines(page, 26)
    _pageno(page, 1)
    page = _pdf_page(doc)
    _pageno(page, 2)
    page = _pdf_page(doc)
    _fill_lines(page, 26)
    _pageno(page, 3)
    _save_pdf(doc, OUT_DIR / "d20_blank_page.pdf")


# --------------------------------------------------------------------------- #
# Suite fixture: build artifacts, run existing + independent detectors once
# --------------------------------------------------------------------------- #


def _rule_ids(result: dict[str, Any]) -> list[str]:
    if "findings" in result and isinstance(result["findings"], list):
        return sorted({str(f.get("rule_id")) for f in result["findings"] if f.get("rule_id")})
    if "rule_counts" in result:
        return sorted(result["rule_counts"].keys())
    return []


def _audit_summary(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "passed": result.get("passed"),
        "counts": result.get("counts"),
        "rule_counts": result.get("rule_counts"),
        "findings": [
            {"rule_id": f.get("rule_id"), "severity": f.get("severity"), "page": f.get("page"), "message": f.get("message")}
            for f in result.get("findings", [])
        ],
        "images": [
            {k: im.get(k) for k in ("page", "source_px", "displayed_mm", "ppi_x", "ppi_y", "effective_ppi")}
            for im in result.get("images", [])
        ],
    }


def _compliance_failures(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "summary": result.get("summary"),
        "failures": [
            {"rule_id": f.get("rule_id"), "requirement": f.get("requirement"), "actual": f.get("actual"),
             "status": f.get("status"), "evidence": f.get("evidence")}
            for f in result.get("failures", [])
        ],
        "checks": [
            {"rule_id": c.get("rule_id"), "status": c.get("status"), "actual": c.get("actual"),
             "evidence": c.get("evidence")}
            for c in result.get("checks", [])
        ],
    }


@pytest.fixture(scope="module")
def artifacts() -> dict[str, Any]:
    _require_fonts()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    clean_docx = _build_clean_docx(OUT_DIR / "clean.docx")
    pure_docx = _build_clean_docx(OUT_DIR / "control_pure_chinese.docx", pure_chinese=True)
    _build_docx_defects(clean_docx)
    _build_pdf_fixtures()

    profile = profile_schema.load_profile(PROFILE_ID)

    # Baseline existing-module results
    clean_comp = compliance.check_document_compliance(clean_docx, profile)
    clean_audit = audit_pdf_layout(OUT_DIR / "clean.pdf")
    clean_cit = citations.audit_docx_citations(clean_docx)
    clean_eq = equations.validate_docx_equations(clean_docx)
    clean_self_diff = doc_diff.diff_documents(clean_docx, clean_docx)
    pure_comp = compliance.check_document_compliance(pure_docx, profile)

    results: dict[str, dict[str, Any]] = {}
    results["clean"] = {
        "docx_compliance": _compliance_failures(clean_comp),
        "pdf_audit": _audit_summary(clean_audit),
        "citations": {"ok": clean_cit["ok"], "summary": clean_cit["summary"]},
        "equations": {"ok": clean_eq["ok"], "errors": clean_eq["errors"], "warnings": clean_eq["warnings"]},
        "diff_self": {"content_preserved": clean_self_diff["content_preserved"]},
        "independent": {
            "table_cross_page": defects.detect_table_cross_page(OUT_DIR / "clean.pdf"),
            "missing_cjk_font": defects.detect_missing_cjk_font(OUT_DIR / "clean.pdf"),
        },
    }
    results["control_pure_chinese"] = {
        "compliance": _compliance_failures(pure_comp),
    }

    # DOCX compliance defects
    for cid in ("D01", "D02", "D03", "D04", "D10"):
        meta = next(m for m in DEFECT_CLASSES if m["id"] == cid)
        rep = compliance.check_document_compliance(OUT_DIR / meta["fixture"], profile)
        results[cid] = {
            "existing": {"module": "compliance", "result": _compliance_failures(rep), "rule_ids": _rule_ids(rep),
                         "detected": bool(rep["failures"])},
        }
        results[cid]["existing"]["rule_ids"] = sorted({f["rule_id"] for f in rep.get("failures", [])})
        results[cid]["existing"]["all_failures"] = [
            {"rule_id": f["rule_id"], "actual": f["actual"], "requirement": f["requirement"]}
            for f in rep["failures"]
        ]

    # PDF existing + independent detector results
    pdf_classes = ("D05", "D06", "D07", "D08", "D09", "D11", "D12", "D16", "D20")
    for cid in pdf_classes:
        meta = next(m for m in DEFECT_CLASSES if m["id"] == cid)
        audit = audit_pdf_layout(OUT_DIR / meta["fixture"])
        entry: dict[str, Any] = {
            "existing": {
                "module": "pdf_review",
                "result": _audit_summary(audit),
                "rule_ids": _rule_ids(audit),
                "detected": bool(audit.get("findings")),
            }
        }
        if cid == "D11":
            entry["independent"] = defects.detect_table_cross_page(OUT_DIR / meta["fixture"])
            entry["existing"]["detected"] = any(
                "table" in rid.lower() for rid in entry["existing"]["rule_ids"]
            )
        if cid == "D16":
            entry["independent"] = defects.detect_missing_cjk_font(OUT_DIR / meta["fixture"])
            entry["existing"]["detected"] = any(
                any(k in rid.lower() for k in ("font", "glyph", "cjk", "search"))
                for rid in entry["existing"]["rule_ids"]
            )
        results[cid] = entry

    # Independent controls
    results["clean_table_split_header_repeat"] = {
        "audit": _audit_summary(audit_pdf_layout(OUT_DIR / "clean_table_split_header_repeat.pdf")),
        "independent": defects.detect_table_cross_page(OUT_DIR / "clean_table_split_header_repeat.pdf"),
    }

    # Equation defects
    eq13 = equations.validate_docx_equations(OUT_DIR / "d13_equation_number_misaligned.docx")
    results["D13"] = {
        "existing": {
            "module": "equations",
            "detected": bool(eq13.get("alignment_issues")) and not eq13.get("ok"),
            "ok": eq13.get("ok"),
            "errors": eq13.get("errors"),
            "alignment_issues": eq13.get("alignment_issues"),
            "numbering_issues": eq13.get("numbering_issues"),
        }
    }
    eq14 = equations.validate_docx_equations(OUT_DIR / "d14_broken_crossref.docx")
    results["D14"] = {
        "existing": {
            "module": "equations",
            "detected": bool(eq14.get("broken_refs")) and not eq14.get("ok"),
            "ok": eq14.get("ok"),
            "errors": eq14.get("errors"),
            "broken_refs": eq14.get("broken_refs"),
        }
    }

    # Citation defect
    cit15 = citations.audit_docx_citations(OUT_DIR / "d15_missing_reference.docx")
    results["D15"] = {
        "existing": {
            "module": "citations",
            "detected": bool(cit15.get("missing_references")) and not cit15.get("ok"),
            "ok": cit15.get("ok"),
            "summary": cit15.get("summary"),
            "missing_references": cit15.get("missing_references"),
        }
    }

    # Content-integrity diff defects
    for cid in ("D17", "D18", "D19"):
        meta = next(m for m in DEFECT_CLASSES if m["id"] == cid)
        diff = doc_diff.diff_documents(clean_docx, OUT_DIR / meta["fixture"])
        categories = sorted({c.get("category") for c in diff.get("unexpected_changes", [])})
        results[cid] = {
            "existing": {
                "module": "doc_diff",
                "detected": not diff.get("content_preserved"),
                "content_preserved": diff.get("content_preserved"),
                "categories": categories,
                "text_diff": diff.get("text_diff"),
                "numeric_diff": diff.get("numeric_diff"),
                "equation_diff": diff.get("equation_diff"),
                "unexpected_changes": diff.get("unexpected_changes"),
            }
        }

    # Write manifest + machine-readable results (concise evidence, no huge blobs)
    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "profile_id": PROFILE_ID,
        "controls": [
            {"name": "clean.docx", "purpose": "baseline DOCX: zero compliance failures, citations ok, equations ok, self-diff preserved"},
            {"name": "clean.pdf", "purpose": "baseline PDF: audit_pdf_layout zero findings; independent detectors pass"},
            {"name": "clean_table_split_header_repeat.pdf", "purpose": "table split across pages WITH repeated header row (detector control)"},
            {"name": "control_pure_chinese.docx", "purpose": "known existing-module false-positive reproduction: pure Chinese has no Latin letters"},
        ],
        "classes": DEFECT_CLASSES,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return {
        "dir": OUT_DIR,
        "profile": profile,
        "results": results,
        "manifest": manifest,
        "paths": {p.name: p for p in OUT_DIR.iterdir() if p.is_file()},
    }


def _class_result(artifacts: dict[str, Any], cid: str) -> dict[str, Any]:
    meta = next(m for m in DEFECT_CLASSES if m["id"] == cid)
    assert (artifacts["dir"] / meta["fixture"]).is_file(), f"fixture missing for {cid}"
    return artifacts["results"][cid]


# --------------------------------------------------------------------------- #
# Baseline / control tests
# --------------------------------------------------------------------------- #


def test_clean_controls_no_false_positive(artifacts: dict[str, Any]) -> None:
    clean = artifacts["results"]["clean"]
    assert clean["docx_compliance"]["summary"]["fail"] == 0, clean["docx_compliance"]["failures"]
    assert clean["pdf_audit"]["counts"] == {"ERROR": 0, "WARNING": 0, "REVIEW": 0}, clean["pdf_audit"]
    assert clean["pdf_audit"]["findings"] == []
    assert clean["citations"]["ok"] is True
    assert clean["equations"]["ok"] is True
    assert clean["diff_self"]["content_preserved"] is True
    for key, det in clean["independent"].items():
        assert det["passed"] is True, (key, det)
        assert det["findings"] == []
    # control: table split WITH repeated header must not be flagged
    ctrl = artifacts["results"]["clean_table_split_header_repeat"]
    assert ctrl["independent"]["passed"] is True, ctrl["independent"]
    assert ctrl["audit"]["rule_counts"] == {}, ctrl["audit"]


def test_known_existing_false_positive_pure_chinese_font_en(artifacts: dict[str, Any]) -> None:
    """Fixed: a scope without Latin letters makes the Latin font rule *not applicable*.

    ``check_typography`` / ``check_headings`` used to emit a hard ``fail`` with
    ``actual=None`` when the profile required a Latin font but the document had
    only CJK characters — recorded as a known false positive in
    ``docs/v3.1/defect_results.md``.  The rule is now reported as
    ``cannot_auto_verify`` / ``needs_user_confirm`` together with the evidence
    that no Latin-bearing run exists in scope.  A real Latin font mismatch is
    still a definite failure (see ``tests/test_compliance_context.py``).
    """
    pure = artifacts["results"]["control_pure_chinese"]["compliance"]
    failed = {f["rule_id"]: f for f in pure["failures"]}
    checks = {c["rule_id"]: c for c in pure["checks"]}
    for rule in ("TYPO-002", "HEAD-102", "HEAD-202", "HEAD-302", "HEAD-402"):
        assert rule not in failed, failed.keys()
        record = checks[rule]
        assert record["actual"] is None, record
        assert record["status"] in {"cannot_auto_verify", "needs_user_confirm"}, record
        assert record["evidence"], record


# --------------------------------------------------------------------------- #
# D01-D20 explicit tests
# --------------------------------------------------------------------------- #


def test_d01_font_inconsistent(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D01")["existing"]
    assert res["detected"] is True
    assert "TYPO-009" in res["rule_ids"], res
    assert any(f["rule_id"] == "TYPO-009" and f["actual"] and len(f["actual"]) >= 2 for f in res["all_failures"])


def test_d02_heading_font_size(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D02")["existing"]
    assert res["detected"] is True
    assert "HEAD-103" in res["rule_ids"], res
    assert any(f["rule_id"] == "HEAD-103" and f["actual"] == 12.0 for f in res["all_failures"])


def test_d03_line_spacing(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D03")["existing"]
    assert res["detected"] is True
    assert "TYPO-004" in res["rule_ids"], res
    assert any(f["rule_id"] == "TYPO-004" and abs(float(f["actual"]) - 1.5) < 0.01 for f in res["all_failures"])


def test_d04_first_line_indent(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D04")["existing"]
    assert res["detected"] is True
    assert "TYPO-005" in res["rule_ids"], res
    assert any(f["rule_id"] == "TYPO-005" and abs(float(f["actual"])) < 0.01 for f in res["all_failures"])


def test_d05_orphan_heading(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D05")["existing"]
    assert res["detected"] is True
    assert "pdf.orphan_heading" in res["rule_ids"], res
    assert any(f["page"] == 2 for f in res["result"]["findings"] if f["rule_id"] == "pdf.orphan_heading")


def test_d06_image_cropped(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D06")["existing"]
    assert res["detected"] is True
    assert "pdf.content_clipped" in res["rule_ids"], res


def test_d07_image_stretched(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D07")["existing"]
    assert res["detected"] is True
    assert "pdf.image_stretched" in res["rule_ids"], res


def test_d08_image_lowres(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D08")["existing"]
    assert res["detected"] is True
    assert "pdf.low_effective_ppi" in res["rule_ids"], res


def test_d09_figure_caption_split(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D09")["existing"]
    assert res["detected"] is True
    assert "pdf.figure_caption_split" in res["rule_ids"], res


def test_d10_table_overflow(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D10")["existing"]
    assert res["detected"] is True
    assert "TBL-001" in res["rule_ids"], res


def test_d11_table_cross_page_existing_miss_and_independent_detection(artifacts: dict[str, Any]) -> None:
    entry = _class_result(artifacts, "D11")
    existing = entry["existing"]
    # Existing pdf_review has no table-continuation rule: real miss, recorded honestly.
    assert existing["detected"] is False, existing
    assert existing["rule_ids"] == [], existing
    independent = entry["independent"]
    assert independent["passed"] is False
    assert [f["rule_id"] for f in independent["findings"]] == ["defect.table_cross_page_header_missing"]
    finding = independent["findings"][0]
    assert finding["page"] == 1
    assert finding["evidence"]["continuation_page"] == 2
    assert finding["evidence"]["header_row"].replace(" ", "") == "MethodAccuracyF1"
    assert "M7" in finding["evidence"]["continuation_first_row"]


def test_d12_page_number_gap(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D12")["existing"]
    assert res["detected"] is True
    assert "pdf.page_number_sequence_gap" in res["rule_ids"], res


def test_d13_equation_number_misaligned(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D13")["existing"]
    assert res["detected"] is True
    assert res["ok"] is False
    kinds = [issue.get("kind") for issue in res["alignment_issues"]]
    assert "number_not_right_aligned" in kinds, res


def test_d14_broken_crossref(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D14")["existing"]
    assert res["detected"] is True
    assert res["ok"] is False
    targets = [item.get("target") for item in res["broken_refs"]]
    assert "_RefMissing" in targets, res


def test_d15_missing_reference(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D15")["existing"]
    assert res["detected"] is True
    assert res["ok"] is False
    assert res["summary"]["missing_reference_count"] == 1
    assert res["missing_references"][0]["index"] == 2, res


def test_d16_missing_cjk_font_existing_miss_and_independent_detection(artifacts: dict[str, Any]) -> None:
    entry = _class_result(artifacts, "D16")
    existing = entry["existing"]
    # Embedded Latin font turns CJK text into missing glyphs (NUL/'?'); existing audit passes it.
    assert existing["detected"] is False, existing
    assert existing["rule_ids"] == [], existing
    independent = entry["independent"]
    assert independent["passed"] is False
    assert [f["rule_id"] for f in independent["findings"]] == ["defect.missing_cjk_font"]
    finding = independent["findings"][0]
    assert finding["severity"] == "critical"
    assert finding["page"] == 1
    assert finding["evidence"]["run_length"] >= 4
    assert any("Arial" in name for name in finding["evidence"]["page_fonts"])


def test_d17_body_text_deleted(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D17")["existing"]
    assert res["detected"] is True
    assert res["content_preserved"] is False
    assert "body_text" in res["categories"], res
    assert res["text_diff"]["removed_count"] >= 1


def test_d18_number_changed(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D18")["existing"]
    assert res["detected"] is True
    assert res["content_preserved"] is False
    assert "numbers" in res["categories"], res
    numeric = res["numeric_diff"]
    assert numeric["identical"] is False
    assert "42.5%" in numeric["removed"] and "48.7%" in numeric["added"], numeric


def test_d19_formula_changed(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D19")["existing"]
    assert res["detected"] is True
    assert res["content_preserved"] is False
    assert "equations" in res["categories"], res
    assert res["equation_diff"]["changed_count"] >= 1


def test_d20_blank_page(artifacts: dict[str, Any]) -> None:
    res = _class_result(artifacts, "D20")["existing"]
    assert res["detected"] is True
    assert "pdf.blank_page" in res["rule_ids"], res
    assert any(f["page"] == 2 for f in res["result"]["findings"] if f["rule_id"] == "pdf.blank_page")


# --------------------------------------------------------------------------- #
# Report / manifest integrity
# --------------------------------------------------------------------------- #


def test_all_20_classes_are_real_detected_and_report_consistent(artifacts: dict[str, Any]) -> None:
    assert len(DEFECT_CLASSES) == 20
    assert len({c["id"] for c in DEFECT_CLASSES}) == 20
    results = artifacts["results"]
    for meta in DEFECT_CLASSES:
        entry = results[meta["id"]]
        existing_detected = bool(entry["existing"]["detected"])
        independent = entry.get("independent")
        independent_detected = bool(independent and not independent["passed"])
        assert existing_detected == meta["expected_existing"], (meta["id"], existing_detected)
        # Every class must be detected by at least one real detector (no fake pass).
        assert existing_detected or independent_detected, meta["id"]
        if not existing_detected:
            assert independent_detected, meta["id"]

    # Generated results.json must agree with the in-memory run.
    saved = json.loads((OUT_DIR / "results.json").read_text(encoding="utf-8"))
    assert set(saved.keys()) >= {c["id"] for c in DEFECT_CLASSES} | {"clean"}
    assert (OUT_DIR / "manifest.json").is_file()
    # Make sure no fixture is a zero-byte placeholder or fake text file.
    for meta in DEFECT_CLASSES:
        path = OUT_DIR / meta["fixture"]
        assert path.is_file() and path.stat().st_size > 1000, path
        if path.suffix == ".docx":
            with zipfile.ZipFile(path) as zf:
                assert "word/document.xml" in zf.namelist()
        elif path.suffix == ".pdf":
            with fitz.open(str(path)) as doc:
                assert doc.page_count >= 1
