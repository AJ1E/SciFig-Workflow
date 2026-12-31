"""Unified SciFig Classic preflight runner & Markdown/JSON report formatter."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from ..colors import contrast_ratio, get_palette
from ..paths import CONFIG_DIR, load_yaml_file
from .data_hooks import capture_plotted_data, verify_plotted_against_csv
from .geometry_check import check_figure_geometry
from .pdf_preflight import preflight_pdf
from .svg_geometry import preflight_svg

__all__ = ["run_preflight", "format_preflight_report"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")


def _finding(
    fid: str,
    severity: str,
    source: str,
    message: str,
    *,
    location: Optional[dict[str, Any]] = None,
    metrics: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    sev = str(severity).upper()
    if sev not in SEVERITIES:
        raise ValueError(f"Invalid severity {severity!r}; must be one of {SEVERITIES}")
    return {
        "id": fid,
        "severity": sev,
        "source": source,
        "message": message,
        "location": location or {},
        "metrics": metrics or {},
    }


def _check_palette_contrast(palette_name: Optional[str] = None) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    name = palette_name or "scifig_v1"
    colors: list[str] = []
    try:
        pal = get_palette(name, kind="categorical")
        if isinstance(pal, list):
            colors = [str(c) for c in pal]
    except Exception:
        cfg = load_yaml_file(CONFIG_DIR / "colors.yaml", default={}) or {}
        cat = (cfg.get("palettes") or {}).get("categorical") or {}
        if cat:
            name = next(iter(cat))
            entry = cat[name]
            raw = entry.get("colors") if isinstance(entry, dict) else entry
            if isinstance(raw, list):
                colors = [str(c) for c in raw]

    ratios: list[dict[str, Any]] = []
    for c in colors:
        try:
            r = round(float(contrast_ratio(c, "#FFFFFF")), 2)
            ratios.append({"color": c, "ratio_on_white": r})
            if r < 2.0:
                findings.append(
                    _finding(
                        "contrast.low_on_white",
                        "WARNING",
                        "contrast_check",
                        f"Palette '{name}' color {c} has low contrast on white ({r:.2f} < 2.0)",
                        metrics={"palette": name, "color": c, "contrast_ratio": r},
                    )
                )
            elif r < 3.0:
                findings.append(
                    _finding(
                        "contrast.moderate_on_white",
                        "REVIEW",
                        "contrast_check",
                        f"Palette '{name}' color {c} has moderate contrast ({r:.2f} < 3.0); avoid for thin text/hairlines",
                        metrics={"palette": name, "color": c, "contrast_ratio": r},
                    )
                )
        except Exception:
            continue

    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    return {
        "check": "contrast_check",
        "palette": name,
        "colors": ratios,
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "findings": findings,
    }


def _resolve_targets(target_path: Optional[str | Path]) -> tuple[Optional[Path], Optional[Path]]:
    """Resolve optional SVG and PDF paths from a file path or figure stem."""
    if target_path is None:
        return None, None
    p = Path(target_path)
    suf = p.suffix.lower()
    if suf == ".svg":
        pdf_sib = p.with_suffix(".pdf")
        return p, (pdf_sib if pdf_sib.is_file() else None)
    if suf == ".pdf":
        svg_sib = p.with_suffix(".svg")
        return (svg_sib if svg_sib.is_file() else None), p
    if p.name.lower().endswith(".meta.json"):
        stem = p.with_name(p.name[: -len(".meta.json")])
    elif suf in (".png", ".tif", ".tiff", ".eps", ".jpg", ".jpeg"):
        stem = p.with_suffix("")
    else:
        stem = p
    svg_cand = stem.with_suffix(".svg")
    pdf_cand = stem.with_suffix(".pdf")
    return (svg_cand if svg_cand.is_file() else None), (pdf_cand if pdf_cand.is_file() else None)


def run_preflight(
    target_path: Optional[str | Path] = None,
    *,
    data_files: Optional[str | Path | Sequence[str | Path]] = None,
    venue: Optional[str] = None,
    check_svg: bool = True,
    check_pdf: bool = True,
    check_contrast: bool = True,
    fig: Any = None,
    captured_data: Optional[capture_plotted_data | Sequence[dict[str, Any]]] = None,
    data_mapping: Optional[Mapping[Any, Mapping[str, str]]] = None,
    y_cols: Optional[Sequence[str]] = None,
    x_col: Optional[str] = None,
    expected_width_mm: Optional[float] = None,
    min_ppi_photo: float = 300.0,
    min_ppi_lineart: float = 600.0,
    palette_name: Optional[str] = None,
    use_inkscape: bool = True,
) -> dict[str, Any]:
    """Run all applicable SciFig preflight checks and return JSON + Markdown report."""
    findings: list[dict[str, Any]] = []
    details: dict[str, Any] = {}

    if fig is not None:
        geo = check_figure_geometry(fig, venue=venue)
        details["geometry"] = geo
        findings.extend(geo["findings"])

    svg_path, pdf_path = _resolve_targets(target_path)

    if check_svg and svg_path is not None:
        svg_res = preflight_svg(svg_path, use_inkscape=use_inkscape)
        details["svg"] = svg_res
        findings.extend(svg_res["findings"])
    elif check_svg and target_path is not None and Path(target_path).suffix.lower() == ".svg":
        svg_res = preflight_svg(Path(target_path), use_inkscape=use_inkscape)
        details["svg"] = svg_res
        findings.extend(svg_res["findings"])

    if check_pdf and pdf_path is not None:
        pdf_res = preflight_pdf(
            pdf_path,
            min_ppi_photo=min_ppi_photo,
            min_ppi_lineart=min_ppi_lineart,
            expected_width_mm=expected_width_mm,
        )
        details["pdf"] = pdf_res
        findings.extend(pdf_res["findings"])
    elif check_pdf and target_path is not None and Path(target_path).suffix.lower() == ".pdf":
        pdf_res = preflight_pdf(
            Path(target_path),
            min_ppi_photo=min_ppi_photo,
            min_ppi_lineart=min_ppi_lineart,
            expected_width_mm=expected_width_mm,
        )
        details["pdf"] = pdf_res
        findings.extend(pdf_res["findings"])

    if data_files is not None:
        files_list = [data_files] if isinstance(data_files, (str, Path)) else list(data_files)
        data_results: list[dict[str, Any]] = []
        for df_path in files_list:
            if captured_data is not None:
                dres = verify_plotted_against_csv(
                    captured_data,
                    df_path,
                    mapping=data_mapping,
                    x_col=x_col,
                    y_cols=y_cols,
                )
            else:
                p = Path(df_path)
                if not p.is_file():
                    dres = {
                        "check": "data_hooks",
                        "csv_path": str(p),
                        "passed": False,
                        "counts": {"ERROR": 1, "WARNING": 0, "REVIEW": 0},
                        "findings": [
                            _finding("data.csv_not_found", "ERROR", "data_hooks", f"Data CSV not found: {p}")
                        ],
                    }
                else:
                    dres = {
                        "check": "data_hooks",
                        "csv_path": str(p),
                        "passed": True,
                        "counts": {"ERROR": 0, "WARNING": 0, "REVIEW": 1},
                        "findings": [
                            _finding(
                                "data.hooks_not_captured",
                                "REVIEW",
                                "data_hooks",
                                f"CSV '{p.name}' exists, but captured_data was not provided; pass capture_plotted_data() to verify plotted values",
                            )
                        ],
                    }
            data_results.append(dres)
            findings.extend(dres["findings"])
        details["data"] = data_results

    if check_contrast:
        c_res = _check_palette_contrast(palette_name)
        details["contrast"] = c_res
        findings.extend(c_res["findings"])

    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        sev = str(f.get("severity", "")).upper()
        if sev not in SEVERITIES:
            raise ValueError(f"Unexpected finding severity {sev!r}")
        counts[sev] += 1

    if counts["ERROR"] > 0:
        status = "FAIL"
    elif counts["WARNING"] > 0:
        status = "WARN"
    elif counts["REVIEW"] > 0:
        status = "REVIEW"
    else:
        status = "PASS"

    report: dict[str, Any] = {
        "schema": "scifig.preflight/3.0",
        "target": str(target_path) if target_path is not None else None,
        "venue": venue,
        "status": status,
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "findings": findings,
        "details": details,
    }
    report["markdown"] = format_preflight_report(report)
    return report


def format_preflight_report(report: dict[str, Any]) -> str:
    """Format a preflight report dictionary as clean Markdown."""
    counts = report.get("counts") or {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    lines: list[str] = [
        "# SciFig Preflight Report",
        "",
        f"- **Status**: `{report.get('status', 'UNKNOWN')}` (passed={report.get('passed', False)})",
        f"- **Target**: `{report.get('target') or 'live-figure'}`",
        f"- **Venue**: `{report.get('venue') or 'default'}`",
        f"- **Counts**: ERROR={counts.get('ERROR', 0)}, WARNING={counts.get('WARNING', 0)}, REVIEW={counts.get('REVIEW', 0)}",
        "",
    ]

    findings = report.get("findings") or []
    if not findings:
        lines.append("No issues detected.")
        return "\n".join(lines)

    for sev in SEVERITIES:
        group = [f for f in findings if f.get("severity") == sev]
        if not group:
            continue
        lines.append(f"## {sev} ({len(group)})")
        lines.append("")
        for f in group:
            lines.append(f"- **[{f.get('id')}]** ({f.get('source')}): {f.get('message')}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
