"""Deterministic publication-grade chart recommendation engine for SciFig Classic.

Routes a structured ``RecommendationQuery`` (optionally backed by a real
DataFrame or CSV path for auto-profiling) across 11 core scientific scenarios
and 11 research domains, returning:
- Top 2–3 recommended chart specs (mapped to SciFig Classic primitives and templates),
- Optional alternatives,
- Explicit ``not_recommended`` charts with statistical/perceptual justifications,
- Rationale,
- Explicit ``statistical_constraints`` (emitting ``"insufficient_data_need_raw_samples"``
  when raw sample data is missing or ``n < 4`` rather than guessing shape),
- ``recommended_visual_encoding`` (primary channel, secondary channel, layout,
  axis transform rules, uncertainty encoding, color strategy).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Union

import numpy as np
import pandas as pd

from .stats_audit import analyze_distribution, check_timeseries_autocorr

__all__ = [
    "SUPPORTED_DOMAINS",
    "FOCUS_SCENARIOS",
    "RecommendationQuery",
    "RecommendationResult",
    "recommend_chart",
    "recommend",
]

SUPPORTED_DOMAINS: tuple[str, ...] = (
    "general",
    "statistics",
    "machine_learning",
    "deep_learning",
    "kalman_filter",
    "federated_learning",
    "time_series",
    "robotics",
    "control",
    "architecture",
    "simulation",
)

FOCUS_SCENARIOS: tuple[str, ...] = (
    "multi_method_comparison",
    "paired_difference",
    "univariate_distribution",
    "multivariate_distribution",
    "high_skew_data",
    "dense_time_series",
    "hyperparameter_sensitivity",
    "high_dimensional_data",
    "confidence_intervals",
    "algorithm_architecture",
    "network_spatial_data",
)


@dataclass
class RecommendationQuery:
    """Structured query describing a scientific visualization task."""

    research_question: str = ""
    data_fields: Union[list[str], dict[str, str]] = field(default_factory=list)
    data_types: Union[dict[str, str], list[str]] = field(default_factory=dict)
    num_methods: int = 1
    sample_size: Optional[int] = None
    is_paired: bool = False
    is_repeated_measures: bool = False
    is_time_series: bool = False
    has_multi_seed: bool = False
    has_zeros_or_negatives: Optional[bool] = None
    has_outliers: Optional[bool] = None
    target_width_mm: float = 140.0
    domain: str = "general"
    # Optional auto-profiling inputs
    df: Any = None
    csv_path: Optional[Union[str, Path]] = None
    value_col: Optional[str] = None
    group_col: Optional[str] = None
    x_col: Optional[str] = None
    scenario: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RecommendationQuery":
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


class RecommendationResult(dict):
    """Dict-based recommendation result supporting both key and attribute access."""

    def __getattr__(self, item: str) -> Any:
        try:
            return self[item]
        except KeyError as exc:
            raise AttributeError(item) from exc

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(dict(self))


# ---------------------------------------------------------------------------
# Auto-profiling from CSV / DataFrame
# ---------------------------------------------------------------------------
def _profile_dataframe(query: RecommendationQuery) -> tuple[RecommendationQuery, Optional[dict[str, Any]]]:
    """Populate missing query metadata from ``query.df`` or ``query.csv_path``."""
    q = copy.copy(query)
    df: Optional[pd.DataFrame] = None
    if q.df is not None:
        df = q.df if isinstance(q.df, pd.DataFrame) else pd.DataFrame(q.df)
    elif q.csv_path is not None:
        p = Path(q.csv_path)
        if not p.is_file():
            raise FileNotFoundError(f"csv_path not found: {p}")
        df = pd.read_csv(p)

    if df is None or df.empty:
        return q, None

    inferred_types: dict[str, str] = {}
    numeric_cols: list[str] = []
    categorical_cols: list[str] = []
    time_cols: list[str] = []

    for col in df.columns:
        cname = str(col)
        s = df[col]
        low = cname.lower()
        if pd.api.types.is_datetime64_any_dtype(s) or any(
            tok in low for tok in ("time", "date", "epoch", "round", "step", "timestamp")
        ):
            inferred_types[cname] = "time_or_ordered"
            time_cols.append(cname)
            if pd.api.types.is_numeric_dtype(s):
                numeric_cols.append(cname)
        elif pd.api.types.is_bool_dtype(s):
            inferred_types[cname] = "boolean"
            categorical_cols.append(cname)
        elif pd.api.types.is_numeric_dtype(s):
            inferred_types[cname] = "numeric"
            numeric_cols.append(cname)
        else:
            inferred_types[cname] = "categorical"
            categorical_cols.append(cname)

    if not q.data_fields:
        q.data_fields = list(df.columns.astype(str))
    if not q.data_types:
        q.data_types = inferred_types

    # Choose group_col and value_col if omitted
    group_col = q.group_col
    if group_col is None:
        for cand in categorical_cols:
            if any(tok in cand.lower() for tok in ("method", "model", "algo", "group", "filter", "variant")):
                group_col = cand
                break
        if group_col is None and categorical_cols:
            group_col = categorical_cols[0]

    value_col = q.value_col
    if value_col is None:
        non_time_num = [c for c in numeric_cols if c not in time_cols and c != "seed"]
        value_col = non_time_num[0] if non_time_num else (numeric_cols[0] if numeric_cols else None)

    if group_col is not None and group_col in df.columns:
        n_groups = int(df[group_col].nunique(dropna=True))
        if q.num_methods <= 1 and n_groups > 1:
            q.num_methods = n_groups

    if any(str(c).lower() in ("seed", "run", "trial", "mc_run") for c in df.columns):
        q.has_multi_seed = True

    if time_cols and not q.is_time_series:
        if any(tok in t.lower() for t in time_cols for tok in ("time", "date", "epoch", "round", "step")):
            q.is_time_series = True

    profile: dict[str, Any] = {
        "n_rows": int(len(df)),
        "n_cols": int(df.shape[1]),
        "numeric_cols": numeric_cols,
        "categorical_cols": categorical_cols,
        "time_cols": time_cols,
        "inferred_value_col": value_col,
        "inferred_group_col": group_col,
        "distribution": None,
        "autocorr": None,
    }

    if value_col is not None and value_col in df.columns:
        vals = pd.to_numeric(df[value_col], errors="coerce").dropna().to_numpy()
        dist = analyze_distribution(vals)
        profile["distribution"] = dist

        if q.sample_size is None:
            if group_col is not None and group_col in df.columns:
                per_group = df.groupby(group_col)[value_col].count()
                q.sample_size = int(per_group.min()) if len(per_group) else int(dist["n"])
                profile["per_group_n"] = {str(k): int(v) for k, v in per_group.items()}
            else:
                q.sample_size = int(dist["n"])

        if q.has_zeros_or_negatives is None:
            q.has_zeros_or_negatives = bool(dist["has_zeros"] or dist["has_negatives"])

        if q.has_outliers is None:
            out_frac = dist.get("shape_diagnostics", {}).get("outlier_fraction_iqr", 0.0)
            q.has_outliers = bool(out_frac and out_frac > 0.0)

        if q.is_time_series and dist["n"] >= 4:
            profile["autocorr"] = check_timeseries_autocorr(vals)
    elif q.sample_size is None:
        q.sample_size = int(len(df))

    return q, profile


# ---------------------------------------------------------------------------
# Deterministic scenario classifier (11 scenarios)
# ---------------------------------------------------------------------------
def _detect_scenario(
    q: RecommendationQuery,
    profile: Optional[dict[str, Any]],
) -> str:
    if q.scenario and q.scenario in FOCUS_SCENARIOS:
        return q.scenario

    text = f"{q.research_question} {' '.join(q.data_fields if isinstance(q.data_fields, list) else q.data_fields.keys())}".lower()
    domain = str(q.domain).strip().lower()

    # 1. Architecture / pipeline / flowchart
    if domain == "architecture" or any(
        k in text
        for k in (
            "architecture",
            "flowchart",
            "pipeline",
            "framework",
            "diagram",
            "schematic",
            "transformer block",
            "predict-update",
            "架构",
            "流程图",
            "示意图",
        )
    ):
        return "algorithm_architecture"

    # 2. Hyperparameter sensitivity
    if any(
        k in text
        for k in (
            "hyperparam",
            "sensitivity",
            "grid search",
            "ablation grid",
            "learning rate",
            "regularization",
            "lambda",
            "超参数",
            "参数敏感",
        )
    ):
        return "hyperparameter_sensitivity"

    # 3. Network / spatial / trajectory / field
    if (
        domain in ("robotics", "control")
        and any(k in text for k in ("trajectory", "path", "pose", "spatial", "2d", "3d", "map", "轨迹"))
    ) or any(
        k in text
        for k in (
            "trajectory",
            "spatial",
            "network",
            "graph",
            "topology",
            "field",
            "contour",
            "lorenz",
            "phase portrait",
            "attractor",
            "轨迹",
            "空间",
            "等高线",
            "相图",
            "网络",
        )
    ):
        return "network_spatial_data"

    # 4. Paired difference / repeated measures
    if q.is_paired or q.is_repeated_measures or any(
        k in text
        for k in ("paired", "before and after", "pre/post", "within-subject", "matched", "配对", "差值")
    ):
        return "paired_difference"

    # 5. Confidence intervals / effect size / forest / meta-analysis
    if any(
        k in text
        for k in (
            "confidence interval",
            "effect size",
            "forest",
            "odds ratio",
            "hazard ratio",
            "bootstrap ci",
            "rliable",
            "interval estimate",
            "置信区间",
            "效应量",
            "森林图",
        )
    ):
        return "confidence_intervals"

    # 6. Dense time series / convergence / rounds / epochs
    if q.is_time_series or domain == "time_series" or any(
        k in text
        for k in (
            "time series",
            "temporal",
            "rolling",
            "convergence",
            "epoch",
            "communication round",
            "autocorr",
            "forecast",
            "state error",
            "kalman gain",
            "时序",
            "时间序列",
            "收敛",
            "轮次",
        )
    ):
        return "dense_time_series"

    # 7. High-skew data (ONLY from joint shape diagnostics or explicit mention — NEVER CV alone!)
    dist = profile.get("distribution") if profile else None
    heavy_skew_from_data = bool(
        dist
        and dist.get("skewness_assessment") in ("heavy_right_skew", "heavy_left_skew")
    )
    if heavy_skew_from_data or any(
        k in text
        for k in (
            "heavy tail",
            "heavy-tail",
            "skew",
            "long tail",
            "long-tail",
            "power law",
            "pareto tail",
            "extreme value",
            "偏态",
            "长尾",
            "重尾",
        )
    ):
        return "high_skew_data"

    # 8. High-dimensional data
    n_num = len(profile["numeric_cols"]) if profile else (
        sum(1 for t in q.data_types.values() if "num" in str(t).lower())
        if isinstance(q.data_types, dict)
        else 0
    )
    if n_num >= 6 or any(
        k in text
        for k in (
            "high dimensional",
            "high-dimensional",
            "embedding",
            "tsne",
            "t-sne",
            "umap",
            "pca",
            "many metrics",
            "multi-metric",
            "高维",
            "降维",
        )
    ):
        return "high_dimensional_data"

    # 9. Multivariate distribution / correlation / joint relationship
    if any(
        k in text
        for k in (
            "correlation",
            "multivariate",
            "relationship",
            "regression",
            "joint distribution",
            "scatter",
            "trade-off",
            "tradeoff",
            "pareto",
            "flops",
            "相关性",
            "多变量",
            "回归",
            "权衡",
        )
    ):
        return "multivariate_distribution"

    # 10. Multi-method comparison
    if q.num_methods >= 2 or q.has_multi_seed or any(
        k in text
        for k in (
            "compare",
            "comparison",
            "benchmark",
            "baseline",
            "ablation",
            "ranking",
            "methods",
            "models",
            "对比",
            "消融",
            "基准",
        )
    ):
        return "multi_method_comparison"

    # 11. Univariate distribution
    return "univariate_distribution"


# ---------------------------------------------------------------------------
# Scenario catalog (all 11 scenarios -> deterministic chart specs)
# ---------------------------------------------------------------------------
def _build_scenario_bundle(
    scenario: str,
    q: RecommendationQuery,
    profile: Optional[dict[str, Any]],
) -> dict[str, Any]:
    domain = str(q.domain).strip().lower()
    narrow = float(q.target_width_mm) <= 95.0
    n = q.sample_size
    has_zero_neg = q.has_zeros_or_negatives

    # Base encoding & layout guidance
    layout_note = (
        f"Single-column compact layout ({q.target_width_mm:.1f} mm): prefer vertical stacking, "
        "horizontal category labels, direct labeling or top figure legend."
        if narrow
        else f"Double-column / standard layout ({q.target_width_mm:.1f} mm): supports 2-panel side-by-side "
        "or asymmetric GridSpec with aligned y-labels and unified top legend."
    )

    axis_rules: list[str] = [
        "Keep linear axes by default unless spanning >= 2 orders of magnitude with strictly positive values.",
    ]
    if has_zero_neg is True:
        axis_rules.append(
            "Zeros or negative values are present: standard log scale is INVALID; use linear or explicitly justified symlog."
        )
    elif has_zero_neg is None:
        axis_rules.append(
            "Verify min(x) > 0 before enabling any log scale; never apply log transform based on CV alone."
        )

    if scenario == "multi_method_comparison":
        rec = []
        if q.has_multi_seed or domain in ("machine_learning", "deep_learning"):
            rec.append(
                {
                    "rank": 1,
                    "chart_type": "rliable_interval_and_profile",
                    "title": "Stratified Bootstrap CI Interval Plot + Performance Profile",
                    "primitives": ["Interval", "Density", "Reference"],
                    "template_ids": ["24_multi_seed_rliable", "11_forest_plot"],
                    "when_to_use": "Multi-seed / multi-task ML benchmarks comparing >= 2 methods rigorously.",
                }
            )
            rec.append(
                {
                    "rank": 2,
                    "chart_type": "raincloud_or_box_jitter",
                    "title": "Raincloud or Boxplot + Jittered Raw Seeds",
                    "primitives": ["Distribution", "Annotation"],
                    "template_ids": ["10_raincloud_summary", "08_boxplot"],
                    "when_to_use": "Shows per-seed / per-trial distribution alongside mean/median without bar-chart bias.",
                }
            )
            rec.append(
                {
                    "rank": 3,
                    "chart_type": "horizontal_cleveland_dot",
                    "title": "Horizontal Ranked Dot / Ablation Delta Plot",
                    "primitives": ["Interval", "Reference"],
                    "template_ids": ["06_horizontal_dot", "21_ablation_study"],
                    "when_to_use": "Clean ranking with long method names or ablation deltas without rotated x-labels.",
                }
            )
        elif domain == "kalman_filter":
            rec = [
                {
                    "rank": 1,
                    "chart_type": "monte_carlo_rmse_distribution",
                    "title": "Monte Carlo RMSE Boxplot+Jitter + Noise Sensitivity Curve",
                    "primitives": ["Distribution", "Line"],
                    "template_ids": ["30_rmse_comparison", "08_boxplot"],
                    "when_to_use": "Comparing KF/EKF/UKF/PF/adaptive_filter estimation accuracy across Monte Carlo trials.",
                },
                {
                    "rank": 2,
                    "chart_type": "horizontal_interval_ranking",
                    "title": "Horizontal Interval Plot with Exact Numeric Table",
                    "primitives": ["Interval", "Reference"],
                    "template_ids": ["11_forest_plot", "06_horizontal_dot"],
                    "when_to_use": "Compact journal-width comparison with exact RMSE and 95% CI table.",
                },
            ]
        elif domain == "federated_learning":
            rec = [
                {
                    "rank": 1,
                    "chart_type": "fl_client_distribution_and_comm",
                    "title": "Client Accuracy Distribution + Communication Cost Trade-off",
                    "primitives": ["Distribution", "Line"],
                    "template_ids": ["33_fl_client_heterogeneity", "35_fl_comm_cost_perf"],
                    "when_to_use": "Comparing FedAvg/FedProx/SCAFFOLD/MOON on fairness and communication efficiency.",
                },
                {
                    "rank": 2,
                    "chart_type": "fl_rounds_convergence",
                    "title": "Communication Rounds vs Accuracy/Loss (Multi-Seed CI)",
                    "primitives": ["Line", "Reference"],
                    "template_ids": ["32_fl_rounds_accuracy", "03_line_error_band"],
                    "when_to_use": "Tracking convergence speed across FL methods.",
                },
            ]
        else:
            rec = [
                {
                    "rank": 1,
                    "chart_type": "horizontal_cleveland_dot_ci",
                    "title": "Horizontal Ranked Dot / Interval Plot with Exact Table",
                    "primitives": ["Interval", "Reference"],
                    "template_ids": ["06_horizontal_dot", "11_forest_plot"],
                    "when_to_use": "Cleanest perceptual comparison of methods with uncertainty and long labels.",
                },
                {
                    "rank": 2,
                    "chart_type": "raincloud_summary",
                    "title": "Raincloud (Half-KDE + Raw Points + Mean/95% CI)",
                    "primitives": ["Distribution"],
                    "template_ids": ["10_raincloud_summary", "08_boxplot"],
                    "when_to_use": "When replicate samples exist and distribution shape matters.",
                },
                {
                    "rank": 3,
                    "chart_type": "grouped_bar_zero_baseline",
                    "title": "Grouped Bar Chart (Zero Baseline + Hatch + Raw Overlay)",
                    "primitives": ["Bar", "Scatter"],
                    "template_ids": ["05_grouped_bar", "21_ablation_study"],
                    "when_to_use": "Only for ratio-scale totals/counts with zero baseline and large symmetric samples.",
                },
            ]
        alts = [
            {"chart_type": "ecdf_comparison", "primitives": ["Density"], "template_ids": ["13_ecdf"]},
            {"chart_type": "pareto_efficiency_scatter", "primitives": ["Scatter", "Annotation"], "template_ids": ["23_perf_vs_compute"]},
        ]
        not_rec = [
            {
                "chart_type": "plain_bar_sd_without_raw_points",
                "reason": "Dynamite bar+SD plots hide sample size, multimodality, and skewness; on non-negative data mean-SD can imply impossible negative values.",
            },
            {
                "chart_type": "radar_spider_chart",
                "reason": "Polygon area depends arbitrarily on axis ordering and distorts radial distance comparisons.",
            },
            {
                "chart_type": "3d_bar_chart",
                "reason": "Perspective occlusion destroys accurate bar-height reading.",
            },
        ]
        encoding = {
            "primary_channel": "Position along common aligned scale (x or y)",
            "secondary_channel": "Color + marker shape / linestyle (CVD & grayscale redundant)",
            "layout": layout_note,
            "axis_transform_rules": axis_rules + ["Bar charts MUST include zero baseline; dot/interval plots may zoom with clear tick labels."],
            "uncertainty_encoding": "95% bootstrap CI (cross_seed_spread or ci95_bootstrap) + raw points when n <= 30.",
            "color_strategy": "Use scifig_v1 with distinct markers and line patterns.",
        }

    elif scenario == "paired_difference":
        rec = [
            {
                "rank": 1,
                "chart_type": "gardner_altman_paired_diff",
                "title": "Gardner-Altman Paired Estimation Plot (Paired Lines + Bootstrap Diff CI)",
                "primitives": ["Interval", "Scatter", "Reference"],
                "template_ids": ["12_paired_diff"],
                "when_to_use": "Shows individual subject/instance trajectories alongside exact paired mean difference and 95% CI.",
            },
            {
                "rank": 2,
                "chart_type": "paired_forest_plot",
                "title": "Paired Effect-Size Forest Plot with Filled/Hollow Zero Exclusion",
                "primitives": ["Interval", "Reference"],
                "template_ids": ["11_forest_plot"],
                "when_to_use": "Comparing paired improvements across multiple datasets, metrics, or tasks.",
            },
            {
                "rank": 3,
                "chart_type": "paired_scatter_identity",
                "title": "Method A vs Method B Scatter with y = x Identity Diagonal",
                "primitives": ["Scatter", "Reference"],
                "template_ids": ["04_scatter_regression"],
                "when_to_use": "Large number of paired instances where points above/below y=x show win rate immediately.",
            },
        ]
        alts = [
            {"chart_type": "raincloud_of_differences", "primitives": ["Distribution", "Reference"], "template_ids": ["10_raincloud_summary"]},
        ]
        not_rec = [
            {
                "chart_type": "unpaired_grouped_bar",
                "reason": "Destroys within-pair correlation, visually inflating error bars and hiding consistent paired gains.",
            },
            {
                "chart_type": "unpaired_boxplot",
                "reason": "Cannot show which individual units improved or regressed between paired conditions.",
            },
        ]
        encoding = {
            "primary_channel": "Signed paired difference Δ = A - B aligned to explicit zero line",
            "secondary_channel": "Slope connectors for individual pairs + filled vs hollow marker for CI excluding 0",
            "layout": layout_note,
            "axis_transform_rules": ["Signed differences MUST remain on linear scale with a prominent zero reference line."],
            "uncertainty_encoding": "Paired bootstrap 95% CI computed on paired differences (paired_bootstrap_diff).",
            "color_strategy": "Neutral grey pair lines; semantic accent color for positive vs negative shift.",
        }

    elif scenario == "univariate_distribution":
        rec = [
            {
                "rank": 1,
                "chart_type": "raincloud_plot",
                "title": "Raincloud Plot (Half-KDE + Jittered Raw Samples + Box/CI)",
                "primitives": ["Distribution"],
                "template_ids": ["10_raincloud_summary"],
                "when_to_use": "Gold standard for showing full shape, raw samples, and central tendency simultaneously.",
            },
            {
                "rank": 2,
                "chart_type": "ecdf_with_quantiles",
                "title": "ECDF Step Curve with P50/P95 Quantile References",
                "primitives": ["Density", "Reference"],
                "template_ids": ["13_ecdf"],
                "when_to_use": "Zero binning or bandwidth bias; reads exact percentiles directly.",
            },
            {
                "rank": 3,
                "chart_type": "boxplot_with_jitter_or_quantile_dotplot",
                "title": "Boxplot + Jittered Raw Data (or Quantile Dotplot)",
                "primitives": ["Distribution"],
                "template_ids": ["08_boxplot", "09_violin"],
                "when_to_use": "Compact multi-group summary or intuitive discrete uncertainty communication.",
            },
        ]
        alts = [
            {"chart_type": "histogram_with_kde", "primitives": ["Density"], "template_ids": ["14_histogram_kde"]},
            {"chart_type": "violin_cut0", "primitives": ["Distribution"], "template_ids": ["09_violin"]},
        ]
        not_rec = [
            {
                "chart_type": "bar_chart_mean_sd",
                "reason": "Bars conceal skewness, bimodality, outliers, and sample size.",
            },
            {
                "chart_type": "unclipped_violin_plot",
                "reason": "Violin plots without cut=0 extrapolate phantom density outside the observed [min, max] domain (e.g., below zero).",
            },
        ]
        encoding = {
            "primary_channel": "Position along metric axis + empirical density / cumulative probability",
            "secondary_channel": "Individual sample dots (alpha + jitter) + median/IQR marker",
            "layout": layout_note,
            "axis_transform_rules": axis_rules,
            "uncertainty_encoding": "Report both median [Q25, Q75] (quantile_interval) and mean ± SD when appropriate.",
            "color_strategy": "Low-saturation categorical fill with high-contrast median/CI marker.",
        }

    elif scenario == "multivariate_distribution":
        rec = [
            {
                "rank": 1,
                "chart_type": "correlation_lower_triangle_heatmap",
                "title": "Zero-Centered Diverging Correlation Heatmap (Lower Triangle)",
                "primitives": ["Heatmap"],
                "template_ids": ["15_correlation_heatmap"],
                "when_to_use": "Pairwise relationships across 3–15 continuous variables without upper-triangle redundancy.",
            },
            {
                "rank": 2,
                "chart_type": "scatter_with_trend_and_ci",
                "title": "Grouped Scatter with OLS/LOESS Trend + 95% CI (Hexbin if Dense)",
                "primitives": ["Scatter", "Annotation"],
                "template_ids": ["04_scatter_regression", "23_perf_vs_compute"],
                "when_to_use": "Continuous bivariate association, scaling law, or accuracy-vs-compute Pareto trade-off.",
            },
            {
                "rank": 3,
                "chart_type": "small_multiples_facet",
                "title": "Small-Multiples Faceted Scatter / Contour Matrix",
                "primitives": ["Facet", "Scatter", "Contour"],
                "template_ids": ["07_multi_panel", "31_heatmap_contour"],
                "when_to_use": "Stratifying multivariate relationships by subgroup or condition.",
            },
        ]
        alts = [
            {"chart_type": "confusion_matrix", "primitives": ["Heatmap"], "template_ids": ["20_confusion_matrix"]},
            {"chart_type": "2d_density_contour", "primitives": ["Contour"], "template_ids": ["31_heatmap_contour"]},
        ]
        not_rec = [
            {
                "chart_type": "rainbow_jet_heatmap",
                "reason": "Non-uniform luminance in jet/rainbow creates artificial visual bands and fails CVD/grayscale print.",
            },
            {
                "chart_type": "opaque_uncontrolled_scatter_overplot",
                "reason": "Thousands of opaque overlapping points hide the true joint density; use alpha+white-edge or hexbin/contour.",
            },
        ]
        encoding = {
            "primary_channel": "2D Cartesian position (scatter/contour) or zero-centered diverging color (correlation)",
            "secondary_channel": "Marker shape/hue or adaptive-contrast cell annotations",
            "layout": layout_note,
            "axis_transform_rules": axis_rules,
            "uncertainty_encoding": "Regression 95% CI band + exact r / R² / n annotation box.",
            "color_strategy": "Diverging zero-centered (cmc.vik / RdBu_r) for signed correlations; sequential (cmc.batlow / viridis) for density.",
        }

    elif scenario == "high_skew_data":
        rec = [
            {
                "rank": 1,
                "chart_type": "ecdf_with_tail_quantiles",
                "title": "ECDF Step Curve with P50 / P95 / P99 Tail Markers",
                "primitives": ["Density", "Reference"],
                "template_ids": ["13_ecdf"],
                "when_to_use": "Handles heavy tails and zeros/negatives gracefully without histogram bin distortion.",
            },
            {
                "rank": 2,
                "chart_type": "raincloud_median_iqr",
                "title": "Raincloud / Boxplot + Jitter with Median & IQR (+ Mean Marker)",
                "primitives": ["Distribution", "Annotation"],
                "template_ids": ["10_raincloud_summary", "08_boxplot"],
                "when_to_use": "Shows both bulk and extreme tail points while preserving original mean/SD in caption/table.",
            },
            {
                "rank": 3,
                "chart_type": "tail_exceedance_density",
                "title": "Density + Shaded Tail Exceedance Region",
                "primitives": ["Density", "Reference", "Inset"],
                "template_ids": ["14_histogram_kde"],
                "when_to_use": "Highlights tail risk P(X >= τ) with an optional zoomed inset of the tail.",
            },
        ]
        alts = [
            {
                "chart_type": "positive_only_log_ecdf_or_violin",
                "primitives": ["Density", "Distribution"],
                "template_ids": ["13_ecdf", "09_violin"],
                "note": "ONLY valid when min(x) > 0 strictly; never use if zeros or negatives exist.",
            },
        ]
        not_rec = [
            {
                "chart_type": "bar_chart_mean_plus_minus_sd",
                "reason": "Mean ± SD on heavily skewed non-negative data frequently dips below zero and severely misrepresents typical values.",
            },
            {
                "chart_type": "forced_log_axis_from_cv_alone",
                "reason": "CV alone does NOT diagnose skewness and log axes fail silently or drop points when zeros/negatives exist.",
            },
            {
                "chart_type": "truncated_one_sided_error_bars",
                "reason": "Truncating SD bars at 0 hides statistical mismatch instead of switching to honest quantile/bootstrap intervals.",
            },
        ]
        encoding = {
            "primary_channel": "Empirical quantile / cumulative probability (ECDF) or median + IQR + raw points",
            "secondary_channel": "Tail-exceedance shading or zoomed inset for extreme values",
            "layout": layout_note,
            "axis_transform_rules": axis_rules + [
                "Use linear axis with zoomed inset or ECDF when zeros/negatives exist; use log scale ONLY if strictly positive and spanning orders of magnitude."
            ],
            "uncertainty_encoding": "quantile_interval (median [Q25, Q75]) and ci95_bootstrap for mean; keep original mean/SD documented.",
            "color_strategy": "Muted base density + high-contrast accent for tail threshold / median.",
        }

    elif scenario == "dense_time_series":
        rec = [
            {
                "rank": 1,
                "chart_type": "multi_series_line_error_band",
                "title": "Multi-Series Line Plot with Error Band & Direct End-Labels",
                "primitives": ["Line", "Reference", "Inset"],
                "template_ids": (
                    ["32_fl_rounds_accuracy", "03_line_error_band"]
                    if domain == "federated_learning"
                    else ["16_train_val_loss", "17_accuracy_curve", "03_line_error_band"]
                    if domain in ("machine_learning", "deep_learning")
                    else ["26_estimation_error", "28_covariance_gain"]
                    if domain == "kalman_filter"
                    else ["02_multi_algorithm_line", "03_line_error_band"]
                ),
                "when_to_use": "Continuous temporal trajectories, training curves, or filter errors with zoomed convergence inset.",
            },
            {
                "rank": 2,
                "chart_type": "shared_x_multistate_panels",
                "title": "Shared-X Stacked Multi-Panel Time Series",
                "primitives": ["Facet", "Line", "Reference"],
                "template_ids": ["27_multidim_states", "28_covariance_gain"],
                "when_to_use": "Multiple physical variables or > 4 dense curves that would spaghetti on one axis.",
            },
            {
                "rank": 3,
                "chart_type": "temporal_regime_with_block_ci",
                "title": "Time Series with Event/Causal Spans + Circular Block Bootstrap Summary",
                "primitives": ["Line", "Reference", "Interval"],
                "template_ids": ["01_single_line", "26_estimation_error"],
                "when_to_use": "Autocorrelated or rolling-window series requiring causal cutoff wall and block-bootstrap intervals.",
            },
        ]
        alts = [
            {"chart_type": "small_multiples_facet_lines", "primitives": ["Facet", "Line"], "template_ids": ["07_multi_panel"]},
        ]
        not_rec = [
            {
                "chart_type": "dense_markers_every_point",
                "reason": "Markers on every timestep merge into solid blobs in journal column widths; use line-only or markevery.",
            },
            {
                "chart_type": "dual_y_axis_arbitrary_scales",
                "reason": "Dual y-axes invite false visual intersections; split into stacked shared-x panels instead.",
            },
            {
                "chart_type": "spaghetti_plot_over_6_series",
                "reason": "More than 5–6 overlapping curves become unreadable; use small multiples or highlight foreground vs grey background.",
            },
        ]
        encoding = {
            "primary_channel": "Horizontal time/step axis + vertical response position",
            "secondary_channel": "Color + linestyle (redundant for grayscale) + translucent uncertainty band",
            "layout": layout_note,
            "axis_transform_rules": axis_rules + [
                "Use markevery or line-only when physical point spacing < marker diameter; add causal cutoff wall between train/test."
            ],
            "uncertainty_encoding": "ci95_block_bootstrap if |r1| > 0.25 (time_series_variation), or cross_seed_spread across independent seeds.",
            "color_strategy": "Semantic encoding (truth/EKF/UKF/adaptive_filter or train/val) with thin subtle error bands (alpha 0.15–0.20).",
        }

    elif scenario == "hyperparameter_sensitivity":
        rec = [
            {
                "rank": 1,
                "chart_type": "1d_2d_hyperparam_combo",
                "title": "Dual-Panel 1D Sensitivity Curve + 2D Parameter Grid Heatmap",
                "primitives": ["Line", "Heatmap", "Annotation"],
                "template_ids": ["22_hyperparam_sensitivity"],
                "when_to_use": "Jointly showing marginal sensitivity (often log-spaced param) and pairwise interaction with best-cell highlight.",
            },
            {
                "rank": 2,
                "chart_type": "2d_contour_response_surface",
                "title": "Filled Response Surface + Labeled Isolines + Optimum Marker",
                "primitives": ["Contour", "Annotation"],
                "template_ids": ["31_heatmap_contour"],
                "when_to_use": "Smooth continuous 2-parameter sweeps where plateau width matters.",
            },
        ]
        alts = [
            {"chart_type": "faceted_1d_curves", "primitives": ["Facet", "Line"], "template_ids": ["03_line_error_band"]},
        ]
        not_rec = [
            {
                "chart_type": "3d_surface_without_contour",
                "reason": "3D perspective surfaces obscure exact grid values and hide optima behind peaks.",
            },
            {
                "chart_type": "unlabeled_heatmap_with_rainbow_cmap",
                "reason": "Perceptually non-uniform colormaps distort response gradients; use viridis/batlow + cell annotations.",
            },
        ]
        encoding = {
            "primary_channel": "1D position (marginal curve) + perceptually uniform color luminance (2D grid)",
            "secondary_channel": "Best-cell highlight frame + adaptive-contrast numeric cell values + error band",
            "layout": layout_note,
            "axis_transform_rules": ["Log x-axis is appropriate ONLY for strictly positive multiplicative hyperparameters (e.g., learning rate 1e-5..1e-1)."],
            "uncertainty_encoding": "Show cross_seed_spread or 95% CI band on 1D curve; annotate optimal cell ± SD.",
            "color_strategy": "Perceptually uniform sequential colormap (cmc.batlow / viridis).",
        }

    elif scenario == "high_dimensional_data":
        rec = [
            {
                "rank": 1,
                "chart_type": "small_multiples_facet_grid",
                "title": "Small-Multiples Faceted Comparison Grid with Unified Legend",
                "primitives": ["Facet", "Interval", "Distribution"],
                "template_ids": ["07_multi_panel", "34_fl_non_iid_heatmap"],
                "when_to_use": "Preserves exact metric scales across many tasks/dimensions without distortion.",
            },
            {
                "rank": 2,
                "chart_type": "clustered_or_structured_heatmap",
                "title": "Structured Matrix Heatmap (Entity × Metric / Client × Class)",
                "primitives": ["Heatmap"],
                "template_ids": ["34_fl_non_iid_heatmap", "15_correlation_heatmap"],
                "when_to_use": "Compact overview of dozens of features, clients, or classes in one matrix.",
            },
            {
                "rank": 3,
                "chart_type": "embedding_scatter_with_density",
                "title": "2D Embedding Scatter (PCA/UMAP) + Density Contours",
                "primitives": ["Scatter", "Contour", "Annotation"],
                "template_ids": ["04_scatter_regression"],
                "when_to_use": "Qualitative cluster structure exploration (always disclose projection method and variance explained).",
            },
        ]
        alts = [
            {"chart_type": "horizontal_multi_metric_dot", "primitives": ["Interval"], "template_ids": ["06_horizontal_dot", "11_forest_plot"]},
        ]
        not_rec = [
            {
                "chart_type": "radar_spider_chart",
                "reason": "Circular axes distort visual area and depend on arbitrary feature permutation.",
            },
            {
                "chart_type": "3d_scatter_cloud_alone",
                "reason": "Static 3D point clouds suffer severe depth ambiguity without companion 2D projections.",
            },
        ]
        encoding = {
            "primary_channel": "Small-multiples aligned position or 2D matrix color intensity",
            "secondary_channel": "Consistent categorical hue across facets + unified single legend",
            "layout": layout_note,
            "axis_transform_rules": ["Standardize/normalize metrics explicitly if combining heterogeneous units on one heatmap."],
            "uncertainty_encoding": "Include per-facet CI or cross_entity_spread summary.",
            "color_strategy": "Perceptually uniform sequential/diverging cmap for matrices; <= 6 categorical hues.",
        }

    elif scenario == "confidence_intervals":
        rec = [
            {
                "rank": 1,
                "chart_type": "forest_plot_with_exact_table",
                "title": "Forest Plot with Zero Line, Filled/Hollow Significance & Exact Numeric Table",
                "primitives": ["Interval", "Reference"],
                "template_ids": ["11_forest_plot"],
                "when_to_use": "Clear comparison of point estimates and 95% CIs with exact numerical traceability.",
            },
            {
                "rank": 2,
                "chart_type": "dual_layer_ci_interval_plot",
                "title": "Dual-Layer Interval Plot (e.g., iid Bootstrap + Circular Block Bootstrap CI)",
                "primitives": ["Interval", "Reference"],
                "template_ids": ["11_forest_plot", "24_multi_seed_rliable"],
                "when_to_use": "When comparing sensitivity of inference to autocorrelation or nesting structure.",
            },
            {
                "rank": 3,
                "chart_type": "rliable_aggregate_ci",
                "title": "Stratified Bootstrap Aggregate CI + Probability of Improvement",
                "primitives": ["Interval", "Density"],
                "template_ids": ["24_multi_seed_rliable"],
                "when_to_use": "Aggregating multi-task, multi-seed experimental benchmarks.",
            },
        ]
        alts = [
            {"chart_type": "quantile_dotplot", "primitives": ["Distribution"], "template_ids": ["10_raincloud_summary"]},
        ]
        not_rec = [
            {
                "chart_type": "sem_bar_chart_as_ci",
                "reason": "SEM bars (~68% interval) visually exaggerate statistical certainty compared to 95% CIs.",
            },
            {
                "chart_type": "star_spam_without_effect_size",
                "reason": "Significance asterisks alone hide effect magnitude and practical importance; always plot effect size + CI.",
            },
        ]
        encoding = {
            "primary_channel": "Horizontal point + interval span relative to null/reference line",
            "secondary_channel": "Filled (CI excludes null) vs hollow (CI crosses null) marker + right-aligned exact numeric table",
            "layout": layout_note,
            "axis_transform_rules": ["Use linear scale for differences; log scale ONLY for strictly positive ratios (OR/HR/RR) centered at 1.0."],
            "uncertainty_encoding": "Explicitly label ci95_bootstrap, ci95_block_bootstrap, or ci95_t with exact n and B.",
            "color_strategy": "Semantic accent for intervals excluding null; muted slate for intervals crossing null.",
        }

    elif scenario == "algorithm_architecture":
        tmpl_map = {
            "deep_learning": ["37_neural_network_arch", "40_data_train_infer_pipeline"],
            "federated_learning": ["38_fl_system_arch", "36_algorithm_flowchart"],
            "kalman_filter": ["39_kalman_predict_update", "36_algorithm_flowchart"],
        }
        rec = [
            {
                "rank": 1,
                "chart_type": "editable_vector_architecture_diagram",
                "title": "Editable Vector Architecture Diagram (Draw.io / SVG / SciFig Diagram Primitive)",
                "primitives": ["Diagram"],
                "template_ids": tmpl_map.get(domain, ["36_algorithm_flowchart", "40_data_train_infer_pipeline"]),
                "when_to_use": "Publication schematics with crisp typography, tensor icons, stage containers, and orthogonal connectors.",
            },
            {
                "rank": 2,
                "chart_type": "graphviz_or_pipeline_schematic",
                "title": "Structured Data/Training/Inference Pipeline Schematic",
                "primitives": ["Diagram", "Annotation"],
                "template_ids": ["40_data_train_infer_pipeline", "36_algorithm_flowchart"],
                "when_to_use": "Explicitly separating offline training vs online inference and leakage boundaries.",
            },
        ]
        alts = [
            {"chart_type": "hybrid_diagram_plus_data_panel", "primitives": ["Diagram", "Line"], "template_ids": ["07_multi_panel"]},
        ]
        not_rec = [
            {
                "chart_type": "ai_generated_bitmap_diagram",
                "reason": "STRICTLY FORBIDDEN for information-bearing scientific diagrams: produces garbled math/text, non-editable pixels, and factual hallucinations.",
            },
            {
                "chart_type": "low_res_screenshot_export",
                "reason": "Rasterized blurry boxes fail journal vector standards; always export SVG/PDF + .drawio source.",
            },
        ]
        encoding = {
            "primary_channel": "Left-to-right or top-to-bottom spatial flow with orthogonal connectors",
            "secondary_channel": "Grouped stage containers, tensor/matrix icons, solid (forward/train) vs dashed (feedback/infer) lines",
            "layout": layout_note,
            "axis_transform_rules": ["Use equal-aspect vector canvas with no data axes; maintain >= 7–8 pt typography at final print width."],
            "uncertainty_encoding": "Not applicable (structural schematic); annotate tensor shapes and equations accurately.",
            "color_strategy": "Low-saturation pastel fills (10–15% tint) with dark crisp strokes (WCAG >= 4.5:1 text contrast).",
        }

    else:  # network_spatial_data
        rec = [
            {
                "rank": 1,
                "chart_type": "2d_equal_aspect_trajectory_with_ellipses",
                "title": "Equal-Aspect 2D Trajectory with χ² Covariance Ellipses & Zoom Inset",
                "primitives": ["Trajectory", "Inset", "Annotation"],
                "template_ids": ["25_state_trajectory"],
                "when_to_use": "Robot/vehicle/target tracking and state estimation where spatial geometry must remain 1:1.",
            },
            {
                "rank": 2,
                "chart_type": "2d_field_heatmap_contour",
                "title": "2D Spatial Field Heatmap + Labeled Contour Isolines",
                "primitives": ["Contour", "Heatmap"],
                "template_ids": ["31_heatmap_contour"],
                "when_to_use": "Spatial potential fields, error maps, or PDE simulation outputs.",
            },
            {
                "rank": 3,
                "chart_type": "3d_scene_with_2d_projection",
                "title": "Fixed-Camera 3D Trajectory/Surface + Companion 2D Projections",
                "primitives": ["Scene3D", "Line"],
                "template_ids": ["29_lorenz_3d"],
                "when_to_use": "3D dynamical attractors or 3D trajectories paired with quantitative 2D projections to prevent depth ambiguity.",
            },
        ]
        alts = [
            {"chart_type": "adjacency_matrix_heatmap", "primitives": ["Heatmap"], "template_ids": ["15_correlation_heatmap"]},
        ]
        not_rec = [
            {
                "chart_type": "stretched_non_equal_aspect_trajectory",
                "reason": "Non-1:1 aspect ratio distorts turning radii, angles, and covariance ellipses.",
            },
            {
                "chart_type": "standalone_3d_plot_without_2d_projection",
                "reason": "Single-view 3D plots suffer from severe perspective depth ambiguity.",
            },
        ]
        encoding = {
            "primary_channel": "Equal-aspect 2D/3D spatial coordinates (x, y[, z])",
            "secondary_channel": "Semantic trajectory color/linestyle + χ² covariance ellipses + directional arrows",
            "layout": layout_note,
            "axis_transform_rules": ["Enforce aspect='equal' on 2D trajectories; pair any 3D view with at least one 2D projection or time slice."],
            "uncertainty_encoding": "2D/3D χ²-scaled covariance ellipses/ellipsoids (state confidence level e.g. 95%).",
            "color_strategy": "Semantic method map (truth/obs/KF/EKF/UKF/adaptive_filter) or perceptually uniform sequential cmap for fields.",
        }

    return {
        "recommended": rec,
        "optional_alternatives": alts,
        "not_recommended": not_rec,
        "recommended_visual_encoding": encoding,
    }


# ---------------------------------------------------------------------------
# Main deterministic recommender
# ---------------------------------------------------------------------------
def recommend_chart(
    query: Union[RecommendationQuery, Mapping[str, Any]],
) -> RecommendationResult:
    """Deterministically recommend charts, encodings, and statistical constraints."""
    if isinstance(query, Mapping):
        q_in = RecommendationQuery.from_dict(query)
    elif isinstance(query, RecommendationQuery):
        q_in = query
    else:
        raise TypeError("query must be a RecommendationQuery or dict.")

    domain = str(q_in.domain or "general").strip().lower()
    if domain not in SUPPORTED_DOMAINS:
        domain = "general"
    q_in.domain = domain

    q, profile = _profile_dataframe(q_in)
    scenario = _detect_scenario(q, profile)
    bundle = _build_scenario_bundle(scenario, q, profile)

    # Assemble statistical constraints rigorously
    constraints: list[str] = []
    dist = profile.get("distribution") if profile else None
    autocorr = profile.get("autocorr") if profile else None

    # Critical guard: never guess distribution shape without adequate sample size
    if scenario != "algorithm_architecture":
        if q.sample_size is None:
            constraints.append("insufficient_data_need_raw_samples")
            constraints.append(
                "Sample size / raw sample values were not provided: inspect raw data "
                "(quantiles, skewness, zeros/negatives) before finalizing distribution encoding or axis transforms."
            )
        elif q.sample_size < 4:
            constraints.append("insufficient_data_need_raw_samples")
            constraints.append(
                f"Sample size n={q.sample_size} (< 4) is too small to infer distribution shape or skewness; "
                "plot raw sample points directly and report exact values."
            )
        elif q.sample_size <= 30:
            constraints.append(
                f"Small-to-moderate sample size (n={q.sample_size} <= 30): overlay raw observations "
                "(jitter/beeswarm/raincloud) rather than hiding samples behind opaque bars."
            )

    if q.has_zeros_or_negatives is True:
        constraints.append(
            "Zeros or negative values detected: standard log axis is invalid; "
            "keep linear scale or explicitly justify symlog."
        )

    if q.has_outliers is True:
        constraints.append(
            "Outliers present: report robust statistics (median & IQR) alongside mean/SD; "
            "do not hide or delete outliers without explicit documented justification."
        )

    if q.is_paired or q.is_repeated_measures:
        constraints.append(
            "Paired/repeated-measures structure: preserve pairing (compute paired_bootstrap_diff "
            "or mixed-effects intervals) rather than using unpaired group comparisons."
        )

    if q.is_time_series:
        if autocorr and autocorr.get("recommend_block_bootstrap"):
            constraints.append(
                f"Lag-1 autocorrelation r1={autocorr['r1']:.3f} (> 0.25): use circular_block_bootstrap_ci "
                f"(suggested block_len={autocorr['suggested_block_len']}) instead of iid bootstrap."
            )
        else:
            constraints.append(
                "Time-series structure: test lag-1 autocorrelation before computing CIs; "
                "use circular block bootstrap if |r1| > 0.25 and avoid dense overlapping markers."
            )

    if q.has_multi_seed:
        constraints.append(
            "Multi-seed experiment: explicitly state number of seeds S and whether bands show "
            "cross_seed_spread (SD/IQR) or stratified 95% bootstrap CI."
        )

    if dist is not None:
        if dist.get("dips_below_zero"):
            constraints.append(
                f"mean - SD ({dist['mean_minus_sd']:.4g}) < 0 on non-negative data: do not use "
                "symmetric bar ± SD; preserve original mean/SD in table/caption and plot distribution/quantiles."
            )
        if dist.get("cv") is not None and dist["cv"] > 1.0:
            constraints.append(
                f"CV={dist['cv']:.2f} measures relative dispersion only; never use CV alone to infer "
                f"skewness (joint assessment: {dist['skewness_assessment']})."
            )

    constraints.append(
        "Always declare exact uncertainty semantic (sd, sem, ci95_t, ci95_bootstrap, "
        "ci95_block_bootstrap, prediction_interval, quantile_interval, cross_entity_spread, "
        "cross_seed_spread, or time_series_variation), sample size n, and physical units."
    )

    # Deduplicate constraints preserving order
    seen_c: set[str] = set()
    dedup_constraints: list[str] = []
    for c in constraints:
        if c not in seen_c:
            seen_c.add(c)
            dedup_constraints.append(c)

    rationale_parts = [
        f"Classified task into scenario '{scenario}' (domain='{domain}', "
        f"num_methods={q.num_methods}, target_width={q.target_width_mm:.1f} mm).",
        f"Top recommendation: {bundle['recommended'][0]['title']} "
        f"using primitives {bundle['recommended'][0]['primitives']}.",
    ]
    if profile is not None and profile.get("distribution"):
        d = profile["distribution"]
        rationale_parts.append(
            f"Auto-profiled data (n={d['n']}, assessment='{d['skewness_assessment']}', "
            f"has_zeros={d['has_zeros']}, has_negatives={d['has_negatives']})."
        )
    if "insufficient_data_need_raw_samples" in dedup_constraints:
        rationale_parts.append(
            "Flagged 'insufficient_data_need_raw_samples' because raw sample size is missing or < 4."
        )

    return RecommendationResult(
        {
            "scenario": scenario,
            "domain": domain,
            "recommended": bundle["recommended"],
            "optional_alternatives": bundle["optional_alternatives"],
            "not_recommended": bundle["not_recommended"],
            "rationale": " ".join(rationale_parts),
            "statistical_constraints": dedup_constraints,
            "recommended_visual_encoding": bundle["recommended_visual_encoding"],
            "data_profile": profile,
        }
    )


recommend = recommend_chart
