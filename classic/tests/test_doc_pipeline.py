"""Tests for :mod:`scifig.documents.pipeline` (SciFig v3.1 safe-copy loop).

The suite is Word-free by default: the native Word 2024 COM export is replaced
by a PyMuPDF stub so the export → audit → page-render → feedback path is still
exercised.  The single real-Word test is opt-in via ``SCIFIG_TEST_WORD=1``
(only the agent that owns the Word COM queue may run it).

Covered behaviours
------------------
* overwrite / argument guards (existing output, output == source, bad rounds);
* profile resolution from a mapping and from a YAML file;
* source immutability (SHA-256 before/after) and JSON-serialisable report;
* bounded rounds, non-improving round discarded, hard cap clamping;
* content-integrity interception (a mutating "fix" is rolled back, never
  delivered);
* export → page-by-page render → feedback, plus graceful export failure;
* work directory hygiene and report-file overwrite refusal.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from scifig.documents import compliance as _compliance
from scifig.documents import doc_diff as _doc_diff
from scifig.documents import pipeline as _pipeline


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _build_sample_docx(path: Path) -> Path:
    """Create a small but structurally realistic Chinese/English report."""
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.add_paragraph("测试文档格式闭环验证", style="Title")
    doc.add_heading("第1章 绪论", level=1)
    doc.add_paragraph(
        "本章用于验证安全副本闭环：自动修复只允许改动格式，绝不允许改动任何正文文字与数字 12345。"
    )
    doc.add_paragraph(
        "This paragraph mixes English and 中文 so that both font slots are exercised by the checker."
    )
    doc.add_heading("1.1 研究背景", level=2)
    doc.add_paragraph(
        "研究背景段落需要足够长，以便被识别为正文区域并参与字体、字号、行距与首行缩进的加权统计。"
    )
    doc.add_paragraph("表 1 测试数据表")
    table = doc.add_table(rows=3, cols=3)
    for r_index, row in enumerate(table.rows):
        for c_index, cell in enumerate(row.cells):
            cell.text = f"单元格{r_index}-{c_index}"
    doc.add_heading("第2章 结论", level=1)
    doc.add_paragraph("结论段落同样需要足够长，用于验证自动修复前后的内容完整性差异为零。")
    doc.add_heading("参考文献", level=1)
    doc.add_paragraph("[1] 张三. 测试参考文献条目[M]. 北京: 测试出版社, 2024: 10-20.")
    for paragraph in doc.paragraphs:
        for run in paragraph.runs:
            run.font.size = Pt(11)
    doc.save(str(path))
    return path


PROFILE_MAPPING = {
    "profile_id": "test_course_paper",
    "name": "测试课程论文 Profile",
    "category": "course_paper",
    "official_status": "general_reference",
    "language": "zh",
    "page": {
        "paper_size": "A4",
        "width_mm": 210.0,
        "height_mm": 297.0,
        "orientation": "portrait",
        "margins_mm": {"top": 30.0, "bottom": 30.0, "left": 30.0, "right": 30.0},
        "gutter_mm": 0.0,
        "header_distance_mm": 15.0,
        "footer_distance_mm": 17.5,
        "doc_grid": {"type": "lines", "lines_per_page": 40},
    },
    "typography": {
        "body": {
            "font_zh": "宋体",
            "font_en": "Times New Roman",
            "size_pt": 12.0,
            "alignment": "justify",
            "line_spacing_multiple": 1.5,
            "first_line_indent_chars": 2.0,
            "space_before_pt": 0.0,
            "space_after_pt": 0.0,
        },
        "headings": {
            "h1": {
                "font_zh": "黑体",
                "font_en": "Times New Roman",
                "size_pt": 16.0,
                "bold": True,
                "alignment": "center",
                "keep_with_next": True,
            },
            "h2": {
                "font_zh": "黑体",
                "font_en": "Times New Roman",
                "size_pt": 14.0,
                "bold": True,
                "alignment": "left",
                "keep_with_next": True,
            },
        },
    },
    "elements": {
        "figure_caption": {"position": "below", "size_pt": 10.5, "alignment": "center"},
        "table_caption": {"position": "above", "size_pt": 10.5, "alignment": "center"},
        "table_style": {"three_line": True, "vertical_borders": False},
    },
}

PROFILE_YAML = """
profile_id: test_yaml_profile
name: YAML 测试 Profile
category: course_paper
official_status: general_reference
language: zh
page:
  paper_size: A4
  width_mm: 210.0
  height_mm: 297.0
  margins_mm:
    top: 28.0
    bottom: 28.0
    left: 28.0
    right: 28.0
typography:
  body:
    font_zh: 宋体
    font_en: Times New Roman
    size_pt: 12.0
    alignment: justify
    line_spacing_multiple: 1.5
    first_line_indent_chars: 2.0
"""


@pytest.fixture()
def source_docx(tmp_path: Path) -> Path:
    return _build_sample_docx(tmp_path / "source.docx")


@pytest.fixture()
def profile_yaml(tmp_path: Path) -> Path:
    path = tmp_path / "profile.yaml"
    path.write_text(PROFILE_YAML, encoding="utf-8")
    return path


def _fake_export_factory(pages: int = 2):
    """Return a stub replacing the native Word export (no COM involved)."""

    def _fake_export(docx_path, pdf_path, *, update_fields=True):  # noqa: ARG001
        import pymupdf

        target = Path(pdf_path)
        assert not target.exists(), "the pipeline must never overwrite an existing PDF"
        target.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open()
        try:
            for index in range(pages):
                page = doc.new_page(width=595.3, height=841.9)
                page.insert_text((72, 120 + 20 * index), f"Fake Word export page {index + 1}", fontsize=12)
            doc.save(str(target))
        finally:
            doc.close()
        return {
            "page_count": pages,
            "toc_count": 0,
            "toc_entry_count": 0,
            "toc_updated": False,
            "story_ranges_updated": 0,
            "pdf_path": str(target),
            "pdf_size_bytes": target.stat().st_size,
            "elapsed_seconds": 0.0,
            "preflight": {},
        }

    return _fake_export


# --------------------------------------------------------------------------- #
# Guards
# --------------------------------------------------------------------------- #


def test_missing_source_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        _pipeline.format_document(tmp_path / "nope.docx", PROFILE_MAPPING, tmp_path / "out.docx")


def test_existing_output_is_never_overwritten(source_docx: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.docx"
    out.write_bytes(b"precious user file")
    with pytest.raises(FileExistsError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, out)
    assert out.read_bytes() == b"precious user file"


def test_output_must_differ_from_source(source_docx: Path) -> None:
    with pytest.raises(ValueError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, source_docx)


def test_non_docx_paths_rejected(source_docx: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, tmp_path / "out.pdf")
    with pytest.raises(ValueError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, tmp_path / "out")


def test_invalid_max_rounds(source_docx: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, tmp_path / "out.docx", max_rounds=0)


def test_existing_work_dir_refused(source_docx: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(FileExistsError):
        _pipeline.format_document(
            source_docx, PROFILE_MAPPING, tmp_path / "out.docx", work_dir=work
        )


def test_existing_pdf_refused_when_exporting(source_docx: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.docx"
    out.with_suffix(".pdf").write_bytes(b"%PDF-1.4 user file")
    with pytest.raises(FileExistsError):
        _pipeline.format_document(source_docx, PROFILE_MAPPING, out, export_pdf=True)


# --------------------------------------------------------------------------- #
# Happy path (no Word)
# --------------------------------------------------------------------------- #


def test_copy_only_run_is_json_safe_and_keeps_source_intact(source_docx: Path, tmp_path: Path) -> None:
    before = _sha256(source_docx)
    out = tmp_path / "formatted.docx"

    result = _pipeline.format_document(source_docx, PROFILE_MAPPING, out, max_rounds=2)

    # JSON-serialisable without a custom encoder.
    json.dumps(result, ensure_ascii=False)

    assert out.is_file()
    assert _sha256(source_docx) == before
    assert result["source_sha256"]["untouched"] is True
    assert result["content_preserved"] is True
    assert result["delivered"] is True
    assert result["status"] in {"ok", "ok_with_open_items"}
    assert result["max_rounds_effective"] == 2
    assert result["rounds_executed"] <= 2
    assert result["profile"]["profile_id"] == "test_course_paper"
    assert result["compliance"]["before_summary"]["total"] > 0
    assert isinstance(result["feedback"], list)
    assert result["work_dir_retained"] is False
    assert not (tmp_path / "formatted.pipeline_work").exists()

    # The delivered document really is content-identical to the source.
    integrity = _doc_diff.diff_documents(source_docx, out)
    assert integrity["content_preserved"] is True


def test_profile_may_be_a_yaml_file(source_docx: Path, profile_yaml: Path, tmp_path: Path) -> None:
    out = tmp_path / "yaml_out.docx"
    result = _pipeline.format_document(source_docx, profile_yaml, out, max_rounds=1)

    assert result["profile"]["profile_id"] == "test_yaml_profile"
    assert result["profile"]["kind"] == "file_or_id"
    assert out.is_file()
    assert result["content_preserved"] is True


def test_max_rounds_is_clamped_to_hard_cap(source_docx: Path, tmp_path: Path) -> None:
    result = _pipeline.format_document(
        source_docx, PROFILE_MAPPING, tmp_path / "clamped.docx", max_rounds=9
    )
    assert result["max_rounds_requested"] == 9
    assert result["max_rounds_effective"] == _pipeline.MAX_ROUNDS_HARD_CAP
    assert any("hard cap" in warning for warning in result["warnings"])
    assert result["rounds_executed"] <= _pipeline.MAX_ROUNDS_HARD_CAP


def test_work_dir_is_retained_on_request(source_docx: Path, tmp_path: Path) -> None:
    work = tmp_path / "keep_work"
    result = _pipeline.format_document(
        source_docx,
        PROFILE_MAPPING,
        tmp_path / "kept.docx",
        max_rounds=1,
        work_dir=work,
        keep_work_dir=True,
    )
    assert result["work_dir_retained"] is True
    assert work.is_dir()
    assert (work / "round_00_baseline.docx").is_file()


def test_report_file_is_written_and_never_overwritten(source_docx: Path, tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    _pipeline.format_document(
        source_docx, PROFILE_MAPPING, tmp_path / "first.docx", max_rounds=1, report_path=report
    )
    assert report.is_file()
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["check"] == "document_format_pipeline"

    with pytest.raises(FileExistsError):
        _pipeline.format_document(
            source_docx, PROFILE_MAPPING, tmp_path / "second.docx", max_rounds=1, report_path=report
        )


# --------------------------------------------------------------------------- #
# Round control & fidelity interception
# --------------------------------------------------------------------------- #


def test_non_improving_round_is_discarded(source_docx: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(_compliance, "_apply_fixes", lambda docx_path, profile: [])

    out = tmp_path / "no_improve.docx"
    result = _pipeline.format_document(source_docx, PROFILE_MAPPING, out, max_rounds=2)

    assert result["rounds_executed"] == 1
    assert result["rounds_accepted"] == 0
    assert result["rounds"][0]["decision"] == "rejected_no_improvement"
    assert result["content_preserved"] is True
    assert out.is_file()


def test_mutating_round_is_intercepted_and_rolled_back(
    source_docx: Path, tmp_path: Path, monkeypatch
) -> None:
    def _mutating_apply(docx_path, profile):  # noqa: ARG001
        from docx import Document

        doc = Document(str(docx_path))
        doc.add_paragraph("偷偷注入的新句子 injected sentence 42")
        doc.save(str(docx_path))
        return [{"target": "test", "changes": ["injected content"]}]

    monkeypatch.setattr(_compliance, "_apply_fixes", _mutating_apply)

    out = tmp_path / "tampered.docx"
    result = _pipeline.format_document(source_docx, PROFILE_MAPPING, out, max_rounds=2)

    assert result["rounds"][0]["decision"] == "rejected_fidelity_violation"
    assert result["rounds_accepted"] == 0
    assert result["fidelity_interceptions"], "a mutating round must be intercepted"
    assert result["status"] == "rolled_back"
    assert result["content_preserved"] is True

    # The delivered file must not contain the injected sentence.
    from docx import Document

    texts = [p.text for p in Document(str(out)).paragraphs]
    assert not any("injected sentence 42" in text for text in texts)
    assert _doc_diff.diff_documents(source_docx, out)["content_preserved"] is True


def test_baseline_copy_tampering_aborts_before_any_fix(
    source_docx: Path, tmp_path: Path, monkeypatch
) -> None:
    real_copy = _pipeline.copy_docx_safely

    def _tampering_copy(src, dst, **kwargs):
        target = real_copy(src, dst, **kwargs)
        from docx import Document

        doc = Document(str(target))
        doc.add_paragraph("baseline tampered")
        doc.save(str(target))
        return target

    monkeypatch.setattr(_pipeline, "copy_docx_safely", _tampering_copy)

    out = tmp_path / "never.docx"
    result = _pipeline.format_document(source_docx, PROFILE_MAPPING, out, max_rounds=1)

    assert result["status"] == "fidelity_violation"
    assert result["delivered"] is False
    assert not out.exists()


# --------------------------------------------------------------------------- #
# Export + page review (Word stubbed)
# --------------------------------------------------------------------------- #


def test_export_renders_every_page_and_feeds_back_issues(
    source_docx: Path, tmp_path: Path, monkeypatch
) -> None:
    pytest.importorskip("pymupdf")
    monkeypatch.setattr(_pipeline, "_export_pdf", _fake_export_factory(pages=2))

    out = tmp_path / "exported.docx"
    result = _pipeline.format_document(
        source_docx, PROFILE_MAPPING, out, export_pdf=True, max_rounds=1, keep_work_dir=True
    )

    pdf = out.with_suffix(".pdf")
    assert pdf.is_file()
    assert result["pdf"]["pdf_path"] == str(pdf)
    assert result["pdf"]["export_error"] is None

    review = result["page_review"]
    assert review["visual_review_required"] is True
    assert review["rendered_page_count"] == 2
    assert len(review["rendered_pages"]) == 2
    for record in review["rendered_pages"]:
        assert Path(record["png_path"]).is_file()
        assert record["pixel_width"] > 0

    assert result["pdf"]["audit_summary"]["page_count"] == 2
    assert any(item["source"] == "pdf_audit" for item in result["feedback"])
    assert result["word_queue"]["sessions"] >= 1


def test_export_failure_degrades_without_losing_the_docx(
    source_docx: Path, tmp_path: Path, monkeypatch
) -> None:
    def _failing_export(docx_path, pdf_path, *, update_fields=True):  # noqa: ARG001
        raise RuntimeError("Word COM unavailable in this environment")

    monkeypatch.setattr(_pipeline, "_export_pdf", _failing_export)

    out = tmp_path / "degraded.docx"
    result = _pipeline.format_document(source_docx, PROFILE_MAPPING, out, export_pdf=True, max_rounds=1)

    assert out.is_file()
    assert result["content_preserved"] is True
    assert result["pdf"]["export_error"].startswith("RuntimeError")
    assert any(item["rule_id"] == "PIPELINE-EXPORT" for item in result["feedback"])
    assert not out.with_suffix(".pdf").exists()


# --------------------------------------------------------------------------- #
# Opt-in real Word 2024 COM run (queue owner only)
# --------------------------------------------------------------------------- #


@pytest.mark.skipif(
    os.environ.get("SCIFIG_TEST_WORD") != "1",
    reason="real Word COM run is opt-in: set SCIFIG_TEST_WORD=1 (Word queue owner only)",
)
def test_real_word_export_and_page_review(source_docx: Path, tmp_path: Path) -> None:
    out = tmp_path / "real_word.docx"
    result = _pipeline.format_document(
        source_docx, PROFILE_MAPPING, out, export_pdf=True, max_rounds=1, keep_work_dir=True
    )

    assert out.with_suffix(".pdf").is_file()
    assert result["pdf"]["export_error"] is None
    assert result["page_review"]["rendered_page_count"] >= 1
    assert result["content_preserved"] is True
