"""Kalman-family consistency, covariance ellipse/ellipsoid, and uncertainty helpers.

Scientific rigor guarantees (Bar-Shalom, Li & Kirubarajan, 2001):
- Averaged NEES/NIS over ``M = n_runs`` independent Monte Carlo runs with state
  or measurement dimension ``dim`` follows ``chi2(df = M * dim) / M`` under a
  consistent linear-Gaussian filter. Two-sided confidence bounds are computed
  **exclusively** via ``scipy.stats.chi2.ppf([alpha / 2, 1 - alpha / 2],
  df=n_runs * dim) / n_runs`` — never heuristic normal approximations.
- Model covariance intervals (``±k * sqrt(P)``), single-run estimation errors,
  and cross-Monte-Carlo empirical spreads (or mean CIs) are **strictly separated**
  in both API signatures and legend/annotation labels.
- 2D covariance error ellipses use exact eigendecomposition of symmetric PSD
  ``2x2`` covariance matrices scaled by ``sqrt(chi2.ppf(confidence, df=2))``.
- 3D covariance error ellipsoids use exact eigendecomposition of symmetric PSD
  ``3x3`` covariance matrices scaled by ``sqrt(chi2.ppf(confidence, df=3))``.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np
from matplotlib.patches import Ellipse
from scipy.stats import chi2

from ..colors import get_palette
from ..layout import add_zero_line, apply_clean_grid

__all__ = [
    "chi2_consistency_bounds",
    "compute_nees",
    "compute_nis",
    "innovation_acf",
    "plot_nees_nis",
    "plot_innovation_acf",
    "plot_error_ellipse",
    "plot_error_ellipsoid",
    "plot_3d_shadow_projection",
    "plot_covariance_vs_empirical_spread",
]


def chi2_consistency_bounds(
    dim: int,
    n_runs: int = 1,
    confidence: float = 0.95,
) -> dict[str, float]:
    """Compute exact two-sided χ² acceptance bounds for (averaged) NEES/NIS.

    Under consistency, ``M`` independent runs of a ``dim``-dimensional
    quadratic form satisfy ``M * bar_epsilon ~ chi2(df = M * dim)``, so the
    two-sided ``confidence`` interval for ``bar_epsilon`` is:

    ``[chi2.ppf(alpha/2, M*dim) / M,  chi2.ppf(1 - alpha/2, M*dim) / M]``.
    """
    dim_i = int(dim)
    m_i = int(n_runs)
    conf = float(confidence)
    if dim_i < 1:
        raise ValueError(f"dim must be >= 1, got {dim!r}.")
    if m_i < 1:
        raise ValueError(f"n_runs must be >= 1, got {n_runs!r}.")
    if not (0.0 < conf < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence!r}.")

    alpha = 1.0 - conf
    df = m_i * dim_i
    lo, hi = chi2.ppf([alpha / 2.0, 1.0 - alpha / 2.0], df=df) / float(m_i)
    return {
        "dim": float(dim_i),
        "n_runs": float(m_i),
        "df": float(df),
        "confidence": conf,
        "expected": float(dim_i),
        "lower": float(lo),
        "upper": float(hi),
    }


def compute_nees(
    errors: np.ndarray,
    covariances: np.ndarray,
    jitter: float = 1e-12,
) -> np.ndarray:
    """Compute Normalized Estimation Error Squared ``e^T P^{-1} e``.

    Supports shapes ``(T, d)`` & ``(T, d, d)`` for a single run, or
    ``(M, T, d)`` & ``(M, T, d, d)`` for ``M`` Monte Carlo runs.
    """
    e = np.asarray(errors, dtype=float)
    P = np.asarray(covariances, dtype=float)
    if e.ndim == 2 and P.ndim == 3:
        d = e.shape[-1]
        reg = np.eye(d)[None, :, :] * float(jitter)
        sol = np.linalg.solve(P + reg, e[..., None])[..., 0]
        return np.einsum("ti,ti->t", e, sol)
    if e.ndim == 3 and P.ndim == 4:
        d = e.shape[-1]
        reg = np.eye(d)[None, None, :, :] * float(jitter)
        sol = np.linalg.solve(P + reg, e[..., None])[..., 0]
        return np.einsum("mti,mti->mt", e, sol)
    raise ValueError(
        f"Incompatible shapes for NEES: errors={e.shape}, covariances={P.shape}."
    )


def compute_nis(
    innovations: np.ndarray,
    innovation_covs: np.ndarray,
    jitter: float = 1e-12,
) -> np.ndarray:
    """Compute Normalized Innovation Squared ``nu^T S^{-1} nu``."""
    return compute_nees(innovations, innovation_covs, jitter=jitter)


def innovation_acf(
    innovations: np.ndarray,
    max_lag: int = 15,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Compute sample autocorrelation function (ACF) of a 1D innovation series.

    Returns ``(lags, acf_values, bartlett_95_bound)`` where lags are
    ``1 .. max_lag`` and ``bartlett_95_bound = 1.96 / sqrt(N)`` is the
    two-sided 95% white-noise threshold.
    """
    x = np.asarray(innovations, dtype=float).ravel()
    x = x[np.isfinite(x)]
    n = int(x.size)
    if n < 4:
        raise ValueError("Need at least 4 finite innovation samples for ACF.")
    k_max = min(int(max_lag), n - 2)
    centered = x - float(np.mean(x))
    denom = float(np.dot(centered, centered))
    lags = np.arange(1, k_max + 1, dtype=int)
    if denom <= 0.0:
        acf = np.zeros_like(lags, dtype=float)
    else:
        acf = np.array(
            [float(np.dot(centered[:-k], centered[k:]) / denom) for k in lags],
            dtype=float,
        )
    bound = float(1.96 / np.sqrt(n))
    return lags, acf, bound


def plot_nees_nis(
    ax: Any,
    time: Sequence[float],
    series_map: dict[str, Sequence[float]],
    dim: int,
    n_runs: int = 1,
    confidence: float = 0.95,
    metric: str = "NEES",
    colors: Optional[dict[str, str]] = None,
    linestyles: Optional[dict[str, Any]] = None,
    band_color: str = "#1B8A6B",
    show_expected: bool = True,
    show_annotation: bool = True,
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Plot time-indexed (averaged) NEES or NIS with exact χ² 95% bounds.

    Parameters
    ----------
    ax:
        Target Matplotlib Axes.
    time:
        1D time vector.
    series_map:
        Mapping ``{filter_name: values_1d}`` of averaged NEES/NIS values across
        ``n_runs`` Monte Carlo runs (or single run if ``n_runs == 1``).
    dim:
        State dimension (for NEES) or measurement dimension (for NIS).
    n_runs:
        Number of independent Monte Carlo runs ``M`` averaged at each step.
    confidence:
        Two-sided confidence level (default 0.95).
    metric:
        ``"NEES"`` or ``"NIS"``.
    """
    t = np.asarray(time, dtype=float)
    bounds = chi2_consistency_bounds(dim=dim, n_runs=n_runs, confidence=confidence)
    lo, hi, exp_val = bounds["lower"], bounds["upper"], bounds["expected"]
    df = int(bounds["df"])
    pct = int(round(confidence * 100))

    palette = get_palette("scifig_v1", kind="categorical")
    default_ls = ["-", "--", "-.", ":"]

    band_label = (
        f"{pct}% χ² 接受区"
        if use_chinese
        else f"{pct}% χ² region"
    )
    ax.axhspan(lo, hi, color=band_color, alpha=0.13, lw=0, zorder=0.8, label=band_label)
    ax.axhline(lo, color=band_color, lw=0.85, ls="--", alpha=0.85, zorder=1.4)
    ax.axhline(hi, color=band_color, lw=0.85, ls="--", alpha=0.85, zorder=1.4)
    if show_expected:
        exp_lbl = (
            f"期望值 E[{metric}] = {dim}"
            if use_chinese
            else f"Expected E[{metric}] = {dim}"
        )
        ax.axhline(exp_val, color="#4B5563", lw=0.85, ls=":", zorder=1.5, label=exp_lbl)

    in_bound_rates: dict[str, float] = {}
    mean_vals: dict[str, float] = {}
    for idx, (name, raw_vals) in enumerate(series_map.items()):
        vals = np.asarray(raw_vals, dtype=float)
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ls = (linestyles or {}).get(name, default_ls[idx % len(default_ls)])
        in_rate = float(np.mean((vals >= lo) & (vals <= hi)) * 100.0)
        in_bound_rates[name] = round(in_rate, 2)
        mean_vals[name] = round(float(np.mean(vals)), 3)
        ax.plot(
            t,
            vals,
            color=c,
            linestyle=ls,
            linewidth=1.25 if idx == 0 else 1.1,
            zorder=3.0 + 0.1 * idx,
            label=f"{name} ({in_rate:.1f}%)",
        )

    ax.set_xlim(float(t.min()), float(t.max()))
    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.5)
    ax.grid(False, axis="x")

    if show_annotation:
        meta_txt = (
            f"M={n_runs}, d={dim}, df={df}\n{pct}% χ²/M: [{lo:.2f}, {hi:.2f}]"
            if use_chinese
            else f"M={n_runs}, d={dim}, df={df}\n{pct}% χ²/M: [{lo:.2f}, {hi:.2f}]"
        )
        ax.text(
            0.985,
            0.965,
            meta_txt,
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=6.3,
            color="#1F2937",
            bbox=dict(
                boxstyle="round,pad=0.26",
                facecolor="white",
                edgecolor="#D1D5DB",
                alpha=0.92,
            ),
            zorder=7,
        )

    return {
        "bounds": bounds,
        "in_bound_pct": in_bound_rates,
        "mean_values": mean_vals,
    }


def plot_innovation_acf(
    ax: Any,
    lags: Sequence[int],
    acf_map: dict[str, Sequence[float]],
    n_samples: int,
    colors: Optional[dict[str, str]] = None,
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Plot innovation autocorrelation function (ACF) with 95% whiteness band."""
    lag_arr = np.asarray(lags, dtype=float)
    bound = float(1.96 / np.sqrt(max(int(n_samples), 1)))
    palette = get_palette("scifig_v1", kind="categorical")

    band_lbl = (
        f"95% 白噪声界 ±{bound:.3f} (N={n_samples})"
        if use_chinese
        else f"95% white-noise bound ±{bound:.3f} (N={n_samples})"
    )
    ax.axhspan(-bound, bound, color="#1B8A6B", alpha=0.12, lw=0, zorder=0.8, label=band_lbl)
    ax.axhline(bound, color="#1B8A6B", lw=0.8, ls="--", zorder=1.3)
    ax.axhline(-bound, color="#1B8A6B", lw=0.8, ls="--", zorder=1.3)
    add_zero_line(ax, orientation="h", color="#6B7280", lw=0.7)

    names = list(acf_map.keys())
    k_series = max(len(names), 1)
    width = min(0.34, 0.72 / k_series)
    exceed_counts: dict[str, int] = {}

    for idx, name in enumerate(names):
        vals = np.asarray(acf_map[name], dtype=float)
        offset = (idx - 0.5 * (k_series - 1)) * width
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ax.bar(
            lag_arr + offset,
            vals,
            width=width * 0.88,
            color=c,
            alpha=0.86,
            edgecolor="none",
            zorder=3.0,
            label=name,
        )
        exceed_counts[name] = int(np.sum(np.abs(vals) > bound))

    ax.set_xticks(lag_arr.astype(int))
    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.5)
    ax.grid(False, axis="x")
    return {"whiteness_bound_95": round(bound, 4), "exceed_lags": exceed_counts}


def plot_error_ellipse(
    ax: Any,
    mean_xy: Sequence[float],
    cov_2x2: np.ndarray,
    confidence: float = 0.95,
    edgecolor: str = "#09699E",
    facecolor: str = "#09699E",
    alpha: float = 0.16,
    lw: float = 1.1,
    linestyle: str = "-",
    show_center: bool = True,
    label: Optional[str] = None,
    zorder: float = 3.0,
) -> dict[str, Any]:
    """Draw an exact 2D Gaussian covariance error ellipse via eigendecomposition.

    Semi-axes equal ``sqrt(lambda_i * chi2.ppf(confidence, df=2))``.
    Requires symmetric positive semi-definite ``cov_2x2``.
    """
    mu = np.asarray(mean_xy, dtype=float).ravel()
    cov = np.asarray(cov_2x2, dtype=float)
    if mu.size != 2 or cov.shape != (2, 2):
        raise ValueError(f"Expected mean_xy len=2 and cov_2x2 (2,2), got {mu.shape}, {cov.shape}.")
    cov_sym = 0.5 * (cov + cov.T)
    eigvals, eigvecs = np.linalg.eigh(cov_sym)
    eigvals = np.maximum(eigvals, 0.0)
    order = np.argsort(eigvals)[::-1]
    eigvals = eigvals[order]
    eigvecs = eigvecs[:, order]

    chi2_scale = float(np.sqrt(chi2.ppf(float(confidence), df=2)))
    semi_major = float(chi2_scale * np.sqrt(eigvals[0]))
    semi_minor = float(chi2_scale * np.sqrt(eigvals[1]))
    angle_deg = float(np.degrees(np.arctan2(eigvecs[1, 0], eigvecs[0, 0])))

    patch = Ellipse(
        xy=(float(mu[0]), float(mu[1])),
        width=2.0 * semi_major,
        height=2.0 * semi_minor,
        angle=angle_deg,
        edgecolor=edgecolor,
        facecolor=facecolor,
        linewidth=lw,
        linestyle=linestyle,
        alpha=alpha,
        zorder=zorder,
    )
    ax.add_patch(patch)
    # Crisp un-faded perimeter so ellipse boundary stays sharp at 600 DPI
    outline = Ellipse(
        xy=(float(mu[0]), float(mu[1])),
        width=2.0 * semi_major,
        height=2.0 * semi_minor,
        angle=angle_deg,
        edgecolor=edgecolor,
        facecolor="none",
        linewidth=lw,
        linestyle=linestyle,
        alpha=0.92,
        zorder=zorder + 0.1,
        label=label,
    )
    ax.add_patch(outline)
    if show_center:
        ax.scatter(
            [float(mu[0])],
            [float(mu[1])],
            s=14,
            color=edgecolor,
            edgecolors="white",
            linewidths=0.5,
            zorder=zorder + 0.3,
        )

    return {
        "semi_major": semi_major,
        "semi_minor": semi_minor,
        "angle_deg": angle_deg,
        "chi2_radius": chi2_scale,
        "patch": patch,
        "outline": outline,
    }


def plot_error_ellipsoid(
    ax3d: Any,
    mean_xyz: Sequence[float],
    cov_3x3: np.ndarray,
    confidence: float = 0.95,
    color: str = "#09699E",
    alpha: float = 0.18,
    wireframe_alpha: float = 0.38,
    n_u: int = 24,
    n_v: int = 16,
    show_center: bool = True,
    zorder: float = 3.0,
) -> dict[str, Any]:
    """Draw an exact 3D Gaussian covariance error ellipsoid via eigendecomposition.

    Semi-axes equal ``sqrt(lambda_i * chi2.ppf(confidence, df=3))``.
    """
    mu = np.asarray(mean_xyz, dtype=float).ravel()
    cov = np.asarray(cov_3x3, dtype=float)
    if mu.size != 3 or cov.shape != (3, 3):
        raise ValueError(f"Expected mean_xyz len=3 and cov_3x3 (3,3), got {mu.shape}, {cov.shape}.")

    cov_sym = 0.5 * (cov + cov.T)
    eigvals, eigvecs = np.linalg.eigh(cov_sym)
    eigvals = np.maximum(eigvals, 0.0)
    chi2_scale = float(np.sqrt(chi2.ppf(float(confidence), df=3)))
    radii = chi2_scale * np.sqrt(eigvals)

    u = np.linspace(0.0, 2.0 * np.pi, int(n_u))
    v = np.linspace(0.0, np.pi, int(n_v))
    xs = np.outer(np.cos(u), np.sin(v))
    ys = np.outer(np.sin(u), np.sin(v))
    zs = np.outer(np.ones_like(u), np.cos(v))

    sphere = np.stack([xs, ys, zs], axis=-1)  # (n_u, n_v, 3)
    scaled = sphere * radii[None, None, :]
    world = np.einsum("ij,uvj->uvi", eigvecs, scaled) + mu[None, None, :]

    surf = ax3d.plot_surface(
        world[:, :, 0],
        world[:, :, 1],
        world[:, :, 2],
        color=color,
        alpha=alpha,
        linewidth=0.25,
        edgecolor=color,
        shade=True,
        zorder=zorder,
    )
    if wireframe_alpha > 0:
        ax3d.plot_wireframe(
            world[:, :, 0],
            world[:, :, 1],
            world[:, :, 2],
            rstride=max(1, n_u // 6),
            cstride=max(1, n_v // 4),
            color=color,
            alpha=wireframe_alpha,
            linewidth=0.4,
            zorder=zorder + 0.1,
        )
    if show_center:
        ax3d.scatter(
            [float(mu[0])],
            [float(mu[1])],
            [float(mu[2])],
            s=14,
            color=color,
            edgecolors="white",
            linewidths=0.45,
            depthshade=False,
            zorder=zorder + 0.3,
        )

    return {
        "radii": [float(r) for r in np.sort(radii)[::-1]],
        "chi2_radius": chi2_scale,
        "surface": surf,
    }


def plot_3d_shadow_projection(
    ax3d: Any,
    xyz: np.ndarray,
    plane: str = "z",
    plane_offset: Optional[float] = None,
    color: str = "#94A3B8",
    lw: float = 0.9,
    linestyle: str = "--",
    alpha: float = 0.65,
    label: Optional[str] = None,
) -> Any:
    """Project a 3D trajectory onto a coordinate plane to eliminate depth ambiguity."""
    pts = np.asarray(xyz, dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 3:
        raise ValueError(f"Expected xyz shape (N, 3), got {pts.shape}.")
    p = str(plane).strip().lower()
    if p == "z":
        z0 = float(plane_offset) if plane_offset is not None else float(ax3d.get_zlim()[0])
        return ax3d.plot(
            pts[:, 0], pts[:, 1], np.full(len(pts), z0),
            color=color, lw=lw, ls=linestyle, alpha=alpha, label=label, zorder=1.0,
        )
    if p == "y":
        y0 = float(plane_offset) if plane_offset is not None else float(ax3d.get_ylim()[1])
        return ax3d.plot(
            pts[:, 0], np.full(len(pts), y0), pts[:, 2],
            color=color, lw=lw, ls=linestyle, alpha=alpha, label=label, zorder=1.0,
        )
    if p == "x":
        x0 = float(plane_offset) if plane_offset is not None else float(ax3d.get_xlim()[0])
        return ax3d.plot(
            np.full(len(pts), x0), pts[:, 1], pts[:, 2],
            color=color, lw=lw, ls=linestyle, alpha=alpha, label=label, zorder=1.0,
        )
    raise ValueError(f"plane must be 'x', 'y', or 'z', got {plane!r}.")


def plot_covariance_vs_empirical_spread(
    ax: Any,
    time: Sequence[float],
    single_run_error: Sequence[float],
    model_sigma: Sequence[float],
    mc_empirical_std: Optional[Sequence[float]] = None,
    mc_mean_error: Optional[Sequence[float]] = None,
    n_runs: Optional[int] = None,
    k_sigma: float = 2.0,
    use_chinese: bool = False,
) -> dict[str, Any]:
    """Explicitly separate model covariance ``±k√P`` from Monte Carlo empirical spread.

    Prevents the common Kalman-filtering pitfall of conflating:
    1. Filter self-reported model covariance envelope (``±k * sqrt(P)``),
    2. Single-run posterior error ``e_k``, and
    3. Cross-Monte-Carlo empirical error spread (``±k * SD_MC`` across ``M`` runs).
    """
    t = np.asarray(time, dtype=float)
    err = np.asarray(single_run_error, dtype=float)
    sig = np.asarray(model_sigma, dtype=float)
    k = float(k_sigma)

    model_lbl = (
        f"模型自报协方差 ±{k:g}√P" if use_chinese else f"Model covariance ±{k:g}√P"
    )
    ax.fill_between(
        t, -k * sig, k * sig, color="#09699E", alpha=0.14, lw=0, zorder=1.0, label=model_lbl
    )
    ax.plot(t, k * sig, color="#09699E", lw=0.85, ls="--", zorder=1.8)
    ax.plot(t, -k * sig, color="#09699E", lw=0.85, ls="--", zorder=1.8)

    if mc_empirical_std is not None:
        emp = np.asarray(mc_empirical_std, dtype=float)
        center = (
            np.asarray(mc_mean_error, dtype=float)
            if mc_mean_error is not None
            else np.zeros_like(t)
        )
        m_txt = f" (M={n_runs})" if n_runs else ""
        emp_lbl = (
            f"MC 经验离散度 ±{k:g}·SD_MC{m_txt}"
            if use_chinese
            else f"MC empirical spread ±{k:g}·SD{m_txt}"
        )
        ax.plot(t, center + k * emp, color="#C85A17", lw=1.0, ls="-.", zorder=2.4, label=emp_lbl)
        ax.plot(t, center - k * emp, color="#C85A17", lw=1.0, ls="-.", zorder=2.4)

    add_zero_line(ax, orientation="h", color="#6B7280", lw=0.65)
    err_lbl = "单次运行误差 e_k" if use_chinese else "Single-run error e_k"
    ax.plot(t, err, color="#2B3440", lw=0.95, alpha=0.88, zorder=3.0, label=err_lbl)
    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.5)
    ax.grid(False, axis="x")

    cov_ratio = float(np.mean(np.abs(err) <= k * sig) * 100.0)
    return {"single_run_model_coverage_pct": round(cov_ratio, 2)}
