"""Time-series anomaly detection & event-timeline visualization helpers.

Designed for multi-sensor / multivariate streaming anomaly detection:
- Shared-x multi-track timelines separating raw channels, anomaly score,
  detection threshold, ground-truth anomaly spans, rolling window length, and
  strictly causal train/test (data-visibility) split boundaries.
- Score distribution & threshold diagnostics (normal vs. anomalous density/ECDF
  with empirical TPR/FPR).
- Event-aligned residual/error profiles aligned to anomaly onset ``t - t_event``.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np
from scipy.stats import gaussian_kde

from ..colors import get_palette
from ..layout import add_zero_line, apply_clean_grid

__all__ = [
    "detect_contiguous_spans",
    "plot_multitrack_anomaly_timeline",
    "plot_score_distribution_threshold",
    "plot_event_aligned_profile",
]


def detect_contiguous_spans(
    time: Sequence[float],
    mask: Sequence[bool],
) -> list[tuple[float, float]]:
    """Convert a boolean time-series mask into ``[(t_start, t_end), ...]`` spans."""
    t = np.asarray(time, dtype=float)
    m = np.asarray(mask, dtype=bool)
    if t.size != m.size:
        raise ValueError(f"time ({t.size}) and mask ({m.size}) must have equal length.")
    if t.size == 0 or not np.any(m):
        return []
    edges = np.flatnonzero(np.diff(np.concatenate([[0], m.astype(int), [0]])))
    spans: list[tuple[float, float]] = []
    for i in range(0, len(edges), 2):
        s_idx = int(edges[i])
        e_idx = int(edges[i + 1] - 1)
        spans.append((float(t[s_idx]), float(t[e_idx])))
    return spans


def plot_multitrack_anomaly_timeline(
    axes: Sequence[Any],
    time: Sequence[float],
    channels: list[dict[str, Any]],
    score: Sequence[float],
    threshold: float,
    gt_mask: Optional[Sequence[bool]] = None,
    causal_boundary_t: Optional[float] = None,
    rolling_window_span: Optional[tuple[float, float]] = None,
    gt_color: str = "#C85A17",
    score_color: str = "#09699E",
    alert_color: str = "#B91C1C",
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Render a shared-x multi-track anomaly detection timeline.

    Parameters
    ----------
    axes:
        Sequence of ``len(channels) + 1`` vertically stacked Matplotlib Axes
        (top tracks for raw channels, bottom track for anomaly score).
    time:
        1D timestamp vector.
    channels:
        List of dicts ``{"name": str, "values": array, "unit": str, "color": str}``.
    score:
        1D anomaly score vector (same length as ``time``).
    threshold:
        Detection threshold drawn on the bottom track.
    gt_mask:
        Optional boolean ground-truth anomaly indicator.
    causal_boundary_t:
        Optional timestamp separating historical calibration/training window
        (left) from strictly causal online inference window (right).
    rolling_window_span:
        Optional ``(t_win_start, t_win_end)`` tuple illustrating the causal
        look-back rolling window width ``W`` (strictly to the left of evaluation).
    """
    n_ch = len(channels)
    if len(axes) != n_ch + 1:
        raise ValueError(f"Expected {n_ch + 1} axes, got {len(axes)}.")

    t = np.asarray(time, dtype=float)
    sc = np.asarray(score, dtype=float)
    palette = get_palette("scifig_v1", kind="categorical")
    gt_spans = detect_contiguous_spans(t, gt_mask) if gt_mask is not None else []
    pred_mask = sc >= float(threshold)
    pred_spans = detect_contiguous_spans(t, pred_mask)

    for idx, ch in enumerate(channels):
        ax = axes[idx]
        vals = np.asarray(ch["values"], dtype=float)
        c = ch.get("color", palette[idx % len(palette)])
        for t0, t1 in gt_spans:
            ax.axvspan(t0, t1, color=gt_color, alpha=0.14, lw=0, zorder=0.6)
        if causal_boundary_t is not None:
            ax.axvspan(
                float(t.min()), float(causal_boundary_t),
                color="#64748B", alpha=0.07, lw=0, zorder=0.4,
            )
            ax.axvline(
                float(causal_boundary_t), color="#475569", lw=1.0, ls="--", zorder=2.2
            )
        ax.plot(t, vals, color=c, lw=1.15, zorder=3.0)
        unit = f" ({ch['unit']})" if ch.get("unit") else ""
        ax.set_ylabel(f"{ch['name']}{unit}", labelpad=4)
        apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.45)
        ax.grid(False, axis="x")
        ax.set_xlim(float(t.min()), float(t.max()))
        ax.tick_params(axis="x", labelbottom=False)

    # Bottom track: anomaly score + threshold + rolling causal window indicator
    ax_s = axes[-1]
    for t0, t1 in gt_spans:
        ax_s.axvspan(t0, t1, color=gt_color, alpha=0.14, lw=0, zorder=0.6)
    if causal_boundary_t is not None:
        ax_s.axvspan(
            float(t.min()), float(causal_boundary_t),
            color="#64748B", alpha=0.07, lw=0, zorder=0.4,
        )
        ax_s.axvline(
            float(causal_boundary_t), color="#475569", lw=1.0, ls="--", zorder=2.2
        )

    ax_s.plot(t, sc, color=score_color, lw=1.2, zorder=3.0)
    ax_s.axhline(float(threshold), color=alert_color, lw=1.0, ls="--", zorder=3.4)
    ax_s.fill_between(
        t,
        float(threshold),
        sc,
        where=pred_mask,
        color=alert_color,
        alpha=0.22,
        interpolate=True,
        zorder=2.5,
    )

    if rolling_window_span is not None:
        w0, w1 = float(rolling_window_span[0]), float(rolling_window_span[1])
        ymax = float(np.nanmax(sc))
        y_bar = ymax * 0.90
        ax_s.annotate(
            "",
            xy=(w1, y_bar),
            xytext=(w0, y_bar),
            arrowprops=dict(arrowstyle="<->", color="#1F2937", lw=0.9),
            zorder=5.0,
        )
        win_lbl = (
            f"因果滑动窗 W={w1 - w0:g}" if use_chinese else f"Causal window W={w1 - w0:g}"
        )
        ax_s.text(
            0.5 * (w0 + w1),
            y_bar + 0.05 * ymax,
            win_lbl,
            ha="center",
            va="bottom",
            fontsize=6.5,
            color="#1F2937",
            zorder=5.2,
        )

    ax_s.set_xlim(float(t.min()), float(t.max()))
    apply_clean_grid(ax_s, axis="y", color="#E2E8F0", lw=0.45)
    ax_s.grid(False, axis="x")

    # Compute online point-wise metrics strictly after causal boundary (if given)
    eval_mask = (t >= float(causal_boundary_t)) if causal_boundary_t is not None else np.ones_like(t, dtype=bool)
    metrics: dict[str, Any] = {
        "n_gt_spans": len(gt_spans),
        "n_pred_spans": len(pred_spans),
        "threshold": float(threshold),
    }
    if gt_mask is not None:
        gt = np.asarray(gt_mask, dtype=bool) & eval_mask
        pr = pred_mask & eval_mask
        tp = int(np.sum(gt & pr))
        fp = int(np.sum((~gt) & pr & eval_mask))
        fn = int(np.sum(gt & (~pr)))
        prec = float(tp / max(tp + fp, 1))
        rec = float(tp / max(tp + fn, 1))
        f1 = float(2.0 * prec * rec / max(prec + rec, 1e-12))
        metrics.update(
            {
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
            }
        )
    return metrics


def plot_score_distribution_threshold(
    ax: Any,
    normal_scores: Sequence[float],
    anomaly_scores: Sequence[float],
    threshold: float,
    use_chinese: bool = False,
) -> dict[str, float]:
    """Plot KDE distributions of normal vs. anomalous scores with threshold."""
    norm = np.asarray(normal_scores, dtype=float)
    anom = np.asarray(anomaly_scores, dtype=float)
    norm = norm[np.isfinite(norm)]
    anom = anom[np.isfinite(anom)]

    lo = float(min(norm.min(), anom.min()))
    hi = float(max(norm.max(), anom.max()))
    grid = np.linspace(lo, hi, 240)

    kde_n = gaussian_kde(norm)(grid)
    kde_a = gaussian_kde(anom)(grid)

    lbl_n = "正常样本" if use_chinese else "Normal"
    lbl_a = "异常样本" if use_chinese else "Anomaly"
    lbl_t = f"阈值 τ={threshold:.2f}" if use_chinese else f"Threshold τ={threshold:.2f}"

    ax.fill_between(grid, 0.0, kde_n, color="#09699E", alpha=0.22, lw=0)
    ax.plot(grid, kde_n, color="#09699E", lw=1.25, label=lbl_n)
    ax.fill_between(grid, 0.0, kde_a, color="#C85A17", alpha=0.22, lw=0)
    ax.plot(grid, kde_a, color="#C85A17", lw=1.25, ls="--", label=lbl_a)
    ax.axvline(float(threshold), color="#B91C1C", lw=1.1, ls=":", label=lbl_t)

    fpr = float(np.mean(norm >= threshold))
    tpr = float(np.mean(anom >= threshold))
    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.45)
    ax.grid(False, axis="x")
    return {"tpr": round(tpr, 4), "fpr": round(fpr, 4)}


def plot_event_aligned_profile(
    ax: Any,
    time: Sequence[float],
    signal: Sequence[float],
    event_times: Sequence[float],
    pre_window: float,
    post_window: float,
    n_grid: int = 120,
    color: str = "#09699E",
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Align a signal to multiple event onsets and plot median + IQR envelope."""
    t = np.asarray(time, dtype=float)
    y = np.asarray(signal, dtype=float)
    rel_grid = np.linspace(-abs(float(pre_window)), abs(float(post_window)), int(n_grid))
    aligned: list[np.ndarray] = []

    for ev_t in event_times:
        target_t = float(ev_t) + rel_grid
        if target_t[0] >= t.min() and target_t[-1] <= t.max():
            aligned.append(np.interp(target_t, t, y))

    if not aligned:
        raise ValueError("No events fall fully within the requested pre/post window.")

    mat = np.vstack(aligned)
    med = np.median(mat, axis=0)
    q25 = np.percentile(mat, 25, axis=0)
    q75 = np.percentile(mat, 75, axis=0)

    for row in mat:
        ax.plot(rel_grid, row, color=color, lw=0.6, alpha=0.22, zorder=1.5)
    iqr_lbl = f"四分位区间 IQR (n={len(aligned)})" if use_chinese else f"IQR (n={len(aligned)})"
    med_lbl = "事件对齐中位数" if use_chinese else "Event-aligned median"
    ax.fill_between(rel_grid, q25, q75, color=color, alpha=0.20, lw=0, zorder=2.0, label=iqr_lbl)
    ax.plot(rel_grid, med, color=color, lw=1.45, zorder=3.5, label=med_lbl)
    add_zero_line(ax, orientation="v", color="#B91C1C", lw=0.95)
    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.45)
    ax.grid(False, axis="x")
    return {"n_events_used": len(aligned), "peak_median": round(float(np.max(med)), 4)}
