"""Smart chart recommender that profiles CSV structure without fabricating statistical claims."""
from __future__ import annotations

import math
import re
import shlex
from collections import Counter
from pathlib import Path

from .plots import PLOT_KINDS, parse_iso_datetime
from .workflow import read_table, require_columns

_SUMMARY_TOKENS = {
    "mean", "avg", "average", "median", "sd", "std", "stdev", "se", "sem",
    "ci", "low", "lower", "high", "upper", "min", "max", "iqr", "p50", "p90",
    "p95", "p99", "q1", "q3", "err", "error", "summary", "ci_low", "ci_high",
}
_SUMMARY_ZH_RE = re.compile(r"均值|平均|中位数|标准差|标准误|置信区间|下限|上限|误差")
_TIME_TOKENS = {"time", "epoch", "minute", "min", "sec", "second", "day", "week",
                "month", "year", "date", "datetime", "timestamp", "hour", "step", "iter", "round"}
_TIME_ZH_RE = re.compile(r"时间|日期|年份|轮次|步")
_ID_TOKENS = {"id", "unit", "subject", "patient", "participant", "trial", "run",
              "seed", "sample", "specimen", "plant", "household", "pair", "row", "index"}
_ID_ZH_RE = re.compile(r"编号|序号|行号|样本|个体|受试者")
_TRUE_TOKENS = {"true", "actual", "gold", "gt", "target", "ground", "truth", "label", "observed"}
_PRED_TOKENS = {"pred", "predicted", "prediction", "est", "estimated", "hat", "forecast", "output"}
_COST_TOKENS = {"cost", "energy", "latency", "runtime", "time", "flops", "params", "memory",
                "size", "bytes", "mb", "ms", "power", "watt", "compute", "overhead"}
_SCORE_TOKENS = {"acc", "accuracy", "f1", "auc", "auroc", "score", "reward", "precision",
                 "recall", "bleu", "rouge", "map", "iou", "r2", "throughput", "fps", "psnr"}
_ABLATION_TOKENS = {"ablation", "variant", "config", "component", "module", "setting",
                    "delta", "diff", "gain", "drop", "removed", "without"}
_PARAM_TOKENS = {"alpha", "beta", "gamma", "lambda", "lr", "rate", "weight", "param",
                 "sigma", "tau", "eps", "epsilon", "thresh", "threshold", "scale", "k",
                 "radius", "window", "depth", "dim", "width", "layers", "reg", "penalty"}


def _tokens(name: str) -> set[str]:
    parts = [p for p in re.split(r"[^a-z0-9]+", name.casefold()) if p]
    return set(parts) | {name.casefold()}


def _try_finite(value: str) -> float | None:
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _profile_column(name: str, values: list[str]) -> dict:
    present = [v for v in values if v.strip()]
    missing = len(values) - len(present)
    surrounding_spaces = sum(v.strip() != v for v in present)
    nums = [_try_finite(v) for v in present]
    finite_vals = [v for v in nums if v is not None]
    n_num = len(finite_vals)
    n_dt = sum(parse_iso_datetime(v) is not None for v in present) if n_num < len(present) else 0

    if not present:
        kind = "empty"
    elif n_num == len(present):
        kind = "numeric"
    elif n_dt == len(present):
        kind = "datetime"
    elif n_num > 0 or n_dt > 0:
        kind = "mixed"
    else:
        kind = "categorical"

    toks = _tokens(name)
    is_summary = bool((toks & _SUMMARY_TOKENS) or _SUMMARY_ZH_RE.search(name))
    col_min = min(finite_vals) if kind == "numeric" and finite_vals else None
    col_max = max(finite_vals) if kind == "numeric" and finite_vals else None
    orders = None
    if col_min is not None and col_max is not None and col_min > 0 and col_max > col_min:
        orders = round(math.log10(col_max / col_min), 3)

    return dict(
        kind=kind,
        missing=missing,
        distinct_present=len(set(v.strip() for v in present)),
        finite_numbers=n_num,
        iso_datetimes=n_dt,
        surrounding_spaces=surrounding_spaces,
        is_summary_like=is_summary,
        min=col_min,
        max=col_max,
        orders_of_magnitude=orders,
    )


def _find_bound_pair(rows: list[dict], columns: dict[str, dict], exclude: set[str]) -> list[str] | None:
    num_cols = [c for c, info in columns.items() if info["kind"] == "numeric" and c not in exclude]
    low_cands = [c for c in num_cols if _tokens(c) & {"low", "lower", "min", "ci_low", "lcl", "ymin", "lo"}]
    high_cands = [c for c in num_cols if _tokens(c) & {"high", "upper", "max", "ci_high", "ucl", "ymax", "hi"}]
    for lo in low_cands:
        for hi in high_cands:
            if lo == hi:
                continue
            valid_pairs = 0
            ok = True
            for r in rows:
                a, b = _try_finite(r[lo]), _try_finite(r[hi])
                if a is not None and b is not None:
                    valid_pairs += 1
                    if a > b:
                        ok = False
                        break
            if ok and valid_pairs > 0:
                return [lo, hi]
    return None


def _scale_label(n_rows: int) -> str:
    if n_rows < 10:
        return "tiny"
    if n_rows <= 50:
        return "small"
    if n_rows <= 500:
        return "medium"
    if n_rows <= 5000:
        return "large"
    return "very_large"


def _cmd(csv_name: str, *, kind: str, x: str, y: str, z: str | None = None,
         group: str | None = None, facet: str | None = None,
         low: str | None = None, high: str | None = None,
         stat: str | None = None, extra: list[str] | None = None) -> str:
    parts = ["scifig-workflow", "plot", csv_name, "--kind", kind, "--x", x, "--y", y]
    for flag, val in (
        ("--z", z), ("--group", group), ("--facet", facet),
        ("--low", low), ("--high", high), ("--stat", stat),
    ):
        if val is not None:
            parts.extend([flag, val])
    if extra:
        parts.extend(extra)
    parts.extend(["--out", "figures"])
    return " ".join(shlex.quote(p) for p in parts)


def _is_strictly_increasing(rows: list[dict], x_col: str, x_kind: str, group_col: str | None) -> bool:
    series = {}
    for r in rows:
        raw_x = r[x_col].strip()
        if not raw_x:
            return False
        if x_kind == "numeric":
            val = _try_finite(raw_x)
        elif x_kind == "datetime":
            val = parse_iso_datetime(raw_x)
        else:
            return False
        if val is None:
            return False
        series.setdefault(r[group_col] if group_col else "", []).append(val)
    return bool(series) and all(
        all(a < b for a, b in zip(vals, vals[1:])) for vals in series.values()
    )


def recommend(path, *, x=None, y=None, group=None, unit=None):
    """Profile a CSV and rank candidate chart kinds with explicit statistical ambiguities."""
    csv_path = Path(path)
    rows = read_table(csv_path.read_bytes())
    provided = [v for v in (x, y, group, unit) if v is not None]
    require_columns(rows, provided)
    if len(provided) != len(set(provided)):
        raise ValueError("Use distinct columns for each role (--x, --y, --group, --unit).")

    columns = {col: _profile_column(col, [r[col] for r in rows]) for col in rows[0]}
    duplicate_rows = len(rows) - len({tuple(r.values()) for r in rows})

    num_cols = [c for c, info in columns.items() if info["kind"] == "numeric"]
    dt_cols = [c for c, info in columns.items() if info["kind"] == "datetime"]
    cat_cols = [c for c, info in columns.items() if info["kind"] == "categorical"]
    summary_cols = [c for c, info in columns.items() if info["is_summary_like"]]
    id_candidates = [
        c for c in columns
        if c not in (x, y, group) and ((_tokens(c) & _ID_TOKENS) or _ID_ZH_RE.search(c))
    ]

    repeated_unit_rows = None
    if unit is not None:
        cinfo = columns[unit]
        repeated_unit_rows = len(rows) - cinfo["missing"] - cinfo["distinct_present"]

    bound_pair = _find_bound_pair(rows, columns, {c for c in (x, y, group, unit) if c})
    structure = dict(
        has_datetime=bool(dt_cols),
        has_categorical=bool(cat_cols),
        has_summary_columns=bool(summary_cols),
        repeated_unit_rows=repeated_unit_rows,
        duplicate_rows=duplicate_rows,
        scale=_scale_label(len(rows)),
        numeric_columns=num_cols,
        datetime_columns=dt_cols,
        categorical_columns=cat_cols,
        summary_columns=summary_cols,
        bound_pair=bound_pair,
        possible_id_columns=id_candidates,
    )

    # Infer candidate roles strictly for suggesting commands (flagged in requires_confirmation)
    inferred_roles = x is None or y is None
    bound_set = set(bound_pair or [])
    non_bound_nums = [c for c in num_cols if c not in bound_set and c != unit]

    cx = x
    cy = y
    cgroup = group
    if cx is None:
        if dt_cols:
            cx = dt_cols[0]
        else:
            time_num = [c for c in non_bound_nums if (_tokens(c) & _TIME_TOKENS) or _TIME_ZH_RE.search(c)]
            param_num = [c for c in non_bound_nums if _tokens(c) & _PARAM_TOKENS]
            non_id_cats = [c for c in cat_cols if c not in id_candidates and c != cgroup]
            if time_num:
                cx = time_num[0]
            elif param_num:
                cx = param_num[0]
            elif non_id_cats:
                cx = non_id_cats[0]
            elif non_bound_nums:
                cx = non_bound_nums[0]
            elif cat_cols:
                cx = cat_cols[0]
    if cy is None:
        rem_nums = [c for c in non_bound_nums if c != cx and c != cgroup]
        if rem_nums:
            cy = rem_nums[0]
        elif [c for c in num_cols if c != cx]:
            cy = [c for c in num_cols if c != cx][0]
        elif [c for c in cat_cols if c != cx]:
            cy = [c for c in cat_cols if c != cx][0]
    if cgroup is None:
        rem_cats = [
            c for c in cat_cols
            if c not in (cx, cy, unit) and c not in id_candidates
            and 2 <= columns[c]["distinct_present"] <= 6
        ]
        if rem_cats:
            cgroup = rem_cats[0]

    facet_cands = [
        c for c in cat_cols
        if c not in (cx, cy, cgroup, unit) and c not in id_candidates
        and 2 <= columns[c]["distinct_present"] <= 12
    ]
    high_card_cats = [
        c for c in cat_cols
        if c not in (cx, cy, unit) and c not in id_candidates
        and 7 <= columns[c]["distinct_present"] <= 12
    ]

    csv_name = csv_path.name
    recs: dict[str, dict] = {}

    def add_rec(kind: str, score: float, reasons: list[str], command: str, confirm: list[str]):
        assert kind in PLOT_KINDS
        base_confirm = list(confirm)
        if inferred_roles:
            base_confirm.insert(0, "Confirm column role mapping (--x, --y, --group, --z, --facet).")
        if kind not in recs or score > recs[kind]["score"]:
            recs[kind] = dict(
                kind=kind,
                score=round(min(max(score, 0.0), 1.0), 3),
                reasons=reasons,
                suggested_command=command,
                requires_confirmation=list(dict.fromkeys(base_confirm)),
            )

    # 1. Confusion matrix detection
    true_cols = [c for c in cat_cols if _tokens(c) & _TRUE_TOKENS]
    pred_cols = [c for c in cat_cols if _tokens(c) & _PRED_TOKENS]
    if true_cols and pred_cols and true_cols[0] != pred_cols[0]:
        tcol, pcol = true_cols[0], pred_cols[0]
        count_cols = [c for c in non_bound_nums if _tokens(c) & {"count", "n", "freq", "num", "value", "total"}]
        zcol = count_cols[0] if count_cols else (non_bound_nums[0] if len(non_bound_nums) == 1 else None)
        add_rec(
            "confusion",
            0.94,
            [f"Detected paired label columns ({tcol!r}, {pcol!r})" + (f" with count column {zcol!r}." if zcol else " for cross-tabulation.")],
            _cmd(csv_name, kind="confusion", x=pcol, y=tcol, z=zcol),
            ["Confirm which column is True (rows) and which is Predicted (columns)."],
        )

    # 1b. Pareto tradeoff detection across numeric cost/efficiency vs performance columns
    cost_cols = [c for c in non_bound_nums if _tokens(c) & _COST_TOKENS]
    score_cols = [c for c in non_bound_nums if _tokens(c) & _SCORE_TOKENS]
    if cost_cols and score_cols and 2 <= len(rows) <= 60:
        tc_x = x if (x in cost_cols) else cost_cols[0]
        tc_y_cands = [c for c in score_cols if c != tc_x]
        if tc_y_cands:
            tc_y = y if (y in tc_y_cands) else tc_y_cands[0]
            label_cands = [c for c in cat_cols if c not in (tc_x, tc_y, unit)]
            tc_g = group or (label_cands[0] if label_cands else None)
            add_rec(
                "tradeoff",
                0.92,
                [f"Cost/efficiency column ({tc_x!r}) paired with performance metric ({tc_y!r})."],
                _cmd(csv_name, kind="tradeoff", x=tc_x, y=tc_y, group=tc_g),
                ["Confirm optimization direction (default: lower x, higher y; override with --higher-is-better)."],
            )

    # 2. Matrix / 2D heatmap / 2D sensitivity detection
    if len(columns) >= 3 and non_bound_nums:
        grid_x, grid_y, grid_z = None, None, None
        if x and y and columns[y]["kind"] == "categorical" and non_bound_nums:
            grid_x, grid_y, grid_z = x, y, non_bound_nums[0]
        elif len(cat_cols) >= 2 and len(non_bound_nums) >= 1:
            c1, c2 = cat_cols[0], cat_cols[1]
            if 2 <= columns[c1]["distinct_present"] <= 20 and 2 <= columns[c2]["distinct_present"] <= 20:
                pairs = {(r[c1], r[c2]) for r in rows}
                if len(pairs) == len(rows) and len(pairs) >= 4:
                    grid_x, grid_y, grid_z = c1, c2, non_bound_nums[0]
        elif len(cat_cols) == 1 and len(non_bound_nums) == 2:
            c_cat = cat_cols[0]
            n1, n2 = non_bound_nums
            for g_num, z_num in ((n1, n2), (n2, n1)):
                if (2 <= columns[c_cat]["distinct_present"] <= 20
                        and 2 <= columns[g_num]["distinct_present"] <= 20
                        and columns[g_num]["distinct_present"] < len(rows)):
                    pairs = {(r[c_cat], r[g_num]) for r in rows}
                    if len(pairs) == len(rows) and len(pairs) >= 4:
                        grid_x, grid_y, grid_z = c_cat, g_num, z_num
                        break
        elif len(non_bound_nums) >= 3:
            a, b, c = non_bound_nums[:3]
            if (2 <= columns[a]["distinct_present"] <= 20 and 2 <= columns[b]["distinct_present"] <= 20):
                pairs = {(r[a], r[b]) for r in rows}
                if len(pairs) == len(rows) and len(pairs) >= 4:
                    grid_x, grid_y, grid_z = a, b, c
        if grid_x and grid_y and grid_z:
            add_rec(
                "heatmap",
                0.91,
                [f"Unique ({grid_x!r}, {grid_y!r}) grid cells mapped to numeric {grid_z!r}."],
                _cmd(csv_name, kind="heatmap", x=grid_x, y=grid_y, z=grid_z),
                ["Confirm color scale semantics (sequential vs diverging around zero)."],
            )
            if columns[grid_x]["kind"] == "numeric" and columns[grid_y]["kind"] == "numeric":
                add_rec(
                    "sensitivity",
                    0.86,
                    [f"2D numeric grid ({grid_x!r}, {grid_y!r}) with response {grid_z!r} fits a 2D sensitivity surface."],
                    _cmd(csv_name, kind="sensitivity", x=grid_x, y=grid_y, z=grid_z),
                    ["Confirm whether higher or lower response values represent the optimum."],
                )

    # 3. General x / y recommendations
    if cx and cy and cx in columns and cy in columns:
        xk = columns[cx]["kind"]
        yk = columns[cy]["kind"]
        gx_counts = Counter((r[cgroup] if cgroup else "", r[cx]) for r in rows if r[cy].strip())
        max_rep = max(gx_counts.values(), default=0)
        min_rep = min(gx_counts.values(), default=0)
        has_repeats = max_rep >= 2

        if yk == "numeric":
            # Datetime or numeric x
            if xk in ("numeric", "datetime"):
                ordered = _is_strictly_increasing(rows, cx, xk, cgroup)
                time_like = xk == "datetime" or bool((_tokens(cx) & _TIME_TOKENS) or _TIME_ZH_RE.search(cx))
                param_like = bool(_tokens(cx) & _PARAM_TOKENS)

                if bound_pair and not has_repeats:
                    lo_c, hi_c = bound_pair
                    add_rec(
                        "error_band",
                        0.93,
                        [f"Ordered {xk} x ({cx!r}) with numeric y ({cy!r}) and bound columns ({lo_c!r}, {hi_c!r})."],
                        _cmd(csv_name, kind="error_band", x=cx, y=cy, group=cgroup, low=lo_c, high=hi_c),
                        [f"Confirm exact definition of ({lo_c!r}, {hi_c!r}) bounds (e.g., 95% CI vs SD vs min/max)."],
                    )
                    add_rec(
                        "line",
                        0.84,
                        [f"Line with explicit error bars from ({lo_c!r}, {hi_c!r})."],
                        _cmd(csv_name, kind="line", x=cx, y=cy, group=cgroup, low=lo_c, high=hi_c),
                        ["Confirm error-bar interval definition and whether points represent an ordered process."],
                    )
                elif has_repeats and min_rep >= 2 and (time_like or param_like or columns[cx]["distinct_present"] >= 3):
                    add_rec(
                        "error_band",
                        0.91 if time_like else 0.85,
                        [f"Repeated observations (up to {max_rep} per x) across {columns[cx]['distinct_present']} levels of {cx!r}."],
                        _cmd(csv_name, kind="error_band", x=cx, y=cy, group=cgroup, stat="sd"),
                        [
                            "Confirm that repeated rows per x are independent replicates (not pseudoreplicates).",
                            "Confirm preferred spread statistic (--stat sd, sem, iqr, or minmax).",
                        ],
                    )

                if ordered and not has_repeats:
                    add_rec(
                        "line",
                        0.92 if xk == "datetime" else (0.89 if time_like else 0.80),
                        [f"Strictly increasing {xk} x ({cx!r}) with one observation per (group, x)."],
                        _cmd(csv_name, kind="line", x=cx, y=cy, group=cgroup),
                        ["Confirm that consecutive x values represent a continuous or ordered sequence."],
                    )

                if param_like and 3 <= columns[cx]["distinct_present"] <= 30:
                    add_rec(
                        "sensitivity",
                        0.87,
                        [f"Parameter-like x column ({cx!r}) swept over {columns[cx]['distinct_present']} values."],
                        _cmd(csv_name, kind="sensitivity", x=cx, y=cy, group=cgroup,
                             stat="sd" if (has_repeats and min_rep >= 2) else None),
                        ["Confirm optimization direction (higher vs lower y) and any reference --baseline."],
                    )

                if xk == "numeric":
                    cost_vs_score = bool((_tokens(cx) & _COST_TOKENS) and (_tokens(cy) & _SCORE_TOKENS))
                    if cost_vs_score and 2 <= len(rows) <= 60:
                        add_rec(
                            "tradeoff",
                            0.91,
                            [f"Cost/efficiency column ({cx!r}) paired with performance metric ({cy!r})."],
                            _cmd(csv_name, kind="tradeoff", x=cx, y=cy, group=cgroup),
                            ["Confirm optimization direction (default: lower x, higher y; override with --higher-is-better)."],
                        )
                    add_rec(
                        "scatter",
                        0.88 if (has_repeats and not time_like) else 0.78,
                        [f"Continuous numeric pair ({cx!r}, {cy!r}) suitable for inspecting raw relationships without smoothing."],
                        _cmd(csv_name, kind="scatter", x=cx, y=cy, group=cgroup),
                        ["Confirm whether observations are independent pairs."],
                    )

            # Categorical x
            elif xk == "categorical":
                n_cat = columns[cx]["distinct_present"]
                ablation_like = bool((_tokens(cx) & _ABLATION_TOKENS) or (_tokens(cy) & _ABLATION_TOKENS))
                has_neg = (columns[cy]["min"] is not None and columns[cy]["min"] < 0)

                if bound_pair and not has_repeats:
                    lo_c, hi_c = bound_pair
                    add_rec(
                        "point_interval",
                        0.92,
                        [f"Categorical x ({cx!r}, {n_cat} levels) with explicit interval columns ({lo_c!r}, {hi_c!r})."],
                        _cmd(csv_name, kind="point_interval", x=cx, y=cy, group=cgroup, low=lo_c, high=hi_c),
                        [f"Confirm statistical meaning of ({lo_c!r}, {hi_c!r}) bounds."],
                    )
                if ablation_like and n_cat <= 15:
                    add_rec(
                        "ablation",
                        0.89,
                        [f"Column names ({cx!r}, {cy!r}) suggest variant/ablation comparisons."],
                        _cmd(csv_name, kind="ablation", x=cx, y=cy,
                             stat="sd" if (has_repeats and min_rep >= 2) else None),
                        ["Confirm whether to pass --baseline <variant_or_value> to display deltas vs raw values."],
                    )
                if has_repeats and min_rep >= 5:
                    add_rec(
                        "box",
                        0.90 if max_rep <= 60 else 0.85,
                        [f"Repeated numeric y across {n_cat} categories (min n={min_rep}, max n={max_rep}); box + raw points shows quartiles and outliers."],
                        _cmd(csv_name, kind="box", x=cx, y=cy, group=cgroup),
                        ["Confirm that repeated observations within each category are independent units."],
                    )
                    if min_rep >= 15:
                        add_rec(
                            "violin",
                            0.86 if min_rep >= 25 else 0.80,
                            [f"Sufficient per-category observations (n >= {min_rep}) to inspect distribution shape and multimodality."],
                            _cmd(csv_name, kind="violin", x=cx, y=cy, group=cgroup),
                            ["Confirm distribution smoothness is meaningful for sample size."],
                        )
                elif has_repeats and min_rep >= 2:
                    add_rec(
                        "point_interval",
                        0.84,
                        [f"Small replicate count per category (n={min_rep}..{max_rep}); point + spread interval avoids hiding small-n structure."],
                        _cmd(csv_name, kind="point_interval", x=cx, y=cy, group=cgroup, stat="sd"),
                        ["Confirm --stat choice (sd, sem, iqr, minmax) and independent sampling unit."],
                    )
                if not has_neg and n_cat <= 12:
                    add_rec(
                        "grouped_bar",
                        0.85 if not has_repeats else 0.72,
                        [f"Non-negative magnitudes across {n_cat} categories anchored cleanly at a zero baseline."],
                        _cmd(csv_name, kind="grouped_bar", x=cx, y=cy, group=cgroup,
                             low=bound_pair[0] if (bound_pair and not has_repeats) else None,
                             high=bound_pair[1] if (bound_pair and not has_repeats) else None,
                             stat="sd" if (has_repeats and min_rep >= 2) else None),
                        ["Confirm that zero is a meaningful baseline for this quantity."],
                    )
                elif has_neg and not has_repeats:
                    add_rec(
                        "ablation",
                        0.83,
                        [f"Signed values across {n_cat} categories suit a zero-referenced horizontal comparison."],
                        _cmd(csv_name, kind="ablation", x=cx, y=cy),
                        ["Confirm whether values are already signed deltas or need a --baseline."],
                    )

            # Multi-panel / faceting suggestion
            if high_card_cats:
                fcol = high_card_cats[0]
                add_rec(
                    "multi_panel",
                    0.87,
                    [f"Column {fcol!r} has {columns[fcol]['distinct_present']} groups (> 6); faceting avoids overplotting."],
                    _cmd(csv_name, kind="multi_panel", x=cx, y=cy, facet=fcol),
                    ["Confirm whether shared axes across panels match your comparison goal."],
                )
            elif facet_cands:
                fcol = facet_cands[0]
                add_rec(
                    "multi_panel",
                    0.76,
                    [f"Secondary categorical variable {fcol!r} ({columns[fcol]['distinct_present']} levels) can stratify plots into panels."],
                    _cmd(csv_name, kind="multi_panel", x=cx, y=cy, group=cgroup, facet=fcol),
                    ["Confirm whether to facet by this variable or filter to a subset."],
                )

    # Fallback if nothing matched (e.g. non-numeric y)
    if not recs and cx and cy:
        add_rec(
            "scatter",
            0.40,
            ["Fallback recommendation: verify column types before plotting."],
            _cmd(csv_name, kind="scatter", x=cx, y=cy, group=cgroup),
            ["Resolve non-numeric or missing values in target columns before plotting."],
        )

    ranked = sorted(recs.values(), key=lambda item: (-item["score"], item["kind"]))[:6]

    # Explicit ambiguities that CANNOT be inferred from headers alone
    ambiguities = [
        "Confirm the independent sampling unit and physical units of measurement; row count is not independent sample size.",
    ]
    if inferred_roles:
        ambiguities.append(
            "Column roles (--x, --y, --group, --z, --facet) were not fully specified; verify that suggested roles match the scientific question."
        )
    if summary_cols:
        ambiguities.append(
            f"Summary-like columns detected ({', '.join(summary_cols)}): confirm whether rows are pre-aggregated summaries and verify exact interval semantics (SD vs SEM vs 95% CI vs IQR). Never invent raw points."
        )
    if duplicate_rows:
        ambiguities.append(
            f"Found {duplicate_rows} exact duplicate row(s): confirm against raw data whether these are valid repeated measurements or export duplicates; never deduplicate automatically."
        )
    if repeated_unit_rows is not None and repeated_unit_rows > 0:
        ambiguities.append(
            f"Unit column {unit!r} has {repeated_unit_rows} repeated row(s): confirm longitudinal/paired structure and avoid independent-sample error bars."
        )
    elif unit is None and id_candidates:
        ambiguities.append(
            f"Columns ({', '.join(id_candidates)}) resemble observation/trial IDs: specify --unit to check for repeated measures or pairing."
        )
    missing_cols = [c for c, info in columns.items() if info["missing"] > 0]
    if missing_cols:
        ambiguities.append(
            f"Missing cells present in ({', '.join(missing_cols)}): confirm whether gaps are missing-at-random, outages, or censored values; gaps are never interpolated."
        )
    wide_cols = [c for c, info in columns.items()
                 if info["orders_of_magnitude"] is not None and info["orders_of_magnitude"] >= 2.0]
    if wide_cols:
        ambiguities.append(
            f"Positive numeric column(s) ({', '.join(wide_cols)}) span >= 2 orders of magnitude: confirm whether a linear or logarithmic (--log-x / --log-y) scale is appropriate."
        )
    dirty_cols = [c for c, info in columns.items()
                  if info["surrounding_spaces"] > 0 or info["kind"] == "mixed"]
    if dirty_cols:
        ambiguities.append(
            f"Formatting issues (whitespace padding or mixed numeric/text values) found in ({', '.join(dirty_cols)}): inspect and clean before plotting."
        )
    too_many_groups = [c for c in cat_cols if columns[c]["distinct_present"] > 6]
    if too_many_groups:
        ambiguities.append(
            f"High-cardinality categorical column(s) ({', '.join(too_many_groups)}) exceed 6 levels: confirm whether to facet (--facet) or select focal groups."
        )

    return dict(
        rows=len(rows),
        columns=columns,
        structure=structure,
        recommendations=ranked,
        ambiguities=ambiguities,
    )
