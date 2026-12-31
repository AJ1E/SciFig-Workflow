"""Rigorous statistical honesty auditor for SciFig Classic.

Key methodological principles
-----------------------------
1. **CV is NOT a skewness diagnostic.** Coefficient of variation
   (``CV = SD / Mean``) only measures relative dispersion on strictly positive,
   ratio-scale variables (``min >= 0``, ``mean > 0``, and ``mean`` not near
   zero). It MUST NEVER be used alone to infer skewness or to forcibly switch
   a plot to a log axis, boxplot, or truncated error bars.
2. **Joint distribution evaluation.** Shape diagnostics always evaluate the
   raw sample jointly: quantiles (Q25, median, Q75, IQR), mean-vs-median gap,
   Fisher-Pearson skewness, Bowley quartile skewness, range, sample size ``n``,
   zeros/negatives, near-zero mean guard, and domain semantics.
3. **Never fabricate shape from small samples.** When ``n < 4``, distribution
   shape/skewness cannot be reliably inferred; functions explicitly emit
   ``"insufficient_data_need_raw_samples"`` instead of guessing.
4. **Never delete original statistics.** Warnings about misleading encodings
   (e.g., bar + SD dipping below zero on non-negative data) recommend richer
   visualizations while preserving original summary statistics.
5. **Explicit uncertainty semantics.** Ten distinct uncertainty concepts are
   tracked separately so descriptive spread (SD, IQR, cross-entity spread) is
   never conflated with inferential uncertainty (SEM, t-CI, iid bootstrap CI,
   block bootstrap CI) or predictive intervals.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd
from scipy import stats as _scipy_stats

__all__ = [
    "UNCERTAINTY_SEMANTICS",
    "describe_uncertainty_semantic",
    "analyze_distribution",
    "check_bar_sd_appropriateness",
    "check_timeseries_autocorr",
    "check_physical_marker_spacing",
    "circular_block_bootstrap_ci",
    "audit_statistical_plan",
]

_MAX_BATCH_ELEMENTS = 2_000_000

# ---------------------------------------------------------------------------
# Explicit taxonomy of uncertainty & dispersion semantics
# ---------------------------------------------------------------------------
UNCERTAINTY_SEMANTICS: dict[str, dict[str, Any]] = {
    "sd": {
        "name": "Standard Deviation (SD)",
        "category": "descriptive_spread",
        "describes": "Sample dispersion around the mean of individual observations.",
        "shrinks_with_n": False,
        "symmetric": True,
        "requires_independence": False,
        "recommended_label": "mean ± SD",
        "notes": (
            "Describes data spread, not precision of the mean. On skewed or "
            "non-negative data, mean - SD can dip below zero."
        ),
    },
    "sem": {
        "name": "Standard Error of the Mean (SEM)",
        "category": "inferential_uncertainty",
        "describes": "Estimated standard error of the sample mean (SD / sqrt(n)).",
        "shrinks_with_n": True,
        "symmetric": True,
        "requires_independence": True,
        "recommended_label": "mean ± SEM (n=...)",
        "notes": (
            "Not a 95% confidence interval (~68% coverage for large n). "
            "Never use SEM to conceal data spread; prefer 95% CI with stated n."
        ),
    },
    "ci95_t": {
        "name": "95% Parametric t Confidence Interval",
        "category": "inferential_uncertainty",
        "describes": "95% Student-t CI for the population mean assuming approximate normality and iid observations.",
        "shrinks_with_n": True,
        "symmetric": True,
        "requires_independence": True,
        "recommended_label": "mean (95% t-CI, n=...)",
        "notes": (
            "Sensitive to heavy skewness and outliers at small n; invalid under "
            "strong temporal autocorrelation."
        ),
    },
    "ci95_bootstrap": {
        "name": "95% Nonparametric Bootstrap Confidence Interval",
        "category": "inferential_uncertainty",
        "describes": "95% percentile/BCa bootstrap CI for a summary statistic under iid resampling.",
        "shrinks_with_n": True,
        "symmetric": False,
        "requires_independence": True,
        "recommended_label": "estimate (95% bootstrap CI, B=...)",
        "notes": (
            "Handles skewness naturally, but assumes independent observations; "
            "underestimates uncertainty for autocorrelated time series."
        ),
    },
    "ci95_block_bootstrap": {
        "name": "95% Circular Block Bootstrap Confidence Interval",
        "category": "inferential_uncertainty",
        "describes": "95% block bootstrap CI preserving short-range serial correlation in time series or rolling windows.",
        "shrinks_with_n": True,
        "symmetric": False,
        "requires_independence": False,
        "recommended_label": "estimate (95% block-bootstrap CI, L=..., B=...)",
        "notes": (
            "Preferred when lag-1 autocorrelation |r1| > 0.25 or observations "
            "come from overlapping rolling windows."
        ),
    },
    "prediction_interval": {
        "name": "Prediction Interval",
        "category": "predictive_uncertainty",
        "describes": "Range expected to contain a single future individual observation with stated probability.",
        "shrinks_with_n": False,
        "symmetric": True,
        "requires_independence": True,
        "recommended_label": "95% prediction interval",
        "notes": (
            "Always wider than a confidence interval for the mean because it "
            "includes irreducible observation noise."
        ),
    },
    "quantile_interval": {
        "name": "Quantile / Interquartile Interval (e.g. IQR or P5-P95)",
        "category": "descriptive_spread",
        "describes": "Nonparametric empirical quantile range (such as Q25-Q75 or P5-P95) around the median.",
        "shrinks_with_n": False,
        "symmetric": False,
        "requires_independence": False,
        "recommended_label": "median [Q25, Q75]",
        "notes": (
            "Respects domain boundaries (never dips below observed min) and "
            "remains robust under skewness and outliers."
        ),
    },
    "cross_entity_spread": {
        "name": "Cross-Entity Spread (Clients / Subjects / Tasks)",
        "category": "heterogeneity_spread",
        "describes": "Variation across distinct heterogeneous entities (e.g., FL clients, subjects, datasets).",
        "shrinks_with_n": False,
        "symmetric": False,
        "requires_independence": False,
        "recommended_label": "across entities (N=...)",
        "notes": (
            "Represents structural heterogeneity / fairness rather than "
            "optimization noise; pair with quantiles or raw entity points."
        ),
    },
    "cross_seed_spread": {
        "name": "Cross-Seed / Monte Carlo Run Spread",
        "category": "stochastic_run_variation",
        "describes": "Variation across independent random seeds or Monte Carlo trials of an algorithm.",
        "shrinks_with_n": False,
        "symmetric": False,
        "requires_independence": True,
        "recommended_label": "across seeds (S=...)",
        "notes": (
            "State exact number of seeds S and whether the band is SD, IQR, "
            "or stratified bootstrap 95% CI."
        ),
    },
    "time_series_variation": {
        "name": "Temporal / Rolling-Window Variation",
        "category": "temporal_variation",
        "describes": "Variation of a signal across time steps, regimes, or rolling windows.",
        "shrinks_with_n": False,
        "symmetric": False,
        "requires_independence": False,
        "recommended_label": "temporal variation (window=...)",
        "notes": (
            "Observations are typically autocorrelated; do not treat temporal "
            "fluctuations as iid replicate noise."
        ),
    },
}

_ERROR_TYPE_ALIASES: dict[str, str] = {
    "std": "sd",
    "stdev": "sd",
    "se": "sem",
    "ci95": "ci95_bootstrap",
    "ci": "ci95_bootstrap",
    "t_ci": "ci95_t",
    "ci95_parametric": "ci95_t",
    "bootstrap_ci": "ci95_bootstrap",
    "block_bootstrap": "ci95_block_bootstrap",
    "block_bootstrap_ci": "ci95_block_bootstrap",
    "pi": "prediction_interval",
    "pi95": "prediction_interval",
    "iqr": "quantile_interval",
    "quantile": "quantile_interval",
    "percentile": "quantile_interval",
    "client_spread": "cross_entity_spread",
    "entity_spread": "cross_entity_spread",
    "seed_spread": "cross_seed_spread",
    "seeds": "cross_seed_spread",
    "temporal": "time_series_variation",
    "rolling": "time_series_variation",
}


def _canonicalize_error_type(error_type: Optional[str]) -> Optional[str]:
    if error_type is None:
        return None
    key = str(error_type).strip().lower().replace("-", "_").replace(" ", "_")
    if not key or key == "none":
        return None
    if key in UNCERTAINTY_SEMANTICS:
        return key
    return _ERROR_TYPE_ALIASES.get(key, key)


def describe_uncertainty_semantic(error_type: str) -> dict[str, Any]:
    """Return metadata for a canonical uncertainty semantic (or alias)."""
    canon = _canonicalize_error_type(error_type)
    if canon is None or canon not in UNCERTAINTY_SEMANTICS:
        raise KeyError(
            f"Unknown uncertainty semantic {error_type!r}. "
            f"Supported: {sorted(UNCERTAINTY_SEMANTICS)}"
        )
    out = dict(UNCERTAINTY_SEMANTICS[canon])
    out["key"] = canon
    return out


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _extract_1d_array(values: Any) -> tuple[np.ndarray, int, int]:
    """Return ``(finite_1d, n_raw, n_missing)`` without mutating inputs."""
    raw = np.asarray(values, dtype=float).ravel()
    n_raw = int(raw.size)
    finite_mask = np.isfinite(raw)
    finite = raw[finite_mask]
    n_missing = n_raw - int(finite.size)
    return finite, n_raw, n_missing


def _load_dataframe(csv_path_or_df: Union[str, Path, pd.DataFrame]) -> pd.DataFrame:
    if isinstance(csv_path_or_df, pd.DataFrame):
        return csv_path_or_df
    p = Path(csv_path_or_df)
    if not p.is_file():
        raise FileNotFoundError(f"Data file not found: {p}")
    suffix = p.suffix.lower()
    if suffix in (".tsv", ".txt"):
        return pd.read_csv(p, sep="\t")
    if suffix == ".json":
        return pd.read_json(p)
    return pd.read_csv(p)


# ---------------------------------------------------------------------------
# 1. Distribution analysis (joint diagnostics; NEVER CV-only skewness)
# ---------------------------------------------------------------------------
def analyze_distribution(
    values: Any,
    non_negative_domain: Optional[bool] = None,
) -> dict[str, Any]:
    """Jointly evaluate distribution location, spread, quantiles, and skewness.

    Parameters
    ----------
    values:
        1-D numeric sequence (NaN / inf values are dropped and counted).
    non_negative_domain:
        ``True`` if the measured quantity is physically/mathematically
        non-negative (e.g., RMSE, latency, counts, concentration); ``False``
        for signed or interval-scale variables (e.g., residuals, Celsius,
        deltas); ``None`` to leave domain unspecified (inferred softly from
        observed negatives for boundary warnings only, while keeping CV
        guarded against negatives and near-zero means).

    Returns
    -------
    dict
        Contains ``n``, ``mean``, ``median``, ``sd``, ``iqr``, ``q25``,
        ``q75``, ``min``, ``max``, ``skewness``, ``has_negatives``,
        ``has_zeros``, ``cv_applicable``, ``cv``, ``mean_minus_sd``,
        ``dips_below_zero``, ``skewness_assessment``, ``warnings``, plus
        supplementary ``shape_diagnostics`` and ``n_missing``.
    """
    arr, n_raw, n_missing = _extract_1d_array(values)
    n = int(arr.size)
    warnings_out: list[str] = []

    if n_missing > 0:
        warnings_out.append(
            f"{n_missing} non-finite observation(s) out of {n_raw} were excluded."
        )

    if n == 0:
        warnings_out.append(
            "No finite observations available; raw sample data is required."
        )
        return {
            "n": 0,
            "n_raw": n_raw,
            "n_missing": n_missing,
            "mean": None,
            "median": None,
            "sd": None,
            "iqr": None,
            "q25": None,
            "q75": None,
            "min": None,
            "max": None,
            "skewness": None,
            "has_negatives": False,
            "has_zeros": False,
            "cv_applicable": False,
            "cv": None,
            "mean_minus_sd": None,
            "dips_below_zero": False,
            "skewness_assessment": "insufficient_data_need_raw_samples",
            "shape_diagnostics": {},
            "warnings": warnings_out,
        }

    mean_val = float(np.mean(arr))
    q25, median_val, q75 = (float(v) for v in np.percentile(arr, [25.0, 50.0, 75.0]))
    iqr_val = float(q75 - q25)
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))
    sd_val = float(np.std(arr, ddof=1)) if n > 1 else 0.0

    has_negatives = bool(min_val < 0.0)
    has_zeros = bool(np.any(arr == 0.0))
    mean_minus_sd = float(mean_val - sd_val)

    # Guard domain consistency
    if non_negative_domain is True and has_negatives:
        warnings_out.append(
            f"non_negative_domain=True was declared, but observed min={min_val:.4g} < 0."
        )

    # Near-zero mean guard for CV
    scale_ref = max(abs(min_val), abs(max_val), sd_val, 1e-12)
    near_zero_mean = bool(abs(mean_val) <= 1e-9 or abs(mean_val) < 0.05 * scale_ref)

    # CV ONLY valid on strictly positive ratio-scale variables (min >= 0, mean > 0, not near zero)
    if non_negative_domain is False:
        cv_applicable = False
    elif has_negatives:
        cv_applicable = False
    elif mean_val <= 0.0 or near_zero_mean:
        cv_applicable = False
    else:
        cv_applicable = True

    cv_val = float(sd_val / mean_val) if cv_applicable else None

    effective_non_neg = (
        True
        if non_negative_domain is True
        else (False if non_negative_domain is False else (not has_negatives))
    )
    dips_below_zero = bool(effective_non_neg and n > 1 and mean_minus_sd < 0.0)

    if dips_below_zero:
        warnings_out.append(
            f"mean - SD = {mean_minus_sd:.4g} < 0 on non-negative data "
            f"(min={min_val:.4g}, mean={mean_val:.4g}, SD={sd_val:.4g}). "
            "Symmetric ±SD bars imply impossible negative values; show raw "
            "points, median+IQR, or asymmetric bootstrap CI alongside mean/SD."
        )

    if not cv_applicable:
        if non_negative_domain is False:
            reason = "interval/signed scale (non_negative_domain=False)"
        elif has_negatives:
            reason = f"negative values present (min={min_val:.4g})"
        elif mean_val <= 0.0:
            reason = f"non-positive mean ({mean_val:.4g})"
        else:
            reason = f"mean ({mean_val:.4g}) is near zero relative to data scale ({scale_ref:.4g})"
        warnings_out.append(f"CV is not applicable: {reason}.")

    # Insufficient sample size guard (n < 4)
    if n < 4:
        warnings_out.append(
            f"Sample size n={n} (< 4) is insufficient to assess skewness or "
            "distribution shape; plot raw sample values directly."
        )
        return {
            "n": n,
            "n_raw": n_raw,
            "n_missing": n_missing,
            "mean": mean_val,
            "median": median_val,
            "sd": sd_val,
            "iqr": iqr_val,
            "q25": q25,
            "q75": q75,
            "min": min_val,
            "max": max_val,
            "skewness": None,
            "has_negatives": has_negatives,
            "has_zeros": has_zeros,
            "cv_applicable": cv_applicable,
            "cv": cv_val,
            "mean_minus_sd": mean_minus_sd,
            "dips_below_zero": dips_below_zero,
            "skewness_assessment": "insufficient_data_need_raw_samples",
            "shape_diagnostics": {
                "near_zero_mean": near_zero_mean,
                "reason": "n < 4",
            },
            "warnings": warnings_out,
        }

    # Joint distribution shape diagnostics for n >= 4 (NEVER CV alone!)
    if sd_val <= 1e-15:
        skew_val = 0.0
        bowley_skew = 0.0
        mean_med_gap_iqr = 0.0
        mean_med_gap_sd = 0.0
        outlier_frac = 0.0
        skewness_assessment = "near_constant"
    else:
        skew_raw = float(_scipy_stats.skew(arr, bias=False))
        skew_val = 0.0 if not math.isfinite(skew_raw) else skew_raw
        bowley_skew = (
            float((q75 + q25 - 2.0 * median_val) / iqr_val)
            if iqr_val > 1e-15
            else 0.0
        )
        mean_med_gap_iqr = (
            float((mean_val - median_val) / iqr_val)
            if iqr_val > 1e-15
            else 0.0
        )
        mean_med_gap_sd = float((mean_val - median_val) / sd_val)

        # Tukey 1.5*IQR outlier check
        lower_fence = q25 - 1.5 * iqr_val
        upper_fence = q75 + 1.5 * iqr_val
        n_outliers = int(np.count_nonzero((arr < lower_fence) | (arr > upper_fence)))
        outlier_frac = float(n_outliers / n)

        # Joint decision rule combining Fisher-Pearson skewness, mean-median
        # gap, and quartile asymmetry (Bowley skewness).
        abs_skew = abs(skew_val)
        abs_mm_sd = abs(mean_med_gap_sd)
        abs_bowley = abs(bowley_skew)

        # Require agreement or strong moment skewness to classify heavy skew
        if abs_skew >= 1.5 or (abs_skew >= 1.0 and (abs_mm_sd >= 0.25 or abs_bowley >= 0.25)):
            skewness_assessment = (
                "heavy_right_skew" if skew_val > 0 else "heavy_left_skew"
            )
        elif abs_skew >= 0.5 and (abs_mm_sd >= 0.10 or abs_bowley >= 0.15 or abs_skew >= 0.75):
            skewness_assessment = (
                "moderate_right_skew" if skew_val > 0 else "moderate_left_skew"
            )
        else:
            skewness_assessment = "symmetric_or_mild"

    if cv_val is not None and cv_val > 1.0:
        if skewness_assessment == "symmetric_or_mild":
            warnings_out.append(
                f"High relative dispersion (CV={cv_val:.2f}), yet joint shape "
                f"diagnostics (skewness={skew_val:.2f}, mean-median/SD={mean_med_gap_sd:.2f}) "
                "indicate symmetric/mildly skewed data. Do NOT switch to log-axis or "
                "infer skewness from CV alone."
            )
        else:
            warnings_out.append(
                f"CV={cv_val:.2f} reflects high relative dispersion; skewness "
                f"({skewness_assessment}, Fisher-Pearson={skew_val:.2f}) was "
                "diagnosed jointly from moments and quantiles, not from CV alone."
            )

    if skewness_assessment in ("heavy_right_skew", "heavy_left_skew"):
        if has_zeros or has_negatives:
            warnings_out.append(
                f"Distribution shows {skewness_assessment} (skewness={skew_val:.2f}), "
                "but zeros or negatives are present: a standard log axis is invalid. "
                "Consider ECDF, raincloud/median+IQR, or explicitly justified symlog."
            )
        else:
            warnings_out.append(
                f"Distribution shows {skewness_assessment} (skewness={skew_val:.2f}, "
                f"mean={mean_val:.4g} vs median={median_val:.4g}). Consider showing "
                "median+IQR, ECDF, or raw distribution alongside mean."
            )

    return {
        "n": n,
        "n_raw": n_raw,
        "n_missing": n_missing,
        "mean": mean_val,
        "median": median_val,
        "sd": sd_val,
        "iqr": iqr_val,
        "q25": q25,
        "q75": q75,
        "min": min_val,
        "max": max_val,
        "skewness": skew_val,
        "has_negatives": has_negatives,
        "has_zeros": has_zeros,
        "cv_applicable": cv_applicable,
        "cv": cv_val,
        "mean_minus_sd": mean_minus_sd,
        "dips_below_zero": dips_below_zero,
        "skewness_assessment": skewness_assessment,
        "shape_diagnostics": {
            "bowley_skew": round(bowley_skew, 4),
            "mean_median_gap_iqr": round(mean_med_gap_iqr, 4),
            "mean_median_gap_sd": round(mean_med_gap_sd, 4),
            "outlier_fraction_iqr": round(outlier_frac, 4),
            "near_zero_mean": near_zero_mean,
            "range_ratio_max_min": (
                round(max_val / min_val, 4) if (min_val > 0.0) else None
            ),
        },
        "warnings": warnings_out,
    }


# ---------------------------------------------------------------------------
# 2. Bar + SD appropriateness checker
# ---------------------------------------------------------------------------
def check_bar_sd_appropriateness(
    df: Union[pd.DataFrame, str, Path],
    value_col: str,
    group_col: Optional[str] = None,
    non_negative: bool = True,
) -> dict[str, Any]:
    """Audit whether a bar + SD summary is appropriate for ``value_col``.

    Flags cases where:
    - ``mean - SD < 0`` on non-negative data,
    - joint diagnostics reveal heavy skewness (never using CV alone),
    - small-to-moderate sample size (``n <= 30``) is concealed behind bars,
    - ``n < 4`` (``insufficient_data_need_raw_samples``).

    Never deletes or discards original mean/SD statistics.
    """
    frame = _load_dataframe(df)
    if value_col not in frame.columns:
        raise KeyError(
            f"Column {value_col!r} not found in DataFrame. Available: {list(frame.columns)}"
        )
    if group_col is not None and group_col not in frame.columns:
        raise KeyError(
            f"Group column {group_col!r} not found in DataFrame. Available: {list(frame.columns)}"
        )

    if group_col is None:
        grouped = [("all", frame[value_col])]
    else:
        grouped = [(str(k), g[value_col]) for k, g in frame.groupby(group_col, sort=False)]

    group_reports: dict[str, dict[str, Any]] = {}
    warnings_out: list[str] = []
    recommendations: list[str] = []
    flags: list[str] = []

    for gname, series in grouped:
        dist = analyze_distribution(series.to_numpy(), non_negative_domain=non_negative)
        g_flags: list[str] = []
        n = dist["n"]

        if n < 4:
            g_flags.append("insufficient_data_need_raw_samples")
            warnings_out.append(
                f"Group '{gname}' has n={n} (< 4): insufficient_data_need_raw_samples; "
                "plot individual points directly instead of bar+SD."
            )
        elif n <= 30:
            g_flags.append("small_n_hidden_by_bar")
            warnings_out.append(
                f"Group '{gname}' has small sample size (n={n} <= 30): a bar chart "
                "conceals individual observations and potential multimodality."
            )

        if dist["dips_below_zero"]:
            g_flags.append("bar_sd_dips_below_zero")
            warnings_out.append(
                f"Group '{gname}': mean - SD ({dist['mean_minus_sd']:.4g}) dips below 0 "
                "on non-negative data. Keep original mean/SD in table/caption, but do "
                "not plot symmetric ±SD error bars extending below 0."
            )

        if dist["skewness_assessment"] in ("heavy_right_skew", "heavy_left_skew"):
            g_flags.append("heavy_skew_misrepresented_by_bar_sd")
            warnings_out.append(
                f"Group '{gname}' exhibits {dist['skewness_assessment']} "
                f"(skewness={dist['skewness']:.2f}, mean={dist['mean']:.4g}, "
                f"median={dist['median']:.4g}): bar+SD misrepresents asymmetric spread."
            )

        group_reports[gname] = {
            "distribution": dist,
            "flags": g_flags,
        }
        for fl in g_flags:
            if fl not in flags:
                flags.append(fl)

    if "insufficient_data_need_raw_samples" in flags:
        recommendations.append(
            "Plot individual raw sample markers directly (dot/strip plot) and report exact values."
        )
    if "bar_sd_dips_below_zero" in flags or "heavy_skew_misrepresented_by_bar_sd" in flags:
        recommendations.append(
            "Replace plain bar+SD with a raincloud plot, boxplot+jittered raw points, "
            "or median+IQR/asymmetric bootstrap CI; preserve original mean and SD in "
            "the figure caption or accompanying table."
        )
    elif "small_n_hidden_by_bar" in flags:
        recommendations.append(
            "Overlay jittered raw observations on a dot/boxplot or raincloud summary "
            "rather than showing opaque bars alone."
        )

    appropriate = len(flags) == 0
    if "bar_sd_dips_below_zero" in flags or "insufficient_data_need_raw_samples" in flags:
        status = "warning"
    elif flags:
        status = "warning"
    else:
        status = "pass"

    return {
        "status": status,
        "appropriate": appropriate,
        "value_col": value_col,
        "group_col": group_col,
        "non_negative": bool(non_negative),
        "flags": flags,
        "groups": group_reports,
        "warnings": warnings_out,
        "recommendations": recommendations,
        "preserve_original_stats": True,
    }


# ---------------------------------------------------------------------------
# 3. Time-series lag-1 autocorrelation check
# ---------------------------------------------------------------------------
def check_timeseries_autocorr(values: Any) -> dict[str, Any]:
    """Compute lag-1 autocorrelation ``r1`` and recommend block bootstrap.

    Recommends circular block bootstrap whenever ``|r1| > 0.25`` and
    ``n >= 10``.
    """
    arr, n_raw, n_missing = _extract_1d_array(values)
    n = int(arr.size)

    if n < 4:
        return {
            "n": n,
            "n_raw": n_raw,
            "n_missing": n_missing,
            "lag1_autocorr": None,
            "r1": None,
            "se_white_noise": None,
            "significant_autocorr": False,
            "recommend_block_bootstrap": False,
            "suggested_block_len": None,
            "effective_sample_size": float(n),
            "status": "insufficient_data_need_raw_samples",
            "warning": (
                f"n={n} (< 4) is insufficient to estimate lag-1 autocorrelation; "
                "insufficient_data_need_raw_samples."
            ),
            "recommendation": "Provide a longer series or plot raw temporal trajectory.",
        }

    centered = arr - float(np.mean(arr))
    denom = float(np.dot(centered, centered))
    if denom <= 1e-15:
        r1 = 0.0
    else:
        r1 = float(np.dot(centered[:-1], centered[1:]) / denom)
        r1 = max(-1.0, min(1.0, r1))

    se_white = float(1.0 / math.sqrt(n))
    significant = bool(abs(r1) > 1.96 * se_white)
    recommend_block = bool(abs(r1) > 0.25 and n >= 10)

    # Effective sample size for AR(1) mean estimation: n_eff = n * (1 - r1)/(1 + r1)
    if r1 >= 0.999:
        n_eff = 1.0
    elif r1 > 0.0:
        n_eff = max(1.0, min(float(n), float(n) * (1.0 - r1) / (1.0 + r1)))
    else:
        n_eff = float(n)

    # Rule-of-thumb circular block length (Politis-White / cube-root scaled by |r1|)
    if recommend_block:
        base_len = max(2, int(round(n ** (1.0 / 3.0))))
        if abs(r1) >= 0.7:
            base_len = max(base_len, int(round(1.5 * (n ** (1.0 / 3.0)))))
        suggested_block_len = int(max(2, min(n // 3, base_len)))
    else:
        suggested_block_len = 1

    warning: Optional[str] = None
    if n_missing > 0:
        warning = (
            f"{n_missing} missing/non-finite entries were dropped before lag-1 "
            "autocorrelation calculation; verify equal time spacing."
        )
    if recommend_block:
        ac_msg = (
            f"Substantial lag-1 autocorrelation detected (r1={r1:.3f}, n={n}, "
            f"n_eff≈{n_eff:.1f}). Standard iid bootstrap or t-CI will underestimate "
            f"uncertainty; use circular_block_bootstrap_ci(block_len={suggested_block_len})."
        )
        warning = f"{warning} {ac_msg}".strip() if warning else ac_msg

    recommendation = (
        f"Use circular_block_bootstrap_ci (suggested block_len={suggested_block_len}) "
        "with error_type='ci95_block_bootstrap'."
        if recommend_block
        else "Lag-1 autocorrelation is mild; standard iid bootstrap is acceptable if no higher-order periodicity exists."
    )

    return {
        "n": n,
        "n_raw": n_raw,
        "n_missing": n_missing,
        "lag1_autocorr": round(r1, 6),
        "r1": round(r1, 6),
        "se_white_noise": round(se_white, 6),
        "significant_autocorr": significant,
        "recommend_block_bootstrap": recommend_block,
        "suggested_block_len": suggested_block_len,
        "effective_sample_size": round(n_eff, 2),
        "status": "warning" if recommend_block else "pass",
        "warning": warning,
        "recommendation": recommendation,
    }


# ---------------------------------------------------------------------------
# 4. Physical marker spacing & overlap check
# ---------------------------------------------------------------------------
def check_physical_marker_spacing(
    values: Any,
    axis_span: Union[float, Sequence[float]],
    panel_width_mm: float,
    marker_pt: float = 4.5,
) -> dict[str, Any]:
    """Compute physical center-to-center marker spacing in mm vs marker diameter.

    Flags guaranteed visual overlap (e.g., dense line markers in narrow panels).
    """
    arr, _, _ = _extract_1d_array(values)
    panel_mm = float(panel_width_mm)
    if panel_mm <= 0:
        raise ValueError("panel_width_mm must be positive.")
    mpt = float(marker_pt)
    if mpt <= 0:
        raise ValueError("marker_pt must be positive.")

    if isinstance(axis_span, (tuple, list, np.ndarray)):
        if len(axis_span) != 2:
            raise ValueError("axis_span sequence must have length 2: (vmin, vmax).")
        span = abs(float(axis_span[1]) - float(axis_span[0]))
    else:
        span = abs(float(axis_span))
    if span <= 0:
        raise ValueError("axis_span must be positive.")

    marker_diameter_mm = mpt * 25.4 / 72.0
    n = int(arr.size)
    if n < 2:
        return {
            "n_points": n,
            "panel_width_mm": panel_mm,
            "axis_span": span,
            "marker_pt": mpt,
            "marker_diameter_mm": round(marker_diameter_mm, 4),
            "min_spacing_mm": None,
            "median_spacing_mm": None,
            "overlap_count": 0,
            "severe_overlap_count": 0,
            "overlap_fraction": 0.0,
            "guaranteed_overlap": False,
            "max_non_overlapping_marker_pt": mpt,
            "recommended_markevery": 1,
            "warning": None,
        }

    sorted_vals = np.sort(arr)
    gaps_data = np.diff(sorted_vals)
    gaps_mm = (gaps_data / span) * panel_mm

    min_spacing_mm = float(np.min(gaps_mm))
    median_spacing_mm = float(np.median(gaps_mm))
    overlap_count = int(np.count_nonzero(gaps_mm < marker_diameter_mm))
    severe_overlap_count = int(np.count_nonzero(gaps_mm < 0.7 * marker_diameter_mm))
    overlap_fraction = float(overlap_count / gaps_mm.size)
    guaranteed_overlap = bool(min_spacing_mm < marker_diameter_mm)

    max_safe_pt = (min_spacing_mm * 72.0 / 25.4) if min_spacing_mm > 0 else 0.0
    if median_spacing_mm > 0:
        rec_markevery = max(1, int(math.ceil((1.35 * marker_diameter_mm) / median_spacing_mm)))
    else:
        rec_markevery = max(1, n // 10)

    warning: Optional[str] = None
    if guaranteed_overlap:
        warning = (
            f"Guaranteed marker overlap: min center-to-center spacing is "
            f"{min_spacing_mm:.2f} mm < marker diameter {marker_diameter_mm:.2f} mm "
            f"({mpt:.1f} pt) across {panel_mm:.1f} mm panel "
            f"({overlap_count}/{gaps_mm.size} adjacent pairs overlap). "
            f"Consider markevery={rec_markevery}, line-only encoding, smaller "
            f"markers (<= {max_safe_pt:.1f} pt), or wider panel."
        )

    return {
        "n_points": n,
        "panel_width_mm": panel_mm,
        "axis_span": span,
        "marker_pt": mpt,
        "marker_diameter_mm": round(marker_diameter_mm, 4),
        "min_spacing_mm": round(min_spacing_mm, 4),
        "median_spacing_mm": round(median_spacing_mm, 4),
        "overlap_count": overlap_count,
        "severe_overlap_count": severe_overlap_count,
        "overlap_fraction": round(overlap_fraction, 4),
        "guaranteed_overlap": guaranteed_overlap,
        "max_non_overlapping_marker_pt": round(max_safe_pt, 2),
        "recommended_markevery": rec_markevery,
        "warning": warning,
    }


# ---------------------------------------------------------------------------
# 5. Circular block bootstrap CI (for autocorrelated / rolling-window series)
# ---------------------------------------------------------------------------
def circular_block_bootstrap_ci(
    values: Any,
    block_len: int = 3,
    n_resamples: int = 5000,
    ci: float = 0.95,
    seed: int = 42,
    stat_fn: Callable = np.mean,
) -> dict[str, Any]:
    """Circular block bootstrap confidence interval (Politis & Romano, 1992).

    Designed for temporally autocorrelated series and overlapping rolling
    windows (e.g., 28-day rolling metrics) where standard iid resampling
    underestimates uncertainty.

    Returns
    -------
    dict
        ``estimate``, ``lo``, ``hi``, ``ci_low``, ``ci_high``, ``ci``, ``se``,
        ``block_len``, ``n``, ``n_resamples``, ``seed``, ``method``, ``warning``.
    """
    if int(n_resamples) < 1:
        raise ValueError("n_resamples must be >= 1.")
    if not (0.0 < float(ci) < 1.0):
        raise ValueError("ci must be strictly between 0 and 1.")
    if int(block_len) < 1:
        raise ValueError("block_len must be >= 1.")

    arr, _, n_missing = _extract_1d_array(values)
    n = int(arr.size)
    if n == 0:
        raise ValueError("values contains no finite observations.")

    effective_block = min(int(block_len), n)
    warning: Optional[str] = None
    if n_missing > 0:
        warning = f"{n_missing} non-finite values dropped prior to block resampling."
    if n < 4:
        msg = f"n={n} (< 4): insufficient_data_need_raw_samples for reliable block bootstrap."
        warning = f"{warning} {msg}".strip() if warning else msg
    elif effective_block != int(block_len):
        msg = f"block_len ({block_len}) exceeded n ({n}); clamped to {effective_block}."
        warning = f"{warning} {msg}".strip() if warning else msg

    estimate = float(np.asarray(stat_fn(arr)).ravel()[0])
    if n == 1:
        return {
            "estimate": estimate,
            "lo": estimate,
            "hi": estimate,
            "ci_low": estimate,
            "ci_high": estimate,
            "ci": (estimate, estimate),
            "ci_level": float(ci),
            "se": 0.0,
            "block_len": effective_block,
            "n": n,
            "n_resamples": int(n_resamples),
            "seed": seed,
            "method": "circular_block_bootstrap",
            "warning": warning,
        }

    n_blocks = int(math.ceil(n / effective_block))
    offsets = np.arange(effective_block, dtype=np.int64)
    rng = np.random.default_rng(seed)

    batch = max(1, min(int(n_resamples), _MAX_BATCH_ELEMENTS // max(n, 1)))
    boot = np.empty(int(n_resamples), dtype=float)
    filled = 0
    while filled < n_resamples:
        b = min(batch, int(n_resamples) - filled)
        starts = rng.integers(0, n, size=(b, n_blocks))
        # Broadcast starts (b, n_blocks, 1) + offsets (1, 1, block_len) modulo n
        idx = (starts[:, :, None] + offsets[None, None, :]) % n
        idx = idx.reshape(b, n_blocks * effective_block)[:, :n]
        samples = arr[idx]
        try:
            vals = np.asarray(stat_fn(samples, axis=1), dtype=float).ravel()
        except TypeError:
            vals = np.array(
                [float(np.asarray(stat_fn(samples[i])).ravel()[0]) for i in range(b)],
                dtype=float,
            )
        boot[filled : filled + b] = vals
        filled += b

    alpha = (1.0 - float(ci)) / 2.0
    lo, hi = (float(v) for v in np.percentile(boot, [100.0 * alpha, 100.0 * (1.0 - alpha)]))
    se = float(np.std(boot, ddof=1)) if boot.size > 1 else 0.0

    return {
        "estimate": estimate,
        "lo": lo,
        "hi": hi,
        "ci_low": lo,
        "ci_high": hi,
        "ci": (lo, hi),
        "ci_level": float(ci),
        "se": se,
        "block_len": effective_block,
        "n": n,
        "n_resamples": int(n_resamples),
        "seed": seed,
        "method": "circular_block_bootstrap",
        "warning": warning,
    }


# ---------------------------------------------------------------------------
# 6. End-to-end statistical plan auditor
# ---------------------------------------------------------------------------
def audit_statistical_plan(
    csv_path_or_df: Union[str, Path, pd.DataFrame],
    chart_type: str,
    value_col: str,
    group_col: Optional[str] = None,
    error_type: Optional[str] = None,
    unit: Optional[str] = None,
    paired: bool = False,
    time_series: bool = False,
    panel_width_mm: Optional[float] = None,
    x_col: Optional[str] = None,
    non_negative: Optional[bool] = None,
    marker_pt: float = 4.5,
) -> dict[str, Any]:
    """Audit a proposed visualization & statistical plan against raw data.

    Returns a structured JSON-serializable report dict with ``status``
    (``"pass"``, ``"warning"``, or ``"fail"``), ``errors``, ``warnings``,
    ``notes``, and detailed sub-checks.
    """
    errors: list[str] = []
    warnings_out: list[str] = []
    notes: list[str] = []
    checks: dict[str, Any] = {}

    chart_key = str(chart_type).strip().lower().replace("-", "_").replace(" ", "_")

    try:
        df = _load_dataframe(csv_path_or_df)
    except Exception as exc:
        return {
            "status": "fail",
            "chart_type": chart_key,
            "value_col": value_col,
            "group_col": group_col,
            "errors": [f"Failed to load data: {type(exc).__name__}: {exc}"],
            "warnings": [],
            "notes": [],
            "checks": {},
        }

    if value_col not in df.columns:
        errors.append(
            f"value_col={value_col!r} not found in data columns {list(df.columns)}."
        )
        return {
            "status": "fail",
            "chart_type": chart_key,
            "value_col": value_col,
            "group_col": group_col,
            "errors": errors,
            "warnings": warnings_out,
            "notes": notes,
            "checks": checks,
        }

    if group_col is not None and group_col not in df.columns:
        errors.append(
            f"group_col={group_col!r} not found in data columns {list(df.columns)}."
        )

    # 1. Uncertainty semantics audit
    canon_err = _canonicalize_error_type(error_type)
    needs_error_semantic = any(
        tok in chart_key
        for tok in ("bar", "interval", "forest", "error", "ci", "paired_diff", "band")
    )
    if error_type is not None and canon_err not in UNCERTAINTY_SEMANTICS:
        errors.append(
            f"Unrecognized or ambiguous error_type={error_type!r}. Specify one of: "
            f"{sorted(UNCERTAINTY_SEMANTICS)}."
        )
    elif canon_err is None and needs_error_semantic:
        warnings_out.append(
            f"chart_type={chart_type!r} normally displays uncertainty/spread, but "
            "error_type was not specified. Explicitly declare one of "
            f"{sorted(UNCERTAINTY_SEMANTICS)}."
        )
    elif canon_err is not None:
        sem_info = describe_uncertainty_semantic(canon_err)
        checks["uncertainty_semantic"] = sem_info
        notes.append(
            f"Uncertainty semantic: {sem_info['name']} ({sem_info['category']}). "
            f"Recommended caption label: {sem_info['recommended_label']}."
        )
        if canon_err == "sem":
            warnings_out.append(
                "SEM is narrower than both SD and 95% CI (~68% interval). "
                "Prefer 95% CI for inference or SD/IQR for spread, and always state n."
            )

    if not unit or not str(unit).strip():
        warnings_out.append(
            "Measurement unit was not provided; always include physical or metric "
            "units in axis labels and captions."
        )
    else:
        notes.append(f"Declared measurement unit: {unit}.")

    # 2. Distribution audit (overall and per-group)
    overall_dist = analyze_distribution(
        df[value_col].to_numpy(), non_negative_domain=non_negative
    )
    checks["distribution_overall"] = overall_dist
    if overall_dist["skewness_assessment"] == "insufficient_data_need_raw_samples":
        warnings_out.append(
            "Overall sample size < 4 (insufficient_data_need_raw_samples): "
            "show individual observations directly."
        )
    for w in overall_dist["warnings"]:
        if w not in warnings_out:
            warnings_out.append(w)

    # Check log-axis impossibility
    if "log" in chart_key and "symlog" not in chart_key:
        if overall_dist["has_negatives"] or overall_dist["has_zeros"]:
            errors.append(
                f"Log-scale chart ({chart_type!r}) is invalid because {value_col!r} "
                f"contains zeros or negative values (min={overall_dist['min']})."
            )

    # Check t-CI on heavily skewed small-n data
    if canon_err == "ci95_t":
        if (
            overall_dist["n"] < 30
            and overall_dist["skewness_assessment"]
            in ("heavy_right_skew", "heavy_left_skew")
        ):
            warnings_out.append(
                "Parametric ci95_t requested on heavily skewed small-n data "
                f"(n={overall_dist['n']}, skewness={overall_dist['skewness']:.2f}); "
                "prefer ci95_bootstrap or quantile_interval."
            )

    # 3. Bar + SD check
    if "bar" in chart_key and group_col in (None, *df.columns):
        effective_non_neg = (
            bool(non_negative)
            if non_negative is not None
            else (not overall_dist["has_negatives"])
        )
        bar_check = check_bar_sd_appropriateness(
            df, value_col=value_col, group_col=group_col, non_negative=effective_non_neg
        )
        checks["bar_sd_check"] = bar_check
        for w in bar_check["warnings"]:
            if w not in warnings_out:
                warnings_out.append(w)
        notes.extend(bar_check["recommendations"])

    # 4. Paired design check
    if paired:
        if group_col is not None and group_col in df.columns:
            counts = df.groupby(group_col)[value_col].count().to_dict()
            checks["paired_group_counts"] = {str(k): int(v) for k, v in counts.items()}
            if len(set(counts.values())) > 1:
                errors.append(
                    f"paired=True declared, but group counts in {group_col!r} are unequal: {counts}."
                )
        if any(tok in chart_key for tok in ("bar", "box", "violin")) and "paired" not in chart_key:
            warnings_out.append(
                "paired=True: unpaired bar/box/violin plots obscure within-pair differences. "
                "Prefer paired Gardner-Altman diff plot, slopegraph, or paired forest plot."
            )
        notes.append(
            "Paired design: compute paired differences before bootstrapping (paired_bootstrap_diff)."
        )

    # 5. Time-series autocorrelation check
    if time_series:
        ts_check = check_timeseries_autocorr(df[value_col].to_numpy())
        checks["timeseries_autocorr"] = ts_check
        if ts_check.get("recommend_block_bootstrap"):
            if canon_err in ("ci95_bootstrap", "ci95_t", "sem"):
                warnings_out.append(
                    f"Time series has lag-1 autocorr r1={ts_check['r1']:.3f} (> 0.25), "
                    f"but error_type={canon_err!r} assumes independence. Switch to "
                    f"error_type='ci95_block_bootstrap' (suggested block_len={ts_check['suggested_block_len']})."
                )
            elif ts_check.get("warning"):
                warnings_out.append(ts_check["warning"])
        elif ts_check.get("warning"):
            notes.append(ts_check["warning"])

    # 6. Physical marker spacing check
    if panel_width_mm is not None:
        if x_col is not None and x_col in df.columns:
            x_vals = pd.to_numeric(df[x_col], errors="coerce").dropna().to_numpy()
        else:
            x_vals = np.arange(len(df), dtype=float)
        if x_vals.size >= 2 and float(np.max(x_vals) - np.min(x_vals)) > 0:
            spacing = check_physical_marker_spacing(
                x_vals,
                axis_span=(float(np.min(x_vals)), float(np.max(x_vals))),
                panel_width_mm=float(panel_width_mm),
                marker_pt=marker_pt,
            )
            checks["physical_marker_spacing"] = spacing
            if spacing["guaranteed_overlap"] and spacing["warning"]:
                warnings_out.append(spacing["warning"])

    if errors:
        status = "fail"
    elif warnings_out:
        status = "warning"
    else:
        status = "pass"

    return {
        "status": status,
        "chart_type": chart_key,
        "value_col": value_col,
        "group_col": group_col,
        "error_type": canon_err,
        "unit": unit,
        "paired": bool(paired),
        "time_series": bool(time_series),
        "errors": errors,
        "warnings": warnings_out,
        "notes": notes,
        "checks": checks,
    }
