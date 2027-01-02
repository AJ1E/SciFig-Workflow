"""Evidence-labelled scientific checks and a conservative, exact 100-point rubric.

``stats_meta`` accepts independent-unit counts, ``rates`` (successes,
denominator, reported_pct), estimator, uncertainty (kind/method/level),
``pair_ids`` (condition -> IDs), attempted/plotted counts, ``timings``
(method -> scope/hardware/precision/batch_size), and ``rate_differences``.
Missing evidence stays pending. Declared metadata is never called observed.
The audit assists scientific review; it cannot establish domain conclusions.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.text import Text

from .workflow import read_table

RUBRIC_WEIGHTS = {
    "data_and_science": 20,
    "scientific_expression": 15,
    "information_density": 15,
    "chart_type_suitability": 10,
    "visual_hierarchy": 10,
    "placement_legibility": 10,
    "typography_and_math": 5,
    "color_and_accessibility": 5,
    "caption_and_context": 5,
    "reproducibility_and_engineering": 5,
}
RUBRIC_TITLES_ZH = dict(zip(RUBRIC_WEIGHTS, (
    "数据与科学正确性", "科研表达与论证", "信息密度与认知负担", "图表类型合理性",
    "视觉层次与学术审美", "最终排版可读性", "字体与数学规范", "配色与无障碍",
    "图注与上下文", "可复现性与工程质量",
), strict=True))
_CHECK_NAMES = (
    ("S01_data_fidelity", "Raw data fidelity"),
    ("S02_sample_size_vs_repeats", "Independent units versus repeated runs"),
    ("S03_denominator_consistency", "Rate arithmetic and denominators"),
    ("S04_estimator_clarity", "Estimator definition"),
    ("S05_uncertainty_definition", "Uncertainty definition and bounds"),
    ("S06_paired_design", "Actual paired identifiers"),
    ("S07_failure_omission", "Failure and exclusion accounting"),
    ("S08_timing_comparability", "Timing comparison conditions"),
    ("S09_percentage_vs_pp", "Percentage versus percentage points"),
    ("S10_axis_scale_integrity", "Axis scale and normalization integrity"),
    ("S11_causal_language", "Causal language and design"),
    ("S12_caption_text_consistency", "Figure, caption and body consistency"),
)
_UNITS = {"mean", "median", "quantile"}
_SUCCESS = {"ok", "success", "successful", "passed", "complete", "completed", "converged"}
_FAILURE = {"fail", "failed", "failure", "timeout", "timed_out", "oom", "out_of_memory",
            "nonconverged", "non-convergent", "not_converged", "diverged", "error"}


def _result(index, status="unverified", message="Required evidence was not supplied.", evidence=None,
            verification="unverified"):
    identifier, name = _CHECK_NAMES[index - 1]
    return dict(id=identifier, name=name, status=status, verification=verification,
                message=message, evidence=evidence if evidence is not None else {})


def _numbers(values):
    try:
        array = np.asarray(values, dtype=float).reshape(-1)
        return array if np.all(np.isfinite(array)) else None
    except (TypeError, ValueError):
        return None


def _same(a, b):
    return len(a) == len(b) and bool(np.allclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=False))


def _role(plan, key):
    value = plan.get(key)
    if value:
        return value
    variables = plan.get("variables", {})
    values = variables.get({"x": "independent", "y": "dependent", "group": "grouping"}.get(key, key), [])
    if isinstance(values, str):
        return values
    if len(values) == 1:
        return values[0].get("name", values[0].get("column")) if isinstance(values[0], Mapping) else values[0]
    return None


def _live_values(fig, rows, plan):
    """Return untransformed mapped artist arrays, or a reason mapping is ambiguous."""
    numeric = [key for key in rows[0] if _numbers([r[key] for r in rows]) is not None]
    x = _role(plan, "x")
    y = _role(plan, "y")
    if not y:
        named = [key for key in numeric if key.casefold() in {"y", "value", "score", "mean", "estimate"}]
        candidates = [key for key in numeric if key != x]
        y = named[0] if len(named) == 1 else candidates[0] if len(candidates) == 1 else None
    if not x and "x" in numeric:
        x = "x"
    if y not in numeric:
        return None, "Map a unique numeric y column through plan['y'] or variables.dependent."
    values = {y: []}
    if x in numeric:
        values[x] = []
    group = _role(plan, "group")
    expected_groups = {r[group] for r in rows} if group in rows[0] else set()
    seen_groups = set()
    visible_primary = [
        ax for ax in fig.axes
        if ax.get_visible() and getattr(ax, "_colorbar", None) is None and ax.get_label() != "<colorbar>"
    ]
    if len(visible_primary) > 1:
        return None, "Multi-panel faceted figures require explicit per-panel trace bindings for S01 fidelity."
    for ax in visible_primary:
        if any(isinstance(c, ErrorbarContainer) for c in ax.containers):
            return None, "Error-bar summary artists require explicit plotted_values and a declared transformation."
        if any(type(c).__name__ in ("QuadMesh", "PolyCollection", "FillBetweenPolyCollection") for c in ax.collections):
            return None, "Matrix, shaded-band, or distribution artists require explicit summary trace binding for S01 fidelity."
        if any(type(p).__name__ == "PathPatch" for p in ax.patches):
            return None, "Boxplot or distribution patch artists require explicit summary trace binding for S01 fidelity."
    for ax in visible_primary:
        artists = []
        for line in ax.lines:
            if line.get_visible() and line.get_transform().contains_branch(ax.transData):
                artists.append((line.get_label(), line.get_xdata(), line.get_ydata()))
        for collection in ax.collections:
            if isinstance(collection, PathCollection) and collection.get_visible():
                offsets = np.ma.asarray(collection.get_offsets())
                if np.ma.is_masked(offsets):
                    return None, "Masked scatter points require explicit missing-data accounting."
                # Handle horizontal dot plots (e.g., Cleveland dot) where metric y is plotted on x-axis
                if ax.yaxis_inverted() and ax.get_xlabel() == y:
                    ticks = ax.get_yticks()
                    tlabels = [lbl.get_text().replace("−", "-") for lbl in ax.get_yticklabels()]
                    tvals = _numbers(tlabels)
                    if tvals is not None and len(ticks) == len(tvals) and len(ticks):
                        mapped_x = [tvals[int(np.argmin(np.abs(ticks - pos)))] for pos in offsets[:, 1]]
                        artists.append((collection.get_label(), mapped_x, offsets[:, 0]))
                    else:
                        artists.append((collection.get_label(), offsets[:, 1], offsets[:, 0]))
                else:
                    artists.append((collection.get_label(), offsets[:, 0], offsets[:, 1]))
        for container in ax.containers:
            if isinstance(container, BarContainer):
                horizontal = container.orientation == "horizontal"
                centers = [(p.get_y() + p.get_height() / 2) if horizontal else (p.get_x() + p.get_width() / 2)
                           for p in container.patches]
                ticks = ax.get_yticks() if horizontal else ax.get_xticks()
                labels = ax.get_yticklabels() if horizontal else ax.get_xticklabels()
                tick_values = _numbers([label.get_text().replace("−", "-") for label in labels])
                # Grouped bars use displaced centers around a labelled tick.
                # Tick text supplies the original scientific coordinate when
                # present; otherwise preserve the actual numeric centers.
                if tick_values is not None and len(ticks) == len(tick_values) and len(ticks):
                    centers = [tick_values[int(np.argmin(np.abs(ticks - pos)))] for pos in centers]
                artists.append((container.get_label(), centers, container.datavalues))
        for label, xs, ys in artists:
            numeric_y = _numbers(ys)
            if numeric_y is None:
                return None, "Nonfinite or transformed artists require an explicit raw-to-plot mapping."
            values[y].extend(numeric_y.tolist())
            if x in values:
                numeric_x = _numbers(xs) if xs is not None else None
                if numeric_x is None:
                    return None, "Category positions require explicit plotted_values or labelled numeric ticks."
                values[x].extend(numeric_x.tolist())
            if expected_groups:
                if label not in expected_groups or label in seen_groups:
                    return None, "Map each live series label to one CSV group, or supply explicit plotted_values."
                expected = [float(r[y]) for r in rows if r[group] == label]
                if not _same(numeric_y, expected):
                    return {"__mismatch__": label}, None
                seen_groups.add(label)
    if not values[y]:
        return None, "No supported live line/scatter/bar observations were found."
    if expected_groups and seen_groups != expected_groups:
        return {"__mismatch__": "missing groups"}, None
    # Compare points jointly, retaining x/y association even if series are reordered.
    if x in values and len(values[x]) == len(rows) and len(values[y]) == len(rows):
        observed = sorted(zip(values[x], values[y], strict=True))
        expected = sorted((float(r[x]), float(r[y])) for r in rows)
        if not _same(np.asarray(observed).reshape(-1), np.asarray(expected).reshape(-1)):
            return {"__mismatch__": "x/y association"}, None
        return {"__joint_match__": [x, y]}, None
    return values, None


def _fidelity(fig, rows, plotted_values, plan, raw_digest):
    if not rows:
        return _result(1, message="Supply the read-only raw CSV to verify numeric fidelity.")
    values = plotted_values
    if values is None:
        if fig is None:
            return _result(1, message="Supply live artists or explicit plotted_values.")
        values, reason = _live_values(fig, rows, plan)
        if reason:
            return _result(1, message=reason, evidence={"input_sha256": raw_digest})
        if "__mismatch__" in values:
            return _result(1, "fail", "Live observations differ from raw data.", values, "observed")
        if "__joint_match__" in values:
            return _result(1, "pass", "Live x/y observations match raw pairs within 1e-9 relative tolerance.",
                           {"columns": values["__joint_match__"], "input_sha256": raw_digest}, "observed")
    elif not isinstance(values, Mapping):
        if isinstance(values, (list, tuple)) and values and isinstance(values[0], Mapping):
            values = {key: [row[key] for row in values] for key in values[0]}
        else:
            y = _role(plan, "y")
            if y is None:
                numeric = [key for key in rows[0] if _numbers([r[key] for r in rows]) is not None]
                y = numeric[0] if len(numeric) == 1 else None
            if y is None:
                return _result(1, message="Map plotted_values to named CSV columns to avoid ambiguous comparisons.")
            values = {y: values}
    compared, mismatches = [], []
    for key, actual in values.items():
        if key not in rows[0]:
            mapped = _role(plan, key)
            if mapped not in rows[0]:
                return _result(1, message=f"Plotted column {key!r} has no raw column mapping.")
            key = mapped
        expected = _numbers([r[key] for r in rows])
        observed = _numbers(actual)
        if expected is None or observed is None:
            return _result(1, message=f"Column {key!r} requires missing/non-numeric value accounting.")
        compared.append(key)
        if not _same(observed, expected):
            # Groups can reorder observations, but single-value arrays must retain every value.
            if plotted_values is not None or not _same(np.sort(observed), np.sort(expected)):
                mismatches.append(key)
    if not compared:
        return _result(1, message="No comparable observations were supplied.")
    return _result(1, "fail" if mismatches else "pass",
                   "Plotted numbers differ from raw CSV." if mismatches else "Mapped observations match the raw CSV within tolerance.",
                   {"compared_columns": compared, "mismatched_columns": mismatches, "input_sha256": raw_digest,
                    "scope": "provided columns only"}, "observed")


def _sample_size(meta, rows):
    independent = meta.get("n_independent", meta.get("n_entities"))
    entities = meta.get("n_entities", independent)
    repeats = meta.get("n_repeats")
    reported = meta.get("reported_n")
    evidence = {k: meta[k] for k in ("n_independent", "n_entities", "n_repeats", "reported_n", "independent_unit") if k in meta}
    for key in ("n_independent", "n_entities", "n_repeats", "reported_n"):
        if key in meta and meta[key] is not None:
            n = meta[key]
            if not isinstance(n, (int, float)) or isinstance(n, bool) or not math.isfinite(n) or n <= 0 or int(n) != n:
                return _result(2, "fail", "Sample counts must be positive integers.", evidence, "declared")
    if entities is not None and repeats is not None and repeats > 1 and reported == entities * repeats:
        return _result(2, "fail", "Pseudoreplication: reported n multiplies independent entities by repeated runs/seeds/epochs.", evidence, "declared")
    unit = meta.get("independent_unit")
    if rows and unit in rows[0]:
        if any(not r[unit].strip() for r in rows):
            return _result(2, message="Independent-unit IDs contain missing values.", evidence=evidence)
        observed = len({r[unit] for r in rows})
        evidence["observed_unique_units"] = observed
        if independent is not None and observed != independent:
            return _result(2, "fail", "Declared independent sample size differs from unique entity IDs.", evidence, "observed")
        if reported is not None and reported != observed:
            return _result(2, "fail", "Reported independent n differs from unique entity IDs.", evidence, "observed")
        return _result(2, "pass", "Independent units counted from actual identifiers; repeated rows do not increase n.", evidence, "observed")
    if independent is None or repeats is None or reported is None or not unit:
        return _result(2, message="Declare independent unit, n_independent, n_repeats and reported_n separately.", evidence=evidence)
    if independent != reported:
        return _result(2, "fail", "Reported independent n differs from n_independent.", evidence, "declared")
    return _result(2, "pass", "Declared n counts independent entities separately from repeats.", evidence, "declared")


def _as_records(value, label="group"):
    if isinstance(value, Mapping):
        if "successes" in value or "timing_scope" in value:
            return [dict(value)]
        return [dict(v, **{label: k}) for k, v in value.items()]
    return list(value or [])


def _denominators(meta, rows):
    rates = _as_records(meta.get("rates", meta.get("denominators", meta.get("rate_groups"))))
    verification = "declared"
    if not rates and rows and {"successes", "denominator"} <= rows[0].keys():
        rates, verification = rows, "observed"
    if not rates:
        return _result(3, message="Supply group successes, denominators, percentages, and disclosure metadata.")
    problems, denominators = [], []
    for rate in rates:
        try:
            k, n = float(rate["successes"]), float(rate["denominator"])
            if not math.isfinite(k) or not math.isfinite(n) or n <= 0 or k < 0 or k > n or not k.is_integer() or not n.is_integer():
                problems.append("Require integer counts 0 <= successes <= denominator and denominator > 0.")
                continue
            denominators.append(n)
            pct = rate.get("reported_pct", rate.get("reported_percent", rate.get("percentage")))
            if pct is not None and not math.isclose(float(pct), 100 * k / n, rel_tol=1e-6, abs_tol=0.051):
                problems.append(f"Reported percentage {pct} disagrees with {k:g}/{n:g}.")
        except (KeyError, TypeError, ValueError, OverflowError):
            problems.append("Each rate requires numeric successes and denominator.")
    if len(set(denominators)) > 1 and not (meta.get("denominators_disclosed") is True or all(r.get("denominator_disclosed") is True for r in rates)):
        problems.append("Unequal comparison denominators require explicit per-group N disclosure and explanation.")
    return _result(3, "fail" if problems else "pass", "; ".join(problems) if problems else "Rate arithmetic is valid and unequal denominators are disclosed.",
                   {"rates": rates, "problems": problems}, verification)


def _estimator(meta):
    estimator = meta.get("estimator")
    if not estimator:
        return _result(4, message="Explicitly declare mean, median, or quantile and its level.")
    definition = estimator if isinstance(estimator, Mapping) else {"kind": estimator}
    kind = str(definition.get("kind", definition.get("name", ""))).lower()
    if kind not in _UNITS:
        return _result(4, "fail", "Estimator is ambiguous: distinguish mean, median, and quantile.", definition, "declared")
    if kind == "quantile" and not (isinstance(definition.get("level", meta.get("quantile")), (int, float)) and 0 <= definition.get("level", meta.get("quantile")) <= 1):
        return _result(4, message="Declare the quantile probability between zero and one.", evidence=definition)
    if meta.get("caption_estimator") is not None and str(meta["caption_estimator"]).lower() != kind:
        return _result(4, "fail", "Caption estimator conflicts with the declared plotted estimator.", definition, "declared")
    return _result(4, "pass", "Estimator is explicitly declared and not conflated.", definition, "declared")


def _uncertainty(meta, fig, rows, plan):
    uncertainty = meta.get("uncertainty", meta.get("uncertainty_definition"))
    if isinstance(uncertainty, str):
        uncertainty = {"kind": uncertainty}
    raw_intervals = meta.get("intervals", [])
    intervals = [raw_intervals] if isinstance(raw_intervals, Mapping) else list(raw_intervals)
    if all(key in meta for key in ("low", "center", "high")):
        arrays = [_numbers(meta[key]) for key in ("low", "center", "high")]
        if any(a is None for a in arrays) or len({len(a) for a in arrays}) != 1:
            return _result(5, "fail", "Interval arrays must have equal lengths and finite values.", verification="declared")
        intervals.extend(dict(low=lo, center=mid, high=hi) for lo, mid, hi in zip(*arrays, strict=True))
    low, center, high = plan.get("low"), _role(plan, "y"), plan.get("high")
    verification = "declared"
    if rows and all(key in rows[0] for key in (low, center, high)):
        intervals.extend(dict(low=r[low], center=r[center], high=r[high]) for r in rows)
        verification = "observed"
    for interval in intervals:
        try:
            lo, mid, hi = (float(interval[key]) for key in ("low", "center", "high"))
            if not all(math.isfinite(v) for v in (lo, mid, hi)) or not lo <= mid <= hi:
                return _result(5, "fail", "Interval must satisfy low <= center <= high with finite values.", interval, verification)
        except (KeyError, TypeError, ValueError):
            return _result(5, "fail", "Supply numeric low, center, and high for each interval.", interval, verification)
    visible_errors = fig is not None and (
        any(isinstance(c, ErrorbarContainer) for ax in fig.axes for c in ax.containers)
        or any(type(c).__name__ in ("PolyCollection", "FillBetweenPolyCollection") for ax in fig.axes for c in ax.collections)
    )
    if not uncertainty or not uncertainty.get("kind"):
        if visible_errors or intervals:
            return _result(5, "fail", "Error bars/intervals have no declared SD, SEM, CI, or IQR meaning.", verification="observed" if visible_errors else verification)
        return _result(5, message="Uncertainty meaning was not supplied; absence of metadata is not evidence of no uncertainty.")
    kind = str(uncertainty["kind"]).casefold()
    if kind == "none":
        if visible_errors or intervals:
            return _result(5, "fail", "Declared no uncertainty but interval artists or values are present.", uncertainty, "observed" if visible_errors else verification)
        reason = uncertainty.get("reason", uncertainty.get("reason_if_none"))
        return _result(5, "pass" if reason else "unverified", "No interval is justified explicitly." if reason else "Explain why no uncertainty is applicable.", uncertainty, "declared" if reason else "unverified")
    if kind == "supplied_bounds":
        return _result(
            5, "warning",
            "Supplied [low, high] interval bounds are ordered; explicitly declare whether they represent SD, SEM, 95% CI, or IQR in the caption.",
            {"definition": uncertainty, "intervals_checked": len(intervals)},
            "declared" if not intervals else verification,
        )
    if kind not in {"sd", "sem", "ci", "iqr"}:
        return _result(5, "fail", "Distinguish SD, SEM, CI, and IQR explicitly.", uncertainty, "declared")
    if kind == "ci":
        level = uncertainty.get("level")
        if not uncertainty.get("method") or not isinstance(level, (int, float)) or not math.isfinite(level) or not 0 < level < 100 or level == 1:
            return _result(5, message="A CI needs an explicit method and confidence level (e.g. 0.95 or 95).", evidence=uncertainty)
    return _result(5, "pass", "Uncertainty type is declared; supplied bounds are ordered.",
                   {"definition": uncertainty, "intervals_checked": len(intervals)}, "declared" if not intervals else verification)


def _paired(meta, rows):
    pairs = meta.get("pair_ids")
    verification = "declared"
    pair_key = meta.get("pair_key", meta.get("pair_id_column"))
    condition = meta.get("condition_column", meta.get("group"))
    if rows:
        pair_key = pair_key or next((k for k in ("pair_id", "subject_id", "participant_id") if k in rows[0]), None)
        condition = condition or next((k for k in ("condition", "method", "group") if k in rows[0]), None)
        if pair_key and condition:
            pairs = {}
            for row in rows:
                pairs.setdefault(row[condition], []).append(row[pair_key])
            verification = "observed"
    if not pairs or len(pairs) < 2:
        return _result(6, message="Supply actual pair IDs in at least two conditions; equal counts alone do not verify pairing.",
                       evidence={"paired_declared": meta.get("paired"), "pair_key": pair_key})
    counters = {str(k): Counter(str(v) for v in values) for k, values in pairs.items()}
    if any("" in counter or "None" in counter for counter in counters.values()):
        return _result(6, "fail", "Missing pair IDs prevent matched comparisons.", {"conditions": list(counters)}, verification)
    first = next(iter(counters.values()))
    if any(counter != first for counter in counters.values()):
        return _result(6, "fail", "Actual pair IDs differ across conditions despite possibly equal group counts.",
                       {"pair_ids": {k: dict(v) for k, v in counters.items()}}, verification)
    if any(count > 1 for count in first.values()):
        return _result(6, "warning", "Repeated pair IDs need a declared repeated-measure design or a composite matching key.",
                       {"pair_ids": {k: dict(v) for k, v in counters.items()}}, verification)
    return _result(6, "pass", "Actual unique pair IDs match across conditions.", {"conditions": list(counters), "matched_pairs": len(first)}, verification)


def _failure_accounting(meta, rows, plotted_values, fig):
    attempted, plotted = meta.get("attempted_n"), meta.get("plotted_n")
    failures, unknown = 0, 0
    status_columns = [key for key in ("status", "converged", "failed", "timeout") if rows and key in rows[0]]
    for row in rows or []:
        states = []
        for key in status_columns:
            token = row[key].strip().casefold().replace(" ", "_")
            if key == "status":
                states.append(False if token in _SUCCESS else True if token in _FAILURE else None)
            elif token in {"true", "1", "yes", "false", "0", "no"}:
                flag = token in {"true", "1", "yes"}
                states.append(not flag if key == "converged" else flag)
            else:
                states.append(None)
        failures += any(s is True for s in states)
        unknown += bool(states) and all(s is None for s in states)
    if attempted is None and status_columns:
        attempted = len(rows)
    if plotted is None and isinstance(plotted_values, Mapping) and plotted_values:
        lengths = {len(v) for v in plotted_values.values() if isinstance(v, (list, tuple, np.ndarray))}
        if len(lengths) == 1:
            plotted = lengths.pop()
    count_observed = False
    if plotted is None and fig is not None and failures:
        count = 0
        for ax in fig.axes:
            # A line plus overlaid markers is one set of observations. For
            # heterogeneous panels, explicit plotted_n is still required.
            lines = sum(len(line.get_ydata()) for line in ax.lines if line.get_visible()
                        and line.get_transform().contains_branch(ax.transData))
            scatters = sum(len(c.get_offsets()) for c in ax.collections if isinstance(c, PathCollection) and c.get_visible())
            bars = sum(len(c.patches) for c in ax.containers if isinstance(c, BarContainer))
            count += max(lines, scatters, bars)
        if 0 < count <= len(rows):
            plotted, count_observed = count, True
    evidence = dict(attempted_n=attempted, plotted_n=plotted, observed_failed_rows=failures,
                    unknown_status_rows=unknown, status_columns=status_columns,
                    plotted_count_observed=count_observed)
    if attempted is None or plotted is None:
        return _result(7, message="Supply attempted and plotted counts plus exclusion/failure disposition.", evidence=evidence)
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v < 0 or int(v) != v for v in (attempted, plotted)) or plotted > attempted:
        return _result(7, "fail", "Counts must be nonnegative integers with plotted_n <= attempted_n.", evidence, "declared")
    disclosed = bool(meta.get("exclusions_disclosed") and meta.get("exclusion_reason", meta.get("exclusions")))
    if attempted > plotted and not disclosed:
        return _result(7, "fail", "Attempted runs are omitted without explicit exclusion/failure accounting (survivorship bias).", evidence, "observed" if status_columns else "declared")
    if unknown:
        return _result(7, message="Some raw statuses are unknown; reconcile them before accepting exclusion accounting.", evidence=evidence)
    if attempted > plotted and meta.get("excluded_n", attempted - plotted) != attempted - plotted:
        return _result(7, "fail", "Excluded count does not reconcile attempted_n - plotted_n.", evidence, "declared")
    return _result(7, "pass", "Attempted and plotted counts reconcile; exclusions are explained when present.", evidence, "observed" if status_columns else "declared")


def _timing(meta):
    raw_timings = _as_records(meta.get("timings", meta.get("timing_comparisons")), "method")
    if len(raw_timings) < 2:
        return _result(8, message="Supply scope, hardware, precision, and batch size for each compared method.")
    timings = []
    for item in raw_timings:
        rec = dict(item)
        if rec.get("timing_scope") is None and rec.get("scope") is not None:
            rec["timing_scope"] = rec["scope"]
        timings.append(rec)
    fields = ("timing_scope", "hardware", "precision", "batch_size")
    # Immediately catch declared mismatches on any populated comparability field (especially kernel vs end_to_end!)
    present_differences = [
        field for field in fields
        if len({str(t[field]).casefold() for t in timings if t.get(field) is not None}) > 1
    ]
    invalid = [
        t["timing_scope"] for t in timings
        if t.get("timing_scope") is not None and t["timing_scope"] not in {"kernel", "end_to_end"}
    ]
    if present_differences or invalid:
        return _result(8, "fail", "Timing comparisons differ in scope/hardware/precision/batch size; speedup is not directly comparable.",
                       {"timings": timings, "different_fields": present_differences, "invalid_scopes": invalid}, "declared")
    missing = [f"{t.get('method', i)}:{field}" for i, t in enumerate(timings) for field in fields if t.get(field) is None]
    if missing:
        return _result(8, message="Timing comparison conditions are incomplete.", evidence={"missing": missing})
    return _result(8, "pass", "All declared timing comparison conditions match.", {"timings": timings}, "declared")


def _percentage(meta):
    claims = meta.get("rate_differences", meta.get("percentage_claims", meta.get("rate_difference")))
    if isinstance(claims, Mapping):
        claims = [claims]
    if not claims:
        return _result(9, message="No structured rate-difference claims were supplied for verification.")
    problems = []
    for claim in claims:
        try:
            a, b, claimed = (float(claim[k]) for k in ("from_pct", "to_pct", "claimed_delta"))
            if not all(math.isfinite(v) for v in (a, b, claimed)) or not 0 <= a <= 100 or not 0 <= b <= 100:
                problems.append("Rates must be finite percentages between 0 and 100.")
                continue
            unit = claim.get("unit")
            if unit not in ("%", "pp"):
                problems.append("Use explicit '%' (relative change) or 'pp' (percentage points).")
                continue
            if unit == "%" and a == 0:
                problems.append("Relative percentage change is undefined at a zero baseline.")
                continue
            expected = b - a if unit == "pp" else 100 * (b - a) / a
            if not math.isclose(claimed, expected, rel_tol=1e-6, abs_tol=0.051):
                problems.append(f"{a:g}% -> {b:g}% is {expected:g} {unit}, not {claimed:g} {unit}.")
        except (KeyError, TypeError, ValueError):
            problems.append("Supply numeric from_pct, to_pct, and claimed_delta.")
    return _result(9, "fail" if problems else "pass", "; ".join(problems) if problems else "Relative percent and percentage-point arithmetic agree.",
                   {"claims": claims, "problems": problems}, "declared")


def _axes(fig, plan):
    problems, observations = [], []
    spec = plan.get("axis", plan.get("axes", {}))
    if isinstance(spec, list):
        specs = spec
    else:
        specs = [spec]
    if fig is not None:
        for index, ax in enumerate(fig.axes):
            for container in ax.containers:
                if isinstance(container, BarContainer):
                    horizontal = container.orientation == "horizontal"
                    lo, hi = ax.get_xlim() if horizontal else ax.get_ylim()
                    if min(lo, hi) > 0 or max(lo, hi) < 0:
                        problems.append(f"Axes {index}: bars have a truncated zero baseline.")
                    if any(abs(patch.get_x() if horizontal else patch.get_y()) > 1e-12 for patch in container.patches):
                        problems.append(f"Axes {index}: bar starts are displaced from zero; declare a valid floating-bar design.")
                    observations.append("bar baseline observed")
            for axis in ("x", "y"):
                scale = getattr(ax, f"get_{axis}scale")()
                if scale == "log":
                    arrays = [getattr(line, f"get_{axis}data")() for line in ax.lines]
                    arrays.extend(np.asarray(collection.get_offsets())[:, 0 if axis == "x" else 1] for collection in ax.collections if isinstance(collection, PathCollection))
                    for values in arrays:
                        nums = _numbers(values)
                        if nums is not None and np.any(nums <= 0):
                            problems.append(f"Axes {index}: nonpositive values on logarithmic {axis} axis.")
                    observations.append(f"log {axis} observed")
        observations.append("live axes inspected")
    for axis in specs:
        if not isinstance(axis, Mapping):
            continue
        kind = axis.get("kind", plan.get("kind"))
        baseline = axis.get("baseline", plan.get("baseline"))
        if kind in {"bar", "grouped_bar"} and baseline is not None and baseline != 0:
            problems.append("Bar spec uses a nonzero baseline.")
        if kind in {"bar", "grouped_bar"} and axis.get("ylim") and not min(axis["ylim"]) <= 0 <= max(axis["ylim"]):
            problems.append("Bar spec truncates the zero baseline.")
        for name in ("x", "y"):
            if axis.get(f"{name}scale") == "log" or axis.get(f"log_{name}"):
                values = _numbers(axis.get(f"{name}_values", []))
                if values is not None and len(values) and np.any(values <= 0):
                    problems.append(f"Nonpositive values on logarithmic {name} axis in spec.")
    normalization = plan.get("normalization", spec.get("normalization") if isinstance(spec, Mapping) else None)
    if normalization not in (None, False, "none"):
        if not plan.get("normalization_disclosed") and not (isinstance(normalization, Mapping) and normalization.get("disclosed")):
            problems.append("Normalization is applied without an explicit definition/disclosure.")
    if problems:
        return _result(10, "fail", "; ".join(problems), {"observations": observations, "problems": problems}, "observed" if fig is not None else "declared")
    # A partial spec is not proof that an unknown normalization is absent.
    if fig is None and not any(specs) and normalization is None:
        return _result(10, message="Supply live axes or a complete scale/normalization specification.")
    if normalization is None and plan.get("normalization_disclosed") is not True:
        return _result(10, message="Visible axes checked; declare whether normalization was applied.", evidence={"observations": observations})
    return _result(10, "pass", "Inspected scales and declared normalization have no detected integrity violation.",
                   {"observations": observations, "normalization": normalization}, "observed" if fig is not None else "declared")


def _causal(meta, plan, caption, body_text):
    claim = plan.get("main_claim", {})
    text = claim.get("text", "") if isinstance(claim, Mapping) else str(claim)
    content = " ".join(v for v in (caption, body_text, text) if v)
    if not content:
        return _result(11, message="Supply claims/caption and the study design for language review.")
    matches = re.findall(r"\bcauses?\b|\bleads? to\b|\bproves?\b|导致|证明因果", content, flags=re.I)
    design = str(meta.get("design", plan.get("comparison", {}).get("design", "unknown"))).casefold()
    if matches:
        return _result(11, "manual", "Causal wording requires domain adjudication against the study design; regex alone cannot establish an error.",
                       {"phrases": matches, "design": design}, "manual")
    return _result(11, "pass", "No listed causal-language trigger occurs in the supplied text; this does not validate the scientific conclusion.",
                   {"design": design, "scope": "lexical screening of supplied text"}, "observed")


def _figure_text(fig, *, exclude_ticks=True):
    if fig is None:
        return ""
    tick_texts = set()
    if exclude_ticks:
        for ax in fig.axes:
            for axis in (ax.xaxis, ax.yaxis):
                for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                    tick_texts.add(id(tick.label1))
                    tick_texts.add(id(tick.label2))
    return " ".join(
        text.get_text()
        for text in fig.findobj(Text)
        if text.get_visible() and text.get_text() and id(text) not in tick_texts
    )


def _consistency(fig, caption, body_text, meta):
    figure = _figure_text(fig, exclude_ticks=True) or meta.get("figure_text", "")
    texts = {key: value for key, value in (("figure", figure), ("caption", caption), ("body", body_text)) if value}
    if "figure" not in texts or "caption" not in texts:
        return _result(12, message="Supply figure text (or a live figure) and caption for cross-checking.")
    problems, comparisons = [], []
    patterns = {
        "hardware": r"\b(?:A100|H100|H200|B100|B200|A6000|A40|L40S|V100|P100|T4|RTX\s*\d{4}|GTX\s*\d{4}|TPU\s*v\d+[a-z]?|Xeon|EPYC)\b",
        "panels": r"(?:^|\s)\(([a-z])\)(?=\s|$)",
    }
    dataset_names = meta.get("dataset_names", [])
    # Known dataset tokens plus explicitly supplied domain-specific names.
    dataset_names = list(dataset_names) + ["ImageNet", "CIFAR-10", "CIFAR-100", "MNIST", "COCO", "KITTI", "ScanNet", "NYUv2"]
    for field, pattern in patterns.items():
        observed = {key: {str(token).replace(" ", "").casefold() for token in re.findall(pattern, text)} for key, text in texts.items()}
        for key in ("caption", "body"):
            if key in observed and observed["figure"] and observed[key]:
                comparisons.append(field)
                if observed["figure"] != observed[key]:
                    problems.append(f"{field} differ between figure and {key}: {sorted(observed['figure'])} vs {sorted(observed[key])}.")
    named_pattern = r"\b(accuracy|score|mAP|F1|AUC|n|N|latency|throughput|runtime|mean|median)\s*(?:=|:|\bis\b)?\s*([-+]?\d+(?:\.\d+)?)"
    named_values = {}
    for key, text in texts.items():
        named_values[key] = {}
        for label, value in re.findall(named_pattern, text, flags=re.I):
            named_values[key].setdefault(label.casefold(), set()).add(float(value))
    for key in ("caption", "body"):
        if key in named_values:
            for label in named_values["figure"].keys() & named_values[key].keys():
                comparisons.append("named_numeric_callouts")
                left, right = sorted(named_values["figure"][label]), sorted(named_values[key][label])
                if not _same(left, right):
                    problems.append(f"Numeric claim {label!r} differs between figure and {key}: {left} vs {right}.")
    datasets = {key: {name.casefold() for name in dataset_names if re.search(r"(?<!\w)" + re.escape(name) + r"(?![\w-])", text, re.I)} for key, text in texts.items()}
    for key in ("caption", "body"):
        if key in datasets and datasets["figure"] and datasets[key]:
            comparisons.append("datasets")
            if datasets["figure"] != datasets[key]:
                problems.append(f"Dataset names differ between figure and {key}.")
    # Structured callouts avoid treating every axis tick as a claim in the text.
    for item in meta.get("numeric_callouts", []):
        values = [item[key] for key in ("figure", "caption", "body") if key in item]
        if len(values) >= 2:
            comparisons.append("structured_numeric_callouts")
            nums = _numbers(values)
            if nums is None or not np.allclose(nums, nums[0], rtol=1e-9, atol=1e-12):
                problems.append(f"Numeric callout {item.get('label', '')!r} conflicts across figure/text.")
    evidence = dict(problems=problems, compared_fields=sorted(set(comparisons)), body_supplied=bool(body_text))
    if problems:
        # Token mismatches can represent valid different contexts: require review,
        # while still activating the submission consistency veto until resolved.
        return _result(12, "fail", "; ".join(problems) + " Resolve with contextual review.", evidence, "observed")
    if not comparisons:
        return _result(12, message="No shared structured hardware/dataset/panel/numeric claims were checkable; review prose manually.", evidence=evidence)
    if not body_text:
        return _result(12, message="Figure and caption claims agree where checkable; body text remains unverified.", evidence=evidence)
    return _result(12, "pass", "Shared hardware, dataset, panel, and numeric tokens agree in the supplied sources; review prose context separately.", evidence, "observed")


def audit_science(*, fig=None, data_path=None, plotted_values=None, plan=None, stats_meta=None,
                  caption=None, body_text=None, density_report=None, placement_report=None,
                  accessibility_report=None, visual_review=None, reproducibility_meta=None):
    """Run S01–S12, then attach a rubric whose unresolved points stay pending."""
    plan = dict(plan or {})
    meta = dict(stats_meta or {})
    uncertainty = plan.get("uncertainty", {})
    if isinstance(uncertainty, Mapping):
        for key in ("independent_unit", "n_independent", "n_repeats"):
            if uncertainty.get(key) is not None:
                meta.setdefault(key, uncertainty[key])
        if uncertainty.get("kind"):
            meta.setdefault("uncertainty", uncertainty)
    for key, value in (plan.get("comparison") or {}).items() if isinstance(plan.get("comparison"), Mapping) else ():
        meta.setdefault(key, value)
    raw = Path(data_path).read_bytes() if data_path is not None else None
    rows = read_table(raw) if raw is not None else None
    digest = hashlib.sha256(raw).hexdigest() if raw is not None else None
    checks = [
        _fidelity(fig, rows, plotted_values, plan, digest), _sample_size(meta, rows),
        _denominators(meta, rows), _estimator(meta), _uncertainty(meta, fig, rows, plan),
        _paired(meta, rows), _failure_accounting(meta, rows, plotted_values, fig), _timing(meta),
        _percentage(meta), _axes(fig, plan), _causal(meta, plan, caption, body_text),
        _consistency(fig, caption, body_text, meta),
    ]
    report = dict(schema="scifig.science_audit/4.0", checks=checks,
                  passed=all(c["status"] == "pass" for c in checks),
                  has_failures=any(c["status"] == "fail" for c in checks),
                  input_sha256=digest,
                  status_counts=dict(Counter(c["status"] for c in checks)))
    report["rubric"] = compute_rubric(report, plan=plan, density_report=density_report,
                                      placement_report=placement_report, accessibility_report=accessibility_report,
                                      visual_review=visual_review, reproducibility_meta=reproducibility_meta)
    report.update({key: report["rubric"][key] for key in ("veto", "veto_reasons", "submission_eligible")})
    return report


def _assessment(value, message):
    """Normalize actual evidence; an empty dict or naked True is never a pass."""
    if not isinstance(value, Mapping) or not value:
        return dict(status="unverified", verification="unverified", message=message, evidence={})
    status = value.get("status")
    if status not in {"pass", "fail", "warning", "unverified", "manual"}:
        if "tier" in value and "complexity_score" in value:
            tier = str(value.get("tier")).lower()
            has_err = any(f.get("severity") == "error" for f in (value.get("findings") or []))
            if has_err or tier == "severe":
                status = "fail"
            elif tier in ("clean", "moderate") and not has_err:
                status = "pass" if tier == "clean" else "warning"
            else:
                status = "fail"
        elif "input_sha256" in value and "script_sha256" in value and value.get("manifest_files"):
            status = "pass" if value.get("assets_authorized") is not False else "fail"
        elif value.get("passed") is False:
            status = "fail"
        elif value.get("passed") is True:
            status = "pass"
        else:
            status = "unverified"
    # A report must name a check/evidence/finding to resolve points. A bare
    # {passed: True} is a declaration, and remains explicitly labelled as such.
    verification = value.get("verification", "declared" if status in {"pass", "fail", "warning"} else status)
    if verification not in {"observed", "declared", "unverified", "manual"}:
        verification = "unverified"
    if status == "pass" and verification in {"unverified", "manual"}:
        status = "unverified" if verification == "unverified" else "manual"
    return dict(status=status, verification=verification, message=value.get("message", message), evidence=dict(value))


def compute_rubric(science_report=None, *, checks=None, plan=None, density_report=None,
                   placement_report=None, accessibility_report=None, visual_review=None,
                   reproducibility_meta=None, category_assessments=None, veto_gates=None):
    """Compute exact point accounting and hard scientific vetoes.

    Explicit ``category_assessments`` may supply status plus earned_points for
    resolved categories. A fail deducts all points unless an explicit partial
    award is given; warning/manual/unverified evidence remains pending. Full
    final scores require a resolved scientific audit and visual sign-off.
    Aesthetic category overrides can never remove a scientific veto.
    """
    plan = plan or {}
    science_report = science_report or {}
    if checks is None:
        checks = science_report.get("checks", []) if isinstance(science_report, Mapping) else science_report
    checks = list(checks or [])
    by_id = {c["id"]: c for c in checks}
    visual = visual_review if isinstance(visual_review, Mapping) else {}
    review_present = visual.get("reviewed") is True or (
        visual.get("visual_review_status") in {"completed", "completed_with_position_bias"}
        and visual.get("valid_response_count", 0) > 0
    )
    reproducibility = reproducibility_meta if isinstance(reproducibility_meta, Mapping) else {}
    categories = category_assessments or {}

    def group(identifiers):
        subset = [by_id.get(identifier) for identifier in identifiers]
        actual = [c for c in subset if c is not None]
        if any(c.get("status") == "fail" for c in actual):
            status = "fail"
        elif len(actual) == len(identifiers) and all(c.get("status") == "pass" and c.get("verification") in {"observed", "declared"} for c in actual):
            status = "pass"
        else:
            status = "unverified"
        return dict(status=status, verification="declared" if status in {"pass", "fail"} else "unverified",
                    message="; ".join(c.get("message", "") for c in actual) or "Scientific checks are missing.",
                    evidence={"check_ids": list(identifiers)})

    all_ids = [key for key, _ in _CHECK_NAMES]
    placement_assessment = _assessment(placement_report, "Inspect essential text at final placement size.")
    if isinstance(placement_report, Mapping) and placement_report.get("manuscript_verified") is False and placement_assessment["status"] == "pass":
        placement_assessment.update(status="unverified", verification="unverified",
                                    message="Standalone export passed; final manuscript placement is not yet verified.")
    defaults = {
        "data_and_science": group(all_ids[:10]),
        "scientific_expression": group([all_ids[1], all_ids[3], all_ids[10]]),
        "information_density": _assessment(density_report, "Provide a density/cognitive-load review."),
        "chart_type_suitability": _assessment(visual.get("chart_type_suitability"), "Review chart suitability against the reader task and data."),
        "visual_hierarchy": _assessment(visual.get("visual_hierarchy"), "Visually inspect the rendered hierarchy and academic styling."),
        "placement_legibility": placement_assessment,
        "typography_and_math": _assessment(visual.get("typography_and_math"), "Review fonts, symbols, equations, and mathematical meaning."),
        "color_and_accessibility": _assessment(accessibility_report, "Provide color, grayscale, contrast, and CVD evidence."),
        "caption_and_context": group([all_ids[11]]),
        "reproducibility_and_engineering": _assessment(reproducibility, "Provide input/source hashes, environment, commands, and asset authorization."),
    }
    # Scientific categories are assessed check-by-check to preserve earned
    # credit while keeping every unresolved check pending.
    memberships = {"data_and_science": all_ids[:10],
                   "scientific_expression": [all_ids[1], all_ids[3], all_ids[10]],
                   "caption_and_context": [all_ids[11]]}
    result_categories, deductions = [], []
    total_earned = total_pending = total_deducted = Decimal(0)
    for key, weight in RUBRIC_WEIGHTS.items():
        assessment = _assessment(categories[key], f"Resolve {key}.") if key in categories else defaults[key]
        if key in {"visual_hierarchy", "typography_and_math"} and not review_present:
            assessment = dict(status="manual", verification="manual",
                              message="Inspect the rendered artifact and record the visual review before resolving these points.", evidence={})
        earned = pending = deducted = Decimal(0)
        parts = []
        if key in memberships:
            ids = memberships[key]
            portions = [Decimal(weight) / len(ids)] * len(ids)
            portions[-1] = Decimal(weight) - sum(portions[:-1])
            for identifier, portion in zip(ids, portions, strict=True):
                check = by_id.get(identifier, {})
                status = check.get("status", "unverified")
                if status == "pass" and check.get("verification") in {"observed", "declared"}:
                    earned += portion
                elif status == "fail":
                    deducted += portion
                    parts.append(check.get("message", identifier))
                else:
                    pending += portion
        else:
            status = assessment["status"]
            if status in {"pass", "fail"}:
                supplied = categories.get(key, {})
                points = supplied.get("earned_points", weight if status == "pass" else 0)
                try:
                    earned = Decimal(str(points))
                except Exception as exc:
                    raise ValueError(f"Invalid earned_points for {key}.") from exc
                if not earned.is_finite() or not 0 <= earned <= weight:
                    raise ValueError(f"earned_points for {key} must be between zero and {weight}.")
                deducted = Decimal(weight) - earned
                if deducted:
                    parts.append(assessment["message"])
            else:
                pending = Decimal(weight)
        total_earned += earned
        total_pending += pending
        total_deducted += deducted
        result_categories.append(dict(id=key, name_zh=RUBRIC_TITLES_ZH[key], weight=weight,
                                      status=assessment["status"], verification=assessment["verification"],
                                      earned_points=float(earned), pending_points=float(pending), deducted_points=float(deducted)))
        if deducted:
            deductions.append(dict(category=key, points=float(deducted), reasons=parts,
                                   fix=f"Resolve {key}: " + "; ".join(parts)))

    veto_reasons = []
    failed_ids = {c["id"] for c in checks if c.get("status") == "fail"}

    def gate(identifier, condition, reason):
        if condition:
            veto_reasons.append(dict(id=identifier, reason=reason))

    gate("V01_data_error", "S01_data_fidelity" in failed_ids, "Plotted observations differ from the raw CSV.")
    statistical = {all_ids[i - 1] for i in (2, 3, 4, 5, 6, 8, 9, 10)}
    gate("V02_statistical_misleading", bool(statistical & failed_ids), "Resolve failed statistical design/arithmetic/scale checks.")
    gate("V03_wrong_conclusion", visual.get("wrong_conclusion") is True or visual.get("conclusion_correct") is False,
         "Scientific/domain review identifies an unsupported or wrong conclusion.")
    gate("V04_omitted_failures", "S07_failure_omission" in failed_ids, "Failure/exclusion accounting is inconsistent or undisclosed.")
    placement = placement_report if isinstance(placement_report, Mapping) else {}
    unreadable_issue = any(item.get("code") in {"effective_font_below_5pt", "essential_text_unreadable"}
                           and item.get("severity") == "error" for item in placement.get("issues", []))
    gate("V05_unreadable_essential_text", placement.get("essential_text_readable") is False or placement.get("unreadable_essential_text") is True
         or visual.get("essential_text_readable") is False or unreadable_issue, "Essential text is unreadable at the final placement size.")
    gate("V06_figure_text_inconsistency", "S12_caption_text_consistency" in failed_ids or visual.get("figure_text_consistent") is False,
         "Hardware, datasets, panels, or numeric claims conflict across figure and text.")
    gate("V07_unauthorized_assets", reproducibility.get("assets_authorized") is False or visual.get("unauthorized_assets") is True,
         "One or more assets lack authorization.")
    known_gates = {f"V0{i}_{name}" for i, name in enumerate(("data_error", "statistical_misleading", "wrong_conclusion", "omitted_failures", "unreadable_essential_text", "figure_text_inconsistency", "unauthorized_assets"), 1)}
    for key, value in (veto_gates or {}).items():
        if key not in known_gates:
            raise ValueError(f"Unknown scientific veto gate {key!r}.")
        triggered = value is True or isinstance(value, Mapping) and value.get("triggered") is True
        if triggered and not any(item["id"] == key for item in veto_reasons):
            gate(key, True, value.get("reason", "Explicit review veto.") if isinstance(value, Mapping) else "Explicit review veto.")
    # Decimal allocations make the exact accounting independent of binary float sums.
    earned_float = round(float(total_earned), 10)
    deducted_float = round(float(total_deducted), 10)
    pending_float = round(100 - earned_float - deducted_float, 10)
    if not math.isclose(float(total_earned + total_pending + total_deducted), 100, abs_tol=1e-12):
        raise AssertionError("Internal rubric must total exactly 100 points.")
    final = earned_float if pending_float == 0 else None
    veto = bool(veto_reasons)
    grade_zh = None
    if veto:
        grade, grade_zh = "vetoed_redesign", "科学否决，重新设计"
    elif final is None:
        grade = "pending"
    else:
        bands = [(95, "exemplary", "卓越示范"), (90, "excellent", "优秀"),
                 (85, "good_refine", "良好，继续精修"), (80, "acceptable_revise", "合格，需要明显优化"),
                 (0, "redesign", "重新设计")]
        _, grade, grade_zh = next(band for band in bands if final >= band[0])
    # Missing overall visual review must never authorize submission, even when
    # individual categories were declared resolved.
    signed_off = review_present and visual.get("passed") is True
    eligible = not veto and final is not None and final >= 90 and signed_off
    return dict(schema="scifig.rubric/4.0", maximum_points=100, weights=dict(RUBRIC_WEIGHTS),
                categories=result_categories, earned_points=earned_float, pending_points=pending_float,
                deducted_points=deducted_float, score_range=[earned_float, round(earned_float + pending_float, 10)],
                final_score=final, grade=grade, grade_zh=grade_zh, deductions=deductions,
                veto=veto, veto_reasons=veto_reasons, submission_eligible=eligible,
                visual_review_complete=signed_off)
