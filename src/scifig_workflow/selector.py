"""Deterministic selection of scientific displays; a score is not scientific evidence."""
from __future__ import annotations

import math
from collections.abc import Mapping

from .recommend import recommend


# The renderer field is an executable route through schematics.render_chart.
_DEFINITIONS = (
    ("line", "trend", "Line plot", "折线图", ("trend",), "ordered x, numeric y", "Ordered change", "Unordered categories joined by lines"),
    ("scatter", "relationship", "Scatter plot", "散点图", ("relationship",), "numeric x and y", "Association and individual observations", "Inferring causality from association"),
    ("grouped_bar", "comparison", "Grouped bars", "分组柱状图", ("compare",), "categories and comparable numeric values", "Few groups with a meaningful zero", "Truncated baseline or too many groups"),
    ("cleveland_dot", "comparison", "Cleveland dot plot", "克利夫兰点图", ("compare", "rank"), "categories and numeric values", "Compact ranked comparisons", "Unexplained ordering"),
    ("forest", "uncertainty", "Forest plot", "森林图", ("uncertainty", "compare"), "estimate, low, high per category", "Estimates with defined intervals", "Mixing incompatible estimands"),
    ("box", "distribution", "Box plot", "箱线图", ("distribution",), "raw observations per group", "Median and quartiles", "Using summary means as raw samples"),
    ("violin", "distribution", "Violin plot", "小提琴图", ("distribution",), "raw observations per group", "Distribution shape with adequate observations", "Density estimates from sparse samples"),
    ("ecdf", "distribution", "Empirical CDF", "经验累积分布图", ("distribution",), "raw numeric observations", "Compare entire empirical distributions", "Treating censored samples as complete"),
    ("histogram", "distribution", "Histogram", "直方图", ("distribution",), "raw numeric observations", "Frequency distribution with stated bins", "Changing bins to support a claim"),
    ("error_band", "uncertainty", "Uncertainty band", "误差带图", ("trend", "uncertainty"), "ordered x, center, defined bounds or independent repeats", "Uncertainty along an ordered process", "Invented bands or pseudoreplicates"),
    ("point_interval", "uncertainty", "Point and interval", "点区间图", ("uncertainty", "compare"), "estimate and defined bounds", "Compact uncertainty comparisons", "Unlabeled SD, SEM, CI, or IQR"),
    ("heatmap", "matrix", "Heatmap", "热力图", ("matrix", "compare"), "two coordinates and numeric cells", "Pattern in a numeric matrix", "Rainbow scales for ordered values"),
    ("confusion", "matrix", "Confusion matrix", "混淆矩阵", ("classification",), "true and predicted labels or counts", "Classification errors with denominators", "Undisclosed row normalization"),
    ("ablation", "comparison", "Ablation plot", "消融图", ("ablation",), "controlled variants and response", "Contribution of controlled changes", "Confounding multiple uncontrolled changes"),
    ("tradeoff", "relationship", "Tradeoff plot", "权衡图", ("tradeoff",), "cost and performance with directions", "Competing objectives", "Comparing incompatible timing scopes"),
    ("log_semilog", "trend", "Log/semilog plot", "对数及半对数图", ("trend", "orders_of_magnitude"), "positive numeric values on logarithmic axes", "Multiplicative change across orders of magnitude", "Zero or negative logarithmic values"),
    ("sensitivity", "trend", "Sensitivity plot", "敏感性图", ("sensitivity",), "parameter settings and response", "Response to controlled parameter changes", "Interpolation over unobserved settings"),
    ("time_series", "trend", "Time series", "时间序列图", ("trend", "time"), "ordered times and observations", "Temporal evolution with gaps retained", "Connecting missing intervals"),
    ("multi_panel", "composite", "Multi-panel figure", "多面板图", ("compare", "multiple_tasks"), "panel mapping and compatible scales", "Related comparisons with shared encodings", "Crowded unrelated panels"),
    ("algorithm_flowchart", "schematic", "Algorithm flowchart", "算法流程图", ("mechanism", "process"), "stages and directed edges", "Algorithm order and branches", "Unreconciled branch counts"),
    ("network_diagram", "schematic", "Network diagram", "网络拓扑图", ("topology",), "nodes and edges", "Connectivity and direction", "Layout implying unverified quantities"),
    ("neural_arch", "schematic", "Neural architecture", "神经网络结构图", ("mechanism", "architecture"), "stages, tensor dimensions and connections", "Model computation and residual paths", "Unspecified frozen/trainable components"),
    ("control_block", "schematic", "Control block diagram", "控制框图", ("mechanism", "control"), "blocks, summing signs and feedback edges", "Control and feedback structure", "Ambiguous summing signs or direction"),
    ("system_arch", "schematic", "System architecture", "系统架构图", ("architecture", "mechanism"), "components, boundaries and typed flows", "Layered components and interfaces", "Conflating control and data flow"),
    ("math_geometry", "schematic", "Mathematical geometry", "数学几何图", ("geometry",), "coordinates and mathematical annotations", "Geometric relationships at equal aspect", "Distorting lengths with unequal aspect"),
    ("three_line_table", "table", "Three-line table", "三线表", ("exact_lookup", "compare"), "headers and exact cells", "Exact lookup and heterogeneous metrics", "Vertical rules or silently rounded data"),
)

CHART_CATALOG = tuple(
    dict(id=kind, family=family, title_en=en, title_zh=zh, tasks=tasks,
         required_data=required, when_to_use=use, anti_patterns=(avoid,),
         readability_checks=("Check labels at final physical width.",
                             "Declare units, sampling design, and any transformations."),
         core_renderer_available=True, renderer="scifig_workflow.schematics.render_chart")
    for kind, family, en, zh, tasks, required, use, avoid in _DEFINITIONS
)

PROHIBITED_PATTERNS = {
    "3d_bar": "Perspective and occlusion distort quantitative bar comparisons; use 2D marks.",
    "decorative_shadow": "Decorative shadows add false visual depth; remove shadow effects.",
    "complex_gradient": "Decorative gradients obscure quantitative encoding; use flat fills.",
    "excessive_rounded_box": "Excessive rounded boxes add clutter; use simple boundaries.",
    "meaningless_background": "Background decoration competes with scientific evidence; remove it.",
    "business_dashboard": "Dashboard styling obscures the scientific argument; use a focused figure.",
    "rainbow_ordered_cmap": "Rainbow colors are not perceptually ordered; use cividis or viridis.",
}
_RAINBOW = {"jet", "rainbow", "hsv", "gist_rainbow", "nipy_spectral", "turbo"}


def check_prohibited_design(spec_or_fig):
    """Return explicit violations visible in a structured spec or a live figure.

    Absence of a detected violation does not establish a completed visual review.
    False-valued flags are deliberately ignored. Quantitative smooth colormaps are
    not treated as decorative gradients.
    """
    found = set()

    def visit(value):
        if isinstance(value, Mapping):
            for key, val in value.items():
                if key in PROHIBITED_PATTERNS and val:
                    found.add(key)
                if key in {"cmap", "colormap", "colormap_name"} and isinstance(val, str):
                    if val.lower().removesuffix("_r") in _RAINBOW:
                        found.add("rainbow_ordered_cmap")
                visit(val)
        elif isinstance(value, (list, tuple, set)):
            for val in value:
                visit(val)
        elif isinstance(value, str) and value in PROHIBITED_PATTERNS:
            found.add(value)

    if isinstance(spec_or_fig, (Mapping, list, tuple, str)):
        visit(spec_or_fig)
    elif hasattr(spec_or_fig, "axes"):
        from matplotlib.patches import FancyBboxPatch
        rounded = 0
        for ax in spec_or_fig.axes:
            if getattr(ax, "name", "") == "3d" and any(type(c).__name__ == "Poly3DCollection" for c in ax.collections):
                found.add("3d_bar")
            for obj in ax.get_children():
                if isinstance(obj, FancyBboxPatch) and "round" in type(obj.get_boxstyle()).__name__.lower():
                    rounded += 1
                if hasattr(obj, "get_path_effects") and any(
                    "shadow" in type(effect).__name__.lower() for effect in obj.get_path_effects()
                ):
                    found.add("decorative_shadow")
                if hasattr(obj, "get_cmap") and obj.get_cmap().name.removesuffix("_r") in _RAINBOW:
                    found.add("rainbow_ordered_cmap")
        if rounded > 6:
            found.add("excessive_rounded_box")
    violations = [dict(id=key, reason=PROHIBITED_PATTERNS[key]) for key in sorted(found)]
    return dict(passed=not violations, allowed=not violations, violations=violations,
                manual_review_required=True)


def select_chart(source=None, *, purpose=None, x=None, y=None, group=None, unit=None,
                 exact_lookup=False, n_metrics=1, width_mm=None, plan=None):
    """Rank all eligible catalog types, recording assumptions rather than inventing data.

    Scores comprise task (40), data shape (25), statistical compatibility (15),
    physical fit (10), and exact lookup (10). A table priority override applies
    to exact lookup, heterogeneous units, and more than eight requested metrics.
    """
    if isinstance(source, Mapping):
        if plan is not None:
            raise ValueError("Supply a plan through source or plan, not both.")
        plan, source = source, None
    plan = dict(plan or {})
    intent = plan.get("figure_purpose", {})
    if isinstance(intent, str):
        intent = {"task": intent}
    purpose = purpose or plan.get("purpose") or intent.get("task")
    width_mm = width_mm if width_mm is not None else plan.get("publication_target", {}).get("width_mm")
    if width_mm is not None and (not math.isfinite(width_mm) or width_mm <= 0):
        raise ValueError("width_mm must be a positive finite number.")
    if not isinstance(n_metrics, int) or isinstance(n_metrics, bool) or n_metrics < 1:
        raise ValueError("n_metrics must be a positive integer.")
    metrics = plan.get("evidence", {}).get("metrics", [])
    n_metrics = max(n_metrics, len(metrics))
    profile = recommend(source, x=x, y=y, group=group, unit=unit) if source is not None else None
    ambiguities = list(profile["ambiguities"]) if profile else [
        "No raw data profiled; confirm the declared data shape and statistical design before rendering."
    ]
    columns = profile["columns"] if profile else {}
    numeric = [key for key, val in columns.items() if val["kind"] == "numeric"]
    # Different numeric scales alone are not evidence of heterogeneous units.
    units = plan.get("variables", {}).get("units", plan.get("units", {}))
    metric_units = {str(v) for v in units.values() if v} if isinstance(units, Mapping) else set()
    heterogeneous = bool(plan.get("heterogeneous_numeric_columns") or len(metric_units) > 1)
    if profile and len(numeric) > 8:
        n_metrics = max(n_metrics, len(numeric))
    exact_lookup = bool(exact_lookup or plan.get("exact_lookup") or intent.get("task") == "exact_lookup"
                        or purpose == "exact_lookup" or intent.get("exact_lookup_priority") == "high")
    table_first = exact_lookup or heterogeneous or n_metrics > 8
    style = check_prohibited_design(plan)
    if purpose in PROHIBITED_PATTERNS:
        style = check_prohibited_design(purpose)
    rejected = [dict(id=v["id"], reasons=[v["reason"]]) for v in style["violations"]]
    if not style["allowed"]:
        return dict(recommendations=[], rejected=rejected, table_recommendation=None,
                    ambiguities=ambiguities, catalog_size=26, profile=profile)
    base = {r["kind"]: r["score"] for r in profile["recommendations"]} if profile else {}
    has_bounds = bool(profile and profile["structure"]["bound_pair"]) or bool(plan.get("has_bounds"))
    summary = bool(profile and profile["structure"]["has_summary_columns"])
    rows_are_raw = plan.get("data_level") == "raw" or bool(profile and not summary)
    known = {entry["id"] for entry in CHART_CATALOG}
    if purpose and purpose not in known and not any(purpose in e["tasks"] for e in CHART_CATALOG):
        ambiguities.append(f"Unrecognized purpose {purpose!r}; clarify the reader task.")
    if profile and len(numeric) > 1 and not units:
        ambiguities.append("Numeric columns may have different units; declare units before combining metrics.")
    ranked = []
    for entry in CHART_CATALOG:
        kind = entry["id"]
        reasons = []
        if summary and kind in {"box", "violin", "ecdf", "histogram"}:
            rejected.append(dict(id=kind, reasons=["Summary columns cannot establish a raw distribution."]))
            continue
        if profile and not numeric and entry["family"] not in {"schematic", "table", "matrix"}:
            rejected.append(dict(id=kind, reasons=["No numeric measurement column is available."]))
            continue
        if profile and entry["family"] == "schematic" and purpose != kind:
            rejected.append(dict(id=kind, reasons=["CSV values do not establish diagram topology."]))
            continue
        if kind == "log_semilog" and profile and any(columns[c]["min"] <= 0 for c in numeric):
            rejected.append(dict(id=kind, reasons=["Nonpositive values cannot use logarithmic scaling without an explicit column mapping."]))
            continue
        task = 40 if purpose == kind else 30 if purpose in entry["tasks"] else 5
        shape = 25 * base.get(kind, 0.2 if not profile else 0)
        if kind in {"forest", "point_interval", "error_band"} and has_bounds:
            shape = 25
        if entry["family"] == "schematic" and purpose == kind:
            shape = 25
        stats = 15 if (has_bounds and entry["family"] == "uncertainty") else 10
        if kind in {"box", "violin", "ecdf", "histogram"} and rows_are_raw:
            stats = 15
        physical = 10
        if width_mm is not None and width_mm < 95 and (n_metrics > 4 or kind == "multi_panel"):
            physical = 2
            reasons.append("Narrow final width: split content or increase width; verify essential text.")
        lookup = 10 if table_first and kind == "three_line_table" else 0
        if table_first and kind == "three_line_table":
            task, shape, stats = 40, 25, 15
            physical = 10
            reasons.append("Exact lookup, heterogeneous units, or more than eight metrics favors a table.")
        if base.get(kind):
            reasons.append("CSV structure matches the existing data profiler.")
        if purpose == kind or purpose in entry["tasks"]:
            reasons.append("Matches the declared reader task.")
        components = dict(task_match=task, data_shape=round(shape, 3), statistical_design=stats,
                          physical_width=physical, exact_lookup=lookup)
        ranked.append(dict(id=kind, kind=kind, score=round(sum(components.values()), 3),
                           score_components=components, reasons=reasons or ["Conditional candidate; confirm required data."],
                           core_renderer_available=True))
    ranked.sort(key=lambda item: (not (table_first and item["id"] == "three_line_table"), -item["score"], item["id"]))
    table = None
    if table_first:
        table = dict(id="three_line_table", mode="figure + three_line_table" if purpose not in (None, "exact_lookup", "three_line_table") else "three_line_table",
                     reasons=["Preserve exact cells and column-specific units; avoid crowded metric encodings."],
                     requires_width_review=bool(width_mm and width_mm < 95 and n_metrics > 4))
    return dict(recommendations=ranked[:6], rejected=rejected, table_recommendation=table,
                ambiguities=ambiguities, catalog_size=len(CHART_CATALOG), profile=profile)
