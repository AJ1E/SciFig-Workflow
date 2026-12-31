"""Deterministic Matplotlib live-figure geometry preflight checks.

Inspects a live ``matplotlib.figure.Figure`` after forcing a canvas draw:
- Text bounds & clipping against the figure canvas (including annotations/arrows)
- Pairwise text-to-text collisions (ignoring off-range hidden Matplotlib ticks)
- Adjacent tick-label crowding in physical millimetres
- Legend vs plotted data (lines, bars, scatter, fills) occlusion risk
- Minimum font size (pt) check against a venue specification or explicit floor
- Dense marker physical spacing check (``REVIEW`` only, never false-positive ``ERROR``)
- Multi-panel baseline alignment (row y0/y1 and column x0 alignment in mm)
"""

from __future__ import annotations

import math
from typing import Any, Optional

import matplotlib as mpl
import numpy as np

from . import __name__ as _pkg_name  # noqa: F401
from ..layout import get_journal_spec

__all__ = ["check_figure_geometry"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")


def _finding(
    fid: str,
    severity: str,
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
        "source": "geometry_check",
        "message": message,
        "location": location or {},
        "metrics": metrics or {},
    }


def _short(text: str, limit: int = 50) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 3] + "..."


def _classify_text_role(t: Any, fig: Any) -> str:
    if t is getattr(fig, "_suptitle", None):
        return "suptitle"
    ax = getattr(t, "axes", None)
    if ax is not None:
        if t is ax.title or t is getattr(ax, "_left_title", None) or t is getattr(ax, "_right_title", None):
            return "title"
        if t is ax.xaxis.label:
            return "xlabel"
        if t is ax.yaxis.label:
            return "ylabel"
        leg = ax.get_legend()
        if leg is not None and t in leg.get_texts():
            return "legend"
        if t in getattr(ax, "texts", []):
            return "annotation" if isinstance(t, mpl.text.Annotation) else "axes_text"
    for leg in getattr(fig, "legends", []):
        if t in leg.get_texts():
            return "legend"
    if isinstance(t, mpl.text.Annotation):
        return "annotation"
    return "tick_or_other"


def _hidden_tick_ids(fig: Any) -> set[int]:
    hidden: set[int] = set()
    for ax in getattr(fig, "axes", []):
        try:
            ax_off = (not ax.get_visible()) or (not getattr(ax, "axison", True))
            for axis_obj, lim_fn in ((ax.xaxis, ax.get_xlim), (ax.yaxis, ax.get_ylim)):
                lo, hi = sorted(float(v) for v in lim_fn())
                span = max(abs(hi - lo), 1e-12)
                eps = span * 1e-6
                for tick in list(axis_obj.get_major_ticks()) + list(axis_obj.get_minor_ticks()):
                    try:
                        loc = float(tick.get_loc())
                    except Exception:
                        loc = lo
                    in_view = (lo - eps) <= loc <= (hi + eps)
                    tick_vis = tick.get_visible() and axis_obj.get_visible() and (not ax_off)
                    if not (tick_vis and in_view and getattr(tick, "label1On", True)):
                        hidden.add(id(tick.label1))
                    if not (tick_vis and in_view and getattr(tick, "label2On", False)):
                        hidden.add(id(tick.label2))
        except Exception:
            continue
    return hidden


def _resolve_min_font_pt(venue: Optional[str], min_font_pt: Optional[float]) -> tuple[float, str]:
    if min_font_pt is not None:
        return float(min_font_pt), "explicit"
    if venue:
        try:
            spec = get_journal_spec(venue)
            fsize = spec.get("font_size_pt") or {}
            if isinstance(fsize, dict) and fsize.get("min") is not None:
                return float(fsize["min"]), f"venue:{venue}"
        except Exception:
            pass
    return 6.0, "default_floor"


def _px_to_pt(px: float, dpi: float) -> float:
    return float(px) * 72.0 / max(float(dpi), 1.0)


def _px_to_mm(px: float, dpi: float) -> float:
    return float(px) * 25.4 / max(float(dpi), 1.0)


def _densify_display_polyline(pts: np.ndarray, step_px: float = 4.0) -> np.ndarray:
    if len(pts) <= 1:
        return pts
    out = [pts[0]]
    for i in range(len(pts) - 1):
        p0 = pts[i]
        p1 = pts[i + 1]
        if not (np.all(np.isfinite(p0)) and np.all(np.isfinite(p1))):
            out.append(p1)
            continue
        dist = float(np.hypot(p1[0] - p0[0], p1[1] - p0[1]))
        if dist > step_px:
            n_sub = min(int(math.ceil(dist / step_px)), 200)
            ts = np.linspace(0.0, 1.0, n_sub + 1)[1:]
            seg = p0[None, :] + ts[:, None] * (p1 - p0)[None, :]
            out.extend(seg)
        else:
            out.append(p1)
    return np.asarray(out, dtype=float)


def _bbox_dict(b: Any) -> list[float]:
    return [round(float(b.x0), 2), round(float(b.y0), 2), round(float(b.x1), 2), round(float(b.y1), 2)]


def _is_colorbar_axes(ax: Any) -> bool:
    if getattr(ax, "_colorbar", None) is not None:
        return True
    label = str(ax.get_label() or "").lower()
    return "colorbar" in label


def check_figure_geometry(
    fig: Any,
    *,
    venue: Optional[str] = None,
    min_font_pt: Optional[float] = None,
    max_text_overlap_ratio: float = 0.15,
    min_tick_gap_mm: float = 0.4,
    max_panel_misalign_mm: float = 1.5,
    dense_marker_overlap_threshold: float = 0.75,
) -> dict[str, Any]:
    """Run deterministic geometry, layout, font-size and overlap checks on *fig*."""
    findings: list[dict[str, Any]] = []

    try:
        fig.canvas.draw()
    except Exception as exc:
        findings.append(
            _finding(
                "geo.draw_failed",
                "ERROR",
                f"Failed to draw Matplotlib figure canvas: {type(exc).__name__}: {exc}",
            )
        )
        return _summarize(findings, dpi=float(getattr(fig, "dpi", 100.0) or 100.0))

    renderer = None
    try:
        get_renderer = getattr(fig.canvas, "get_renderer", None)
        if callable(get_renderer):
            renderer = get_renderer()
    except Exception:
        renderer = None

    dpi = float(getattr(fig, "dpi", 100.0) or 100.0)
    fig_bbox = fig.bbox
    floor_pt, floor_source = _resolve_min_font_pt(venue, min_font_pt)

    # 1. Collect visible text artists (excluding off-range Matplotlib ticks)
    hidden_ids = _hidden_tick_ids(fig)
    text_items: list[dict[str, Any]] = []
    seen_text_ids: set[int] = set()

    for t in fig.findobj(mpl.text.Text):
        tid = id(t)
        if tid in seen_text_ids or tid in hidden_ids:
            continue
        seen_text_ids.add(tid)
        try:
            if not t.get_visible():
                continue
            alpha = t.get_alpha()
            if alpha is not None and float(alpha) <= 0.0:
                continue
            ax = getattr(t, "axes", None)
            if ax is not None and not ax.get_visible():
                continue
            raw = t.get_text()
            if not isinstance(raw, str) or not raw.strip():
                continue
            bbox = t.get_window_extent(renderer=renderer) if renderer is not None else t.get_window_extent()
            if bbox is None or bbox.width <= 0 or bbox.height <= 0:
                continue
            role = _classify_text_role(t, fig)
            fontsize = float(t.get_fontsize())
            text_items.append(
                {
                    "artist": t,
                    "text": raw,
                    "snippet": _short(raw),
                    "role": role,
                    "fontsize_pt": round(fontsize, 2),
                    "bbox": bbox,
                }
            )
        except Exception:
            continue

    # 2. Text clipping & annotation arrow bounds against figure canvas
    for item in text_items:
        bbox = item["bbox"]
        overflow_px = {
            "left": max(0.0, float(fig_bbox.x0 - bbox.x0)),
            "right": max(0.0, float(bbox.x1 - fig_bbox.x1)),
            "bottom": max(0.0, float(fig_bbox.y0 - bbox.y0)),
            "top": max(0.0, float(bbox.y1 - fig_bbox.y1)),
        }
        worst_edge = max(overflow_px, key=overflow_px.get)
        max_over_px = overflow_px[worst_edge]
        max_over_pt = _px_to_pt(max_over_px, dpi)
        if max_over_pt > 0.5:
            sev = "ERROR" if max_over_pt >= 2.0 else "WARNING"
            findings.append(
                _finding(
                    "geo.text_clipped",
                    sev,
                    f"Text ({item['role']}) clipped at {worst_edge} edge by {max_over_pt:.1f} pt: '{item['snippet']}'",
                    location={"role": item["role"], "edge": worst_edge, "bbox_px": _bbox_dict(bbox)},
                    metrics={"overflow_pt": round(max_over_pt, 2), "overflow_mm": round(_px_to_mm(max_over_px, dpi), 2)},
                )
            )

        # Annotation arrow check
        art = item["artist"]
        if isinstance(art, mpl.text.Annotation) and art.arrow_patch is not None:
            try:
                if art.arrow_patch.get_visible():
                    abbox = art.arrow_patch.get_window_extent(renderer=renderer) if renderer is not None else art.arrow_patch.get_window_extent()
                    if abbox is not None:
                        a_over = max(
                            0.0,
                            float(fig_bbox.x0 - abbox.x0),
                            float(abbox.x1 - fig_bbox.x1),
                            float(fig_bbox.y0 - abbox.y0),
                            float(abbox.y1 - fig_bbox.y1),
                        )
                        a_over_pt = _px_to_pt(a_over, dpi)
                        if a_over_pt > 1.0:
                            findings.append(
                                _finding(
                                    "geo.arrow_clipped",
                                    "ERROR" if a_over_pt >= 2.5 else "WARNING",
                                    f"Annotation arrow for '{item['snippet']}' extends {a_over_pt:.1f} pt outside figure canvas",
                                    location={"role": "annotation_arrow", "bbox_px": _bbox_dict(abbox)},
                                    metrics={"overflow_pt": round(a_over_pt, 2)},
                                )
                            )
            except Exception:
                pass

    # 3. Minimum font size check
    for item in text_items:
        fs = item["fontsize_pt"]
        if fs < floor_pt - 0.05:
            sev = "ERROR" if fs < floor_pt - 1.0 or fs < 4.5 else "WARNING"
            findings.append(
                _finding(
                    "geo.font_too_small",
                    sev,
                    f"Font size {fs:.1f} pt ({item['role']}: '{item['snippet']}') is below {floor_pt:.1f} pt floor ({floor_source})",
                    location={"role": item["role"], "text": item["snippet"]},
                    metrics={"fontsize_pt": fs, "floor_pt": floor_pt, "floor_source": floor_source},
                )
            )

    # 4. Pairwise text-to-text collisions
    n_txt = len(text_items)
    for i in range(n_txt):
        ti = text_items[i]
        bi = ti["bbox"]
        for j in range(i + 1, n_txt):
            tj = text_items[j]
            bj = tj["bbox"]
            ox = min(float(bi.x1), float(bj.x1)) - max(float(bi.x0), float(bj.x0))
            if ox <= 0.0:
                continue
            oy = min(float(bi.y1), float(bj.y1)) - max(float(bi.y0), float(bj.y0))
            if oy <= 0.0:
                continue
            ox_pt = _px_to_pt(ox, dpi)
            oy_pt = _px_to_pt(oy, dpi)
            if ox_pt < 0.75 or oy_pt < 0.75:
                continue
            area_i = float(bi.width * bi.height)
            area_j = float(bj.width * bj.height)
            smaller = min(area_i, area_j)
            if smaller <= 0.0:
                continue
            inter = float(ox * oy)
            overlap_ratio = inter / smaller
            union = area_i + area_j - inter
            iou = inter / union if union > 0 else 0.0
            if overlap_ratio < 0.05:
                continue
            is_severe = overlap_ratio >= max_text_overlap_ratio or (ox_pt >= 3.0 and oy_pt >= 3.0)
            sev = "ERROR" if is_severe else "WARNING"
            findings.append(
                _finding(
                    "geo.text_overlap",
                    sev,
                    f"Text overlap ({overlap_ratio * 100:.0f}% of smaller box): '{ti['snippet']}' ({ti['role']}) vs '{tj['snippet']}' ({tj['role']})",
                    location={
                        "texts": [ti["snippet"], tj["snippet"]],
                        "roles": [ti["role"], tj["role"]],
                        "bboxes_px": [_bbox_dict(bi), _bbox_dict(bj)],
                    },
                    metrics={
                        "overlap_ratio": round(overlap_ratio, 3),
                        "iou": round(iou, 3),
                        "overlap_pt": [round(ox_pt, 2), round(oy_pt, 2)],
                    },
                )
            )

    # 5. Adjacent visible tick label crowding (non-overlapping but too tight)
    for ax_idx, ax in enumerate(getattr(fig, "axes", [])):
        if not ax.get_visible() or not getattr(ax, "axison", True):
            continue
        for axis_name, axis_obj, lim_fn in (("x", ax.xaxis, ax.get_xlim), ("y", ax.yaxis, ax.get_ylim)):
            if not axis_obj.get_visible():
                continue
            try:
                lo, hi = sorted(float(v) for v in lim_fn())
                span = max(abs(hi - lo), 1e-12)
                eps = span * 1e-6
                tick_boxes: list[tuple[str, Any]] = []
                for tick in axis_obj.get_major_ticks():
                    loc = float(tick.get_loc())
                    if not (tick.get_visible() and (lo - eps) <= loc <= (hi + eps)):
                        continue
                    for lab in (tick.label1, tick.label2):
                        if lab.get_visible() and str(lab.get_text()).strip() and id(lab) not in hidden_ids:
                            bb = lab.get_window_extent(renderer=renderer) if renderer is not None else lab.get_window_extent()
                            if bb is not None and bb.width > 0 and bb.height > 0:
                                tick_boxes.append((_short(lab.get_text(), 24), bb))
                if len(tick_boxes) < 2:
                    continue
                if axis_name == "x":
                    tick_boxes.sort(key=lambda item: float(item[1].x0))
                else:
                    tick_boxes.sort(key=lambda item: float(item[1].y0))
                for k in range(len(tick_boxes) - 1):
                    t1_str, b1 = tick_boxes[k]
                    t2_str, b2 = tick_boxes[k + 1]
                    if axis_name == "x":
                        # Check perpendicular y overlap before calling them crowded
                        perp_ov = min(float(b1.y1), float(b2.y1)) - max(float(b1.y0), float(b2.y0))
                        if perp_ov <= 0:
                            continue
                        gap_px = float(b2.x0 - b1.x1)
                    else:
                        perp_ov = min(float(b1.x1), float(b2.x1)) - max(float(b1.x0), float(b2.x0))
                        if perp_ov <= 0:
                            continue
                        gap_px = float(b2.y0 - b1.y1)
                    gap_mm = _px_to_mm(gap_px, dpi)
                    if 0.0 <= gap_mm < min_tick_gap_mm:
                        findings.append(
                            _finding(
                                "geo.tick_crowding",
                                "WARNING",
                                f"Adjacent {axis_name}-ticks '{t1_str}' and '{t2_str}' have tight gap ({gap_mm:.2f} mm < {min_tick_gap_mm:.2f} mm)",
                                location={"axes_index": ax_idx, "axis": axis_name, "ticks": [t1_str, t2_str]},
                                metrics={"gap_mm": round(gap_mm, 3), "min_tick_gap_mm": min_tick_gap_mm},
                            )
                        )
            except Exception:
                continue

    # 6. Legend clipping & legend vs plotted data collision risk
    legends_seen: set[int] = set()
    legends: list[tuple[Any, Any]] = []
    for ax in getattr(fig, "axes", []):
        leg = ax.get_legend()
        if leg is not None and id(leg) not in legends_seen:
            legends_seen.add(id(leg))
            legends.append((leg, ax))
    for leg in getattr(fig, "legends", []):
        if leg is not None and id(leg) not in legends_seen:
            legends_seen.add(id(leg))
            legends.append((leg, None))

    for leg_idx, (leg, owner_ax) in enumerate(legends):
        try:
            if not leg.get_visible():
                continue
            lb = leg.get_window_extent(renderer=renderer) if renderer is not None else leg.get_window_extent()
            if lb is None or lb.width <= 0 or lb.height <= 0:
                continue
        except Exception:
            continue

        # Check legend clipping outside figure canvas
        over_px = max(
            0.0,
            float(fig_bbox.x0 - lb.x0),
            float(lb.x1 - fig_bbox.x1),
            float(fig_bbox.y0 - lb.y0),
            float(lb.y1 - fig_bbox.y1),
        )
        over_pt = _px_to_pt(over_px, dpi)
        if over_pt > 0.5:
            findings.append(
                _finding(
                    "geo.legend_clipped",
                    "ERROR" if over_pt >= 2.0 else "WARNING",
                    f"Legend #{leg_idx + 1} extends {over_pt:.1f} pt outside figure canvas",
                    location={"legend_index": leg_idx, "bbox_px": _bbox_dict(lb)},
                    metrics={"overflow_pt": round(over_pt, 2)},
                )
            )

        # Check data occlusion inside candidate axes
        candidate_axes = [owner_ax] if owner_ax is not None else [a for a in fig.axes if a.get_visible()]
        for ax in candidate_axes:
            if ax is None or not ax.get_visible() or _is_colorbar_axes(ax):
                continue
            # Shrink legend box slightly (1 px) so tangent frame touches do not trigger
            lx0, ly0, lx1, ly1 = float(lb.x0) + 1.0, float(lb.y0) + 1.0, float(lb.x1) - 1.0, float(lb.y1) - 1.0
            if lx1 <= lx0 or ly1 <= ly0:
                continue

            # Lines
            for line in getattr(ax, "lines", []):
                try:
                    if not line.get_visible():
                        continue
                    xy = line.get_xydata()
                    if xy is None or len(xy) < 2:
                        continue
                    disp = line.get_transform().transform(np.asarray(xy, dtype=float))
                    dense = _densify_display_polyline(disp, step_px=4.0)
                    inside = (
                        (dense[:, 0] >= lx0)
                        & (dense[:, 0] <= lx1)
                        & (dense[:, 1] >= ly0)
                        & (dense[:, 1] <= ly1)
                    )
                    n_in = int(np.sum(inside))
                    if n_in > 0:
                        frac = n_in / max(len(dense), 1)
                        label = _short(line.get_label() or "line", 30)
                        sev = "ERROR" if (frac >= 0.15 or n_in >= 12) else "WARNING"
                        findings.append(
                            _finding(
                                "geo.legend_occludes_data",
                                sev,
                                f"Legend collides with line '{label}' ({n_in} sampled segment points inside legend box)",
                                location={"legend_index": leg_idx, "series": label, "legend_bbox_px": _bbox_dict(lb)},
                                metrics={"points_inside": n_in, "fraction": round(frac, 3)},
                            )
                        )
                except Exception:
                    continue

            # Bars / patches (exclude ax.patch background)
            for patch in getattr(ax, "patches", []):
                try:
                    if patch is ax.patch or not patch.get_visible():
                        continue
                    pb = patch.get_window_extent(renderer=renderer) if renderer is not None else patch.get_window_extent()
                    if pb is None or pb.width <= 0 or pb.height <= 0:
                        continue
                    ox = min(lx1, float(pb.x1)) - max(lx0, float(pb.x0))
                    oy = min(ly1, float(pb.y1)) - max(ly0, float(pb.y0))
                    if ox > 2.0 and oy > 2.0:
                        patch_area = float(pb.width * pb.height)
                        occ_ratio = float(ox * oy) / max(patch_area, 1.0)
                        if occ_ratio > 0.05:
                            sev = "ERROR" if occ_ratio >= 0.20 else "WARNING"
                            findings.append(
                                _finding(
                                    "geo.legend_occludes_patch",
                                    sev,
                                    f"Legend occludes {occ_ratio * 100:.0f}% of a bar/patch element",
                                    location={"legend_index": leg_idx, "patch_bbox_px": _bbox_dict(pb)},
                                    metrics={"occlusion_ratio": round(occ_ratio, 3)},
                                )
                            )
                            break  # one summary finding per legend/patch group avoids noise
                except Exception:
                    continue

            # Scatter PathCollection
            for col in getattr(ax, "collections", []):
                try:
                    if not col.get_visible():
                        continue
                    if isinstance(col, mpl.collections.PathCollection):
                        offsets = col.get_offsets()
                        if offsets is None or len(offsets) == 0:
                            continue
                        disp = col.get_offset_transform().transform(np.asarray(offsets, dtype=float))
                        inside = (
                            (disp[:, 0] >= lx0)
                            & (disp[:, 0] <= lx1)
                            & (disp[:, 1] >= ly0)
                            & (disp[:, 1] <= ly1)
                        )
                        n_in = int(np.sum(inside))
                        if n_in > 0:
                            frac = n_in / max(len(disp), 1)
                            sev = "ERROR" if (frac >= 0.25 or n_in >= 15) else "WARNING"
                            findings.append(
                                _finding(
                                    "geo.legend_occludes_scatter",
                                    sev,
                                    f"Legend covers {n_in}/{len(disp)} scatter points",
                                    location={"legend_index": leg_idx, "legend_bbox_px": _bbox_dict(lb)},
                                    metrics={"points_inside": n_in, "total_points": len(disp), "fraction": round(frac, 3)},
                                )
                            )
                except Exception:
                    continue

    # 7. Dense marker physical spacing (REVIEW only, never false-positive ERROR)
    for ax_idx, ax in enumerate(getattr(fig, "axes", [])):
        if not ax.get_visible() or _is_colorbar_axes(ax):
            continue
        for col_idx, col in enumerate(getattr(ax, "collections", [])):
            try:
                if not col.get_visible() or not isinstance(col, mpl.collections.PathCollection):
                    continue
                offsets = np.asarray(col.get_offsets(), dtype=float)
                if len(offsets) < 15:
                    continue
                alpha = col.get_alpha()
                alpha_val = 1.0 if alpha is None else float(np.mean(alpha))
                if alpha_val < 0.85:
                    continue
                disp = col.get_offset_transform().transform(offsets)
                disp = disp[np.all(np.isfinite(disp), axis=1)]
                if len(disp) < 15:
                    continue
                if len(disp) > 600:
                    idx = np.linspace(0, len(disp) - 1, 600, dtype=int)
                    disp = disp[idx]
                pts_mm = disp * (25.4 / max(dpi, 1.0))
                sizes = col.get_sizes()
                diam_pt = math.sqrt(float(np.median(sizes))) if len(sizes) > 0 else 6.0
                diam_mm = max(diam_pt * 25.4 / 72.0, 0.8)
                diff = pts_mm[:, None, :] - pts_mm[None, :, :]
                dists = np.hypot(diff[..., 0], diff[..., 1])
                np.fill_diagonal(dists, np.inf)
                nn = np.min(dists, axis=1)
                overlap_frac = float(np.mean(nn < 0.75 * diam_mm))
                if overlap_frac >= dense_marker_overlap_threshold:
                    findings.append(
                        _finding(
                            "geo.dense_markers",
                            "REVIEW",
                            f"Dense scatter cloud ({overlap_frac * 100:.0f}% of markers physically overlap at alpha={alpha_val:.2f}); verify readability or consider alpha/jitter/density plot if unintended",
                            location={"axes_index": ax_idx, "collection_index": col_idx},
                            metrics={
                                "overlap_fraction": round(overlap_frac, 3),
                                "marker_diam_mm": round(diam_mm, 2),
                                "alpha": round(alpha_val, 2),
                            },
                        )
                    )
            except Exception:
                continue

    # 8. Multi-panel baseline alignment check
    primary_axes: list[tuple[int, Any, Any]] = []
    for idx, ax in enumerate(getattr(fig, "axes", [])):
        if not ax.get_visible() or not getattr(ax, "axison", True) or _is_colorbar_axes(ax):
            continue
        try:
            ab = ax.get_window_extent(renderer=renderer) if renderer is not None else ax.get_window_extent()
            if ab is not None and ab.width > 0 and ab.height > 0:
                primary_axes.append((idx, ax, ab))
        except Exception:
            continue

    # Exclude small inset axes strictly nested inside a much larger parent axes
    filtered_axes: list[tuple[int, Any, Any]] = []
    for idx, ax, ab in primary_axes:
        is_inset = False
        for oidx, _oax, ob in primary_axes:
            if oidx == idx:
                continue
            if (
                ab.x0 >= ob.x0
                and ab.x1 <= ob.x1
                and ab.y0 >= ob.y0
                and ab.y1 <= ob.y1
                and ab.width < 0.55 * ob.width
                and ab.height < 0.55 * ob.height
            ):
                is_inset = True
                break
        if not is_inset:
            filtered_axes.append((idx, ax, ab))

    if len(filtered_axes) >= 2:
        # Row grouping
        row_groups: list[list[tuple[int, Any, Any]]] = []
        for item in sorted(filtered_axes, key=lambda x: -float(x[2].y0)):
            placed = False
            b = item[2]
            for grp in row_groups:
                ref = grp[0][2]
                ov_y = min(float(b.y1), float(ref.y1)) - max(float(b.y0), float(ref.y0))
                min_h = min(float(b.height), float(ref.height))
                if min_h > 0 and (ov_y / min_h) >= 0.5:
                    grp.append(item)
                    placed = True
                    break
            if not placed:
                row_groups.append([item])

        for r_idx, grp in enumerate(row_groups):
            if len(grp) < 2:
                continue
            y0_mm = [_px_to_mm(float(it[2].y0), dpi) for it in grp]
            y1_mm = [_px_to_mm(float(it[2].y1), dpi) for it in grp]
            spread_y0 = max(y0_mm) - min(y0_mm)
            spread_y1 = max(y1_mm) - min(y1_mm)
            if spread_y0 > max_panel_misalign_mm or spread_y1 > max_panel_misalign_mm:
                findings.append(
                    _finding(
                        "geo.panel_row_misaligned",
                        "WARNING",
                        f"Multi-panel row #{r_idx + 1} baselines misaligned (bottom spread={spread_y0:.2f} mm, top spread={spread_y1:.2f} mm > {max_panel_misalign_mm:.2f} mm)",
                        location={"row_index": r_idx, "axes_indices": [it[0] for it in grp]},
                        metrics={"bottom_spread_mm": round(spread_y0, 2), "top_spread_mm": round(spread_y1, 2)},
                    )
                )

        # Column grouping
        col_groups: list[list[tuple[int, Any, Any]]] = []
        for item in sorted(filtered_axes, key=lambda x: float(x[2].x0)):
            placed = False
            b = item[2]
            for grp in col_groups:
                ref = grp[0][2]
                ov_x = min(float(b.x1), float(ref.x1)) - max(float(b.x0), float(ref.x0))
                min_w = min(float(b.width), float(ref.width))
                if min_w > 0 and (ov_x / min_w) >= 0.5:
                    grp.append(item)
                    placed = True
                    break
            if not placed:
                col_groups.append([item])

        for c_idx, grp in enumerate(col_groups):
            if len(grp) < 2:
                continue
            x0_mm = [_px_to_mm(float(it[2].x0), dpi) for it in grp]
            spread_x0 = max(x0_mm) - min(x0_mm)
            if spread_x0 > max_panel_misalign_mm:
                findings.append(
                    _finding(
                        "geo.panel_col_misaligned",
                        "WARNING",
                        f"Multi-panel column #{c_idx + 1} left spines misaligned (spread={spread_x0:.2f} mm > {max_panel_misalign_mm:.2f} mm)",
                        location={"col_index": c_idx, "axes_indices": [it[0] for it in grp]},
                        metrics={"left_spread_mm": round(spread_x0, 2)},
                    )
                )

    return _summarize(
        findings,
        dpi=dpi,
        extra={
            "text_count": len(text_items),
            "axes_count": len(getattr(fig, "axes", [])),
            "primary_panel_count": len(filtered_axes),
            "floor_pt": floor_pt,
            "floor_source": floor_source,
        },
    )


def _summarize(
    findings: list[dict[str, Any]],
    *,
    dpi: float,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    out: dict[str, Any] = {
        "check": "geometry_check",
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "dpi": dpi,
        "findings": findings,
    }
    if extra:
        out.update(extra)
    return out
