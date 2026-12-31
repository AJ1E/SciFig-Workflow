"""SciFig v3.1 — Safe-copy document formatting pipeline (closed loop).

:func:`format_document` implements the *copy → check → autofix → fidelity-gate →
export → page-review → feedback* loop on top of the existing v3.1 document
modules:

* :mod:`scifig.documents.compliance` — five-state compliance ledger and the
  formatting-only auto-fixer (always on a **copy**).
* :mod:`scifig.documents.doc_diff` — full-dimension content-integrity diff used
  as a **hard gate**: a round whose result is not ``content_preserved`` is
  rolled back and never delivered.
* :mod:`scifig.documents.word_com` — serialized (``WordCOMLock`` queue),
  isolated Word 2024 COM session used for the native PDF export.
* :mod:`scifig.documents.pdf_review` — programmatic page-by-page layout audit
  plus per-page PNG rendering for the mandatory multimodal visual review.

Safety contract
---------------
1. The **source document is never opened for writing**; its SHA-256 is recorded
   before and after the run and reported as ``source_untouched``.
2. The **output must be a brand-new ``.docx`` path**.  An existing output, an
   output equal to the source, or an existing PDF/work directory aborts the run
   with :class:`FileExistsError` / :class:`ValueError` — nothing is overwritten.
3. Auto-fix rounds are **bounded** (``max_rounds``, hard cap
   :data:`MAX_ROUNDS_HARD_CAP`) and a round is accepted only when it (a) keeps
   content intact and (b) strictly reduces the number of ``fail`` records.
   Non-improving rounds are discarded (no negative optimisation).
4. If the final candidate fails the fidelity gate, **nothing is delivered**:
   the output file is not created (or is removed again) and the report says so.

The returned value is a plain JSON-serialisable ``dict`` (paths are ``str``,
tuples/sets are lists, unknown objects are stringified).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import compliance as _compliance
from . import doc_diff as _doc_diff
from . import pdf_review as _pdf_review
from . import profile_schema as _ps
from . import word_com as _word_com
from .ooxml_utils import copy_docx_safely

LOGGER = logging.getLogger("scifig.documents.pipeline")

__all__ = [
    "format_document",
    "MAX_ROUNDS_HARD_CAP",
    "PIPELINE_SCHEMA_VERSION",
    "DEFAULT_RENDER_DPI",
]

PIPELINE_SCHEMA_VERSION = "1.0"

#: Hard upper bound for auto-fix rounds (matches the v3.1 skill policy).
MAX_ROUNDS_HARD_CAP = 3

#: Default rasterisation DPI for the per-page PNG review artefacts.
DEFAULT_RENDER_DPI = 150

#: Maximum number of feedback items embedded in the report.
MAX_FEEDBACK_ITEMS = 80

#: Maximum number of applied-change records kept per round (full count kept).
MAX_APPLIED_SAMPLE = 25

_SEVERITY_RANK = {"ERROR": 0, "WARNING": 1, "REVIEW": 2}
_STATUS_SEVERITY = {
    "fail": "ERROR",
    "needs_user_confirm": "REVIEW",
    "cannot_auto_verify": "REVIEW",
}


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_safe(obj: Any) -> Any:
    """Return a structure that :func:`json.dumps` accepts without a custom encoder."""
    if obj is None or isinstance(obj, (str, bool, int, float)):
        return obj
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, Mapping):
        return {str(key): _json_safe(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [_json_safe(value) for value in obj]
    if isinstance(obj, bytes):
        return obj.decode("utf-8", "replace")
    return str(obj)


def _resolve_profile(profile: Mapping[str, Any] | str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(normalised_profile, provenance)`` for a mapping / YAML path / id."""
    if isinstance(profile, (str, Path)):
        resolved = _ps.load_profile(profile)
        source: dict[str, Any] = {"kind": "file_or_id", "requested": str(profile)}
        files = (resolved.get("extraction_metadata") or {}).get("source_files") or []
        if files:
            source["resolved_files"] = [str(item) for item in files]
    elif isinstance(profile, Mapping):
        resolved = _ps.normalize_profile(profile)
        source = {"kind": "mapping", "requested": None}
    else:
        raise TypeError(f"profile must be a mapping, YAML path or profile id, got {type(profile)!r}")
    provenance = {
        **source,
        "profile_id": resolved.get("profile_id"),
        "name": resolved.get("name"),
        "category": resolved.get("category"),
        "official_status": resolved.get("official_status"),
        "institution": resolved.get("institution"),
        "source_year": resolved.get("source_year"),
    }
    return resolved, provenance


def _compliance_summary(result: Mapping[str, Any]) -> dict[str, Any]:
    summary = dict(result.get("summary") or {})
    return {
        "total": int(summary.get("total", 0)),
        "auto_pass": int(summary.get("auto_pass", 0)),
        "visual_pass": int(summary.get("visual_pass", 0)),
        "fail": int(summary.get("fail", 0)),
        "cannot_auto_verify": int(summary.get("cannot_auto_verify", 0)),
        "needs_user_confirm": int(summary.get("needs_user_confirm", 0)),
        "passed": bool(result.get("passed")),
    }


def _failure_rule_ids(result: Mapping[str, Any]) -> list[str]:
    return [str(rec.get("rule_id")) for rec in (result.get("failures") or [])]


def _integrity_summary(diff: Mapping[str, Any]) -> dict[str, Any]:
    unexpected = list(diff.get("unexpected_changes") or [])
    return {
        "content_preserved": bool(diff.get("content_preserved")),
        "unexpected_count": len(unexpected),
        "unexpected_categories": sorted({str(item.get("category")) for item in unexpected}),
        "unexpected_severities": sorted({str(item.get("severity")) for item in unexpected}),
        "expected_categories": sorted({str(item.get("category")) for item in (diff.get("expected_changes") or [])}),
        "blocking_details": [
            {
                "category": str(item.get("category")),
                "severity": str(item.get("severity")),
                "detail": _json_safe(item.get("detail")),
            }
            for item in unexpected[:10]
        ],
    }


def _compact_audit(audit: Mapping[str, Any], *, max_findings: int = 15) -> dict[str, Any]:
    findings = list(audit.get("findings") or [])
    ranked = sorted(
        findings,
        key=lambda item: (
            _SEVERITY_RANK.get(str(item.get("severity")).upper(), 9),
            int(item["page"]) if isinstance(item.get("page"), int) else 0,
            str(item.get("rule_id")),
        ),
    )
    return {
        "path": audit.get("path"),
        "passed": bool(audit.get("passed")),
        "counts": dict(audit.get("counts") or {}),
        "rule_counts": dict(audit.get("rule_counts") or {}),
        "page_count": audit.get("page_count"),
        "page_size_mm": audit.get("page_size_mm"),
        "searchable": audit.get("searchable"),
        "text_layer_coverage": audit.get("text_layer_coverage"),
        "total_text_chars": audit.get("total_text_chars"),
        "total_images": audit.get("total_images"),
        "total_drawings": audit.get("total_drawings"),
        "low_ppi_image_count": audit.get("low_ppi_image_count"),
        "stretched_image_count": audit.get("stretched_image_count"),
        "rendered_page_count": len(audit.get("rendered_pages") or []),
        "summary": audit.get("summary"),
        "top_findings": [
            {
                "rule_id": item.get("rule_id"),
                "severity": item.get("severity"),
                "page": item.get("page"),
                "message": item.get("message"),
                "suggested_fix": item.get("suggested_fix"),
            }
            for item in ranked[:max_findings]
        ],
        "finding_count": len(findings),
    }


def _rendered_pages(audit: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for record in audit.get("rendered_pages") or []:
        out.append(
            {
                "page": record.get("page"),
                "png_path": record.get("png_path"),
                "width_mm": record.get("width_mm"),
                "height_mm": record.get("height_mm"),
                "pixel_width": record.get("pixel_width"),
                "pixel_height": record.get("pixel_height"),
                "dpi": record.get("dpi"),
                "method": record.get("method"),
            }
        )
    return out


def _build_feedback(
    compliance_result: Mapping[str, Any] | None,
    audit: Mapping[str, Any] | None,
    *,
    interceptions: Sequence[Mapping[str, Any]],
    export_error: str | None,
) -> tuple[list[dict[str, Any]], int]:
    """Merge compliance + PDF-audit issues into one actionable feedback list.

    Returns ``(items, total_before_truncation)``.
    """
    items: list[dict[str, Any]] = []

    for record in interceptions:
        items.append(
            {
                "source": "fidelity_gate",
                "rule_id": "PIPELINE-FIDELITY",
                "severity": "ERROR",
                "page": None,
                "location": record.get("stage"),
                "message": record.get("reason"),
                "suggested_fix": "Do not deliver this round; inspect the listed unexpected diff categories.",
                "detail": _json_safe(record.get("integrity")),
            }
        )

    if export_error:
        items.append(
            {
                "source": "word_export",
                "rule_id": "PIPELINE-EXPORT",
                "severity": "ERROR",
                "page": None,
                "location": "pdf export",
                "message": f"Native Word PDF export failed: {export_error}",
                "suggested_fix": "Verify Word 2024 COM availability and the COM lock queue, then re-run with export_pdf=True.",
                "detail": None,
            }
        )

    if compliance_result is not None:
        for record in compliance_result.get("checks") or []:
            status = str(record.get("status"))
            if status not in ("fail", "needs_user_confirm"):
                continue
            items.append(
                {
                    "source": "compliance",
                    "rule_id": record.get("rule_id"),
                    "severity": _STATUS_SEVERITY.get(status, "REVIEW"),
                    "status": status,
                    "page": None,
                    "location": record.get("page_or_location"),
                    "message": record.get("requirement"),
                    "suggested_fix": record.get("suggested_fix"),
                    "detail": {
                        "actual": _json_safe(record.get("actual")),
                        "evidence": record.get("evidence"),
                    },
                }
            )

    if audit is not None:
        for finding in audit.get("findings") or []:
            items.append(
                {
                    "source": "pdf_audit",
                    "rule_id": finding.get("rule_id"),
                    "severity": str(finding.get("severity")).upper(),
                    "page": finding.get("page"),
                    "location": f"page {finding.get('page')}" if finding.get("page") else "document",
                    "message": finding.get("message"),
                    "suggested_fix": finding.get("suggested_fix"),
                    "detail": _json_safe(finding.get("evidence")),
                }
            )

    items.sort(
        key=lambda item: (
            _SEVERITY_RANK.get(str(item.get("severity")).upper(), 9),
            int(item["page"]) if isinstance(item.get("page"), int) else 0,
            str(item.get("source")),
            str(item.get("rule_id")),
        )
    )
    return items[:MAX_FEEDBACK_ITEMS], len(items)


def _unverified_checks(compliance_result: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    if compliance_result is None:
        return []
    return [
        {
            "rule_id": rec.get("rule_id"),
            "requirement": rec.get("requirement"),
            "evidence": rec.get("evidence"),
            "suggested_fix": rec.get("suggested_fix"),
        }
        for rec in (compliance_result.get("checks") or [])
        if rec.get("status") == "cannot_auto_verify"
    ]


def _export_pdf(docx_path: Path, pdf_path: Path, *, update_fields: bool) -> dict[str, Any]:
    """Native Word export through the serialized COM queue (never overwrites)."""
    return _word_com.export_pdf_native(str(docx_path), str(pdf_path), update_fields=update_fields)


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def format_document(
    source: str | Path,
    profile: Mapping[str, Any] | str | Path,
    output: str | Path,
    *,
    export_pdf: bool = False,
    max_rounds: int = 2,
    work_dir: str | Path | None = None,
    keep_work_dir: bool = False,
    render_dpi: int = DEFAULT_RENDER_DPI,
    reexport_each_round: bool = True,
    update_fields: bool = True,
    report_path: str | Path | None = None,
) -> dict[str, Any]:
    """Format ``source`` into a **new** ``output`` document on a safe copy.

    Parameters
    ----------
    source:
        Read-only source ``.docx``.  Never opened for writing.
    profile:
        A profile mapping, a YAML profile path, or a profile id.
    output:
        Destination ``.docx``.  Must not exist and must differ from ``source``.
    export_pdf:
        When true, export a native Word PDF next to ``output``, audit it
        page-by-page and render every page to PNG for visual review.
    max_rounds:
        Auto-fix round budget (>= 1, clamped to :data:`MAX_ROUNDS_HARD_CAP`).
    work_dir:
        Optional staging directory for round candidates / round PDFs.  Must not
        exist; defaults to ``<output stem>.pipeline_work`` beside the output.
    keep_work_dir:
        Keep the staging directory (round candidates, round PDFs, rendered PNGs)
        instead of removing it on success.
    render_dpi:
        DPI used for the final per-page PNG rendering.
    reexport_each_round:
        When ``export_pdf`` is true, re-export and re-audit after every accepted
        round (closed loop) instead of only once at the end.
    update_fields:
        Let Word refresh fields/TOC inside its private scratch copy at export.
    report_path:
        Optional path for a JSON copy of the returned report.

    Returns
    -------
    dict
        JSON-serialisable report (see module docstring for the safety contract).
    """
    started = time.perf_counter()
    warnings: list[str] = []
    interceptions: list[dict[str, Any]] = []

    src = Path(source)
    out = Path(output)

    # ---- 0. argument & overwrite guards ---------------------------------- #
    if not src.is_file():
        raise FileNotFoundError(src)
    if src.suffix.lower() != ".docx":
        raise ValueError(f"source must be a .docx file, got {src.name!r}")
    if out.suffix.lower() != ".docx":
        raise ValueError(f"output must be a .docx file, got {out.name!r}")
    if src.resolve() == out.resolve():
        raise ValueError("output must be a new .docx path, different from the source document")
    if out.exists():
        raise FileExistsError(f"refusing to overwrite an existing output document: {out}")
    try:
        rounds_requested = int(max_rounds)
    except (TypeError, ValueError) as exc:  # pragma: no cover - defensive
        raise ValueError(f"max_rounds must be an integer, got {max_rounds!r}") from exc
    if rounds_requested < 1:
        raise ValueError("max_rounds must be >= 1")
    rounds_budget = min(rounds_requested, MAX_ROUNDS_HARD_CAP)
    if rounds_requested > MAX_ROUNDS_HARD_CAP:
        warnings.append(
            f"max_rounds={rounds_requested} clamped to the hard cap of {MAX_ROUNDS_HARD_CAP} rounds"
        )

    resolved_profile, profile_provenance = _resolve_profile(profile)

    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_path = out.with_suffix(".pdf")
    if export_pdf and pdf_path.exists():
        raise FileExistsError(f"refusing to overwrite an existing PDF: {pdf_path}")

    stage = Path(work_dir) if work_dir is not None else out.parent / f"{out.stem}.pipeline_work"
    if stage.exists():
        raise FileExistsError(f"refusing to reuse an existing work directory: {stage}")
    stage.mkdir(parents=True, exist_ok=False)

    source_sha_before = _sha256(src)

    report: dict[str, Any] = {
        "schema_version": PIPELINE_SCHEMA_VERSION,
        "check": "document_format_pipeline",
        "generated_at": _now(),
        "source_docx": str(src),
        "output_docx": str(out),
        "profile": profile_provenance,
        "export_pdf_requested": bool(export_pdf),
        "max_rounds_requested": rounds_requested,
        "max_rounds_effective": rounds_budget,
        "work_dir": str(stage),
        "work_dir_retained": bool(keep_work_dir),
        "word_queue": {
            "lock_path": str(_word_com.DEFAULT_LOCK_PATH),
            "sessions": 0,
            "note": "every Word call runs inside WordCOMSession (DispatchEx + cross-process lock)",
        },
        "warnings": warnings,
        "rounds": [],
        "fidelity_interceptions": interceptions,
    }

    try:
        # ---- 1. working copy ------------------------------------------------ #
        baseline = stage / "round_00_baseline.docx"
        copy_docx_safely(src, baseline)

        baseline_integrity = _doc_diff.diff_documents(src, baseline)
        report["baseline_integrity"] = _integrity_summary(baseline_integrity)
        if not baseline_integrity.get("content_preserved"):
            interceptions.append(
                {
                    "stage": "baseline_copy",
                    "round": 0,
                    "reason": "the working copy already differs from the source; aborting before any fix",
                    "integrity": _integrity_summary(baseline_integrity),
                }
            )
            report["status"] = "fidelity_violation"
            report["delivered"] = False
            return _finalize(report, src, source_sha_before, started, report_path)

        baseline_check = _compliance.check_document_compliance(baseline, resolved_profile)
        report["compliance"] = {
            "before": baseline_check,
            "before_summary": _compliance_summary(baseline_check),
            "before_failure_rule_ids": _failure_rule_ids(baseline_check),
        }

        current = baseline
        current_check = baseline_check
        current_integrity = baseline_integrity
        current_pdf: Path | None = None
        current_pdf_record: dict[str, Any] | None = None

        # ---- 2. bounded auto-fix rounds ------------------------------------ #
        for round_index in range(1, rounds_budget + 1):
            candidate = stage / f"round_{round_index:02d}_candidate.docx"
            round_record: dict[str, Any] = {
                "round": round_index,
                "base_docx": str(current),
                "candidate_docx": str(candidate),
                "accepted": False,
                "decision": "pending",
                "reason": None,
            }
            try:
                fix = _compliance.autofix_docx_compliance(
                    current, resolved_profile, candidate, max_rounds=1
                )
            except Exception as exc:  # noqa: BLE001 - reported, never fatal
                round_record.update(
                    {
                        "decision": "error",
                        "reason": f"auto-fix raised {type(exc).__name__}: {exc}",
                        "accepted": False,
                    }
                )
                report["rounds"].append(round_record)
                warnings.append(f"round {round_index} aborted: {type(exc).__name__}: {exc}")
                break

            applied = (fix.get("rounds") or [{}])[0].get("applied_changes") or []
            after_check = fix.get("after") or {}
            failures_before = int((fix.get("before") or {}).get("summary", {}).get("fail", 0))
            failures_after = int(after_check.get("summary", {}).get("fail", 0))

            integrity = _doc_diff.diff_documents(src, candidate)
            integrity_summary = _integrity_summary(integrity)

            round_record.update(
                {
                    "applied_change_count": len(applied),
                    "applied_changes_sample": _json_safe(applied[:MAX_APPLIED_SAMPLE]),
                    "failures_before": failures_before,
                    "failures_after": failures_after,
                    "improved": failures_after < failures_before,
                    "integrity": integrity_summary,
                    "compliance_after_summary": _compliance_summary(after_check),
                    "compliance_after_failure_rule_ids": _failure_rule_ids(after_check),
                }
            )

            # -- fidelity gate: content must be preserved -------------------- #
            if not integrity.get("content_preserved"):
                round_record.update(
                    {
                        "decision": "rejected_fidelity_violation",
                        "reason": (
                            "content-integrity diff reported unexpected mutations "
                            f"({', '.join(integrity_summary['unexpected_categories']) or 'unknown'}); "
                            "round rolled back"
                        ),
                    }
                )
                interceptions.append(
                    {
                        "stage": f"round {round_index}",
                        "round": round_index,
                        "reason": round_record["reason"],
                        "integrity": integrity_summary,
                    }
                )
                report["rounds"].append(round_record)
                if candidate.exists():
                    candidate.unlink()
                break

            # -- improvement gate: never accept a non-improving round -------- #
            if failures_after >= failures_before:
                round_record.update(
                    {
                        "decision": "rejected_no_improvement",
                        "reason": (
                            f"fail count did not decrease ({failures_before} -> {failures_after}); "
                            "previous version retained"
                        ),
                    }
                )
                report["rounds"].append(round_record)
                if candidate.exists():
                    candidate.unlink()
                break

            round_record.update({"decision": "accepted", "reason": "content preserved and fail count reduced"})
            round_record["accepted"] = True
            current = candidate
            current_check = after_check
            current_integrity = integrity

            # -- closed loop: re-export and re-audit after an accepted round -- #
            if export_pdf and reexport_each_round:
                round_pdf = stage / f"round_{round_index:02d}.pdf"
                round_record["pdf"] = _export_and_audit(
                    current,
                    round_pdf,
                    resolved_profile,
                    render_dir=None,
                    render_dpi=render_dpi,
                    update_fields=update_fields,
                    report=report,
                    warnings=warnings,
                )
                # Keep the per-round record compact; the full audit lives on the
                # final export only.
                round_record["pdf"].pop("audit_full", None)
                if round_record["pdf"].get("pdf_path"):
                    current_pdf = round_pdf
                    current_pdf_record = round_record["pdf"]

            report["rounds"].append(round_record)

            if failures_after == 0:
                break

        # ---- 3. fidelity gate before delivery ------------------------------ #
        final_integrity = _doc_diff.diff_documents(src, current)
        final_integrity_summary = _integrity_summary(final_integrity)
        report["content_integrity"] = final_integrity
        report["content_integrity_summary"] = final_integrity_summary
        report["content_preserved"] = bool(final_integrity.get("content_preserved"))

        if not final_integrity.get("content_preserved"):
            interceptions.append(
                {
                    "stage": "final_candidate",
                    "round": None,
                    "reason": "final candidate failed the content-integrity gate; nothing delivered",
                    "integrity": final_integrity_summary,
                }
            )
            report["status"] = "fidelity_violation"
            report["delivered"] = False
            return _finalize(report, src, source_sha_before, started, report_path)

        # ---- 4. deliver the accepted candidate ----------------------------- #
        copy_docx_safely(current, out)
        delivered_integrity = _doc_diff.diff_documents(src, out)
        if not delivered_integrity.get("content_preserved"):
            # The copy itself broke fidelity: never leave a tampered deliverable.
            interceptions.append(
                {
                    "stage": "delivery_copy",
                    "round": None,
                    "reason": "delivered copy failed the content-integrity gate; output removed",
                    "integrity": _integrity_summary(delivered_integrity),
                }
            )
            out.unlink(missing_ok=True)
            report["content_integrity"] = delivered_integrity
            report["content_integrity_summary"] = _integrity_summary(delivered_integrity)
            report["content_preserved"] = False
            report["status"] = "fidelity_violation"
            report["delivered"] = False
            return _finalize(report, src, source_sha_before, started, report_path)

        report["content_integrity"] = delivered_integrity
        report["content_integrity_summary"] = _integrity_summary(delivered_integrity)
        report["content_preserved"] = True
        report["delivered"] = True
        report["delivered_from"] = str(current)

        # ---- 5. export + page-by-page review ------------------------------- #
        final_audit: dict[str, Any] | None = None
        export_error: str | None = None
        pdf_record: dict[str, Any] | None = None
        if export_pdf:
            render_dir = stage / "pages_final"
            pdf_record = _export_and_audit(
                out,
                pdf_path,
                resolved_profile,
                render_dir=render_dir,
                render_dpi=render_dpi,
                update_fields=update_fields,
                report=report,
                warnings=warnings,
            )
            export_error = pdf_record.get("export_error")
            final_audit = pdf_record.pop("audit_full", None)
            if export_error is None and final_audit is not None:
                final_check = _compliance.check_document_compliance(out, resolved_profile, pdf_path)
            else:
                final_check = _compliance.check_document_compliance(out, resolved_profile)
            report["pdf"] = pdf_record
            report["page_review"] = {
                "render_dpi": render_dpi,
                "render_dir": str(render_dir),
                "rendered_pages": _rendered_pages(final_audit or {}),
                "rendered_page_count": len(_rendered_pages(final_audit or {})),
                "visual_review_required": True,
                "note": (
                    "programmatic findings are not a substitute for looking at the rendered PNGs; "
                    "no page may be marked visual_pass before a human/multimodal inspection"
                ),
            }
        else:
            final_check = _compliance.check_document_compliance(out, resolved_profile)
            report["pdf"] = None
            report["page_review"] = {
                "render_dpi": None,
                "render_dir": None,
                "rendered_pages": [],
                "rendered_page_count": 0,
                "visual_review_required": bool(export_pdf),
                "note": "export_pdf=False: no PDF was produced, so layout-dependent checks stay unverified",
            }

        report["compliance"]["after"] = final_check
        report["compliance"]["after_summary"] = _compliance_summary(final_check)
        report["compliance"]["after_failure_rule_ids"] = _failure_rule_ids(final_check)
        before_summary = report["compliance"]["before_summary"]
        after_summary = report["compliance"]["after_summary"]
        report["compliance"]["delta"] = {
            key: after_summary[key] - before_summary[key]
            for key in ("total", "auto_pass", "visual_pass", "fail", "cannot_auto_verify", "needs_user_confirm")
        }
        report["compliance"]["unverified_checks"] = _unverified_checks(final_check)

        if final_audit is not None:
            report["pdf"]["audit"] = final_audit
            report["pdf"]["audit_summary"] = _compact_audit(final_audit)

        feedback_items, feedback_total = _build_feedback(
            final_check,
            final_audit,
            interceptions=interceptions,
            export_error=export_error,
        )
        report["feedback"] = feedback_items
        report["feedback_total"] = feedback_total
        report["feedback_truncated"] = feedback_total > len(feedback_items)

        report["rounds_accepted"] = sum(1 for r in report["rounds"] if r.get("accepted"))
        report["rounds_executed"] = len(report["rounds"])
        if not report["content_preserved"]:
            report["status"] = "fidelity_violation"
        elif interceptions:
            # A round was intercepted and rolled back; the delivered document is
            # the last version that passed the content-integrity gate.
            report["status"] = "rolled_back"
        elif after_summary["fail"] == 0:
            report["status"] = "ok"
        else:
            report["status"] = "ok_with_open_items"
        if current_pdf_record is not None and current_pdf is not None:
            report["last_round_pdf"] = current_pdf_record

        return _finalize(report, src, source_sha_before, started, report_path)
    finally:
        # ``_finalize`` already returned a sanitised snapshot, so the retention
        # flag is decided up-front; this block only performs the cleanup.
        if not keep_work_dir and stage.exists():
            shutil.rmtree(stage, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Internals used by :func:`format_document`
# --------------------------------------------------------------------------- #


def _export_and_audit(
    docx_path: Path,
    pdf_path: Path,
    profile: Mapping[str, Any],
    *,
    render_dir: Path | None,
    render_dpi: int,
    update_fields: bool,
    report: dict[str, Any],
    warnings: list[str],
) -> dict[str, Any]:
    """Export ``docx_path`` to ``pdf_path`` (never overwriting) and audit it."""
    record: dict[str, Any] = {
        "docx_path": str(docx_path),
        "pdf_path": None,
        "export_error": None,
        "export": None,
        "audit_summary": None,
        "render_dir": str(render_dir) if render_dir is not None else None,
    }
    try:
        export = _export_pdf(docx_path, pdf_path, update_fields=update_fields)
    except Exception as exc:  # noqa: BLE001 - degrade gracefully, report loudly
        record["export_error"] = f"{type(exc).__name__}: {exc}"
        warnings.append(f"PDF export failed for {docx_path.name}: {record['export_error']}")
        return record

    report["word_queue"]["sessions"] = int(report["word_queue"].get("sessions", 0)) + 1
    record["pdf_path"] = str(pdf_path)
    record["export"] = {
        "page_count": export.get("page_count"),
        "toc_count": export.get("toc_count"),
        "toc_entry_count": export.get("toc_entry_count"),
        "toc_updated": export.get("toc_updated"),
        "story_ranges_updated": export.get("story_ranges_updated"),
        "pdf_size_bytes": export.get("pdf_size_bytes"),
        "elapsed_seconds": export.get("elapsed_seconds"),
    }

    try:
        audit = _pdf_review.audit_pdf_layout(
            pdf_path,
            render_dir=render_dir,
            dpi=render_dpi,
        )
    except Exception as exc:  # noqa: BLE001
        record["audit_error"] = f"{type(exc).__name__}: {exc}"
        warnings.append(f"PDF layout audit failed for {pdf_path.name}: {record['audit_error']}")
        return record

    record["audit_summary"] = _compact_audit(audit)
    record["audit_full"] = audit
    record["rendered_page_count"] = len(audit.get("rendered_pages") or [])
    return record


def _finalize(
    report: dict[str, Any],
    src: Path,
    source_sha_before: str,
    started: float,
    report_path: str | Path | None,
) -> dict[str, Any]:
    """Attach provenance (source SHA-256, timing) and JSON-sanitise the report."""
    source_sha_after = _sha256(src)
    report["source_sha256"] = {
        "before": source_sha_before,
        "after": source_sha_after,
        "untouched": source_sha_before == source_sha_after,
    }
    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    report.setdefault("status", "unknown")
    report.setdefault("delivered", False)
    report.setdefault("rounds_accepted", sum(1 for r in report.get("rounds", []) if r.get("accepted")))
    report.setdefault("rounds_executed", len(report.get("rounds", [])))
    report.setdefault("feedback", [])
    report.setdefault("feedback_total", len(report.get("feedback", [])))
    report.setdefault("feedback_truncated", False)
    report.setdefault("pdf", None)
    report.setdefault("page_review", None)
    report.setdefault("content_preserved", None)
    report.setdefault("content_integrity", None)
    report.setdefault("content_integrity_summary", None)
    report.setdefault("compliance", None)
    report["generated_at"] = _now()

    safe = _json_safe(report)
    # Fail loudly rather than silently returning a non-serialisable report.
    json.dumps(safe, ensure_ascii=False)

    if report_path is not None:
        target = Path(report_path)
        if target.exists():
            raise FileExistsError(f"refusing to overwrite an existing report: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
        safe["report_path"] = str(target)
    return safe
