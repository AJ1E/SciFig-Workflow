"""Unified SciFig v3.1 document CLI groups.

Registers the academic-document command families on the existing v3.0 root
Click group without disturbing any legacy command:

* ``scifig-classic document inspect|format|validate|diff|export``
* ``scifig-classic template extract|list|apply``
* ``scifig-classic latex doctor|build|test``
* ``scifig-classic equation validate``
* ``scifig-classic table format``
* ``scifig-classic citation check``
* ``scifig-classic pdf review``

Only :mod:`click` and the standard library are imported at module import time.
Every heavy engine module (``pipeline``, ``compliance``, ``doc_diff``,
``equations``, ``tables``, ``citations``, ``pdf_review``, ``template_extractor``,
``profile_schema``, ``latex_engine``, ``word_com``) is imported lazily inside
the command that needs it, so CLI startup stays light and optional dependencies
never break unrelated commands.

Safety contract shared by every writing command:
source documents are read-only; outputs must be new paths (never the source and
never an existing file).  ``document format`` and ``template apply`` delegate to
:func:`scifig.documents.pipeline.format_document` on a safe copy.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Mapping, Sequence

import click

__all__ = [
    "citation",
    "document",
    "equation",
    "latex",
    "pdf",
    "register_document_commands",
    "table",
    "template",
]


# --------------------------------------------------------------------------- #
# Small shared helpers
# --------------------------------------------------------------------------- #
def _json_dump(data: Any) -> None:
    """Print machine-readable JSON (UTF-8 text, paths and datetimes coerced)."""
    click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _short(value: Any, limit: int = 160) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _require_file(value: str | Path, label: str) -> Path:
    path = Path(value)
    if not path.is_file():
        raise click.ClickException(f"{label} not found: {path}")
    return path


def _require_suffix(path: Path, suffixes: Sequence[str], label: str) -> None:
    if path.suffix.lower() not in tuple(s.lower() for s in suffixes):
        expected = " / ".join(suffixes)
        raise click.ClickException(
            f"{label} must be one of {expected}, got {path.name!r}"
        )


def _guard_new_output(
    out: Path,
    *,
    source: Path | None = None,
    label: str = "output file",
) -> None:
    """Refuse to overwrite a source document or any existing output file."""
    if source is not None:
        try:
            same = out.resolve() == source.resolve()
        except OSError:  # pragma: no cover - defensive on exotic paths
            same = False
        if same:
            raise click.ClickException(
                f"refusing to overwrite the source document; choose a new {label}: {out}"
            )
    if out.exists():
        raise click.ClickException(f"refusing to overwrite an existing {label}: {out}")


def _format_report_summary(report: Mapping[str, Any]) -> None:
    click.echo(
        "status: {status} | delivered: {delivered} | content_preserved: {preserved}".format(
            status=report.get("status"),
            delivered=report.get("delivered"),
            preserved=report.get("content_preserved"),
        )
    )
    source_sha = report.get("source_sha256")
    if isinstance(source_sha, Mapping):
        click.echo(f"source untouched: {source_sha.get('untouched')}")
    for key in ("output", "pdf_path", "report_path"):
        if report.get(key):
            click.echo(f"{key}: {report[key]}")
    pdf_info = report.get("pdf")
    if isinstance(pdf_info, Mapping) and pdf_info.get("pdf_path"):
        click.echo(f"pdf: {pdf_info.get('pdf_path')}")
    compliance = report.get("compliance")
    if isinstance(compliance, Mapping):
        summary = compliance.get("after_summary") or compliance.get("before_summary")
        if isinstance(summary, Mapping) and summary:
            click.echo(
                "compliance: "
                + ", ".join(f"{key}={value}" for key, value in summary.items())
            )
        elif compliance.get("passed") is not None:
            click.echo(f"compliance passed: {compliance.get('passed')}")
    warnings = report.get("warnings")
    if isinstance(warnings, list) and warnings:
        click.echo(f"warnings: {len(warnings)}")
        for warning in warnings[:10]:
            click.echo(f"  - {_short(warning)}")


def _format_exit_code(report: Mapping[str, Any]) -> int:
    if report.get("delivered") is not True:
        return 1
    if report.get("content_preserved") is False:
        return 1
    return 0


# --------------------------------------------------------------------------- #
# scifig-classic document ...
# --------------------------------------------------------------------------- #
@click.group()
def document() -> None:
    """Inspect, format, validate, diff and export Word (.docx) documents."""


@document.command("inspect")
@click.argument("docx")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def document_inspect(docx: str, as_json: bool) -> None:
    """Inspect a DOCX: content fingerprint plus structure / zone summary."""
    from collections import Counter

    doc = _require_file(docx, "document")
    _require_suffix(doc, [".docx"], "document")

    from .doc_diff import extract_document_fingerprint
    from .template_extractor import analyze_docx

    try:
        fingerprint = extract_document_fingerprint(doc)
        model = analyze_docx(doc)
        model.classify_zones()
        placeholders = model.find_placeholders() or {}
        zones = Counter(
            str(record.get("zone")) for record in model.paragraphs if record.get("zone")
        )
        structure = {
            "paragraphs": len(model.paragraphs),
            "tables": len(model.tables),
            "sections": len(model.sections),
            "styles": len(model.styles),
            "zones": dict(sorted(zones.items())),
            "placeholders": {
                str(kind): len(items)
                for kind, items in placeholders.items()
                if isinstance(items, list) and items
            },
        }
    except Exception as exc:  # noqa: BLE001 - reported as a clean CLI error
        raise click.ClickException(
            f"failed to inspect {doc}: {type(exc).__name__}: {exc}"
        ) from exc

    out: dict[str, Any] = {"fingerprint": fingerprint, "structure": structure}
    if as_json:
        _json_dump(out)
        return

    click.echo(f"Document: {fingerprint.get('path', doc)}")
    click.echo(
        "Paragraphs: {paragraphs} (stable {stable}) | Tables: {tables} | "
        "Equations: {equations} | Media: {media} | Drawings: {drawings}".format(
            paragraphs=fingerprint.get("paragraph_count"),
            stable=fingerprint.get("stable_paragraph_count"),
            tables=fingerprint.get("table_count"),
            equations=fingerprint.get("equation_count"),
            media=len(fingerprint.get("media") or {}),
            drawings=fingerprint.get("drawing_count"),
        )
    )
    click.echo(
        "References: {refs} | Hyperlinks: {links} | Bookmarks: {bookmarks} | "
        "Comments: {comments} | Footnotes: {footnotes}".format(
            refs=fingerprint.get("reference_count"),
            links=fingerprint.get("hyperlink_count"),
            bookmarks=fingerprint.get("bookmark_count"),
            comments=fingerprint.get("comment_count"),
            footnotes=fingerprint.get("footnote_count"),
        )
    )
    click.echo(
        f"Structure: {structure['paragraphs']} paragraphs, {structure['tables']} tables, "
        f"{structure['sections']} sections, {structure['styles']} styles"
    )
    if structure["zones"]:
        click.echo(
            "Zones: "
            + ", ".join(f"{name}={count}" for name, count in structure["zones"].items())
        )
    if structure["placeholders"]:
        click.echo(
            "Placeholders: "
            + ", ".join(
                f"{kind}={count}" for kind, count in structure["placeholders"].items()
            )
        )


def _check_format_paths(
    source: str | Path,
    output: str | Path,
    *,
    export_pdf: bool,
    report_path: str | None,
) -> tuple[Path, Path]:
    src = _require_file(source, "source document")
    _require_suffix(src, [".docx"], "source document")
    out = Path(output)
    _require_suffix(out, [".docx"], "output document")
    _guard_new_output(out, source=src, label="output document")
    if export_pdf:
        pdf_path = out.with_suffix(".pdf")
        _guard_new_output(pdf_path, source=src, label="PDF output")
    if report_path:
        _guard_new_output(Path(report_path), source=src, label="report file")
    return src, out


@document.command("format")
@click.argument("source")
@click.option(
    "--profile",
    required=True,
    help="Profile id (e.g. zh_grad_course_paper), YAML path, or JSON path.",
)
@click.option("-o", "--output", required=True, help="New output .docx (must not exist).")
@click.option(
    "--export-pdf",
    is_flag=True,
    default=False,
    help="Also export a native Word PDF next to the output and audit it.",
)
@click.option(
    "--max-rounds",
    type=click.IntRange(1, 10),
    default=2,
    show_default=True,
    help="Auto-fix round budget (pipeline hard cap is 3).",
)
@click.option("--work-dir", default=None, help="Optional new staging directory for round files.")
@click.option("--keep-work-dir", is_flag=True, default=False, help="Keep the staging directory.")
@click.option("--render-dpi", type=click.IntRange(72, 600), default=150, show_default=True)
@click.option(
    "--update-fields/--no-update-fields",
    default=True,
    show_default=True,
    help="Let Word refresh fields/TOC inside its private scratch copy at export.",
)
@click.option("--report", "report_path", default=None, help="Write the JSON report to a new path.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def document_format(
    source: str,
    profile: str,
    output: str,
    export_pdf: bool,
    max_rounds: int,
    work_dir: str | None,
    keep_work_dir: bool,
    render_dpi: int,
    update_fields: bool,
    report_path: str | None,
    as_json: bool,
) -> None:
    """Format SOURCE into a new copy using a formatting profile."""
    src, out = _check_format_paths(
        source, output, export_pdf=export_pdf, report_path=report_path
    )
    # Lazy import: only ``document format`` needs the pipeline.
    from .pipeline import format_document

    # Always pass the documented core contract (export_pdf, max_rounds); only
    # forward optional pipeline kwargs when the caller actually changed them,
    # so minimal format_document implementations stay compatible.
    pipeline_kwargs: dict[str, Any] = {
        "export_pdf": export_pdf,
        "max_rounds": max_rounds,
    }
    if work_dir is not None:
        pipeline_kwargs["work_dir"] = work_dir
    if keep_work_dir:
        pipeline_kwargs["keep_work_dir"] = True
    if render_dpi != 150:
        pipeline_kwargs["render_dpi"] = render_dpi
    if not update_fields:
        pipeline_kwargs["update_fields"] = False
    if report_path is not None:
        pipeline_kwargs["report_path"] = report_path

    try:
        report = format_document(src, profile, out, **pipeline_kwargs)
    except Exception as exc:  # noqa: BLE001 - reported as a clean CLI error
        raise click.ClickException(
            f"document format failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        _format_report_summary(report)
    exit_code = _format_exit_code(report)
    if exit_code:
        raise click.exceptions.Exit(exit_code)


@document.command("validate")
@click.argument("docx")
@click.option("--profile", required=True, help="Profile id, YAML path, or JSON path.")
@click.option("--pdf", "pdf_path", default=None, help="Optional exported PDF for layout checks.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def document_validate(
    docx: str, profile: str, pdf_path: str | None, as_json: bool
) -> None:
    """Check DOCX compliance against a profile (five-state ledger)."""
    doc = _require_file(docx, "document")
    _require_suffix(doc, [".docx"], "document")
    pdf: Path | None = None
    if pdf_path:
        pdf = _require_file(pdf_path, "PDF")
        _require_suffix(pdf, [".pdf"], "PDF")

    from .compliance import check_document_compliance

    try:
        report = check_document_compliance(doc, profile, pdf_path=pdf)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"document validate failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(
            f"Profile: {report.get('profile_id')} | passed: {report.get('passed')} | "
            f"document: {report.get('docx_path', doc)}"
        )
        summary = report.get("summary") or {}
        if isinstance(summary, Mapping) and summary:
            click.echo(
                "Summary: "
                + ", ".join(f"{key}={value}" for key, value in summary.items())
            )
        failures = report.get("failures") or []
        for failure in failures[:20]:
            click.echo(
                "  [{rule}] {status}: {requirement} (actual={actual})".format(
                    rule=failure.get("rule_id"),
                    status=failure.get("status"),
                    requirement=_short(failure.get("requirement"), 100),
                    actual=_short(failure.get("actual"), 80),
                )
            )
        if len(failures) > 20:
            click.echo(f"  ... {len(failures) - 20} more (use --json for the full ledger)")
    if not report.get("passed"):
        raise click.exceptions.Exit(1)


@document.command("diff")
@click.argument("original")
@click.argument("modified")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def document_diff(original: str, modified: str, as_json: bool) -> None:
    """Diff two DOCX files; exit 1 unless content is preserved."""
    orig = _require_file(original, "original document")
    mod = _require_file(modified, "modified document")
    _require_suffix(orig, [".docx"], "original document")
    _require_suffix(mod, [".docx"], "modified document")

    from .doc_diff import diff_documents

    try:
        report = diff_documents(orig, mod)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"document diff failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        unexpected = report.get("unexpected_changes") or []
        expected = report.get("expected_changes") or []
        click.echo(f"content_preserved: {report.get('content_preserved')}")
        click.echo(
            f"unexpected_changes: {len(unexpected)} | expected_changes: {len(expected)}"
        )
        for change in unexpected[:20]:
            click.echo(
                f"  [{change.get('severity')}] {change.get('category')}: "
                f"{_short(change.get('detail'), 120)}"
            )
        if len(unexpected) > 20:
            click.echo(f"  ... {len(unexpected) - 20} more (use --json for the full diff)")
    if not report.get("content_preserved"):
        raise click.exceptions.Exit(1)


@document.command("export")
@click.argument("docx")
@click.option("-o", "--output", required=True, help="New output .pdf path (must not exist).")
@click.option(
    "--update-fields/--no-update-fields",
    default=True,
    show_default=True,
    help="Refresh fields/TOC inside the private scratch copy before export.",
)
@click.option("--pdfa", is_flag=True, default=False, help="Export PDF/A (ISO 19005-1).")
@click.option(
    "--bookmarks/--no-bookmarks",
    "bookmarks",
    default=True,
    show_default=True,
    help="Create PDF bookmarks from headings.",
)
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def document_export(
    docx: str,
    output: str,
    update_fields: bool,
    pdfa: bool,
    bookmarks: bool,
    as_json: bool,
) -> None:
    """Export a DOCX to a new PDF through an isolated native Word instance."""
    doc = _require_file(docx, "document")
    _require_suffix(doc, [".docx"], "document")
    pdf = Path(output)
    _require_suffix(pdf, [".pdf"], "PDF output")
    _guard_new_output(pdf, source=doc, label="PDF output")

    # Lazy import; COM is only touched when this command actually runs.
    from .word_com import export_pdf_native

    try:
        report = export_pdf_native(
            doc,
            pdf,
            update_fields=update_fields,
            pdfa=pdfa,
            bookmarks_from_headings=bookmarks,
        )
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"document export failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(f"Exported PDF: {report.get('pdf_path', pdf)}")
        click.echo(
            "Pages: {pages} | Size: {size} bytes | Elapsed: {elapsed}s".format(
                pages=report.get("page_count"),
                size=report.get("pdf_size_bytes"),
                elapsed=report.get("elapsed_seconds"),
            )
        )


# --------------------------------------------------------------------------- #
# scifig-classic template ...
# --------------------------------------------------------------------------- #
@click.group()
def template() -> None:
    """Extract, list and apply formatting profiles (templates)."""


@template.command("extract")
@click.argument("path")
@click.option("--profile-id", default=None, help="Explicit profile id for the extracted profile.")
@click.option("-o", "--output", default=None, help="Write the extracted profile YAML to this new path.")
@click.option("--force", is_flag=True, default=False, help="Allow replacing an existing YAML output.")
@click.option("--json", "as_json", is_flag=True, help="Output the extracted profile as JSON")
def template_extract(
    path: str,
    profile_id: str | None,
    output: str | None,
    force: bool,
    as_json: bool,
) -> None:
    """Extract a provenance-tagged profile from a DOCX or PDF template."""
    src = _require_file(path, "template")
    _require_suffix(src, [".docx", ".pdf"], "template")
    out: Path | None = Path(output) if output else None
    if out is not None:
        if out.suffix.lower() not in (".yaml", ".yml", ".json"):
            raise click.ClickException(
                f"profile output must be .yaml, .yml or .json, got {out.name!r}"
            )
        if out.exists() and not force:
            raise click.ClickException(
                f"refusing to overwrite an existing profile file: {out} (pass --force to replace)"
            )

    from .template_extractor import extract_profile

    try:
        profile = extract_profile(src, profile_id=profile_id, out_yaml=out)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"template extract failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(profile)
        return

    from .profile_schema import profile_tier

    meta = profile.get("extraction_metadata") or {}
    click.echo(
        f"Profile: {profile.get('profile_id')} | tier: {profile_tier(profile)} | "
        f"status: {profile.get('official_status')}"
    )
    click.echo(f"Name: {profile.get('name')}")
    click.echo(
        "Field sources: {sources} | uncertainties: {uncertainties}".format(
            sources=len(meta.get("field_sources") or {}),
            uncertainties=len(meta.get("uncertainties") or []),
        )
    )
    if out is not None:
        click.echo(f"Written: {out}")


@template.command("list")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def template_list(as_json: bool) -> None:
    """List built-in formatting profiles and their provenance tiers."""
    from .profile_schema import list_profiles

    try:
        profiles = list_profiles()
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"template list failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(profiles)
        return

    click.echo(f"Profiles: {len(profiles)}")
    click.echo(f"{'PROFILE_ID':<28} {'TIER':<20} {'STATUS':<20} NAME")
    for item in profiles:
        click.echo(
            "{pid:<28} {tier:<20} {status:<20} {name}".format(
                pid=str(item.get("profile_id") or ""),
                tier=str(item.get("tier") or ""),
                status=str(item.get("official_status") or ""),
                name=str(item.get("name") or ""),
            )
        )


@template.command("apply")
@click.argument("source")
@click.option("--profile", required=True, help="Override profile id, YAML path, or JSON path.")
@click.option("-o", "--output", required=True, help="New output .docx (must not exist).")
@click.option(
    "--base-profile",
    default=None,
    help="Optional lower-priority base profile merged with --profile before applying.",
)
@click.option("--export-pdf", is_flag=True, default=False, help="Also export and audit a native Word PDF.")
@click.option("--max-rounds", type=click.IntRange(1, 10), default=2, show_default=True)
@click.option("--work-dir", default=None, help="Optional new staging directory for round files.")
@click.option("--keep-work-dir", is_flag=True, default=False, help="Keep the staging directory.")
@click.option("--render-dpi", type=click.IntRange(72, 600), default=150, show_default=True)
@click.option(
    "--update-fields/--no-update-fields",
    default=True,
    show_default=True,
    help="Let Word refresh fields/TOC inside its private scratch copy at export.",
)
@click.option("--report", "report_path", default=None, help="Write the JSON report to a new path.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def template_apply(
    source: str,
    profile: str,
    output: str,
    base_profile: str | None,
    export_pdf: bool,
    max_rounds: int,
    work_dir: str | None,
    keep_work_dir: bool,
    render_dpi: int,
    update_fields: bool,
    report_path: str | None,
    as_json: bool,
) -> None:
    """Apply a profile (optionally merged over a base profile) to a new copy."""
    src, out = _check_format_paths(
        source, output, export_pdf=export_pdf, report_path=report_path
    )

    profile_arg: Any = profile
    merge_info: dict[str, Any] | None = None
    if base_profile:
        import logging

        from .profile_schema import load_profile, merge_profiles

        # Per-conflict WARNING records would flood stderr; the same conflicts are
        # returned in the report (``profile_merge.conflicts``) and summarised.
        merge_logger = logging.getLogger("scifig.documents.profile_schema")
        previous_level = merge_logger.level
        merge_logger.setLevel(logging.ERROR)
        try:
            base_obj = load_profile(base_profile)
            override_obj = load_profile(profile)
            merged = merge_profiles(base_obj, override_obj, return_report=True)
        except Exception as exc:  # noqa: BLE001
            raise click.ClickException(
                f"template apply profile merge failed: {type(exc).__name__}: {exc}"
            ) from exc
        finally:
            merge_logger.setLevel(previous_level)
        if isinstance(merged, Mapping) and "profile" in merged:
            profile_arg = merged["profile"]
            conflicts = merged.get("conflicts") or []
            merge_info = {
                "base_tier": merged.get("base_tier"),
                "override_tier": merged.get("override_tier"),
                "on_conflict": merged.get("on_conflict"),
                "conflict_count": len(conflicts),
                "conflicts": conflicts,
            }
        else:  # pragma: no cover - defensive against a non-report merge result
            profile_arg = merged

    # Lazy import: only the apply command needs the pipeline.
    from .pipeline import format_document

    # Same minimal-core contract as ``document format``: always pass
    # export_pdf/max_rounds, forward optional kwargs only when non-default.
    pipeline_kwargs: dict[str, Any] = {
        "export_pdf": export_pdf,
        "max_rounds": max_rounds,
    }
    if work_dir is not None:
        pipeline_kwargs["work_dir"] = work_dir
    if keep_work_dir:
        pipeline_kwargs["keep_work_dir"] = True
    if render_dpi != 150:
        pipeline_kwargs["render_dpi"] = render_dpi
    if not update_fields:
        pipeline_kwargs["update_fields"] = False
    if report_path is not None:
        pipeline_kwargs["report_path"] = report_path

    try:
        report = format_document(src, profile_arg, out, **pipeline_kwargs)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"template apply failed: {type(exc).__name__}: {exc}"
        ) from exc

    if merge_info is not None and isinstance(report, dict):
        report["profile_merge"] = merge_info

    if as_json:
        _json_dump(report)
    else:
        if merge_info is not None:
            click.echo(
                "profile merge: {base} + {override} | conflicts resolved: {count}".format(
                    base=merge_info.get("base_tier"),
                    override=merge_info.get("override_tier"),
                    count=merge_info.get("conflict_count"),
                )
            )
        _format_report_summary(report)
    exit_code = _format_exit_code(report)
    if exit_code:
        raise click.exceptions.Exit(exit_code)


# --------------------------------------------------------------------------- #
# scifig-classic latex ...
# --------------------------------------------------------------------------- #
@click.group()
def latex() -> None:
    """Check TeX Live, compile LaTeX documents and run the smoke suite."""


@latex.command("doctor")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def latex_doctor_cmd(as_json: bool) -> None:
    """Check TeX Live installation: 7 tools, 29 required packages and extras."""
    from .latex_engine import latex_doctor

    try:
        report = latex_doctor()
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"latex doctor failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(
            f"TeX Live: {report.get('texlive_root')} | passed: {report.get('passed')}"
        )
        if report.get("version"):
            click.echo(f"Version: {report.get('version')}")
        click.echo(
            f"Disk usage: {report.get('disk_usage_mb')} MB | "
            f"required packages: {report.get('required_package_count')}"
        )
        tools = report.get("tools") or {}
        if isinstance(tools, Mapping):
            ok_tools = sum(1 for item in tools.values() if isinstance(item, Mapping) and item.get("available"))
            click.echo(f"Tools: {ok_tools}/{len(tools)} available")
            missing_tools = [
                name
                for name, item in tools.items()
                if not (isinstance(item, Mapping) and item.get("available"))
            ]
            if missing_tools:
                click.echo("Missing tools: " + ", ".join(missing_tools))
        for label, key in (("packages", "packages"), ("extras", "additional_resources")):
            entries = report.get(key) or {}
            if not isinstance(entries, Mapping) or not entries:
                continue
            ok = sum(1 for item in entries.values() if isinstance(item, Mapping) and item.get("available"))
            click.echo(f"{label.capitalize()}: {ok}/{len(entries)} available")
            missing = [
                name
                for name, item in entries.items()
                if not (isinstance(item, Mapping) and item.get("available"))
            ]
            if missing:
                click.echo(f"Missing {label}: " + ", ".join(missing))
    if not report.get("passed"):
        raise click.exceptions.Exit(1)


@latex.command("build")
@click.argument("tex")
@click.option(
    "--engine",
    type=click.Choice(["xelatex", "pdflatex", "lualatex"], case_sensitive=False),
    default="xelatex",
    show_default=True,
    help="TeX engine.",
)
@click.option("--out-dir", default=None, help="Output directory (default: beside the .tex file).")
@click.option(
    "--bibliography",
    type=click.Choice(["auto", "none", "bibtex", "biber"], case_sensitive=False),
    default="auto",
    show_default=True,
    help="Bibliography backend.",
)
@click.option("--runs", type=click.IntRange(1, 10), default=2, show_default=True, help="Compiler runs.")
@click.option(
    "--latexmk/--no-latexmk",
    "use_latexmk",
    default=True,
    show_default=True,
    help="Use latexmk when available.",
)
@click.option(
    "--shell-escape/--no-shell-escape",
    default=False,
    show_default=True,
    help="Allow TeX shell escape (disabled by default).",
)
@click.option("--timeout", "timeout_s", type=float, default=180.0, show_default=True, help="Per-command timeout (seconds).")
@click.option("--clean-aux", is_flag=True, default=False, help="Remove auxiliary files after a successful build.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def latex_build(
    tex: str,
    engine: str,
    out_dir: str | None,
    bibliography: str,
    runs: int,
    use_latexmk: bool,
    shell_escape: bool,
    timeout_s: float,
    clean_aux: bool,
    as_json: bool,
) -> None:
    """Compile a .tex source with TeX Live and inspect the resulting PDF."""
    source = _require_file(tex, "TeX source")
    _require_suffix(source, [".tex"], "TeX source")
    if timeout_s <= 0:
        raise click.BadParameter("--timeout must be > 0", param_hint="'--timeout'")

    from .latex_engine import compile_latex

    try:
        report = compile_latex(
            source,
            engine=engine.lower(),
            out_dir=out_dir,
            bibliography=bibliography.lower(),
            runs=runs,
            use_latexmk=use_latexmk,
            shell_escape=shell_escape,
            timeout_s=timeout_s,
            clean_aux=clean_aux,
        )
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"latex build failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        pdf_info = report.get("pdf") if isinstance(report.get("pdf"), Mapping) else {}
        click.echo(
            "passed: {passed} | engine: {engine} | latexmk: {mk} | "
            "bibliography: {bib} ({backend}) | {elapsed}s".format(
                passed=report.get("passed"),
                engine=report.get("engine"),
                mk=report.get("used_latexmk"),
                bib=report.get("bibliography"),
                backend=report.get("bibliography_backend"),
                elapsed=report.get("compile_time_s"),
            )
        )
        click.echo(
            f"PDF: {report.get('pdf_path')} | pages: {pdf_info.get('pages')} | "
            f"font check: {pdf_info.get('font_check_passed')}"
        )
        click.echo(
            "errors: {errors} | undefined refs: {refs} | missing font warnings: {fonts} | "
            "overfull hbox: {overfull}".format(
                errors=len(report.get("errors") or []),
                refs=report.get("undefined_reference_count"),
                fonts=len(report.get("missing_font_warnings") or []),
                overfull=report.get("overfull_hbox_count"),
            )
        )
        for error in (report.get("errors") or [])[:10]:
            click.echo(f"  error: {_short(error)}")
        for warning in (report.get("missing_font_warnings") or [])[:10]:
            click.echo(f"  font warning: {_short(warning)}")
    if not report.get("passed"):
        raise click.exceptions.Exit(1)


@latex.command("test")
@click.option("--timeout", "timeout_s", type=float, default=1800.0, show_default=True, help="Overall smoke-suite timeout (seconds).")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def latex_test(timeout_s: float, as_json: bool) -> None:
    """Run the 11 real TeX Live smoke builds and report pass/fail evidence."""
    from ..paths import PROJECT_ROOT

    script = (
        Path(PROJECT_ROOT)
        / "documents"
        / "templates"
        / "latex"
        / "smoke_tests"
        / "run_smoke_tests.py"
    )
    if not script.is_file():
        raise click.ClickException(f"LaTeX smoke-test runner not found: {script}")
    if timeout_s <= 0:
        raise click.BadParameter("--timeout must be > 0", param_hint="'--timeout'")

    env = dict(os.environ)
    src_dir = str(Path(PROJECT_ROOT) / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = src_dir + (os.pathsep + existing if existing else "")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(script)],
            cwd=str(script.parent),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise click.ClickException(
            f"LaTeX smoke suite timed out after {timeout_s:g}s"
        ) from exc
    except OSError as exc:
        raise click.ClickException(
            f"failed to launch LaTeX smoke suite: {type(exc).__name__}: {exc}"
        ) from exc

    report_path = script.parent / "latex_smoke_report.json"
    report: Any = None
    if report_path.is_file():
        try:
            if report_path.stat().st_mtime >= started - 2.0:
                report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - stale/corrupt report is simply omitted
            report = None

    passed = proc.returncode == 0
    if as_json:
        out: dict[str, Any] = {
            "passed": passed,
            "returncode": proc.returncode,
            "report_path": str(report_path),
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
        if report is not None:
            out["report"] = report
        _json_dump(out)
    else:
        if proc.stdout:
            click.echo(proc.stdout.rstrip())
        if proc.stderr:
            click.echo(proc.stderr.rstrip(), err=True)
        click.echo(f"LaTeX smoke suite: {'PASS' if passed else 'FAIL'} (exit {proc.returncode})")
    if not passed:
        raise click.exceptions.Exit(1)


# --------------------------------------------------------------------------- #
# scifig-classic equation validate
# --------------------------------------------------------------------------- #
@click.group()
def equation() -> None:
    """Audit native OMML equations, numbering and cross-references."""


@equation.command("validate")
@click.argument("docx")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def equation_validate(docx: str, as_json: bool) -> None:
    """Validate every equation in a DOCX (native OMML, numbering, refs)."""
    doc = _require_file(docx, "document")
    _require_suffix(doc, [".docx"], "document")

    from .equations import validate_docx_equations

    try:
        report = validate_docx_equations(doc)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"equation validate failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(f"ok: {report.get('ok')} | {report.get('path', doc)}")
        counts = report.get("counts") or {}
        if isinstance(counts, Mapping) and counts:
            click.echo("Counts: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        for key in (
            "errors",
            "warnings",
            "omml_issues",
            "raw_latex_formulas",
            "broken_refs",
            "alignment_issues",
            "numbering_issues",
        ):
            items = report.get(key) or []
            if not items:
                continue
            click.echo(f"{key}: {len(items)}")
            for item in items[:10]:
                click.echo(f"  - {_short(item)}")
            if len(items) > 10:
                click.echo(f"  ... {len(items) - 10} more (use --json for details)")
    if not report.get("ok"):
        raise click.exceptions.Exit(1)


# --------------------------------------------------------------------------- #
# scifig-classic table format
# --------------------------------------------------------------------------- #
@click.group()
def table() -> None:
    """Upgrade existing Word tables to strict three-line tables."""


@table.command("format")
@click.argument("input_docx")
@click.argument("output_docx")
@click.option("--page-width-mm", type=float, default=146.6, show_default=True, help="Usable text width in mm.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def table_format(
    input_docx: str, output_docx: str, page_width_mm: float, as_json: bool
) -> None:
    """Save a copy of INPUT_DOCX with all tables converted to three-line style."""
    src = _require_file(input_docx, "input document")
    _require_suffix(src, [".docx"], "input document")
    out = Path(output_docx)
    _require_suffix(out, [".docx"], "output document")
    if page_width_mm <= 0:
        raise click.BadParameter("--page-width-mm must be > 0", param_hint="'--page-width-mm'")
    _guard_new_output(out, source=src, label="output document")

    from .tables import format_existing_tables_three_line

    try:
        report = format_existing_tables_three_line(src, out, page_width_mm=page_width_mm)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"table format failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(
            "tables: {formatted}/{found} formatted | rows: {rows} | cells: {cells} | "
            "text_preserved: {preserved}".format(
                formatted=report.get("tables_formatted"),
                found=report.get("tables_found"),
                rows=report.get("total_rows"),
                cells=report.get("total_cells"),
                preserved=report.get("text_preserved"),
            )
        )
        click.echo(f"output: {report.get('output', out)}")
    if not report.get("text_preserved"):
        raise click.exceptions.Exit(1)


# --------------------------------------------------------------------------- #
# scifig-classic citation check
# --------------------------------------------------------------------------- #
@click.group()
def citation() -> None:
    """Audit in-text citations, reference lists and citation-manager fields."""


@citation.command("check")
@click.argument("docx")
@click.option("--bib", "bib_path", default=None, help="Optional .bib file for cross-checking cited keys.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def citation_check(docx: str, bib_path: str | None, as_json: bool) -> None:
    """Bidirectional citation audit for a DOCX (optionally against a .bib)."""
    doc = _require_file(docx, "document")
    _require_suffix(doc, [".docx"], "document")
    bib: Path | None = None
    if bib_path:
        bib = _require_file(bib_path, "BibTeX file")

    from .citations import audit_docx_citations

    try:
        report = audit_docx_citations(doc, bib_path=bib)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"citation check failed: {type(exc).__name__}: {exc}"
        ) from exc

    if as_json:
        _json_dump(report)
    else:
        click.echo(f"ok: {report.get('ok')} | {report.get('docx', doc)}")
        summary = report.get("summary") or {}
        if isinstance(summary, Mapping):
            click.echo(
                "Citations: numeric={numeric} | author-year={author_year} | "
                "references={refs} | fields={fields} | issues={issues}".format(
                    numeric=summary.get("numeric_citation_occurrences"),
                    author_year=summary.get("author_year_citation_occurrences"),
                    refs=summary.get("reference_entries"),
                    fields=summary.get("field_count"),
                    issues=summary.get("total_issues"),
                )
            )
        for key in (
            "missing_references",
            "uncited_references",
            "order_warnings",
            "reference_numbering_warnings",
            "malformed_dois",
            "missing_mandatory_fields",
        ):
            items = report.get(key) or []
            if not items:
                continue
            click.echo(f"{key}: {len(items)}")
            for item in items[:10]:
                click.echo(f"  - {_short(item)}")
            if len(items) > 10:
                click.echo(f"  ... {len(items) - 10} more (use --json for details)")
    if not report.get("ok"):
        raise click.exceptions.Exit(1)


# --------------------------------------------------------------------------- #
# scifig-classic pdf review
# --------------------------------------------------------------------------- #
@click.group()
def pdf() -> None:
    """Programmatic page-by-page PDF layout and print-quality review."""


def _parse_pages(raw: str) -> list[int]:
    pages: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            start_s, end_s = token.split("-", 1)
            start, end = int(start_s.strip()), int(end_s.strip())
            if start < 1 or end < start:
                raise ValueError(f"invalid page range {token!r}")
            pages.update(range(start, end + 1))
        else:
            number = int(token)
            if number < 1:
                raise ValueError(f"page numbers are 1-indexed, got {token!r}")
            pages.add(number)
    if not pages:
        raise ValueError("no pages specified")
    return sorted(pages)


def _parse_expected_margins(raw: str) -> list[float] | dict[str, float]:
    text = raw.strip()
    if "=" in text:
        parsed: dict[str, float] = {}
        allowed = {"top", "bottom", "left", "right", "tolerance_mm"}
        for part in text.split(","):
            token = part.strip()
            if not token:
                continue
            if "=" not in token:
                raise ValueError(f"expected key=value pair, got {token!r}")
            key, value = token.split("=", 1)
            key = key.strip().lower()
            if key not in allowed:
                raise ValueError(f"unknown margin key {key!r}; allowed: {sorted(allowed)}")
            parsed[key] = float(value.strip())
        if not parsed:
            raise ValueError("no margins specified")
        return parsed
    values = [part.strip() for part in text.split(",") if part.strip()]
    if len(values) != 4:
        raise ValueError(
            "expected either 4 comma-separated mm values (top,bottom,left,right) "
            "or key=value pairs"
        )
    return [float(value) for value in values]


@pdf.command("review")
@click.argument("pdf_path")
@click.option("--render-dir", default=None, help="Directory for per-page PNG renders (for visual inspection).")
@click.option("--dpi", type=click.IntRange(72, 600), default=150, show_default=True, help="Render DPI.")
@click.option("--pages", "pages_spec", default=None, help="1-indexed pages to render, e.g. 1,3-5 (requires --render-dir).")
@click.option("--min-ppi-photo", type=float, default=300.0, show_default=True, help="Minimum effective PPI for photos.")
@click.option("--min-ppi-lineart", type=float, default=600.0, show_default=True, help="Minimum effective PPI for line art.")
@click.option(
    "--expected-margins",
    default=None,
    help="Expected content margins in mm: top,bottom,left,right or top=..,bottom=..,left=..,right=..",
)
@click.option("--edge-safety-mm", type=float, default=5.0, show_default=True, help="Edge safety zone in mm.")
@click.option("--margin-tolerance-mm", type=float, default=2.0, show_default=True, help="Margin tolerance in mm.")
@click.option("--out-json", default=None, help="Write the full audit report JSON to a new path.")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def pdf_review_cmd(
    pdf_path: str,
    render_dir: str | None,
    dpi: int,
    pages_spec: str | None,
    min_ppi_photo: float,
    min_ppi_lineart: float,
    expected_margins: str | None,
    edge_safety_mm: float,
    margin_tolerance_mm: float,
    out_json: str | None,
    as_json: bool,
) -> None:
    """Audit a PDF page-by-page and optionally render pages to PNG."""
    path = _require_file(pdf_path, "PDF")
    _require_suffix(path, [".pdf"], "PDF")

    pages: list[int] | None = None
    if pages_spec:
        try:
            pages = _parse_pages(pages_spec)
        except ValueError as exc:
            raise click.BadParameter(str(exc), param_hint="'--pages'") from exc

    expected: list[float] | dict[str, float] | None = None
    if expected_margins:
        try:
            expected = _parse_expected_margins(expected_margins)
        except ValueError as exc:
            raise click.BadParameter(str(exc), param_hint="'--expected-margins'") from exc

    if min_ppi_photo <= 0 or min_ppi_lineart <= 0:
        raise click.BadParameter("PPI thresholds must be > 0")
    if edge_safety_mm < 0 or margin_tolerance_mm < 0:
        raise click.BadParameter("--edge-safety-mm and --margin-tolerance-mm must be >= 0")

    out_json_path: Path | None = None
    if out_json:
        out_json_path = Path(out_json)
        _guard_new_output(out_json_path, source=path, label="JSON report file")

    from .pdf_review import audit_pdf_layout

    try:
        report = audit_pdf_layout(
            path,
            render_dir=render_dir,
            dpi=dpi,
            min_ppi_photo=min_ppi_photo,
            min_ppi_lineart=min_ppi_lineart,
            expected_margins_mm=expected,
            edge_safety_mm=edge_safety_mm,
            margin_tolerance_mm=margin_tolerance_mm,
            render_pages=pages,
        )
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(
            f"pdf review failed: {type(exc).__name__}: {exc}"
        ) from exc

    if out_json_path is not None:
        try:
            out_json_path.parent.mkdir(parents=True, exist_ok=True)
            out_json_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
        except OSError as exc:
            raise click.ClickException(
                f"failed to write JSON report {out_json_path}: {exc}"
            ) from exc
        report["report_path"] = str(out_json_path)

    if as_json:
        _json_dump(report)
    else:
        click.echo(f"passed: {report.get('passed')} | {report.get('path', path)}")
        counts = report.get("counts") or {}
        if isinstance(counts, Mapping) and counts:
            click.echo("Findings: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        findings = report.get("findings") or []
        for finding in findings[:20]:
            click.echo(
                "  [{severity}] page {page} {rule}: {message}".format(
                    severity=finding.get("severity"),
                    page=finding.get("page"),
                    rule=finding.get("rule_id"),
                    message=_short(finding.get("message"), 140),
                )
            )
        if len(findings) > 20:
            click.echo(f"  ... {len(findings) - 20} more (use --json for details)")
        rendered = report.get("rendered_pages") or []
        if rendered:
            click.echo(f"Rendered pages: {len(rendered)}")
            for entry in rendered[:10]:
                if isinstance(entry, Mapping):
                    click.echo(f"  page {entry.get('page')}: {entry.get('png_path')}")
        if out_json_path is not None:
            click.echo(f"report: {out_json_path}")
    if not report.get("passed"):
        raise click.exceptions.Exit(1)


# --------------------------------------------------------------------------- #
# Registration on the legacy v3.0 root group
# --------------------------------------------------------------------------- #
def register_document_commands(root: click.Group) -> None:
    """Attach every v3.1 document command group to ``root`` (idempotent)."""
    for command in (document, template, latex, equation, table, citation, pdf):
        existing = root.commands.get(command.name)
        if existing is command:
            continue
        root.add_command(command)
