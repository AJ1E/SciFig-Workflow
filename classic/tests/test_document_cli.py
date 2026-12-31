"""Tests for the unified SciFig v3.1 document CLI (``scifig.documents.cli``).

Covers command registration, legacy-command preservation, cross-directory
invocation, source protection, lazy imports and the mocked COM/pipeline edges.
Real Word COM automation is never executed in this suite.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from click.testing import CliRunner
import pytest

from scifig import PROJECT_ROOT, __version__ as RUNTIME_VERSION
from scifig.cli import main

EXPECTED_VERSION = RUNTIME_VERSION

NEW_GROUPS = ("document", "template", "latex", "equation", "table", "citation", "pdf")
LEGACY_COMMANDS = (
    "doctor",
    "list",
    "gallery",
    "init",
    "plot",
    "recommend",
    "compose",
    "diagram",
    "tokens",
    "preflight",
    "review",
    "compare",
    "reference",
    "export",
    "info",
    "validate",
    "stats-check",
)
SUBCOMMANDS = (
    ("document", "inspect"),
    ("document", "format"),
    ("document", "validate"),
    ("document", "diff"),
    ("document", "export"),
    ("template", "extract"),
    ("template", "list"),
    ("template", "apply"),
    ("latex", "doctor"),
    ("latex", "build"),
    ("latex", "test"),
    ("equation", "validate"),
    ("table", "format"),
    ("citation", "check"),
    ("pdf", "review"),
)
@pytest.fixture(scope="module")
def sample_fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build deterministic synthetic DOCX/PDF fixtures in a temp directory."""
    import fitz
    from docx import Document
    from scifig.documents.ooxml_utils import add_field

    d = tmp_path_factory.mktemp("cli_samples")

    clean_docx = d / "clean.docx"
    doc = Document()
    doc.add_heading("1 Introduction", level=1)
    doc.add_paragraph("Observed accuracy reached 89.4% across all benchmarks [1].")
    tbl = doc.add_table(rows=2, cols=2)
    tbl.rows[0].cells[0].text = "Method"
    tbl.rows[0].cells[1].text = "Score"
    tbl.rows[1].cells[0].text = "Baseline"
    tbl.rows[1].cells[1].text = "89.4"
    doc.add_heading("References", level=1)
    doc.add_paragraph("[1] A. Author. Clean Example Paper. Journal, 2025.")
    doc.save(clean_docx)

    changed_docx = d / "d18_number_changed.docx"
    doc2 = Document(str(clean_docx))
    doc2.paragraphs[1].text = "Observed accuracy reached 99.1% across all benchmarks [1]."
    doc2.save(changed_docx)

    broken_ref = d / "d14_broken_crossref.docx"
    doc3 = Document()
    p = doc3.add_paragraph("See Equation ")
    add_field(p, "REF missing_eq_bookmark \\h")
    doc3.save(broken_ref)

    missing_cit = d / "d15_missing_reference.docx"
    doc4 = Document()
    doc4.add_paragraph("Prior work [1] and missing work [9] are discussed.")
    doc4.add_heading("References", level=1)
    doc4.add_paragraph("[1] A. Author. Existing Paper. 2025.")
    doc4.save(missing_cit)

    clean_pdf = d / "clean.pdf"
    import matplotlib
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    pdf = fitz.open()
    page = pdf.new_page(width=595, height=842)
    page.insert_font(fontname="dv", fontfile=str(ttf))
    page.insert_text((72, 100), "1 Introduction", fontname="dv", fontsize=14)
    y = 132
    for line_idx in range(12):
        page.insert_text(
            (72, y),
            f"Paragraph {line_idx + 1}: This synthetic clean page embeds TrueType DejaVu Sans with healthy margins.",
            fontname="dv",
            fontsize=10.5,
        )
        y += 20
    page.insert_text((290, 810), "1", fontname="dv", fontsize=10)
    pdf.save(clean_pdf)
    pdf.close()

    blank_pdf = d / "d20_blank_page.pdf"
    pdf2 = fitz.open()
    p1 = pdf2.new_page(width=595, height=842)
    p1.insert_text((72, 100), "Page one content", fontsize=12)
    pdf2.new_page(width=595, height=842)
    pdf2.save(blank_pdf)
    pdf2.close()

    return d


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _invoke(*args: str):
    runner = CliRunner()
    return runner.invoke(main, list(args), catch_exceptions=False)


def _json(result) -> object:
    return json.loads(result.output)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run_cli_outside(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    src = str(PROJECT_ROOT / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = src + (os.pathsep + existing if existing else "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["COLUMNS"] = "200"
    return subprocess.run(
        [sys.executable, "-m", "scifig.cli", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


def _make_docx(path: Path, *, body: str = "Body text with 12345 numbers.", table: bool = True) -> Path:
    from docx import Document

    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading("Test Heading", level=1)
    doc.add_paragraph(body)
    if table:
        tbl = doc.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = "Method"
        tbl.cell(0, 1).text = "Score"
        tbl.cell(1, 0).text = "Baseline"
        tbl.cell(1, 1).text = "89.4"
    doc.save(str(path))
    return path


# --------------------------------------------------------------------------- #
# Registration, help and lazy imports
# --------------------------------------------------------------------------- #
def test_root_help_registers_v31_groups_and_keeps_legacy_commands():
    result = _invoke("--help")
    assert result.exit_code == 0, result.output
    for name in NEW_GROUPS:
        assert name in result.output
        assert name in main.commands
    for name in LEGACY_COMMANDS:
        assert name in main.commands, f"legacy command missing: {name}"
    # The old commands still work and the CLI reports the runtime VERSION.
    assert RUNTIME_VERSION == EXPECTED_VERSION
    version = _invoke("--version")
    assert version.exit_code == 0, version.output
    assert EXPECTED_VERSION in version.output
    info = _invoke("info")
    assert info.exit_code == 0, info.output
    assert "Version" in info.output
    assert EXPECTED_VERSION in info.output


@pytest.mark.parametrize("group,sub", SUBCOMMANDS)
def test_every_new_subcommand_help_loads(group: str, sub: str):
    result = _invoke(group, sub, "--help")
    assert result.exit_code == 0, result.output
    assert "--help" in result.output


def test_register_document_commands_is_idempotent():
    from scifig.documents.cli import register_document_commands

    before = set(main.commands)
    register_document_commands(main)
    register_document_commands(main)
    assert set(main.commands) == before
    for name in NEW_GROUPS:
        assert name in main.commands


def test_importing_cli_does_not_import_heavy_document_modules(tmp_path: Path):
    code = (
        "import json, sys; import scifig.cli; "
        "names = ['scifig.documents.pipeline', 'scifig.documents.compliance', "
        "'scifig.documents.doc_diff', 'scifig.documents.equations', "
        "'scifig.documents.tables', 'scifig.documents.citations', "
        "'scifig.documents.pdf_review', 'scifig.documents.template_extractor', "
        "'scifig.documents.profile_schema', 'scifig.documents.latex_engine', "
        "'scifig.documents.word_com', 'win32com.client']; "
        "print(json.dumps([n for n in names if n in sys.modules]))"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip()) == []


def test_cli_runs_from_outside_repo_cwd(tmp_path: Path):
    # Legacy command still works from a foreign cwd and reports the version
    # from VERSION, matching the imported runtime package version.
    assert RUNTIME_VERSION == EXPECTED_VERSION
    version_proc = _run_cli_outside("--version", cwd=tmp_path)
    assert version_proc.returncode == 0, version_proc.stderr
    assert EXPECTED_VERSION in version_proc.stdout
    info = _run_cli_outside("info", cwd=tmp_path)
    assert info.returncode == 0, info.stderr
    assert "Version" in info.stdout
    assert EXPECTED_VERSION in info.stdout

    help_proc = _run_cli_outside("--help", cwd=tmp_path)
    assert help_proc.returncode == 0, help_proc.stderr
    for name in NEW_GROUPS:
        assert name in help_proc.stdout

    listed = _run_cli_outside("template", "list", "--json", cwd=tmp_path)
    assert listed.returncode == 0, listed.stderr
    profiles = json.loads(listed.stdout)
    assert isinstance(profiles, list) and len(profiles) >= 9
    ids = {item["profile_id"] for item in profiles}
    assert {"zh_grad_course_paper", "en_ieee_paper", "zh_master_thesis_generic"} <= ids

    # A real write command also works with relative paths from the foreign cwd.
    src = _make_docx(tmp_path / "input.docx")
    before = _sha256(src)
    formatted = _run_cli_outside("table", "format", "input.docx", "output.docx", "--json", cwd=tmp_path)
    assert formatted.returncode == 0, formatted.stderr
    report = json.loads(formatted.stdout)
    assert report["text_preserved"] is True
    assert report["tables_found"] == 1
    assert (tmp_path / "output.docx").is_file()
    assert _sha256(src) == before


# --------------------------------------------------------------------------- #
# document inspect / format / validate / diff / export
# --------------------------------------------------------------------------- #
def test_document_inspect_json_and_human(tmp_path: Path):
    docx = _make_docx(tmp_path / "paper.docx")
    result = _invoke("document", "inspect", str(docx), "--json")
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert set(data) == {"fingerprint", "structure"}
    fp = data["fingerprint"]
    assert fp["paragraph_count"] >= 3
    assert fp["table_count"] == 1
    assert fp["stable_paragraph_count"] == fp["paragraph_count"]
    structure = data["structure"]
    assert structure["tables"] == 1
    assert structure["sections"] >= 1
    assert isinstance(structure["zones"], dict)

    human = _invoke("document", "inspect", str(docx))
    assert human.exit_code == 0, human.output
    assert "Paragraphs:" in human.output
    assert "Tables: 1" in human.output


def test_document_inspect_rejects_missing_or_wrong_suffix(tmp_path: Path):
    missing = _invoke("document", "inspect", str(tmp_path / "missing.docx"))
    assert missing.exit_code == 1
    assert "not found" in missing.output
    wrong = tmp_path / "paper.pdf"
    wrong.write_bytes(b"%PDF-1.4\n")
    bad = _invoke("document", "inspect", str(wrong))
    assert bad.exit_code == 1
    assert "must be one of" in bad.output


def test_document_format_guards_protect_source_and_existing_output(tmp_path: Path):
    src = _make_docx(tmp_path / "paper.docx")
    src_sha = _sha256(src)

    same = _invoke(
        "document", "format", str(src), "--profile", "zh_grad_course_paper", "-o", str(src)
    )
    assert same.exit_code == 1
    assert "refusing to overwrite the source document" in same.output
    assert _sha256(src) == src_sha

    existing = tmp_path / "existing.docx"
    existing.write_bytes(b"sentinel-existing-document")
    existing_sha = _sha256(existing)
    overwrite = _invoke(
        "document", "format", str(src), "--profile", "zh_grad_course_paper", "-o", str(existing)
    )
    assert overwrite.exit_code == 1
    assert "refusing to overwrite an existing" in overwrite.output
    assert _sha256(existing) == existing_sha
    assert _sha256(src) == src_sha

    # Existing PDF next to the requested --export-pdf output is protected too.
    out = tmp_path / "fresh.docx"
    pdf = tmp_path / "fresh.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    pdf_sha = _sha256(pdf)
    blocked_pdf = _invoke(
        "document",
        "format",
        str(src),
        "--profile",
        "zh_grad_course_paper",
        "-o",
        str(out),
        "--export-pdf",
    )
    assert blocked_pdf.exit_code == 1
    assert "refusing to overwrite an existing PDF output" in blocked_pdf.output
    assert not out.exists()
    assert _sha256(pdf) == pdf_sha
    assert _sha256(src) == src_sha


def test_document_format_calls_pipeline_with_flags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import pipeline

    src = _make_docx(tmp_path / "paper.docx")
    out = tmp_path / "formatted.docx"
    calls: list[dict] = []

    def fake_format_document(source, profile, output, **kwargs):
        calls.append(
            {"source": str(source), "profile": profile, "output": str(output), "kwargs": kwargs}
        )
        Path(output).write_bytes(b"stub-docx")
        if kwargs.get("export_pdf"):
            Path(output).with_suffix(".pdf").write_bytes(b"%PDF-1.4\n")
        return {
            "status": "delivered",
            "delivered": True,
            "content_preserved": True,
            "output": str(output),
            "source_sha256": {"before": "a", "after": "a", "untouched": True},
            "warnings": [],
        }

    monkeypatch.setattr(pipeline, "format_document", fake_format_document)
    result = _invoke(
        "document",
        "format",
        str(src),
        "--profile",
        "zh_grad_course_paper",
        "-o",
        str(out),
        "--export-pdf",
        "--max-rounds",
        "3",
        "--keep-work-dir",
        "--json",
    )
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert data["status"] == "delivered"
    assert data["delivered"] is True
    assert len(calls) == 1
    call = calls[0]
    assert call["profile"] == "zh_grad_course_paper"
    assert call["kwargs"]["export_pdf"] is True
    assert call["kwargs"]["max_rounds"] == 3
    assert call["kwargs"]["keep_work_dir"] is True
    assert Path(call["output"]).resolve() == out.resolve()
    assert out.exists()
    assert out.with_suffix(".pdf").exists()


@pytest.mark.parametrize(
    "report,expected_code",
    [
        ({"status": "blocked", "delivered": False, "content_preserved": False}, 1),
        ({"status": "delivered", "delivered": True, "content_preserved": False}, 1),
        ({"status": "delivered", "delivered": True, "content_preserved": True}, 0),
    ],
)
def test_document_format_exit_code_reflects_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, report: dict, expected_code: int
):
    from scifig.documents import pipeline

    src = _make_docx(tmp_path / "paper.docx")
    out = tmp_path / "formatted.docx"

    def fake_format_document(source, profile, output, **kwargs):
        Path(output).write_bytes(b"stub-docx")
        return dict(report, source_sha256={"untouched": True})

    monkeypatch.setattr(pipeline, "format_document", fake_format_document)
    result = _invoke("document", "format", str(src), "--profile", "p", "-o", str(out), "--json")
    assert result.exit_code == expected_code, result.output
    assert _json(result)["status"] == report["status"]


def test_format_and_apply_work_with_minimal_pipeline_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A stub implementing only the documented 2-kwarg contract must suffice."""
    from scifig.documents import pipeline

    src = _make_docx(tmp_path / "paper.docx")
    seen: list[dict] = []

    def minimal_format_document(source, profile, output, *, export_pdf=False, max_rounds=2):
        seen.append(
            {
                "source": str(source),
                "profile": profile,
                "output": str(output),
                "export_pdf": export_pdf,
                "max_rounds": max_rounds,
            }
        )
        Path(output).write_bytes(b"minimal-stub-docx")
        return {
            "status": "delivered",
            "delivered": True,
            "content_preserved": True,
            "source_sha256": {"untouched": True},
            "warnings": [],
        }

    monkeypatch.setattr(pipeline, "format_document", minimal_format_document)

    out1 = tmp_path / "out1.docx"
    r1 = _invoke(
        "document", "format", str(src), "--profile", "p", "-o", str(out1), "--json"
    )
    assert r1.exit_code == 0, r1.output
    assert seen[-1]["export_pdf"] is False
    assert seen[-1]["max_rounds"] == 2
    assert out1.exists()

    out2 = tmp_path / "out2.docx"
    r2 = _invoke(
        "template",
        "apply",
        str(src),
        "--profile",
        "zh_grad_course_paper",
        "-o",
        str(out2),
        "--json",
    )
    assert r2.exit_code == 0, r2.output
    assert seen[-1]["export_pdf"] is False
    assert seen[-1]["max_rounds"] == 2
    assert out2.exists()

    out3 = tmp_path / "out3.docx"
    r3 = _invoke(
        "document",
        "format",
        str(src),
        "--profile",
        "p",
        "-o",
        str(out3),
        "--export-pdf",
        "--max-rounds",
        "1",
        "--json",
    )
    assert r3.exit_code == 0, r3.output
    assert seen[-1]["export_pdf"] is True
    assert seen[-1]["max_rounds"] == 1


def test_document_format_reports_pipeline_error_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import pipeline

    src = _make_docx(tmp_path / "paper.docx")
    out = tmp_path / "formatted.docx"

    def boom(*args, **kwargs):
        raise RuntimeError("simulated pipeline failure")

    monkeypatch.setattr(pipeline, "format_document", boom)
    result = _invoke("document", "format", str(src), "--profile", "p", "-o", str(out))
    assert result.exit_code == 1
    assert "document format failed" in result.output
    assert "simulated pipeline failure" in result.output


def test_document_validate_json_exit_code_and_ledger(tmp_path: Path):
    docx = _make_docx(tmp_path / "paper.docx")
    result = _invoke(
        "document", "validate", str(docx), "--profile", "zh_grad_course_paper", "--json"
    )
    assert result.exit_code == 1, result.output
    data = _json(result)
    assert data["passed"] is False
    assert data["profile_id"] == "zh_grad_course_paper"
    assert isinstance(data["checks"], list) and data["checks"]
    assert data["summary"]["total"] == len(data["checks"])
    assert "fail" in data["summary"]

    human = _invoke("document", "validate", str(docx), "--profile", "zh_grad_course_paper")
    assert human.exit_code == 1
    assert "passed: False" in human.output
    assert "Summary:" in human.output


def test_document_diff_preserved_and_changed(tmp_path: Path, sample_fixtures: Path):
    clean = sample_fixtures / "clean.docx"
    changed = sample_fixtures / "d18_number_changed.docx"

    # Two identical copies: content is preserved.
    a = tmp_path / "a.docx"
    b = tmp_path / "b.docx"
    shutil.copyfile(clean, a)
    shutil.copyfile(clean, b)
    same = _invoke("document", "diff", str(a), str(b), "--json")
    assert same.exit_code == 0, same.output
    assert _json(same)["content_preserved"] is True

    diff = _invoke("document", "diff", str(clean), str(changed), "--json")
    assert diff.exit_code == 1, diff.output
    data = _json(diff)
    assert data["content_preserved"] is False
    assert data["unexpected_changes"]

    human = _invoke("document", "diff", str(clean), str(changed))
    assert human.exit_code == 1
    assert "content_preserved: False" in human.output
    assert "unexpected_changes:" in human.output


def test_document_export_guards_and_mocked_com(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import word_com

    src = _make_docx(tmp_path / "paper.docx")
    src_sha = _sha256(src)
    calls: list[dict] = []

    def fake_export(docx_path, pdf_path, update_fields=True, pdfa=False, bookmarks_from_headings=True):
        calls.append(
            {
                "docx": str(docx_path),
                "pdf": str(pdf_path),
                "update_fields": update_fields,
                "pdfa": pdfa,
                "bookmarks": bookmarks_from_headings,
            }
        )
        Path(pdf_path).write_bytes(b"%PDF-1.4\n")
        return {
            "pdf_path": str(pdf_path),
            "page_count": 3,
            "pdf_size_bytes": 1234,
            "elapsed_seconds": 0.5,
        }

    monkeypatch.setattr(word_com, "export_pdf_native", fake_export)

    existing = tmp_path / "existing.pdf"
    existing.write_bytes(b"sentinel-pdf")
    existing_sha = _sha256(existing)
    blocked = _invoke("document", "export", str(src), "-o", str(existing))
    assert blocked.exit_code == 1
    assert "refusing to overwrite an existing PDF output" in blocked.output
    assert calls == []
    assert _sha256(existing) == existing_sha

    same = _invoke("document", "export", str(src), "-o", str(src))
    assert same.exit_code == 1
    assert calls == []

    out = tmp_path / "paper.pdf"
    result = _invoke(
        "document", "export", str(src), "-o", str(out), "--no-update-fields", "--pdfa", "--json"
    )
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert data["pdf_path"] == str(out)
    assert data["page_count"] == 3
    assert len(calls) == 1
    assert calls[0]["update_fields"] is False
    assert calls[0]["pdfa"] is True
    assert calls[0]["bookmarks"] is True
    assert _sha256(src) == src_sha

    # Default flags are update_fields=True, pdfa=False, bookmarks=True.
    out2 = tmp_path / "paper_default.pdf"
    second = _invoke("document", "export", str(src), "-o", str(out2), "--json")
    assert second.exit_code == 0, second.output
    assert calls[1]["update_fields"] is True
    assert calls[1]["pdfa"] is False
    assert calls[1]["bookmarks"] is True

    human = _invoke("document", "export", str(src), "-o", str(tmp_path / "paper_human.pdf"))
    assert human.exit_code == 0, human.output
    assert "Exported PDF:" in human.output


# --------------------------------------------------------------------------- #
# template list / extract / apply
# --------------------------------------------------------------------------- #
def test_template_list_json_and_human():
    result = _invoke("template", "list", "--json")
    assert result.exit_code == 0, result.output
    profiles = _json(result)
    assert isinstance(profiles, list) and len(profiles) >= 9
    ids = {p["profile_id"] for p in profiles}
    assert {"zh_grad_course_paper", "zh_master_thesis_generic", "en_ieee_paper"} <= ids
    for item in profiles:
        assert {"path", "profile_id", "name", "official_status", "tier"} <= set(item)

    human = _invoke("template", "list")
    assert human.exit_code == 0, human.output
    assert "Profiles:" in human.output
    assert "en_ieee_paper" in human.output


def test_template_extract_writes_new_yaml_and_refuses_overwrite(tmp_path: Path):
    docx = _make_docx(tmp_path / "template.docx")
    src_sha = _sha256(docx)
    out_yaml = tmp_path / "extracted.yaml"

    result = _invoke(
        "template",
        "extract",
        str(docx),
        "--profile-id",
        "custom_demo",
        "-o",
        str(out_yaml),
        "--json",
    )
    assert result.exit_code == 0, result.output
    profile = _json(result)
    assert profile["profile_id"] == "custom_demo"
    assert profile["official_status"] == "extracted_template"
    assert out_yaml.is_file()
    text = out_yaml.read_text(encoding="utf-8")
    assert "profile_id: custom_demo" in text
    assert "extraction_metadata" in text
    assert _sha256(docx) == src_sha

    refused = _invoke(
        "template", "extract", str(docx), "--profile-id", "custom_demo", "-o", str(out_yaml)
    )
    assert refused.exit_code == 1
    assert "refusing to overwrite an existing profile file" in refused.output

    forced = _invoke(
        "template",
        "extract",
        str(docx),
        "--profile-id",
        "custom_demo_v2",
        "-o",
        str(out_yaml),
        "--force",
        "--json",
    )
    assert forced.exit_code == 0, forced.output
    assert _json(forced)["profile_id"] == "custom_demo_v2"

    human = _invoke("template", "extract", str(docx), "--profile-id", "custom_human")
    assert human.exit_code == 0, human.output
    assert "Profile: custom_human" in human.output
    assert "extracted_template" in human.output


def test_template_extract_bad_input(tmp_path: Path):
    missing = _invoke("template", "extract", str(tmp_path / "missing.docx"))
    assert missing.exit_code == 1
    assert "not found" in missing.output
    bad_suffix = tmp_path / "notes.txt"
    bad_suffix.write_text("hello", encoding="utf-8")
    bad = _invoke("template", "extract", str(bad_suffix))
    assert bad.exit_code == 1
    assert "must be one of" in bad.output


def test_template_apply_merges_base_and_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import pipeline

    src = _make_docx(tmp_path / "paper.docx")
    src_sha = _sha256(src)
    out = tmp_path / "applied.docx"
    calls: list[dict] = []

    def fake_format_document(source, profile, output, **kwargs):
        calls.append({"profile": profile, "kwargs": kwargs, "output": str(output)})
        Path(output).write_bytes(b"stub-docx")
        return {
            "status": "delivered",
            "delivered": True,
            "content_preserved": True,
            "source_sha256": {"untouched": True},
            "warnings": [],
        }

    monkeypatch.setattr(pipeline, "format_document", fake_format_document)

    # Output == source is refused before any merge or pipeline call.
    same = _invoke(
        "template", "apply", str(src), "--profile", "en_ieee_paper", "-o", str(src)
    )
    assert same.exit_code == 1
    assert "refusing to overwrite the source document" in same.output
    assert calls == []

    merged = _invoke(
        "template",
        "apply",
        str(src),
        "--profile",
        "en_ieee_paper",
        "--base-profile",
        "zh_grad_course_paper",
        "-o",
        str(out),
        "--max-rounds",
        "2",
        "--json",
    )
    assert merged.exit_code == 0, merged.output
    data = _json(merged)
    assert data["delivered"] is True
    assert "profile_merge" in data
    merge_info = data["profile_merge"]
    assert isinstance(merge_info["conflict_count"], int)
    assert merge_info["base_tier"] == "general_reference"
    assert merge_info["override_tier"] == "general_reference"
    assert len(calls) == 1
    merged_profile = calls[0]["profile"]
    assert isinstance(merged_profile, dict)
    assert "page" in merged_profile and "typography" in merged_profile
    assert calls[0]["kwargs"]["export_pdf"] is False
    assert calls[0]["kwargs"]["max_rounds"] == 2
    assert _sha256(src) == src_sha

    # Without --base-profile the profile argument is passed through unchanged.
    out2 = tmp_path / "applied2.docx"
    plain = _invoke(
        "template", "apply", str(src), "--profile", "en_ieee_paper", "-o", str(out2), "--json"
    )
    assert plain.exit_code == 0, plain.output
    assert calls[1]["profile"] == "en_ieee_paper"
    assert "profile_merge" not in _json(plain)

    human = _invoke(
        "template",
        "apply",
        str(src),
        "--profile",
        "en_ieee_paper",
        "--base-profile",
        "zh_grad_course_paper",
        "-o",
        str(tmp_path / "applied3.docx"),
    )
    assert human.exit_code == 0, human.output
    assert "profile merge:" in human.output


# --------------------------------------------------------------------------- #
# equation / table / citation
# --------------------------------------------------------------------------- #
def test_equation_validate_ok_and_failure(tmp_path: Path, sample_fixtures: Path):
    docx = _make_docx(tmp_path / "paper.docx")
    ok = _invoke("equation", "validate", str(docx), "--json")
    assert ok.exit_code == 0, ok.output
    data = _json(ok)
    assert data["ok"] is True
    assert data["counts"]["oMath"] == 0

    human = _invoke("equation", "validate", str(docx))
    assert human.exit_code == 0, human.output
    assert "ok: True" in human.output

    broken = _invoke("equation", "validate", str(sample_fixtures / "d14_broken_crossref.docx"), "--json")
    assert broken.exit_code == 1, broken.output
    broken_data = _json(broken)
    assert broken_data["ok"] is False
    assert broken_data["broken_refs"]


def test_table_format_copy_first_and_text_preserved(tmp_path: Path):
    src = _make_docx(tmp_path / "paper.docx")
    src_sha = _sha256(src)
    out = tmp_path / "three_line.docx"

    result = _invoke("table", "format", str(src), str(out), "--json")
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert data["tables_found"] == 1
    assert data["tables_formatted"] == 1
    assert data["text_preserved"] is True
    assert out.is_file()
    assert _sha256(src) == src_sha

    from docx import Document

    texts = [cell.text for tbl in Document(str(out)).tables for row in tbl.rows for cell in row.cells]
    assert "Method" in texts and "89.4" in texts

    same = _invoke("table", "format", str(src), str(src))
    assert same.exit_code == 1
    assert "refusing to overwrite the source document" in same.output
    assert _sha256(src) == src_sha

    out_sha = _sha256(out)
    again = _invoke("table", "format", str(src), str(out))
    assert again.exit_code == 1
    assert "refusing to overwrite an existing" in again.output
    assert _sha256(out) == out_sha

    human = _invoke("table", "format", str(src), str(tmp_path / "three_line2.docx"))
    assert human.exit_code == 0, human.output
    assert "text_preserved: True" in human.output

    missing = _invoke("table", "format", str(tmp_path / "missing.docx"), str(tmp_path / "x.docx"))
    assert missing.exit_code == 1
    assert "not found" in missing.output


def test_citation_check_ok_failure_and_bib_option(tmp_path: Path, sample_fixtures: Path):
    docx = _make_docx(tmp_path / "paper.docx")
    ok = _invoke("citation", "check", str(docx), "--json")
    assert ok.exit_code == 0, ok.output
    data = _json(ok)
    assert data["ok"] is True
    assert data["summary"]["total_issues"] == 0

    human = _invoke("citation", "check", str(docx))
    assert human.exit_code == 0, human.output
    assert "ok: True" in human.output

    bad = _invoke("citation", "check", str(sample_fixtures / "d15_missing_reference.docx"), "--json")
    assert bad.exit_code == 1, bad.output
    bad_data = _json(bad)
    assert bad_data["ok"] is False
    assert bad_data["missing_references"]

    missing_bib = _invoke(
        "citation", "check", str(docx), "--bib", str(tmp_path / "missing.bib")
    )
    assert missing_bib.exit_code == 1
    assert "BibTeX file not found" in missing_bib.output


# --------------------------------------------------------------------------- #
# pdf review
# --------------------------------------------------------------------------- #
def test_pdf_review_pass_fail_and_out_json(tmp_path: Path, sample_fixtures: Path):
    clean = sample_fixtures / "clean.pdf"
    passed = _invoke("pdf", "review", str(clean), "--json")
    assert passed.exit_code == 0, passed.output
    data = _json(passed)
    assert data["passed"] is True
    assert data["counts"] == {"ERROR": 0, "WARNING": 0, "REVIEW": 0}

    human = _invoke("pdf", "review", str(clean))
    assert human.exit_code == 0, human.output
    assert "passed: True" in human.output

    blank = _invoke("pdf", "review", str(sample_fixtures / "d20_blank_page.pdf"), "--json")
    assert blank.exit_code == 1, blank.output
    blank_data = _json(blank)
    assert blank_data["passed"] is False
    assert blank_data["counts"]["ERROR"] >= 1
    assert any(f["rule_id"] == "pdf.blank_page" for f in blank_data["findings"])

    report_path = tmp_path / "audit.json"
    saved = _invoke(
        "pdf",
        "review",
        str(clean),
        "--min-ppi-photo",
        "300",
        "--min-ppi-lineart",
        "600",
        "--edge-safety-mm",
        "5",
        "--margin-tolerance-mm",
        "2",
        "--out-json",
        str(report_path),
        "--json",
    )
    assert saved.exit_code == 0, saved.output
    saved_data = _json(saved)
    assert saved_data["report_path"] == str(report_path)
    assert report_path.is_file()
    on_disk = json.loads(report_path.read_text(encoding="utf-8"))
    assert on_disk["passed"] is True

    refused = _invoke(
        "pdf", "review", str(clean), "--out-json", str(report_path), "--json"
    )
    assert refused.exit_code == 1
    assert "refusing to overwrite an existing JSON report file" in refused.output


def test_pdf_review_render_pages_and_margin_parsing(tmp_path: Path, sample_fixtures: Path):
    clean = sample_fixtures / "clean.pdf"
    renders = tmp_path / "renders"
    result = _invoke(
        "pdf",
        "review",
        str(clean),
        "--render-dir",
        str(renders),
        "--pages",
        "1",
        "--dpi",
        "100",
        "--json",
    )
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert len(data["rendered_pages"]) == 1
    assert Path(data["rendered_pages"][0]["png_path"]).is_file()

    # Bad page specs are rejected as Click usage errors.
    for bad in ("0", "3-1", "abc"):
        bad_pages = _invoke("pdf", "review", str(clean), "--pages", bad)
        assert bad_pages.exit_code == 2, bad_pages.output
        assert "Invalid value" in bad_pages.output

    # Malformed expected margins are rejected as Click usage errors.
    bad_margins = _invoke("pdf", "review", str(clean), "--expected-margins", "1,2,3")
    assert bad_margins.exit_code == 2
    assert "Invalid value" in bad_margins.output


# --------------------------------------------------------------------------- #
# latex doctor / build / test (mocked; no real TeX or COM runs in tests)
# --------------------------------------------------------------------------- #
def _fake_doctor(passed: bool = True) -> dict:
    return {
        "passed": passed,
        "texlive_root": "D:/Tools/texlive/2026",
        "version": "TeX Live test",
        "disk_usage_mb": 873.89,
        "required_package_count": 29,
        "tools": {
            "xelatex": {"available": passed},
            "latexmk": {"available": True},
            "biber": {"available": True},
        },
        "packages": {"ctex.sty": {"available": True}, "tikz.sty": {"available": passed}},
        "additional_resources": {"foo.sty": {"available": True}},
    }


def test_latex_doctor_json_human_and_exit_code(monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import latex_engine

    monkeypatch.setattr(latex_engine, "latex_doctor", lambda: _fake_doctor(True))
    ok = _invoke("latex", "doctor", "--json")
    assert ok.exit_code == 0, ok.output
    assert _json(ok)["passed"] is True

    monkeypatch.setattr(latex_engine, "latex_doctor", lambda: _fake_doctor(False))
    human = _invoke("latex", "doctor")
    assert human.exit_code == 1, human.output
    assert "TeX Live:" in human.output
    assert "Tools: 2/3 available" in human.output
    assert "Missing tools: xelatex" in human.output
    assert "Missing packages: tikz.sty" in human.output

    bad = _invoke("latex", "doctor", "--json")
    assert bad.exit_code == 1
    assert _json(bad)["passed"] is False


def _fake_build_result(tex: Path, passed: bool = True) -> dict:
    return {
        "passed": passed,
        "tex_path": str(tex),
        "pdf_path": str(tex.with_suffix(".pdf")),
        "log_path": str(tex.with_suffix(".log")),
        "engine": "pdflatex",
        "used_latexmk": False,
        "bibliography": "none",
        "bibliography_backend": None,
        "shell_escape": True,
        "compile_time_s": 0.42,
        "errors": [] if passed else ["Undefined control sequence"],
        "missing_font_warnings": [],
        "undefined_reference_count": 0,
        "overfull_hbox_count": 0,
        "pdf": {"valid": True, "pages": 2, "font_check_passed": True},
    }


def test_latex_build_passes_options_and_exit_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import latex_engine

    tex = tmp_path / "paper.tex"
    tex.write_text("\\documentclass{article}\\begin{document}Hi\\end{document}\n", encoding="utf-8")
    calls: list[dict] = []

    def fake_compile(tex_path, **kwargs):
        calls.append({"tex": str(tex_path), **kwargs})
        return _fake_build_result(Path(tex_path), passed=True)

    monkeypatch.setattr(latex_engine, "compile_latex", fake_compile)
    result = _invoke(
        "latex",
        "build",
        str(tex),
        "--engine",
        "pdflatex",
        "--out-dir",
        str(tmp_path / "build"),
        "--bibliography",
        "none",
        "--runs",
        "1",
        "--no-latexmk",
        "--shell-escape",
        "--timeout",
        "45",
        "--clean-aux",
        "--json",
    )
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert data["passed"] is True
    assert len(calls) == 1
    call = calls[0]
    assert call["engine"] == "pdflatex"
    assert call["out_dir"] == str(tmp_path / "build")
    assert call["bibliography"] == "none"
    assert call["runs"] == 1
    assert call["use_latexmk"] is False
    assert call["shell_escape"] is True
    assert call["timeout_s"] == 45.0
    assert call["clean_aux"] is True

    human = _invoke("latex", "build", str(tex))
    assert human.exit_code == 0, human.output
    assert "passed: True" in human.output
    # Defaults: xelatex, latexmk enabled, shell_escape explicitly disabled.
    assert calls[1]["engine"] == "xelatex"
    assert calls[1]["use_latexmk"] is True
    assert calls[1]["shell_escape"] is False
    assert calls[1]["bibliography"] == "auto"

    def failing_compile(tex_path, **kwargs):
        return _fake_build_result(Path(tex_path), passed=False)

    monkeypatch.setattr(latex_engine, "compile_latex", failing_compile)
    failed = _invoke("latex", "build", str(tex), "--json")
    assert failed.exit_code == 1, failed.output
    assert _json(failed)["passed"] is False

    missing = _invoke("latex", "build", str(tmp_path / "missing.tex"))
    assert missing.exit_code == 1
    assert "TeX source not found" in missing.output


def test_latex_test_runs_bundled_smoke_builds(monkeypatch: pytest.MonkeyPatch):
    from scifig.documents import latex_engine

    calls: list[dict] = []

    def fake_compile(tex_path, **kwargs):
        calls.append({"tex": Path(tex_path).name, **kwargs})
        return _fake_build_result(Path(tex_path), passed=True)

    monkeypatch.setattr(latex_engine, "compile_latex", fake_compile)
    result = _invoke("latex", "test", "--json")
    assert result.exit_code == 0, result.output
    data = _json(result)
    assert data["passed"] is True
    assert data["total"] == 11
    assert data["passed_count"] == 11
    assert len(calls) == 11

    def failing_compile(tex_path, **kwargs):
        return _fake_build_result(Path(tex_path), passed=False)

    monkeypatch.setattr(latex_engine, "compile_latex", failing_compile)
    human = _invoke("latex", "test")
    assert human.exit_code == 1, human.output
    assert "LaTeX smoke suite: FAIL" in human.output


# --------------------------------------------------------------------------- #
# Cross-command safety / error hygiene
# --------------------------------------------------------------------------- #
def test_missing_inputs_and_bad_options_fail_cleanly(tmp_path: Path, sample_fixtures: Path):
    cases = [
        ("document", "validate", str(tmp_path / "missing.docx"), "--profile", "zh_grad_course_paper"),
        ("document", "diff", str(tmp_path / "missing.docx"), str(tmp_path / "missing2.docx")),
        ("equation", "validate", str(tmp_path / "missing.docx")),
        ("citation", "check", str(tmp_path / "missing.docx")),
        ("pdf", "review", str(tmp_path / "missing.pdf")),
    ]
    for args in cases:
        result = _invoke(*args)
        assert result.exit_code == 1, (args, result.output)
        assert "not found" in result.output, (args, result.output)

    bad_pdf = _invoke(
        "pdf", "review", str(sample_fixtures / "clean.pdf"), "--expected-margins", "top=abc,bottom=1,left=1,right=1"
    )
    assert bad_pdf.exit_code == 2

    bad_page_width = _invoke(
        "table", "format", str(sample_fixtures / "clean.docx"), str(tmp_path / "out.docx"), "--page-width-mm", "0"
    )
    assert bad_page_width.exit_code == 2
