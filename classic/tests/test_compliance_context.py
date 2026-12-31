"""Context-aware compliance checks: evidence-based REVIEW vs definite non-compliance.

Every fixture is generated deterministically from python-docx / lxml primitives
into pytest's ``tmp_path``; no Word COM, no installs, no network and no real
course document is touched.

The suite pins the behaviour fixed in :mod:`scifig.documents.compliance`:

* a font rule whose scope contains no text of that script is *not applicable*
  (``cannot_auto_verify``) instead of a hard ``fail``;
* paragraphs without ``w:pStyle`` inherit the implicit default paragraph style
  for line spacing;
* appendix-scoped headings and body numbered-list sentences are excluded from
  heading numbering / existence / PDF isolated-heading checks on textual
  evidence;
* equation layout tables (版式表) are excluded from the data-table rules and
  reported for human confirmation;
* a missing ``w:pgNumType`` means Word's implicit decimal (arabic) numbering;
* a single-section document cannot verify cover-scoped expectations separately.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from docx import Document
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt

from scifig.documents import compliance
from scifig.documents.ooxml_utils import set_paragraph_style_format, set_run_fonts

H2_PATTERN = r"^\d{1,2}\.\d{1,2}[\s、．.]?\s*\S"
H1_PATTERN = r"^第\s*[0-9一二三四五六七八九十百]+\s*[章部分篇]"

BODY_ZH = "本文围绕联邦学习中的通信效率问题展开研究并给出可复现的实验分析。"
BODY_LATIN = "Federated Learning 联邦学习通信效率研究与可复现实验分析。"
BODY_SENTENCE_ITEM = "2. 重构项归约。均方误差对全部元素求均值，对应整体重构误差。"


# --------------------------------------------------------------------------- #
# Profile / document helpers
# --------------------------------------------------------------------------- #


def _profile(**overrides: Any) -> dict[str, Any]:
    profile: dict[str, Any] = {
        "profile_id": "ctx_test",
        "name": "context test profile",
        "official_status": "general_reference",
        "typography": {
            "body": {
                "font_zh": "宋体",
                "font_en": "Times New Roman",
                "size_pt": 10.5,
                "line_spacing_multiple": 1.25,
            },
            "headings": {
                "h1": {"font_zh": "黑体", "font_en": "Times New Roman", "size_pt": 15.0, "bold": True},
                "h2": {
                    "font_zh": "黑体",
                    "font_en": "Times New Roman",
                    "size_pt": 12.0,
                    "bold": True,
                    "numbering_pattern": H2_PATTERN,
                },
            },
        },
        "elements": {"table_style": {"three_line": True}},
    }
    profile.update(overrides)
    return profile


def _document(normal_line_spacing: float = 1.25) -> Any:
    doc = Document()
    normal = doc.styles["Normal"]
    set_paragraph_style_format(
        normal,
        "宋体",
        "Times New Roman",
        10.5,
        line_spacing_multiple=normal_line_spacing,
        space_before_pt=0,
        space_after_pt=0,
    )
    return doc


def _strip_pstyle(paragraph: Any) -> Any:
    """Drop ``w:pStyle`` so the paragraph uses the implicit default style."""
    ppr = paragraph._p.find(qn("w:pPr"))
    if ppr is not None:
        pstyle = ppr.find(qn("w:pStyle"))
        if pstyle is not None:
            ppr.remove(pstyle)
    return paragraph


def _abstract_heading(doc: Any) -> Any:
    paragraph = doc.add_paragraph()
    run = paragraph.add_run("摘要")
    set_run_fonts(run, "黑体", "Times New Roman")
    run.font.size = Pt(15.0)
    return paragraph


def _body(doc: Any, text: str, *, zh: str = "宋体", en: str = "Times New Roman") -> Any:
    paragraph = _strip_pstyle(doc.add_paragraph())
    run = paragraph.add_run(text)
    set_run_fonts(run, zh, en)
    run.font.size = Pt(10.5)
    return paragraph


def _heading(doc: Any, text: str, level: int, *, zh: str = "黑体", en: str = "Times New Roman") -> Any:
    paragraph = doc.add_paragraph(style=f"Heading {level}")
    run = paragraph.add_run(text)
    set_run_fonts(run, zh, en)
    return paragraph


def _math(text: str = "x") -> Any:
    return parse_xml(f'<m:oMath {nsdecls("m")}><m:r><m:t>{text}</m:t></m:r></m:oMath>')


def _equation_layout_table(doc: Any) -> Any:
    """A 2x2 版式表: every row holds OMML, cells only carry equation numbers."""
    table = doc.add_table(rows=2, cols=2)
    for row_index, row in enumerate(table.rows):
        row.cells[0].paragraphs[0]._p.append(_math(f"x{row_index}"))
        row.cells[1].paragraphs[0].add_run(f"(3-{row_index + 3})")
    return table


def _data_table(doc: Any) -> Any:
    table = doc.add_table(rows=2, cols=2)
    values = (("参数", "取值"), ("学习率", "0.01"))
    for row, cells in zip(table.rows, values):
        for cell, value in zip(row.cells, cells):
            cell.paragraphs[0].add_run(value)
    borders = OxmlElement("w:tblBorders")
    for edge, value in (
        ("top", "single"),
        ("bottom", "single"),
        ("left", "none"),
        ("right", "none"),
        ("insideH", "none"),
        ("insideV", "none"),
    ):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), value)
        borders.append(element)
    table._tbl.tblPr.append(borders)
    return table


def _check(path: Path, profile: dict[str, Any]) -> dict[str, Any]:
    return compliance.check_document_compliance(path, profile)


def _record(result: dict[str, Any], rule_id: str) -> dict[str, Any]:
    return next(rec for rec in result["checks"] if rec["rule_id"] == rule_id)


def _failed_rule_ids(result: dict[str, Any]) -> set[str]:
    return {rec["rule_id"] for rec in result["failures"]}


# --------------------------------------------------------------------------- #
# Font rules: not applicable vs REVIEW vs definite failure
# --------------------------------------------------------------------------- #


def test_pure_chinese_scope_is_not_a_font_failure(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _heading(doc, "1 绪论", 1)
    _heading(doc, "1.1 研究背景", 2)
    path = tmp_path / "pure_chinese.docx"
    doc.save(str(path))

    result = _check(path, _profile())

    assert "TYPO-002" not in _failed_rule_ids(result)
    assert "HEAD-102" not in _failed_rule_ids(result)
    assert "HEAD-202" not in _failed_rule_ids(result)
    for rule_id in ("TYPO-002", "HEAD-102", "HEAD-202"):
        record = _record(result, rule_id)
        assert record["actual"] is None
        assert record["status"] in {"cannot_auto_verify", "needs_user_confirm"}
        assert "not applicable" in record["evidence"] or "inherit" in record["evidence"]


def test_latin_font_mismatch_is_still_a_definite_failure(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_LATIN, en="Arial")
    _heading(doc, "1 Introduction 绪论", 1, en="Arial")
    _heading(doc, "1.1 Research Background 研究背景", 2, en="Arial")
    path = tmp_path / "latin_mismatch.docx"
    doc.save(str(path))

    result = _check(path, _profile())

    assert "TYPO-002" in _failed_rule_ids(result)
    typo = _record(result, "TYPO-002")
    assert typo["status"] == "fail"
    assert typo["actual"] == "Arial"
    assert "HEAD-102" in _failed_rule_ids(result)
    assert _record(result, "HEAD-102")["actual"] == "Arial"


def test_font_verdict_states() -> None:
    empty_actual, empty_status, _ = compliance._font_verdict([], "Times New Roman")
    assert (empty_actual, empty_status) == (None, "cannot_auto_verify")

    unspecified_actual, unspecified_status, evidence = compliance._font_verdict(
        [(None, 30.0), (None, 10.0)], "Times New Roman"
    )
    assert (unspecified_actual, unspecified_status) == (None, "needs_user_confirm")
    assert "inherit" in evidence

    mismatch_actual, mismatch_status, _ = compliance._font_verdict(
        [("Arial", 40.0)], "Times New Roman"
    )
    assert (mismatch_actual, mismatch_status) == ("Arial", "fail")

    ok_actual, ok_status, _ = compliance._font_verdict(
        [("Times New Roman", 40.0)], "Times New Roman"
    )
    assert (ok_actual, ok_status) == ("Times New Roman", "auto_pass")


# --------------------------------------------------------------------------- #
# Implicit default paragraph style (no w:pStyle)
# --------------------------------------------------------------------------- #


def test_implicit_normal_line_spacing_is_resolved(tmp_path: Path) -> None:
    doc = _document(normal_line_spacing=1.25)
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    path = tmp_path / "implicit_normal_ok.docx"
    doc.save(str(path))

    record = _record(_check(path, _profile()), "TYPO-004")

    assert record["status"] == "auto_pass", record
    assert record["actual"] == pytest.approx(1.25)
    assert "implicit default paragraph style" in record["evidence"]


def test_implicit_normal_line_spacing_mismatch_is_detected(tmp_path: Path) -> None:
    doc = _document(normal_line_spacing=1.5)
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    path = tmp_path / "implicit_normal_bad.docx"
    doc.save(str(path))

    record = _record(_check(path, _profile()), "TYPO-004")

    assert record["status"] == "fail", record
    assert record["actual"] == pytest.approx(1.5)


# --------------------------------------------------------------------------- #
# Appendix headings and body numbered-list paragraphs
# --------------------------------------------------------------------------- #


def test_appendix_heading_is_excluded_from_numbering(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _heading(doc, "第1章 绪论", 1)
    _heading(doc, "1.1 研究背景", 2)
    _heading(doc, "附录A 手算复核样例", 2)
    path = tmp_path / "appendix_heading.docx"
    doc.save(str(path))

    record = _record(_check(path, _profile()), "HEAD-206")

    assert record["status"] == "auto_pass", record
    assert record["actual"] == {"matched": 1, "total": 1}
    assert "附录A" in record["evidence"]


def test_body_numbered_list_paragraph_is_not_a_heading(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _heading(doc, "第1章 绪论", 1)
    item = _strip_pstyle(doc.add_paragraph())
    run = item.add_run(BODY_SENTENCE_ITEM)
    set_run_fonts(run, "宋体", "Times New Roman")
    path = tmp_path / "body_list_item.docx"
    doc.save(str(path))

    result = _check(path, _profile(typography={
        "body": {"font_zh": "宋体", "font_en": "Times New Roman", "size_pt": 10.5,
                 "line_spacing_multiple": 1.25},
        "headings": {
            "h1": {"font_zh": "黑体", "font_en": "Times New Roman", "size_pt": 15.0,
                   "bold": True, "numbering_pattern": H1_PATTERN},
        },
    }))

    record = _record(result, "HEAD-106")
    assert record["status"] == "auto_pass", record
    assert record["actual"] == {"matched": 1, "total": 1}
    assert _record(result, "HEAD-109")["status"] == "auto_pass"


def test_missing_heading_level_is_review_not_failure(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _heading(doc, "第1章 绪论", 1)
    path = tmp_path / "no_h3.docx"
    doc.save(str(path))

    profile = _profile()
    profile["typography"]["headings"]["h3"] = {"font_zh": "黑体", "size_pt": 12.0}
    record = _record(_check(path, profile), "HEAD-300")

    assert record["status"] == "needs_user_confirm", record
    assert "HEAD-300" not in _failed_rule_ids(_check(path, profile))


def test_numbering_mismatch_downgraded_when_profile_declares_uncertainty(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _heading(doc, "1 绪论", 1)
    path = tmp_path / "uncertain_numbering.docx"
    doc.save(str(path))

    profile = _profile()
    profile["typography"]["headings"]["h1"]["numbering_pattern"] = H1_PATTERN
    profile["extraction_metadata"] = {
        "uncertainties": [
            {
                "path": "typography.headings.h1.numbering_pattern",
                "note": "有的课程要求“第1章”，有的要求“1 ”。",
                "severity": "warning",
            }
        ]
    }
    record = _record(_check(path, profile), "HEAD-106")
    assert record["status"] == "needs_user_confirm", record
    assert "uncertainty" in record["evidence"]

    # The same mismatch stays a definite failure when the profile is silent.
    strict = _profile()
    strict["typography"]["headings"]["h1"]["numbering_pattern"] = H1_PATTERN
    assert _record(_check(path, strict), "HEAD-106")["status"] == "fail"


# --------------------------------------------------------------------------- #
# Tables: equation layout tables and appendix-numbered captions
# --------------------------------------------------------------------------- #


def test_equation_layout_table_is_excluded_from_data_table_rules(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _equation_layout_table(doc)
    caption = doc.add_paragraph()
    run = caption.add_run("表1 实验参数设置")
    set_run_fonts(run, "宋体", "Times New Roman")
    _data_table(doc)
    path = tmp_path / "layout_table.docx"
    doc.save(str(path))

    result = _check(path, _profile())

    layout = _record(result, "TBL-004")
    assert layout["status"] == "needs_user_confirm"
    assert layout["actual"]["tables"] == [0]

    caption_record = _record(result, "CAP-TBL-001")
    assert caption_record["status"] == "auto_pass", caption_record
    assert caption_record["actual"]["missing"] == []

    three_line = _record(result, "TBL-002")
    assert three_line["status"] == "auto_pass", three_line
    assert three_line["actual"]["count"] == 0


def test_appendix_numbered_caption_is_recognised(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    caption = doc.add_paragraph()
    run = caption.add_run("表A.1 留出测试期逐日配对结果明细")
    set_run_fonts(run, "宋体", "Times New Roman")
    _data_table(doc)
    path = tmp_path / "appendix_caption.docx"
    doc.save(str(path))

    record = _record(_check(path, _profile()), "CAP-TBL-001")
    assert record["status"] == "auto_pass", record
    assert record["actual"]["missing"] == []


def test_data_table_without_caption_still_fails(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    _data_table(doc)
    path = tmp_path / "no_caption.docx"
    doc.save(str(path))

    record = _record(_check(path, _profile()), "CAP-TBL-001")
    assert record["status"] == "fail", record
    assert record["actual"]["missing"] == [0]


# --------------------------------------------------------------------------- #
# Page-number format and single-section documents
# --------------------------------------------------------------------------- #


def test_missing_page_number_format_uses_word_default(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    path = tmp_path / "no_pgnumtype.docx"
    doc.save(str(path))

    arabic = _check(path, _profile(sections={"body": {"page_numbering": "arabic"}}))
    record = _record(arabic, "HDR-003")
    assert record["status"] == "auto_pass", record
    assert record["actual"][0]["explicit"] is False
    assert "by default" in record["evidence"]

    roman = _check(path, _profile(sections={"body": {"page_numbering": "roman_upper"}}))
    roman_record = _record(roman, "HDR-003")
    assert roman_record["status"] == "fail", roman_record
    assert "by default" in roman_record["evidence"]


def test_single_section_cover_rule_is_review(tmp_path: Path) -> None:
    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    footer = doc.sections[0].footer.paragraphs[0]
    footer.add_run("第 1 页")
    path = tmp_path / "single_section.docx"
    doc.save(str(path))

    result = _check(path, _profile(sections={"cover": {"footer": {"enabled": False}}}))

    record = _record(result, "COV-002")
    assert record["status"] == "needs_user_confirm", record
    assert "single section" in record["evidence"]
    assert "COV-002" not in _failed_rule_ids(result)


# --------------------------------------------------------------------------- #
# Inline OMML prose paragraphs, mixed body font sizes, and appendix prose
# --------------------------------------------------------------------------- #


def test_inline_math_body_paragraph_stays_in_body_zone_and_is_autofixed(tmp_path: Path) -> None:
    """Prose paragraphs with inline <m:oMath> must stay in body zone and be uniformly formatted."""
    from scifig.documents.compliance import autofix_docx_compliance
    from scifig.documents.template_extractor import analyze_docx

    doc = _document()
    _abstract_heading(doc)
    _heading(doc, "第1章 引言", 1)
    # Normal body paragraph at 12pt
    p1 = doc.add_paragraph()
    r1 = p1.add_run(BODY_ZH)
    set_run_fonts(r1, "宋体", "Times New Roman")
    r1.font.size = Pt(12.0)

    # Prose paragraph with inline <m:oMath> at 12pt (must NOT be misclassified as display equation)
    p2 = doc.add_paragraph()
    r2a = p2.add_run("本文将上述约束抽象为一项可检验任务：假定运营方每日依据截至前一日")
    set_run_fonts(r2a, "宋体", "Times New Roman")
    r2a.font.size = Pt(12.0)
    p2._p.append(_math("d-1"))
    r2b = p2.add_run("的历史记录选取十座优先补车站点以应对早高峰净流出。")
    set_run_fonts(r2b, "宋体", "Times New Roman")
    r2b.font.size = Pt(12.0)

    # Standalone display equation paragraph (must remain zone == "equation")
    p_eq = doc.add_paragraph()
    p_eq._p.append(_math("D_{i,d}=O_{i,d}-I_{i,d}"))
    p_eq.add_run(" (3-1)")

    src = tmp_path / "inline_math_src.docx"
    out = tmp_path / "inline_math_fixed.docx"
    doc.save(str(src))

    model_before = analyze_docx(src)
    zones = {r["normalized_text"][:10]: r["zone"] for r in model_before.paragraphs if r["normalized_text"]}
    assert zones[BODY_ZH[:10]] == "body"
    assert zones["本文将上述约束抽象为"] == "body"
    assert any(r["zone"] == "equation" and r["has_omath"] for r in model_before.paragraphs)

    prof = _profile()
    prof["typography"]["body"]["size_pt"] = 10.5
    autofix_docx_compliance(src, prof, out, max_rounds=1)

    model_after = analyze_docx(out)
    inline_rec = next(r for r in model_after.paragraphs if "本文将上述约束抽象为" in r["normalized_text"])
    assert inline_rec["zone"] == "body"
    assert inline_rec["has_omath"] is True
    assert all(r["size_pt"] == 10.5 for r in inline_rec["runs"] if (r.get("text") or "").strip())

    after_check = _check(out, prof)
    assert _record(after_check, "TYPO-003")["status"] == "auto_pass"


def test_typo_003_rejects_mixed_body_font_sizes(tmp_path: Path) -> None:
    """TYPO-003 must NOT falsely auto_pass when a large minority of body text is 12pt vs 10.5pt."""
    doc = _document()
    _abstract_heading(doc)
    for _ in range(3):
        p = doc.add_paragraph()
        r = p.add_run(BODY_ZH)
        set_run_fonts(r, "宋体", "Times New Roman")
        r.font.size = Pt(10.5)
    for _ in range(2):
        p = doc.add_paragraph()
        r = p.add_run(BODY_ZH)
        set_run_fonts(r, "宋体", "Times New Roman")
        r.font.size = Pt(12.0)

    path = tmp_path / "mixed_body_sizes.docx"
    doc.save(str(path))

    prof = _profile()
    prof["typography"]["body"]["size_pt"] = 10.5
    rec = _record(_check(path, prof), "TYPO-003")
    assert rec["status"] == "fail", rec
    assert "mixed/non-conforming" in rec["evidence"]


def test_appendix_prose_body_is_formatted_consistently(tmp_path: Path) -> None:
    """Prose paragraphs inside appendices must be checked and formatted alongside body text."""
    from scifig.documents.compliance import autofix_docx_compliance

    doc = _document()
    _abstract_heading(doc)
    _body(doc, BODY_ZH)
    app_h = doc.add_paragraph()
    app_h.add_run("附录")
    app_p = doc.add_paragraph()
    r = app_p.add_run("构造合成候选站点并在留出测试期逐日复核早高峰净流出排序指标与基准差值。")
    set_run_fonts(r, "宋体", "Times New Roman")
    r.font.size = Pt(12.0)

    src = tmp_path / "appendix_prose.docx"
    out = tmp_path / "appendix_prose_fixed.docx"
    doc.save(str(src))

    prof = _profile()
    prof["typography"]["body"]["size_pt"] = 10.5
    # Before fix, appendix prose is 12pt (~36% of body text) -> TYPO-003 fails
    assert _record(_check(src, prof), "TYPO-003")["status"] == "fail"

    autofix_docx_compliance(src, prof, out, max_rounds=1)
    assert _record(_check(out, prof), "TYPO-003")["status"] == "auto_pass"
