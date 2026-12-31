"""Federated learning visualization helpers for SciFig Classic.

Provides publication-ready helpers for:
- Multi-seed convergence aggregation (mean + 95% bootstrap CI or ±1 SD) with
  explicit seed count ``S`` and client participation rate ``C``.
- Client fairness diagnostics: worst-10% client accuracy, P10/median/P90
  quantiles, and Jain's fairness index.
- Dirichlet Non-IID client-by-class sample distribution heatmaps.
- Cumulative uplink communication volume (MB) vs. test accuracy curves with
  target-accuracy crossing callouts.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np
import pandas as pd

from ..colors import get_palette
from ..layout import apply_clean_grid
from ..stats import bootstrap_ci

__all__ = [
    "compute_jains_fairness",
    "worst_k_percent_mean",
    "summarize_fl_seeds",
    "plot_fl_convergence_with_fairness",
    "plot_dirichlet_non_iid",
    "plot_comm_cost_accuracy",
]


def compute_jains_fairness(values: Sequence[float]) -> float:
    """Compute Jain's fairness index ``(sum x)^2 / (N * sum x^2)`` in ``[1/N, 1]``."""
    arr = np.asarray(values, dtype=float).ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ValueError("values must contain at least one finite number.")
    denom = float(arr.size * np.sum(arr**2))
    if denom <= 0.0:
        return 0.0
    return float((np.sum(arr) ** 2) / denom)


def worst_k_percent_mean(values: Sequence[float], fraction: float = 0.10) -> float:
    """Return mean of the worst ``fraction`` (default 10%) client accuracies."""
    arr = np.sort(np.asarray(values, dtype=float).ravel())
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ValueError("values must contain at least one finite number.")
    frac = float(fraction)
    if not (0.0 < frac <= 1.0):
        raise ValueError(f"fraction must be in (0, 1], got {fraction!r}.")
    k = max(1, int(np.ceil(arr.size * frac)))
    return float(np.mean(arr[:k]))


def summarize_fl_seeds(
    df: pd.DataFrame,
    round_col: str = "round",
    value_col: str = "accuracy",
    group_col: str = "method",
    ci: float = 0.95,
    n_boot: int = 800,
    seed: int = 42,
) -> pd.DataFrame:
    """Aggregate multi-seed FL metrics into mean, SD, and bootstrap CI."""
    rows: list[dict[str, Any]] = []
    for (grp, rnd), sub in df.groupby([group_col, round_col], sort=True):
        vals = pd.to_numeric(sub[value_col], errors="coerce").dropna().to_numpy(float)
        if vals.size == 0:
            continue
        mean_v = float(np.mean(vals))
        sd_v = float(np.std(vals, ddof=1)) if vals.size > 1 else 0.0
        if vals.size >= 3:
            _est, ci_lo, ci_hi = bootstrap_ci(
                vals, n_resamples=n_boot, ci=ci, seed=seed
            )
        else:
            ci_lo, ci_hi = mean_v - sd_v, mean_v + sd_v
        rows.append(
            {
                group_col: grp,
                round_col: float(rnd),
                "n_seeds": int(vals.size),
                "mean": mean_v,
                "sd": sd_v,
                "ci_low": ci_lo,
                "ci_high": ci_hi,
            }
        )
    return pd.DataFrame(rows)


def plot_fl_convergence_with_fairness(
    ax_conv: Any,
    ax_fair: Any,
    conv_summary: pd.DataFrame,
    client_accs: dict[str, Sequence[float]],
    participation_rate: Optional[float] = None,
    round_col: str = "round",
    group_col: str = "method",
    band: str = "ci",
    colors: Optional[dict[str, str]] = None,
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Plot paired FL convergence (left) and client fairness distribution (right).

    Explicitly reports worst-10% client accuracy and Jain's fairness index
    alongside multi-seed global test accuracy.
    """
    palette = get_palette("scifig_v1", kind="categorical")
    linestyles = ["-", "--", "-.", ":"]
    methods = list(dict.fromkeys(conv_summary[group_col].tolist()))

    final_stats: dict[str, dict[str, float]] = {}
    for idx, method in enumerate(methods):
        sub = conv_summary[conv_summary[group_col] == method].sort_values(round_col)
        r = sub[round_col].to_numpy(float)
        m = sub["mean"].to_numpy(float)
        lo = sub["ci_low"].to_numpy(float) if band == "ci" else m - sub["sd"].to_numpy(float)
        hi = sub["ci_high"].to_numpy(float) if band == "ci" else m + sub["sd"].to_numpy(float)
        c = (colors or {}).get(method, palette[idx % len(palette)])
        ls = linestyles[idx % len(linestyles)]
        ax_conv.fill_between(r, lo, hi, color=c, alpha=0.16, lw=0, zorder=1.2)
        ax_conv.plot(r, m, color=c, ls=ls, lw=1.4, zorder=3.0, label=method)
        final_stats[method] = {"final_mean": round(float(m[-1]), 3)}

    apply_clean_grid(ax_conv, axis="y", color="#E2E8F0", lw=0.5)
    ax_conv.grid(False, axis="x")
    if participation_rate is not None:
        p_txt = (
            f"参与率 C = {participation_rate:.2f}"
            if use_chinese
            else f"Participation C = {participation_rate:.2f}"
        )
        ax_conv.text(
            0.98, 0.06, p_txt, transform=ax_conv.transAxes,
            ha="right", va="bottom", fontsize=6.8, color="#374151",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#D1D5DB", alpha=0.9),
        )

    # Right panel: per-client accuracy strip + P10/median/P90 + worst-10% callout
    rng = np.random.default_rng(7)
    fair_methods = [m for m in methods if m in client_accs] or list(client_accs.keys())
    fairness_report: dict[str, dict[str, float]] = {}

    for idx, method in enumerate(fair_methods):
        vals = np.asarray(client_accs[method], dtype=float)
        c = (colors or {}).get(method, palette[idx % len(palette)])
        jitter = rng.uniform(-0.16, 0.16, size=vals.size)
        ax_fair.scatter(
            np.full(vals.size, float(idx)) + jitter,
            vals,
            s=12,
            color=c,
            alpha=0.45,
            edgecolors="none",
            zorder=2.0,
        )
        p10, med, p90 = [float(q) for q in np.percentile(vals, [10, 50, 90])]
        w10 = worst_k_percent_mean(vals, 0.10)
        jain = compute_jains_fairness(vals)
        ax_fair.plot([idx, idx], [p10, p90], color=c, lw=1.6, zorder=3.0)
        ax_fair.scatter([idx], [med], s=32, color="white", edgecolors=c, lw=1.3, zorder=4.0)
        ax_fair.scatter([idx], [w10], s=26, marker="v", color=c, edgecolors="white", lw=0.4, zorder=4.2)
        fairness_report[method] = {
            "median": round(med, 3),
            "p10": round(p10, 3),
            "p90": round(p90, 3),
            "worst_10pct_mean": round(w10, 3),
            "jains_index": round(jain, 4),
        }

    ax_fair.set_xticks(range(len(fair_methods)))
    ax_fair.set_xticklabels(fair_methods)
    apply_clean_grid(ax_fair, axis="y", color="#E2E8F0", lw=0.5)
    ax_fair.grid(False, axis="x")
    return {"convergence": final_stats, "fairness": fairness_report}


def plot_dirichlet_non_iid(
    ax: Any,
    count_matrix: np.ndarray,
    alpha_value: Optional[float] = None,
    cmap: str = "viridis",
    show_values: bool = False,
    cbar_label: Optional[str] = None,
) -> Any:
    """Plot a client-by-class Dirichlet Non-IID sample count heatmap."""
    mat = np.asarray(count_matrix, dtype=float)
    if mat.ndim != 2:
        raise ValueError(f"Expected 2D matrix (n_clients, n_classes), got {mat.shape}.")
    im = ax.imshow(mat, aspect="auto", cmap=cmap, interpolation="nearest")
    ax.set_xlabel("Class ID")
    ax.set_ylabel("Client ID")
    if alpha_value is not None:
        ax.set_title(f"Dirichlet α = {alpha_value:g}")
    if show_values and mat.size <= 160:
        vmax = float(np.nanmax(mat)) if mat.size else 1.0
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                val = mat[i, j]
                txt_c = "white" if val < 0.55 * vmax else "#111827"
                ax.text(j, i, f"{int(round(val))}", ha="center", va="center", fontsize=6.0, color=txt_c)
    if cbar_label:
        cbar = ax.figure.colorbar(im, ax=ax, pad=0.02, fraction=0.045)
        cbar.set_label(cbar_label)
    return im


def plot_comm_cost_accuracy(
    ax: Any,
    curves: dict[str, tuple[Sequence[float], Sequence[float]]],
    target_accuracy: Optional[float] = None,
    colors: Optional[dict[str, str]] = None,
    use_chinese: bool = False,
) -> dict[str, Optional[float]]:
    """Plot cumulative uplink communication cost (MB) vs. test accuracy."""
    palette = get_palette("scifig_v1", kind="categorical")
    linestyles = ["-", "--", "-.", ":"]
    cost_to_target: dict[str, Optional[float]] = {}

    for idx, (name, (mb_seq, acc_seq)) in enumerate(curves.items()):
        mb = np.asarray(mb_seq, dtype=float)
        acc = np.asarray(acc_seq, dtype=float)
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ls = linestyles[idx % len(linestyles)]
        ax.plot(mb, acc, color=c, ls=ls, lw=1.4, label=name, zorder=3.0)

        crossing: Optional[float] = None
        if target_accuracy is not None:
            above = np.flatnonzero(acc >= float(target_accuracy))
            if above.size > 0:
                k = int(above[0])
                if k == 0:
                    crossing = float(mb[0])
                else:
                    a0, a1 = float(acc[k - 1]), float(acc[k])
                    m0, m1 = float(mb[k - 1]), float(mb[k])
                    frac = (float(target_accuracy) - a0) / max(a1 - a0, 1e-12)
                    crossing = float(m0 + np.clip(frac, 0.0, 1.0) * (m1 - m0))
                ax.scatter(
                    [crossing], [float(target_accuracy)],
                    s=28, color=c, edgecolors="white", lw=0.7, zorder=4.5,
                )
        cost_to_target[name] = round(crossing, 2) if crossing is not None else None

    if target_accuracy is not None:
        lbl = (
            f"目标精度 {target_accuracy:g}%"
            if use_chinese
            else f"Target accuracy {target_accuracy:g}%"
        )
        ax.axhline(float(target_accuracy), color="#6B7280", ls=":", lw=0.9, zorder=1.5, label=lbl)

    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.5)
    ax.grid(False, axis="x")
    return cost_to_target
