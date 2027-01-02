"""Structurally distinct multi-design candidate generator (Core Upgrade 7).

Proposes 2–3 genuinely different structural figure designs from the SAME
read-only CSV dataset — never mere recolorings or theme swaps.

Key guarantees:
- ``structural_fingerprint(spec)`` hashes ONLY structural attributes
  (``kind``, ``x``, ``y``, ``group``, ``facet``, ``orientation``,
  ``legend_strategy``, ``has_table_companion``, ``panel_layout``), explicitly
  excluding ``theme``, ``colors``, and ``font``. Two recolored clones produce
  the EXACT same fingerprint and are rejected.
- Zero data fabrication: every candidate reads the original CSV read-only and
  renders deterministically through ``scifig_workflow.workflow.plot`` (plus a
  deterministic publication three-line companion table for hybrid candidates).
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Sequence

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np
from PIL import Image

from .plots import _compute_stat, _detect_axis_mode, _try_finite
from .provenance import digest
from .workflow import plot as render_plot, read_table, require_columns

__all__ = [
    "STRUCTURAL_KEYS",
    "structural_fingerprint",
    "validate_structural_diversity",
    "generate_candidates",
]

STRUCTURAL_KEYS: tuple[str, ...] = (
    "kind",
    "x",
    "y",
    "group",
    "facet",
    "orientation",
    "legend_strategy",
    "has_table_companion",
    "panel_layout",
)


def _norm_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def structural_fingerprint(spec: dict[str, Any]) -> str:
    """Return canonical SHA-256 of structural attributes only.

    Explicitly excludes ``theme``, ``colors``, ``palette``, ``font``, ``dpi``,
    and cosmetic labels so that two mere recolorings yield the exact same hash.
    """
    canonical = {
        "kind": (_norm_str(spec.get("kind")) or "line").lower(),
        "x": _norm_str(spec.get("x")),
        "y": _norm_str(spec.get("y")),
        "group": _norm_str(spec.get("group")),
        "facet": _norm_str(spec.get("facet")),
        "orientation": (_norm_str(spec.get("orientation")) or "vertical").lower(),
        "legend_strategy": (_norm_str(spec.get("legend_strategy")) or "shared_top").lower(),
        "has_table_companion": bool(spec.get("has_table_companion", False)),
        "panel_layout": (_norm_str(spec.get("panel_layout")) or "single").lower(),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_structural_diversity(
    specs: Sequence[dict[str, Any]],
    *,
    strict: bool = False,
) -> dict[str, Any]:
    """Check that every specification has a unique structural fingerprint.

    When ``strict=True``, raises ``ValueError`` if any two specs share a
    structural fingerprint (e.g., mere theme/color/font clones).
    """
    seen: dict[str, int] = {}
    fingerprints: list[str] = []
    duplicate_pairs: list[tuple[int, int]] = []
    unique_specs: list[dict[str, Any]] = []

    for idx, item in enumerate(specs):
        spec = item.get("spec", item) if isinstance(item, dict) else item
        fp = structural_fingerprint(spec)
        fingerprints.append(fp)
        if fp in seen:
            duplicate_pairs.append((seen[fp], idx))
        else:
            seen[fp] = idx
            unique_specs.append(item)

    if strict and duplicate_pairs:
        a, b = duplicate_pairs[0]
        raise ValueError(
            f"Candidate specs {a} and {b} share structural fingerprint {fingerprints[b][:12]} "
            "(recoloring or cosmetic-only variations are rejected)."
        )

    return {
        "all_distinct": len(duplicate_pairs) == 0,
        "total_count": len(specs),
        "unique_count": len(unique_specs),
        "fingerprints": fingerprints,
        "duplicate_pairs": duplicate_pairs,
        "unique_specs": unique_specs,
    }


def _profile_dataset(rows: list[dict[str, str]], *, x: str, y: str, group: str | None,
                     facet: str | None, low: str | None, high: str | None) -> dict[str, Any]:
    x_mode, x_nums, _ = _detect_axis_mode(rows, x)
    distinct_x = list(dict.fromkeys(r[x] for r in rows))
    groups = list(dict.fromkeys(r[group] for r in rows)) if group else []
    facets = list(dict.fromkeys(r[facet] for r in rows)) if facet else []
    has_bounds = bool(low and high)

    cell_counts: dict[tuple[str, str, str], int] = defaultdict(int)
    per_series_x: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row, x_val in zip(rows, x_nums, strict=True):
        fk = row[facet] if facet else ""
        gk = row[group] if group else ""
        cell_counts[(fk, gk, row[x])] += 1
        per_series_x[(fk, gk)].append(x_val)

    max_cell = max(cell_counts.values(), default=0)
    has_repeats = max_cell >= 2
    strictly_increasing_x = all(
        all(a < b for a, b in zip(xs, xs[1:]))
        for xs in per_series_x.values()
        if len(xs) >= 2
    )
    finite_y = [_try_finite(r[y]) for r in rows if r[y].strip()]
    min_y = min((v for v in finite_y if v is not None), default=0.0)
    max_y = max((v for v in finite_y if v is not None), default=0.0)

    return {
        "x_mode": x_mode,
        "n_rows": len(rows),
        "n_x": len(distinct_x),
        "groups": groups,
        "n_groups": len(groups),
        "facets": facets,
        "n_facets": len(facets),
        "has_bounds": has_bounds,
        "has_repeats": has_repeats,
        "strictly_increasing_x": strictly_increasing_x,
        "min_y": min_y,
        "max_y": max_y,
    }


def _describe_structural_diff(spec: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    diffs: list[str] = []
    for key in STRUCTURAL_KEYS:
        v_cur = spec.get(key)
        v_base = baseline.get(key)
        if v_cur != v_base:
            diffs.append(f"{key}: {v_base!r} -> {v_cur!r}")
    return diffs


def _format_num(val: float) -> str:
    if not math.isfinite(val):
        return "—"
    if abs(val) >= 100 or (abs(val) > 0 and abs(val) < 0.01):
        return f"{val:.3g}"
    return f"{val:.2f}"


def _build_companion_table_rows(
    rows: list[dict[str, str]],
    *,
    x: str,
    y: str,
    group: str | None,
    facet: str | None,
    low: str | None,
    high: str | None,
    stat: str | None,
) -> tuple[list[str], list[list[str]], str]:
    """Compute exact-value companion three-line table rows from read-only CSV data."""
    buckets: dict[tuple[str, str, str], list[tuple[float, float | None, float | None]]] = defaultdict(list)
    order: list[tuple[str, str, str]] = []
    for row in rows:
        if not row[y].strip():
            continue
        yv = _try_finite(row[y])
        if yv is None:
            continue
        lv = _try_finite(row[low]) if (low and row[low].strip()) else None
        hv = _try_finite(row[high]) if (high and row[high].strip()) else None
        key = (row[facet] if facet else "", row[group] if group else "", row[x])
        if key not in buckets:
            order.append(key)
        buckets[key].append((yv, lv, hv))

    headers: list[str] = []
    if facet:
        headers.append(facet)
    if group:
        headers.append(group)
    headers.append(x)

    has_bounds = bool(low and high)
    has_repeats = any(len(vals) >= 2 for vals in buckets.values())
    eff_stat = stat or ("sd" if (not has_bounds and has_repeats) else None)

    if has_bounds:
        headers.extend([y, f"[{low}, {high}]"])
        note = "Exact supplied values and interval bounds from source CSV."
    elif eff_stat:
        headers.extend([f"{y} ({eff_stat})", "n"])
        note = f"Exact {eff_stat} summary across repeated source rows (no data invented)."
    else:
        headers.append(y)
        note = "Exact source values from read-only CSV."

    table_rows: list[list[str]] = []
    for key in order[:16]:  # keep companion table crisp and legible at print width
        fk, gk, xk = key
        vals = buckets[key]
        if has_bounds:
            for yv, lv, hv in vals:
                out_row: list[str] = []
                if facet:
                    out_row.append(fk)
                if group:
                    out_row.append(gk)
                out_row.append(xk)
                out_row.append(_format_num(yv))
                out_row.append(f"[{_format_num(lv) if lv is not None else '—'}, {_format_num(hv) if hv is not None else '—'}]")
                table_rows.append(out_row)
            continue
        out_row = []
        if facet:
            out_row.append(fk)
        if group:
            out_row.append(gk)
        out_row.append(xk)
        if eff_stat:
            y_list = [v[0] for v in vals]
            if len(y_list) >= 2 or eff_stat in ("iqr", "minmax"):
                c, lo_v, hi_v = _compute_stat(y_list, eff_stat)
                if eff_stat in ("sd", "sem"):
                    out_row.append(f"{_format_num(c)} ± {_format_num(hi_v - c)}")
                else:
                    out_row.append(f"{_format_num(c)} [{_format_num(lo_v)}, {_format_num(hi_v)}]")
            else:
                out_row.append(_format_num(y_list[0]))
            out_row.append(str(len(y_list)))
        else:
            out_row.append(_format_num(vals[0][0]))
        table_rows.append(out_row)

    if len(order) > 16:
        note += f" Showing first 16 of {len(order)} cells."
    return headers, table_rows, note


def _render_companion_three_line_table(
    headers: list[str],
    table_rows: list[list[str]],
    note: str,
    *,
    width_mm: float,
    dpi: int,
    out_dir: Path,
) -> dict[str, Any]:
    """Render a deterministic publication three-line table (1.5 / 0.75 / 1.5 pt rules)."""
    # Try optional schematics.render_three_line_table if available in the package.
    try:
        from . import schematics  # type: ignore
        if hasattr(schematics, "render_three_line_table"):
            tbl_dir = out_dir / "companion_table"
            res = schematics.render_three_line_table(
                headers=headers, rows=table_rows, footnotes=[note] if note else None,
                width_mm=width_mm, out_dir=tbl_dir,
            )
            if isinstance(res, dict) and res.get("files", {}).get("figure.png"):
                return {
                    "png_path": res["files"]["figure.png"],
                    "pdf_path": res["files"].get("figure.pdf"),
                    "svg_path": res["files"].get("figure.svg"),
                    "latex_path": res["files"].get("table.tex"),
                    "markdown_path": res["files"].get("table.md"),
                    "latex_booktabs": res.get("latex_booktabs", ""),
                    "markdown": res.get("markdown", ""),
                }
    except Exception:
        pass

    n_rows = len(table_rows) + 1
    n_cols = max(1, len(headers))
    width_in = width_mm / 25.4
    row_h_in = 0.24
    height_in = max(1.15, (n_rows + 1.4) * row_h_in)

    params = {
        "font.family": ["DejaVu Sans"],
        "pdf.fonttype": 42,
        "svg.fonttype": "path",
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    }
    with mpl.rc_context(params):
        fig = Figure(figsize=(width_in, height_in), dpi=dpi)
        FigureCanvasAgg(fig)
        ax = fig.add_axes([0.02, 0.14, 0.96, 0.80])
        ax.set_xlim(0.0, float(n_cols))
        ax.set_ylim(0.0, float(n_rows) + 0.35)
        ax.axis("off")

        y_top = float(n_rows) + 0.15
        y_mid = float(n_rows) - 0.85
        y_bot = 0.15
        # Classic booktabs three-line rules: 1.5 pt top, 0.75 pt header midrule, 1.5 pt bottom
        ax.plot([0.0, n_cols], [y_top, y_top], color="#111827", lw=1.5, clip_on=False)
        ax.plot([0.0, n_cols], [y_mid, y_mid], color="#111827", lw=0.75, clip_on=False)
        ax.plot([0.0, n_cols], [y_bot, y_bot], color="#111827", lw=1.5, clip_on=False)

        col_positions = [(c + 0.5) for c in range(n_cols)]
        for c, text in enumerate(headers):
            ax.text(
                col_positions[c],
                y_top - 0.5,
                str(text),
                ha="center",
                va="center",
                fontsize=8.0,
                fontweight="bold",
                color="#111827",
            )

        for r_idx, row in enumerate(table_rows):
            y_row = y_mid - 0.5 - r_idx
            for c, cell in enumerate(row):
                ax.text(
                    col_positions[c],
                    y_row,
                    str(cell),
                    ha="center",
                    va="center",
                    fontsize=7.5,
                    color="#1F2937",
                )

        fig.text(0.02, 0.03, note, ha="left", va="bottom", fontsize=7.0, color="#4B5563")

        fig.canvas.draw()
        rgba = np.asarray(fig.canvas.buffer_rgba())
        rgb = Image.fromarray(rgba, mode="RGBA").convert("RGB")

        png_path = out_dir / "companion_table.png"
        pdf_path = out_dir / "companion_table.pdf"
        svg_path = out_dir / "companion_table.svg"
        rgb.save(png_path, format="PNG", dpi=(dpi, dpi), compress_level=1)
        fig.savefig(pdf_path, dpi=dpi, metadata={"CreationDate": None, "ModDate": None})
        with svg_path.open("w", encoding="utf-8", newline="\n") as fh:
            fig.savefig(fh, format="svg", dpi=dpi, metadata={"Date": None})

    return {
        "png_path": str(png_path),
        "pdf_path": str(pdf_path),
        "svg_path": str(svg_path),
        "row_count": len(table_rows),
        "headers": headers,
        "note": note,
    }


def _stack_composite_png(top_png: Path, bottom_png: Path, out_png: Path, dpi: int) -> Path:
    with Image.open(top_png) as top_im, Image.open(bottom_png) as bot_im:
        top_rgb = top_im.convert("RGB")
        bot_rgb = bot_im.convert("RGB")
        target_w = max(top_rgb.width, bot_rgb.width)
        if top_rgb.width != target_w:
            new_h = max(1, round(top_rgb.height * target_w / top_rgb.width))
            top_rgb = top_rgb.resize((target_w, new_h), Image.Resampling.LANCZOS)
        if bot_rgb.width != target_w:
            new_h = max(1, round(bot_rgb.height * target_w / bot_rgb.width))
            bot_rgb = bot_rgb.resize((target_w, new_h), Image.Resampling.LANCZOS)
        pad = max(12, int(dpi * 0.08))
        canvas = Image.new("RGB", (target_w, top_rgb.height + pad + bot_rgb.height), (255, 255, 255))
        canvas.paste(top_rgb, (0, 0))
        canvas.paste(bot_rgb, (0, top_rgb.height + pad))
        canvas.save(out_png, format="PNG", dpi=(dpi, dpi), compress_level=1)
    return out_png


def _propose_candidate_specs(
    profile: dict[str, Any],
    *,
    x: str,
    y: str,
    group: str | None,
    facet: str | None,
    low: str | None,
    high: str | None,
    stat: str | None,
) -> list[dict[str, Any]]:
    x_mode = profile["x_mode"]
    has_bounds = profile["has_bounds"]
    has_repeats = profile["has_repeats"]
    n_groups = profile["n_groups"]
    n_x = profile["n_x"]
    strictly_inc = profile["strictly_increasing_x"]
    eff_stat = stat or ("sd" if (not has_bounds and has_repeats) else None)
    base_layout = "faceted_grid" if facet else "single"
    proposals: list[dict[str, Any]] = []

    if x_mode in ("numeric", "datetime"):
        # Candidate 1: Continuous trajectory / uncertainty band overlay
        if has_bounds or has_repeats:
            proposals.append({
                "candidate_id": "cand_01_error_band_overlay",
                "design_name": "Shared-axis uncertainty band overlay",
                "rationale": "Preserves continuous trend comparison on one shared scale with explicit uncertainty bands.",
                "spec": {
                    "kind": "error_band",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None if has_bounds else eff_stat,
                    "orientation": "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })
        elif strictly_inc:
            proposals.append({
                "candidate_id": "cand_01_line_overlay",
                "design_name": "Shared-axis multi-series line trajectory",
                "rationale": "Direct visual comparison of ordered trajectories on a single aligned y-axis.",
                "spec": {
                    "kind": "line",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None,
                    "orientation": "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })
        else:
            proposals.append({
                "candidate_id": "cand_01_scatter_overlay",
                "design_name": "Shared-axis scatter plot",
                "rationale": "Displays raw unordered/repeated numeric observations without fabricated interpolation.",
                "spec": {
                    "kind": "scatter",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None,
                    "orientation": "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })

        # Candidate 2: Small-multiples faceting (eliminates overplotting/legend lookup) OR point_interval
        if facet is None and group is not None and 2 <= n_groups <= 12:
            c2_kind = "error_band" if (has_bounds or has_repeats) else ("line" if strictly_inc else "scatter")
            proposals.append({
                "candidate_id": "cand_02_small_multiples",
                "design_name": "Faceted small-multiples by group",
                "rationale": "Splits groups into synchronized panels to eliminate curve overlap and legend lookup.",
                "spec": {
                    "kind": c2_kind,
                    "x": x,
                    "y": y,
                    "group": None,
                    "facet": group,
                    "low": low,
                    "high": high,
                    "stat": None if has_bounds else (eff_stat if c2_kind == "error_band" else None),
                    "orientation": "vertical",
                    "legend_strategy": "panel_titles",
                    "has_table_companion": False,
                    "panel_layout": "small_multiples",
                },
            })
        elif has_bounds or has_repeats:
            proposals.append({
                "candidate_id": "cand_02_point_interval",
                "design_name": "Discrete point-and-interval comparison",
                "rationale": "Separates overlapping uncertainty ribbons into dodged point estimates with crisp interval whiskers.",
                "spec": {
                    "kind": "point_interval",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None if has_bounds else eff_stat,
                    "orientation": "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })
        else:
            c2_kind = "grouped_bar" if n_x <= 10 else "scatter"
            proposals.append({
                "candidate_id": f"cand_02_{c2_kind}",
                "design_name": "Horizontal grouped bar comparison" if c2_kind == "grouped_bar" else "Unconnected marker scatter",
                "rationale": "Replaces line slopes with explicit magnitude comparison anchored at zero." if c2_kind == "grouped_bar" else "Highlights discrete observed coordinates without implying interpolation.",
                "spec": {
                    "kind": c2_kind,
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None,
                    "orientation": "horizontal" if c2_kind == "grouped_bar" else "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })

        # Candidate 3: Hybrid focused summary plot + exact-value three-line companion table
        if has_bounds or has_repeats:
            c3_kind = "point_interval"
            c3_orient = "vertical" if n_x > 8 else "horizontal"
            c3_stat = None if has_bounds else eff_stat
        elif n_x <= 10:
            c3_kind = "grouped_bar"
            c3_orient = "horizontal"
            c3_stat = None
        else:
            c3_kind = "line" if strictly_inc else "scatter"
            c3_orient = "vertical"
            c3_stat = None

        proposals.append({
            "candidate_id": "cand_03_hybrid_plot_table",
            "design_name": "Focused summary plot + exact-value three-line table",
            "rationale": "Offloads exact numeric lookup to a compact booktabs three-line table while keeping the plot clean.",
            "spec": {
                "kind": c3_kind,
                "x": x,
                "y": y,
                "group": group,
                "facet": facet,
                "low": low,
                "high": high,
                "stat": c3_stat,
                "orientation": c3_orient,
                "legend_strategy": "shared_bottom_with_table" if group else "table_aligned",
                "has_table_companion": True,
                "panel_layout": "plot_plus_table",
            },
        })
    else:
        # Categorical x-axis
        if has_bounds or has_repeats:
            proposals.append({
                "candidate_id": "cand_01_horizontal_point_interval",
                "design_name": "Horizontal point-and-interval chart",
                "rationale": "Maximizes category label readability and focuses attention on effect size and interval overlap.",
                "spec": {
                    "kind": "point_interval",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None if has_bounds else eff_stat,
                    "orientation": "horizontal",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })
            if has_repeats and not has_bounds:
                proposals.append({
                    "candidate_id": "cand_02_distribution_box",
                    "design_name": "Horizontal distribution box-and-strip plot",
                    "rationale": "Reveals medians, quartiles, skew, and raw replicate spread instead of parametric intervals alone.",
                    "spec": {
                        "kind": "box",
                        "x": x,
                        "y": y,
                        "group": group,
                        "facet": facet,
                        "low": None,
                        "high": None,
                        "stat": None,
                        "orientation": "horizontal",
                        "legend_strategy": "shared_top" if group else "none",
                        "has_table_companion": False,
                        "panel_layout": base_layout,
                    },
                })
            else:
                proposals.append({
                    "candidate_id": "cand_02_grouped_bar",
                    "design_name": "Vertical grouped bar chart with zero baseline",
                    "rationale": "Emphasizes absolute magnitudes relative to zero with explicit error whiskers.",
                    "spec": {
                        "kind": "grouped_bar",
                        "x": x,
                        "y": y,
                        "group": group,
                        "facet": facet,
                        "low": low,
                        "high": high,
                        "stat": None if has_bounds else eff_stat,
                        "orientation": "vertical",
                        "legend_strategy": "shared_top" if group else "none",
                        "has_table_companion": False,
                        "panel_layout": base_layout,
                    },
                })
            proposals.append({
                "candidate_id": "cand_03_hybrid_plot_table",
                "design_name": "Focused interval summary + exact-value three-line table",
                "rationale": "Combines rapid visual ranking with exact numeric verification in a companion three-line table.",
                "spec": {
                    "kind": "point_interval",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": low,
                    "high": high,
                    "stat": None if has_bounds else eff_stat,
                    "orientation": "horizontal",
                    "legend_strategy": "shared_bottom_with_table" if group else "table_aligned",
                    "has_table_companion": True,
                    "panel_layout": "plot_plus_table",
                },
            })
        else:
            proposals.append({
                "candidate_id": "cand_01_vertical_grouped_bar",
                "design_name": "Vertical grouped bar comparison",
                "rationale": "Standard zero-baseline magnitude comparison across categories and groups.",
                "spec": {
                    "kind": "grouped_bar",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": None,
                    "high": None,
                    "stat": None,
                    "orientation": "vertical",
                    "legend_strategy": "shared_top" if group else "none",
                    "has_table_companion": False,
                    "panel_layout": base_layout,
                },
            })
            if facet is None and group is not None and 2 <= n_groups <= 12:
                proposals.append({
                    "candidate_id": "cand_02_faceted_horizontal_bars",
                    "design_name": "Faceted horizontal small-multiples",
                    "rationale": "Separates groups into aligned panels with horizontal category labels and zero legend lookup.",
                    "spec": {
                        "kind": "grouped_bar",
                        "x": x,
                        "y": y,
                        "group": None,
                        "facet": group,
                        "low": None,
                        "high": None,
                        "stat": None,
                        "orientation": "horizontal",
                        "legend_strategy": "panel_titles",
                        "has_table_companion": False,
                        "panel_layout": "small_multiples",
                    },
                })
            else:
                proposals.append({
                    "candidate_id": "cand_02_horizontal_grouped_bar",
                    "design_name": "Horizontal grouped bar chart",
                    "rationale": "Avoids rotated x-tick labels and eases horizontal scanning across long category names.",
                    "spec": {
                        "kind": "grouped_bar",
                        "x": x,
                        "y": y,
                        "group": group,
                        "facet": facet,
                        "low": None,
                        "high": None,
                        "stat": None,
                        "orientation": "horizontal",
                        "legend_strategy": "shared_top" if group else "none",
                        "has_table_companion": False,
                        "panel_layout": base_layout,
                    },
                })
            proposals.append({
                "candidate_id": "cand_03_hybrid_plot_table",
                "design_name": "Horizontal summary chart + exact-value three-line table",
                "rationale": "Pairs a clean visual overview with an exact booktabs three-line table for precision lookup.",
                "spec": {
                    "kind": "grouped_bar",
                    "x": x,
                    "y": y,
                    "group": group,
                    "facet": facet,
                    "low": None,
                    "high": None,
                    "stat": None,
                    "orientation": "horizontal",
                    "legend_strategy": "shared_bottom_with_table" if group else "table_aligned",
                    "has_table_companion": True,
                    "panel_layout": "plot_plus_table",
                },
            })

    return proposals


def generate_candidates(
    csv_path: str | Path,
    *,
    x: str,
    y: str,
    group: str | None = None,
    facet: str | None = None,
    low: str | None = None,
    high: str | None = None,
    stat: str | None = None,
    width_mm: float = 146.5,
    theme: str = "paper",
    count: int = 3,
    out_dir: str | Path | None = None,
    dpi: int = 200,
) -> dict[str, Any]:
    """Propose and optionally render 2–3 structurally distinct figure candidates.

    Every pair of returned candidates is guaranteed to have a distinct
    :func:`structural_fingerprint` (recolored clones are rejected).
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 2:
        raise ValueError("count must be an integer >= 2 so multiple distinct designs are compared.")
    if bool(low) != bool(high):
        raise ValueError("Supply both low and high columns, or neither.")

    source_path = Path(csv_path).resolve()
    raw = source_path.read_bytes()
    rows = read_table(raw)
    required = [x, y] + [c for c in (group, facet, low, high) if c]
    require_columns(rows, required)

    profile = _profile_dataset(rows, x=x, y=y, group=group, facet=facet, low=low, high=high)
    raw_proposals = _propose_candidate_specs(
        profile, x=x, y=y, group=group, facet=facet, low=low, high=high, stat=stat,
    )

    # Filter any accidental structural duplicates so only genuinely distinct structures survive.
    diversity = validate_structural_diversity(raw_proposals, strict=False)
    selected = diversity["unique_specs"][:count]
    if len(selected) < 2:
        raise ValueError("Could not synthesize at least 2 structurally distinct candidates for this dataset.")

    # Re-verify strict structural diversity on the final selection.
    final_div = validate_structural_diversity(selected, strict=True)
    baseline_spec = selected[0]["spec"]

    out_root = Path(out_dir).resolve() if out_dir is not None else None
    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for idx, item in enumerate(selected):
        spec = item["spec"]
        fp = final_div["fingerprints"][idx]
        entry: dict[str, Any] = {
            "candidate_id": item["candidate_id"],
            "design_name": item["design_name"],
            "rationale": item["rationale"],
            "spec": dict(spec),
            "structural_fingerprint": fp,
            "structural_differences": [] if idx == 0 else _describe_structural_diff(spec, baseline_spec),
            "rendered": False,
            "artifacts": {},
            "preview_path": None,
            "sha256": {},
            "live_audit_issue_count": None,
            "live_audit_issues": [],
        }

        if out_root is not None:
            cand_dir = out_root / item["candidate_id"]
            cand_dir.mkdir(parents=True, exist_ok=True)
            meta = render_plot(
                source_path,
                x=spec["x"],
                y=spec["y"],
                group=spec["group"],
                facet=spec["facet"],
                low=spec["low"],
                high=spec["high"],
                kind=spec["kind"],
                stat=spec["stat"],
                orientation=spec["orientation"],
                theme=theme,
                width_mm=width_mm,
                dpi=dpi,
                out=cand_dir,
            )
            fig_png = cand_dir / "figure.png"
            artifacts: dict[str, str] = {
                "figure_png": str(fig_png),
                "figure_pdf": str(cand_dir / "figure.pdf"),
                "figure_svg": str(cand_dir / "figure.svg"),
                "outlined_svg": str(cand_dir / "outlined.svg"),
                "manifest_json": str(cand_dir / "manifest.json"),
            }
            hashes: dict[str, str] = {
                name: digest(Path(p).read_bytes())
                for name, p in artifacts.items()
                if Path(p).is_file()
            }
            preview_path = str(fig_png)

            if spec.get("has_table_companion"):
                headers, t_rows, note = _build_companion_table_rows(
                    rows, x=x, y=y, group=group, facet=facet, low=low, high=high, stat=stat,
                )
                tbl = _render_companion_three_line_table(
                    headers, t_rows, note, width_mm=width_mm, dpi=dpi, out_dir=cand_dir,
                )
                artifacts["companion_table_png"] = tbl["png_path"]
                artifacts["companion_table_pdf"] = tbl["pdf_path"]
                artifacts["companion_table_svg"] = tbl["svg_path"]
                comp_png = _stack_composite_png(
                    fig_png, Path(tbl["png_path"]), cand_dir / "composite.png", dpi=dpi,
                )
                artifacts["composite_png"] = str(comp_png)
                for k in ("companion_table_png", "companion_table_pdf", "companion_table_svg", "composite_png"):
                    hashes[k] = digest(Path(artifacts[k]).read_bytes())
                preview_path = str(comp_png)

            issues = list(meta.get("issues", []))
            entry.update({
                "rendered": True,
                "artifacts": artifacts,
                "preview_path": preview_path,
                "sha256": hashes,
                "live_audit_issue_count": len(issues),
                "live_audit_issues": issues,
            })

        results.append(entry)

    return {
        "schema": "scifig.candidates/4.0",
        "csv_path": str(source_path),
        "input_sha256": digest(raw),
        "width_mm": float(width_mm),
        "theme": theme,
        "count": len(results),
        "all_structurally_distinct": True,
        "unique_fingerprints": [c["structural_fingerprint"] for c in results],
        "candidates": results,
    }
