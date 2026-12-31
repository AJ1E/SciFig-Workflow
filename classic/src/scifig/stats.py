"""Lightweight statistical utilities for SciFig Classic.

Pure NumPy/SciPy implementations distilling the ideas of Google Research's
archived ``rliable`` package (bootstrap confidence intervals, performance
profiles, probability of improvement) without depending on it.

Conventions
-----------
* Inputs may contain NaN/inf; non-finite entries are ignored unless noted.
* Resampling uses ``numpy.random.default_rng(seed)`` for reproducibility.
* Intervals are percentile bootstrap intervals.
"""

from __future__ import annotations

import warnings
from typing import Callable, Optional

import numpy as np
from scipy import stats as _scipy_stats

__all__ = [
    "bootstrap_ci",
    "paired_bootstrap_diff",
    "holm_bonferroni",
    "ecdf_xy",
    "performance_profile",
    "probability_of_improvement",
    "summarize_seeds",
]

_MAX_BATCH_ELEMENTS = 2_000_000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _finite_1d(values: object, name: str = "values") -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim == 0:
        arr = arr.reshape(1)
    arr = arr.ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ValueError(f"{name} contains no finite values.")
    return arr


def _validate_bootstrap_args(n_resamples: int, ci: float) -> None:
    if int(n_resamples) < 1:
        raise ValueError("n_resamples must be >= 1.")
    if not (0.0 < float(ci) < 1.0):
        raise ValueError("ci must be strictly between 0 and 1 (e.g. 0.95).")


def _percentile_interval(boot: np.ndarray, ci: float) -> tuple[float, float]:
    alpha = (1.0 - float(ci)) / 2.0
    lo, hi = np.percentile(boot, [100.0 * alpha, 100.0 * (1.0 - alpha)])
    return float(lo), float(hi)


def _bootstrap_stat(
    data: np.ndarray,
    stat_fn: Callable,
    n_resamples: int,
    ci: float,
    rng: np.random.Generator,
) -> tuple[float, float, float]:
    """Bootstrap a 1-D sample; returns ``(estimate, lo, hi)``."""
    n = int(data.size)
    estimate = float(np.asarray(stat_fn(data)).ravel()[0])
    if n == 1 or n_resamples <= 0:
        return estimate, estimate, estimate

    batch = max(1, min(int(n_resamples), _MAX_BATCH_ELEMENTS // max(n, 1)))
    boot = np.empty(int(n_resamples), dtype=float)
    filled = 0
    while filled < n_resamples:
        b = min(batch, n_resamples - filled)
        idx = rng.integers(0, n, size=(b, n))
        samples = data[idx]
        try:
            vals = np.asarray(stat_fn(samples, axis=1), dtype=float).ravel()
        except TypeError:
            vals = np.array([float(np.asarray(stat_fn(samples[i])).ravel()[0]) for i in range(b)])
        boot[filled : filled + b] = vals
        filled += b

    lo, hi = _percentile_interval(boot, ci)
    return estimate, lo, hi


# ---------------------------------------------------------------------------
# Bootstrap confidence intervals
# ---------------------------------------------------------------------------
def bootstrap_ci(
    values: object,
    stat_fn: Callable = np.mean,
    n_resamples: int = 10000,
    ci: float = 0.95,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Percentile bootstrap confidence interval for a statistic.

    Parameters
    ----------
    values:
        1-D sample (NaNs dropped).
    stat_fn:
        Callable computing the statistic.  It is first called on the whole
        sample; resamples pass ``axis=1`` when supported, otherwise it is
        applied row-by-row.
    n_resamples, ci, seed:
        Number of bootstrap resamples, confidence level and RNG seed.

    Returns
    -------
    (estimate, lo, hi)
        Point estimate and the ``[lo, hi]`` percentile interval.
    """
    _validate_bootstrap_args(n_resamples, ci)
    data = _finite_1d(values, "values")
    rng = np.random.default_rng(seed)
    return _bootstrap_stat(data, stat_fn, int(n_resamples), float(ci), rng)


def paired_bootstrap_diff(
    a: object,
    b: object,
    n_resamples: int = 10000,
    ci: float = 0.95,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Paired bootstrap for the mean difference ``mean(a - b)``.

    Pairs where either value is non-finite are dropped.  Resampling is over
    paired differences, preserving within-pair dependence.
    """
    _validate_bootstrap_args(n_resamples, ci)
    arr_a = np.asarray(a, dtype=float).ravel()
    arr_b = np.asarray(b, dtype=float).ravel()
    if arr_a.size != arr_b.size:
        raise ValueError(
            f"Paired samples must have equal length (got {arr_a.size} and {arr_b.size})."
        )
    mask = np.isfinite(arr_a) & np.isfinite(arr_b)
    if not np.any(mask):
        raise ValueError("No finite paired observations remain.")
    diffs = arr_a[mask] - arr_b[mask]
    rng = np.random.default_rng(seed)
    return _bootstrap_stat(diffs, np.mean, int(n_resamples), float(ci), rng)


# ---------------------------------------------------------------------------
# Multiple comparisons
# ---------------------------------------------------------------------------
def holm_bonferroni(p_values: object) -> np.ndarray:
    """Holm-Bonferroni step-down adjusted p-values (FWER control).

    Adjusted values are monotone non-decreasing in the sorted p-values and
    capped at 1.0.  NaN inputs stay NaN and are excluded from the family size.
    """
    p = np.asarray(p_values, dtype=float).ravel()
    adj = np.full(p.shape, np.nan, dtype=float)
    valid = np.isfinite(p)
    m = int(np.count_nonzero(valid))
    if m == 0:
        return adj
    pv = np.clip(p[valid], 0.0, 1.0)
    order = np.argsort(pv, kind="mergesort")
    ranked = pv[order] * (m - np.arange(m, dtype=float))
    ranked = np.minimum(1.0, np.maximum.accumulate(ranked))
    adjusted = np.empty(m, dtype=float)
    adjusted[order] = ranked
    adj[valid] = adjusted
    return adj


# ---------------------------------------------------------------------------
# Empirical CDF & performance profiles
# ---------------------------------------------------------------------------
def ecdf_xy(values: object) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(x_sorted, y_ecdf)`` for the empirical CDF (step function)."""
    data = _finite_1d(values, "values")
    x = np.sort(data)
    y = np.arange(1, x.size + 1, dtype=float) / float(x.size)
    return x, y


def performance_profile(
    scores_matrix: object,
    thresholds: object,
    return_thresholds: bool = False,
):
    """Fraction of run-task scores at or above each threshold.

    Inspired by the performance profiles of Agarwal et al. (NeurIPS 2021,
    ``rliable``): for each threshold ``tau`` the profile value is the fraction
    of finite entries in ``scores_matrix`` with ``score >= tau``.

    Parameters
    ----------
    scores_matrix:
        Array of shape ``(n_runs, n_tasks)`` (or 1-D / any shape, flattened).
        Non-finite scores are excluded from the denominator.
    thresholds:
        Scalar or 1-D array of score thresholds (higher is better).
    return_thresholds:
        When true, return ``(thresholds_array, fractions)`` instead of just
        ``fractions``.

    Returns
    -------
    np.ndarray or (np.ndarray, np.ndarray)
        Fraction in ``[0, 1]`` for each threshold.
    """
    scores = np.asarray(scores_matrix, dtype=float).ravel()
    finite = scores[np.isfinite(scores)]
    if finite.size == 0:
        raise ValueError("scores_matrix contains no finite values.")
    thr = np.atleast_1d(np.asarray(thresholds, dtype=float)).ravel()
    if thr.size == 0:
        raise ValueError("thresholds must contain at least one value.")
    fractions = np.array(
        [np.count_nonzero(finite >= t) / float(finite.size) for t in thr],
        dtype=float,
    )
    if return_thresholds:
        return thr, fractions
    return fractions


# ---------------------------------------------------------------------------
# Probability of improvement (Mann-Whitney U)
# ---------------------------------------------------------------------------
def probability_of_improvement(
    scores_a: object,
    scores_b: object,
    n_resamples: int = 5000,
    ci: float = 0.95,
    seed: int = 42,
) -> dict:
    """Estimate ``P(A > B)`` from independent samples via Mann-Whitney U.

    The point estimate is ``U / (n_a * n_b)`` (ties count as 0.5), equivalent
    to the common-language effect size.  A percentile bootstrap CI resamples
    both samples independently with replacement.  The two-sided Mann-Whitney
    p-value is reported alongside.

    Returns
    -------
    dict
        ``probability`` (alias ``p_a_gt_b``), ``ci_low``, ``ci_high``,
        ``ci`` (tuple), ``u_statistic``, ``p_value``, ``n_a``, ``n_b``.
    """
    _validate_bootstrap_args(n_resamples, ci)
    a = _finite_1d(scores_a, "scores_a")
    b = _finite_1d(scores_b, "scores_b")
    na, nb = int(a.size), int(b.size)

    test = _scipy_stats.mannwhitneyu(a, b, alternative="two-sided", method="auto")
    u_stat = float(test.statistic)
    p_value = float(test.pvalue)
    probability = u_stat / float(na * nb)

    rng = np.random.default_rng(seed)
    total = na + nb
    batch = max(1, min(int(n_resamples), _MAX_BATCH_ELEMENTS // max(total, 1)))
    boot = np.empty(int(n_resamples), dtype=float)
    filled = 0
    while filled < n_resamples:
        bsz = min(batch, n_resamples - filled)
        sample_a = a[rng.integers(0, na, size=(bsz, na))]
        sample_b = b[rng.integers(0, nb, size=(bsz, nb))]
        combined = np.concatenate([sample_a, sample_b], axis=1)
        ranks = _scipy_stats.rankdata(combined, axis=1)
        u_boot = ranks[:, :na].sum(axis=1) - na * (na + 1) / 2.0
        boot[filled : filled + bsz] = u_boot / float(na * nb)
        filled += bsz

    lo, hi = _percentile_interval(boot, ci)
    return {
        "probability": float(probability),
        "p_a_gt_b": float(probability),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "ci": (float(lo), float(hi)),
        "u_statistic": u_stat,
        "p_value": p_value,
        "n_a": na,
        "n_b": nb,
        "n_resamples": int(n_resamples),
        "seed": seed,
    }


# ---------------------------------------------------------------------------
# Seed aggregation
# ---------------------------------------------------------------------------
def summarize_seeds(
    curves_2d: object,
    mode: str = "ci95",
    seed: int = 42,
    n_resamples: int = 2000,
    ci: float = 0.95,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Summarise replicate curves across seeds into ``(center, lo, hi)``.

    Parameters
    ----------
    curves_2d:
        Array of shape ``(n_seeds, n_points)``.  A 1-D array is treated as a
        single curve (zero-width band).
    mode:
        ``"ci95"`` percentile bootstrap CI of the mean across seeds;
        ``"sd"`` mean +/- 1 sample standard deviation;
        ``"sem"`` mean +/- 1 standard error of the mean;
        ``"iqr"`` median with the 25th/75th percentiles.
    seed, n_resamples, ci:
        RNG seed, bootstrap resamples and confidence level (``ci95`` only).

    NaNs are ignored per x-position.  Positions with fewer than two finite
    seeds get a zero-width band for sd/sem/ci95.
    """
    arr = np.asarray(curves_2d, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError(
            f"curves_2d must be 1-D or 2-D (n_seeds, n_points), got shape {arr.shape}."
        )
    n_seeds, n_points = arr.shape
    mode_key = str(mode).strip().lower()
    if mode_key not in ("ci95", "sd", "sem", "iqr"):
        raise ValueError("mode must be one of 'ci95', 'sd', 'sem', 'iqr'.")
    if mode_key == "ci95":
        _validate_bootstrap_args(n_resamples, ci)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)

        if mode_key == "iqr":
            center = np.nanmedian(arr, axis=0)
            lo, hi = np.nanpercentile(arr, [25.0, 75.0], axis=0)
            return (
                np.asarray(center, dtype=float),
                np.asarray(lo, dtype=float),
                np.asarray(hi, dtype=float),
            )

        center = np.nanmean(arr, axis=0)
        n_valid = np.sum(np.isfinite(arr), axis=0)

        if mode_key in ("sd", "sem"):
            if n_seeds > 1:
                sd = np.nanstd(arr, axis=0, ddof=1)
            else:
                sd = np.zeros(n_points, dtype=float)
            sd = np.where(np.isfinite(sd), sd, 0.0)
            if mode_key == "sd":
                spread = sd
            else:
                spread = np.where(
                    n_valid > 1,
                    sd / np.sqrt(np.maximum(n_valid, 1)),
                    0.0,
                )
            spread = np.where(n_valid > 1, spread, 0.0)
            lo = center - spread
            hi = center + spread
            return (
                np.asarray(center, dtype=float),
                np.asarray(lo, dtype=float),
                np.asarray(hi, dtype=float),
            )

        # mode == "ci95"
        if n_seeds <= 1 or int(n_resamples) <= 0:
            return (
                np.asarray(center, dtype=float),
                np.asarray(center, dtype=float),
                np.asarray(center, dtype=float),
            )

        rng = np.random.default_rng(seed)
        boot = np.empty((int(n_resamples), n_points), dtype=float)
        for i in range(int(n_resamples)):
            idx = rng.integers(0, n_seeds, size=n_seeds)
            boot[i] = np.nanmean(arr[idx], axis=0)
        alpha = (1.0 - float(ci)) / 2.0
        lo = np.nanpercentile(boot, 100.0 * alpha, axis=0)
        hi = np.nanpercentile(boot, 100.0 * (1.0 - alpha), axis=0)
        lo = np.where(np.isfinite(lo), lo, center)
        hi = np.where(np.isfinite(hi), hi, center)
        # Fewer than two finite seeds at a position -> no uncertainty band.
        lo = np.where(n_valid > 1, lo, center)
        hi = np.where(n_valid > 1, hi, center)
        return (
            np.asarray(center, dtype=float),
            np.asarray(lo, dtype=float),
            np.asarray(hi, dtype=float),
        )
