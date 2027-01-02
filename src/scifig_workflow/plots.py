"""Expanded generic CSV plot renderers with strict statistical honesty."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import datetime

import matplotlib.dates as mdates
import numpy as np
from matplotlib import colormaps
from matplotlib.colors import Normalize, TwoSlopeNorm, to_rgb
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullFormatter
from matplotlib.transforms import ScaledTranslation

COLORS = ["#155b91", "#b24914", "#007666", "#714386", "#845700", "#474c53"]
MARKERS = ["o", "s", "^", "D", "v", "P"]
LINESTYLES = ["-", "--", "-.", ":", "--", "-."]
PLOT_KINDS = (
    "line",
    "scatter",
    "grouped_bar",
    "point_interval",
    "box",
    "violin",
    "heatmap",
    "error_band",
    "confusion",
    "sensitivity",
    "ablation",
    "tradeoff",
    "multi_panel",
    "cleveland_dot",
    "forest",
    "ecdf",
    "histogram",
    "time_series",
)
STATS = ("sd", "sem", "iqr", "minmax")

_ISO_DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$"
)


def parse_iso_datetime(value: str) -> datetime | None:
    """Parse strict ISO-8601 date or datetime strings; return None otherwise."""
    text = value.strip()
    if not _ISO_DATE_RE.match(text):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _finite_number(value: str, field: str, line: int) -> float:
    try:
        v = float(value)
        if math.isfinite(v):
            return v
    except ValueError:
        pass
    raise ValueError(f"Record {line}, {field}: supply a finite number without units.")


def _try_finite(value: str) -> float | None:
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _clean_label(value: str, role: str, line: int) -> str:
    if not value.strip():
        raise ValueError(f"Record {line}: supply a {role} label.")
    if value != value.strip():
        raise ValueError(f"Record {line}: remove surrounding whitespace from {role} labels.")
    return value


def _detect_axis_mode(rows, col):
    """Detect whether column *col* is numeric, ISO-8601 datetime, or categorical."""
    raw_vals = []
    for i, row in enumerate(rows, 1):
        raw_vals.append(_clean_label(row[col], col, i))
    nums = [_try_finite(v) for v in raw_vals]
    if all(v is not None for v in nums):
        return "numeric", nums, None
    dts = [parse_iso_datetime(v) for v in raw_vals]
    if all(v is not None for v in dts):
        has_tz = [d.tzinfo is not None for d in dts]
        if any(has_tz) and not all(has_tz):
            raise ValueError(f"Column {col}: mix of timezone-aware and naive ISO datetimes.")
        return "datetime", [float(mdates.date2num(d)) for d in dts], dts
    categories = list(dict.fromkeys(raw_vals))
    index = {c: idx for idx, c in enumerate(categories)}
    return "categorical", [float(index[v]) for v in raw_vals], categories


def _tint(color, weight=0.22):
    r, g, b = to_rgb(color)
    return (
        weight * r + (1.0 - weight),
        weight * g + (1.0 - weight),
        weight * b + (1.0 - weight),
    )


def _text_color_for_rgba(rgba):
    rgb = np.asarray(rgba[:3], dtype=float)
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    lum = float(linear @ [0.2126, 0.7152, 0.0722])
    # Exact WCAG contrast comparison between #ffffff (L=1.0) and #111111 (L≈0.0056).
    c_white = 1.05 / (lum + 0.05)
    c_dark = (lum + 0.05) / 0.0556
    return "#ffffff" if c_white >= c_dark else "#111111"


def _offsets(y):
    """Deterministic golden-ratio horizontal jitter for raw data overlays."""
    arr = np.asarray(y, dtype=float)
    order = np.argsort(arr, kind="stable")
    out = np.zeros(len(arr))
    out[order] = (np.arange(len(arr)) * 0.61803398875 + 0.5) % 1.0 - 0.5
    return out


def _compute_stat(values, stat):
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n == 0:
        return math.nan, math.nan, math.nan
    if stat == "sd":
        if n < 2:
            raise ValueError("Computing --stat sd requires at least 2 observations per group and x.")
        center = float(np.mean(arr))
        half = float(np.std(arr, ddof=1))
        return center, center - half, center + half
    if stat == "sem":
        if n < 2:
            raise ValueError("Computing --stat sem requires at least 2 observations per group and x.")
        center = float(np.mean(arr))
        half = float(np.std(arr, ddof=1) / math.sqrt(n))
        return center, center - half, center + half
    if stat == "iqr":
        q25, med, q75 = np.percentile(arr, [25, 50, 75])
        return float(med), float(q25), float(q75)
    if stat == "minmax":
        return float(np.mean(arr)), float(np.min(arr)), float(np.max(arr))
    raise ValueError(f"Choose --stat from {list(STATS)}.")


def _stat_description(stat):
    return {
        "sd": "Mean ± 1 sample SD (ddof=1)",
        "sem": "Mean ± 1 SEM (sample SD / sqrt(n))",
        "iqr": "Median with interquartile range (Q1–Q3)",
        "minmax": "Mean with min–max range",
    }[stat]


def _format_date_axis(ax, dts, axis="x"):
    span_days = (max(dts) - min(dts)).total_seconds() / 86400.0 if len(dts) >= 2 else 1.0
    locator = mdates.AutoDateLocator(minticks=3, maxticks=6)
    if span_days <= 2.0:
        fmt = mdates.DateFormatter("%Y-%m-%d\n%H:%M")
    elif span_days <= 365.0 * 3:
        fmt = mdates.DateFormatter("%Y-%m-%d")
    else:
        fmt = mdates.DateFormatter("%Y-%m")
    target = ax.xaxis if axis == "x" else ax.yaxis
    target.set_major_locator(locator)
    target.set_major_formatter(fmt)
    if axis == "x":
        for label in ax.get_xticklabels():
            label.set_rotation(25)
            label.set_ha("right")


def _apply_categorical_ticks(ax, categories, axis="x"):
    positions = np.arange(len(categories))
    if axis == "x":
        ax.set_xticks(positions, categories)
        total_chars = sum(len(c) for c in categories)
        max_chars = max((len(c) for c in categories), default=0)
        if len(categories) >= 6 or max_chars > 10 or total_chars > 38:
            for label in ax.get_xticklabels():
                label.set_rotation(30)
                label.set_ha("right")
                label.set_rotation_mode("anchor")
    else:
        ax.set_yticks(positions, categories)


def _apply_log_axis(ax, axis="y"):
    target = ax.yaxis if axis == "y" else ax.xaxis
    if axis == "y":
        ax.set_yscale("log")
        lo, hi = ax.get_ylim()
    else:
        ax.set_xscale("log")
        lo, hi = ax.get_xlim()
    if lo <= 0 or hi <= 0:
        raise ValueError("A log axis requires positive values and bounds.")
    span = math.log10(hi) - math.log10(lo)
    if span < 1e-7:
        raise ValueError("Log tick labels would be indistinguishable. Use a linear axis.")
    if span < 0.55:
        ticks = MaxNLocator(nbins=4).tick_values(lo, hi)
        target.set_ticks(ticks[(ticks >= lo) & (ticks <= hi)])
    elif span < 3:
        decades = np.arange(math.floor(math.log10(lo)), math.ceil(math.log10(hi)) + 1)
        factors = [1, 2, 5] if span < 2.1 else [1, 3]
        ticks = (np.power(10.0, decades[:, None]) * factors).ravel()
        target.set_ticks(ticks[(ticks >= lo) & (ticks <= hi)])
    target.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.10g}"))
    target.set_minor_formatter(NullFormatter())


def _series_legend(ax, handles, labels):
    """Choose a column count from rendered text widths in the active font."""
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    width = ax.bbox.width * 0.98
    title = ax.title.get_window_extent(renderer)
    offset = max(0, title.y1 - ax.bbox.y1) if ax.title.get_text() else 0
    transform = ax.transAxes + ScaledTranslation(0, (offset + 2) / fig.dpi, fig.dpi_scale_trans)
    for n in range(min(3, len(labels)), 0, -1):
        legend = ax.legend(
            handles,
            list(map(str, range(len(labels)))),
            loc="lower center",
            bbox_to_anchor=(0.5, 1),
            bbox_transform=transform,
            borderaxespad=0.2,
            borderpad=0.25,
            columnspacing=1.1,
            handlelength=1.6,
            handletextpad=0.5,
            numpoints=1,
            ncols=n,
        )
        for text, label in zip(legend.get_texts(), labels, strict=True):
            text.set_text(label)
        box = legend.get_window_extent(renderer)
        if box.width <= width or n == 1:
            break
    if box.width > width:
        available = width - (
            box.width - max(t.get_window_extent(renderer).width for t in legend.get_texts())
        )
        for text in legend.get_texts():
            label = text.get_text()
            if " " not in label or "\n" in label or "  " in label:
                continue
            prop = text.get_fontproperties()
            lines = []
            for word in label.split(" "):
                candidate = lines[-1] + " " + word if lines else word
                if lines and renderer.get_text_width_height_descent(candidate, prop, False)[0] <= available:
                    lines[-1] = candidate
                else:
                    lines.append(word)
            text.set_text("\n".join(lines))
        box = legend.get_window_extent(renderer)
    needed = (box.height + offset + 6) / fig.dpi + 1.9
    if needed > fig.get_figheight():
        fig.set_figheight(needed)


def _figure_legend(fig, handles, labels):
    """Add a shared non-overlapping legend outside the top/bottom of faceted figures."""
    ncols = min(len(labels), 4)
    legend = fig.legend(
        handles,
        list(map(str, range(len(labels)))),
        loc="outside lower center",
        ncols=ncols,
        frameon=False,
        columnspacing=1.2,
        handlelength=1.6,
        handletextpad=0.5,
    )
    for text, label in zip(legend.get_texts(), labels, strict=True):
        text.set_text(label)


def _series_color(idx, theme):
    if theme == "mono":
        return "#252525"
    from .visual_system import ACADEMIC_STYLES
    if theme in ACADEMIC_STYLES:
        pal = ACADEMIC_STYLES[theme]["palette"]
        return pal[idx % len(pal)]
    return COLORS[idx % len(COLORS)]


def direct_label_lines(ax, lines, labels, *, fontsize=8.0, min_gap_frac=0.075):
    """Place collision-aware direct labels at the right endpoint of each line.

    Pure-Python greedy vertical spacing so legends can be omitted cleanly for
    2–5 distinct series without hiding curves.
    """
    entries = []
    for line, label in zip(lines, labels):
        if not label:
            continue
        xd = np.asarray(line.get_xdata(), dtype=float)
        yd = np.asarray(line.get_ydata(), dtype=float)
        valid = np.isfinite(xd) & np.isfinite(yd)
        if not valid.any():
            continue
        idx = int(np.argmax(xd[valid]))
        entries.append([float(xd[valid][idx]), float(yd[valid][idx]), str(label), line.get_color()])
    if not entries:
        return []
    entries.sort(key=lambda item: item[1])
    y0, y1 = ax.get_ylim()
    span_y = max(abs(y1 - y0), 1e-9)
    min_gap = span_y * min_gap_frac
    placed_y = [e[1] for e in entries]
    for i in range(1, len(placed_y)):
        if placed_y[i] - placed_y[i - 1] < min_gap:
            placed_y[i] = placed_y[i - 1] + min_gap
    x0, x1 = ax.get_xlim()
    x_pad = (x1 - x0) * 0.02
    ax.set_xlim(x0, x1 + (x1 - x0) * 0.22)
    texts = []
    for (ex, _ey, lbl, col), py in zip(entries, placed_y):
        txt = ax.text(
            ex + x_pad, py, lbl, color=col, fontsize=fontsize,
            va="center", ha="left", fontweight="semibold", clip_on=False,
        )
        texts.append(txt)
    return texts


def _parse_higher_is_better(value):
    """Return (x_higher, y_higher) booleans. Default: lower x, higher y."""
    if value is None or value == "y":
        return False, True
    if value is True or value == "both":
        return True, True
    if value is False or value == "none":
        return False, False
    if value == "x":
        return True, False
    raise ValueError("Choose --higher-is-better from y, x, both, or none.")


def _facet_grid_shape(n_panels):
    if n_panels <= 0:
        raise ValueError("At least one facet panel is required.")
    if n_panels <= 3:
        return 1, n_panels
    if n_panels == 4:
        return 2, 2
    if n_panels <= 6:
        return 2, 3
    if n_panels <= 9:
        return 3, 3
    if n_panels <= 12:
        return 3, 4
    raise ValueError("Split more than 12 facet panels into separate figures.")


def _draw_line_or_scatter(ax, rows, *, x, y, group, low, high, kind, log_y, theme,
                          x_mode, x_nums, x_meta, group_order):
    groups = {g: [] for g in group_order} if group else {"": []}
    missing = 0
    for idx, (row, a) in enumerate(zip(rows, x_nums, strict=True), 1):
        key = row[group] if group else ""
        if not row[y].strip() and not low and kind == "line":
            missing += 1
            b = u = v = math.nan
        else:
            b = _finite_number(row[y], y, idx)
            u, v = (
                (_finite_number(row[low], low, idx), _finite_number(row[high], high, idx))
                if low
                else (b, b)
            )
            if not u <= b <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            if log_y and u <= 0:
                raise ValueError(f"Record {idx}: a log axis requires positive values and bounds.")
        data = groups.setdefault(key, [])
        if kind == "line" and data and data[-1][0] >= a:
            raise ValueError(
                f"Record {idx}: duplicate or unordered x. Sort within group or use scatter for repeats."
            )
        data.append((a, b, u, v))

    handles = []
    drawn_labels = []
    for j, (name, data) in enumerate(groups.items()):
        if not data:
            continue
        a, b, u, v = np.array(data, dtype=float).T
        if not np.isfinite(b).any():
            raise ValueError("Every group needs at least one observed y value.")
        color = _series_color(j, theme)
        line, = ax.plot(
            a,
            b,
            marker=MARKERS[j % len(MARKERS)],
            ms=4.5,
            color=color,
            label=name,
            ls=LINESTYLES[j % len(LINESTYLES)] if kind == "line" else "none",
        )
        handles.append(line)
        drawn_labels.append(name)
        np.testing.assert_equal(line.get_xydata(), np.column_stack([a, b]))
        if low:
            ax.errorbar(a, b, yerr=[b - u, v - b], fmt="none", ecolor=color, capsize=3)

    if x_mode == "datetime":
        _format_date_axis(ax, x_meta, "x")
    elif x_mode == "categorical":
        _apply_categorical_ticks(ax, x_meta, "x")
    ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_y:
        _apply_log_axis(ax, "y")

    stat_text = "Raw y with supplied bounds" if low else "Raw y"
    proc_text = (
        "Input order within group. No aggregation. "
        + ("Empty y breaks a line." if kind == "line" and not low else "Complete observations required.")
    )
    if x_mode == "datetime":
        proc_text += " ISO-8601 datetime x-axis without gap interpolation."
    elif x_mode == "categorical":
        proc_text += " Categorical x-axis in first-seen order."
    return dict(handles=handles, labels=drawn_labels, missing_y=missing,
                statistic=stat_text, processing=proc_text)


def _draw_error_band(ax, rows, *, x, y, group, low, high, stat, log_y, theme,
                     x_mode, x_nums, x_meta, group_order):
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for error_band, not both.")
    missing = 0
    handles = []
    drawn_labels = []
    n_min, n_max = None, None
    used_stat = stat

    if low:
        groups = {g: [] for g in group_order} if group else {"": []}
        for idx, (row, a) in enumerate(zip(rows, x_nums, strict=True), 1):
            key = row[group] if group else ""
            if not row[y].strip():
                missing += 1
                b = u = v = math.nan
            else:
                b = _finite_number(row[y], y, idx)
                u = _finite_number(row[low], low, idx)
                v = _finite_number(row[high], high, idx)
                if not u <= b <= v:
                    raise ValueError(f"Record {idx}: check that low <= y <= high.")
                if log_y and u <= 0:
                    raise ValueError(f"Record {idx}: a log axis requires positive values and bounds.")
            data = groups.setdefault(key, [])
            if data and data[-1][0] >= a:
                raise ValueError(f"Record {idx}: duplicate or unordered x for supplied-bound error_band.")
            data.append((a, b, u, v))
        for j, (name, data) in enumerate(groups.items()):
            if not data:
                continue
            a, b, u, v = np.array(data, dtype=float).T
            if not np.isfinite(b).any():
                raise ValueError("Every group needs at least one observed y value.")
            color = _series_color(j, theme)
            fill_kw = (
                dict(color=_tint(color, 0.22), lw=0, zorder=1)
                if len(groups) == 1
                else dict(color=color, alpha=0.18, lw=0, zorder=1)
            )
            ax.fill_between(a, u, v, **fill_kw)
            line, = ax.plot(a, b, color=color, lw=1.8, ls=LINESTYLES[j % len(LINESTYLES)],
                            marker=MARKERS[j % len(MARKERS)], ms=3.8, label=name, zorder=2)
            handles.append(line)
            drawn_labels.append(name)
        stat_text = "Supplied y with supplied [low, high] band"
        proc_text = "Input order within group. No aggregation. Empty y breaks line and band."
    else:
        buckets = {g: defaultdict(list) for g in (group_order if group else [""])}
        for idx, (row, a) in enumerate(zip(rows, x_nums, strict=True), 1):
            key = row[group] if group else ""
            if not row[y].strip():
                missing += 1
                buckets.setdefault(key, defaultdict(list))[a].append(math.nan)
            else:
                val = _finite_number(row[y], y, idx)
                if log_y and val <= 0:
                    raise ValueError(f"Record {idx}: a log axis requires positive values.")
                buckets.setdefault(key, defaultdict(list))[a].append(val)
        if used_stat is None:
            has_repeats = any(
                sum(math.isfinite(v) for v in vals) >= 2
                for by_x in buckets.values()
                for vals in by_x.values()
            )
            if not has_repeats:
                raise ValueError(
                    "error_band requires --low/--high or repeated observations per (group, x) with --stat."
                )
            used_stat = "sd"
        for j, (name, by_x) in enumerate(buckets.items()):
            if not by_x:
                continue
            xs = sorted(by_x.keys())
            centers, lows, highs = [], [], []
            for a in xs:
                finite_vals = [v for v in by_x[a] if math.isfinite(v)]
                if not finite_vals:
                    centers.append(math.nan)
                    lows.append(math.nan)
                    highs.append(math.nan)
                    continue
                n_here = len(finite_vals)
                n_min = n_here if n_min is None else min(n_min, n_here)
                n_max = n_here if n_max is None else max(n_max, n_here)
                c, lo_v, hi_v = _compute_stat(finite_vals, used_stat)
                if log_y and lo_v <= 0:
                    raise ValueError("Computed lower band bound is non-positive on a log axis.")
                centers.append(c)
                lows.append(lo_v)
                highs.append(hi_v)
            xs_arr = np.array(xs, dtype=float)
            c_arr = np.array(centers, dtype=float)
            lo_arr = np.array(lows, dtype=float)
            hi_arr = np.array(highs, dtype=float)
            if not np.isfinite(c_arr).any():
                raise ValueError("Every group needs at least one observed y value.")
            color = _series_color(j, theme)
            fill_kw = (
                dict(color=_tint(color, 0.22), lw=0, zorder=1)
                if len(buckets) == 1
                else dict(color=color, alpha=0.18, lw=0, zorder=1)
            )
            ax.fill_between(xs_arr, lo_arr, hi_arr, **fill_kw)
            line, = ax.plot(xs_arr, c_arr, color=color, lw=1.9, ls=LINESTYLES[j % len(LINESTYLES)],
                            marker=MARKERS[j % len(MARKERS)], ms=3.8, label=name, zorder=2)
            handles.append(line)
            drawn_labels.append(name)
        n_desc = f"n = {n_min}" if n_min == n_max else f"n = {n_min}..{n_max}"
        stat_text = f"{_stat_description(used_stat)} across repeated observations per x ({n_desc})"
        proc_text = (
            f"Grouped repeated observations by (group, x) and computed {used_stat}. "
            "Missing y cells excluded from per-x summaries; all-missing x positions break line and band."
        )

    if x_mode == "datetime":
        _format_date_axis(ax, x_meta, "x")
    elif x_mode == "categorical":
        _apply_categorical_ticks(ax, x_meta, "x")
    ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_y:
        _apply_log_axis(ax, "y")
    return dict(handles=handles, labels=drawn_labels, missing_y=missing,
                statistic=stat_text, processing=proc_text)


def _draw_grouped_bar(ax, rows, *, x, y, group, low, high, stat, log_y, theme,
                      orientation, group_order):
    if log_y:
        raise ValueError("Bar charts encode magnitude from a zero baseline; use point_interval for --log-y.")
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for grouped_bar, not both.")
    categories = list(dict.fromkeys(_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)))
    groups = group_order if group else [""]
    missing = 0
    cells = {(c, g): [] for c in categories for g in groups}
    bounds = {}

    for idx, row in enumerate(rows, 1):
        c = _clean_label(row[x], x, idx)
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        cells[(c, g)].append(val)
        if low:
            u = _finite_number(row[low], low, idx)
            v = _finite_number(row[high], high, idx)
            if not u <= val <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            if (c, g) in bounds:
                raise ValueError(f"Record {idx}: duplicate (x, group) row with explicit bounds.")
            bounds[(c, g)] = (u, v)

    max_count = max((len(v) for v in cells.values()), default=0)
    if max_count == 0:
        raise ValueError("No finite y observations to plot.")
    if max_count > 1 and stat is None:
        raise ValueError(
            "Multiple rows per (x, group) in grouped_bar. Specify --stat sd|sem|iqr|minmax to aggregate explicitly."
        )

    n_groups = len(groups)
    total_w = 0.76
    bar_w = total_w / n_groups
    positions = np.arange(len(categories), dtype=float)
    handles = []
    drawn_labels = []
    all_vals = [0.0]

    for j, g in enumerate(groups):
        offset = (j - (n_groups - 1) / 2.0) * bar_w
        ys, err_lo, err_hi = [], [], []
        has_err = bool(low or stat)
        for c in categories:
            vals = cells[(c, g)]
            if not vals:
                ys.append(math.nan)
                err_lo.append(0.0)
                err_hi.append(0.0)
                continue
            if low:
                center = vals[0]
                lo_v, hi_v = bounds[(c, g)]
            elif stat:
                center, lo_v, hi_v = _compute_stat(vals, stat)
            else:
                center = vals[0]
                lo_v = hi_v = center
            ys.append(center)
            err_lo.append(max(0.0, center - lo_v))
            err_hi.append(max(0.0, hi_v - center))
            all_vals.extend([center, lo_v, hi_v])

        color = _series_color(j, theme)
        ys_arr = np.array(ys, dtype=float)
        valid = np.isfinite(ys_arr)
        pos = positions[valid] + offset
        vals_v = ys_arr[valid]
        yerr = (
            np.vstack([np.array(err_lo)[valid], np.array(err_hi)[valid]])
            if has_err and valid.any()
            else None
        )
        if orientation == "horizontal":
            container = ax.barh(
                pos, vals_v, height=bar_w * 0.9, color=color, edgecolor="white",
                linewidth=0.6, label=g, xerr=yerr,
                error_kw=dict(ecolor="#1b354e", lw=1.1, capsize=2.5),
            )
        else:
            container = ax.bar(
                pos, vals_v, width=bar_w * 0.9, color=color, edgecolor="white",
                linewidth=0.6, label=g, yerr=yerr,
                error_kw=dict(ecolor="#1b354e", lw=1.1, capsize=2.5),
            )
        handles.append(container)
        drawn_labels.append(g)

    lo_val, hi_val = min(all_vals), max(all_vals)
    span = max(hi_val - lo_val, 1.0)
    pad_lo = 0.0 if lo_val >= 0 else lo_val - 0.1 * span
    pad_hi = 0.0 if hi_val <= 0 else hi_val + 0.12 * span
    if orientation == "horizontal":
        _apply_categorical_ticks(ax, categories, "y")
        ax.invert_yaxis()
        ax.set_xlim(pad_lo, pad_hi)
        if lo_val < 0 < hi_val:
            ax.axvline(0, color="#536577", lw=0.9)
        ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
    else:
        _apply_categorical_ticks(ax, categories, "x")
        ax.set_ylim(pad_lo, pad_hi)
        if lo_val < 0 < hi_val:
            ax.axhline(0, color="#536577", lw=0.9)
        ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)

    if low:
        stat_text = "Supplied bar heights with supplied [low, high] error bars"
        proc_text = "Exact supplied values anchored at 0 baseline."
    elif stat:
        stat_text = f"{_stat_description(stat)} per category"
        proc_text = f"Aggregated repeated rows per (x, group) using {stat}; value axis includes 0."
    else:
        stat_text = "Raw values"
        proc_text = "One value per (x, group); no aggregation; value axis includes 0."
    return dict(handles=handles, labels=drawn_labels, missing_y=missing,
                statistic=stat_text, processing=proc_text)


def _draw_point_interval(ax, rows, *, x, y, group, low, high, stat, log_y, theme,
                         orientation, x_mode, x_nums, x_meta, group_order):
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for point_interval, not both.")
    groups = group_order if group else [""]
    missing = 0
    used_stat = stat

    if x_mode == "categorical":
        categories = x_meta
        key_order = list(range(len(categories)))
    else:
        key_order = sorted(set(x_nums))

    buckets = {(k, g): [] for k in key_order for g in groups}
    bounds = {}
    for idx, (row, a) in enumerate(zip(rows, x_nums, strict=True), 1):
        key_x = int(a) if x_mode == "categorical" else a
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        if log_y and val <= 0:
            raise ValueError(f"Record {idx}: a log axis requires positive values.")
        buckets.setdefault((key_x, g), []).append(val)
        if low:
            u = _finite_number(row[low], low, idx)
            v = _finite_number(row[high], high, idx)
            if not u <= val <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            if log_y and u <= 0:
                raise ValueError(f"Record {idx}: a log axis requires positive values and bounds.")
            if (key_x, g) in bounds:
                raise ValueError(f"Record {idx}: duplicate (x, group) row with explicit bounds.")
            bounds[(key_x, g)] = (u, v)

    if not low and used_stat is None:
        has_repeats = any(len(v) >= 2 for v in buckets.values())
        if not has_repeats:
            raise ValueError(
                "point_interval requires --low/--high or repeated observations per (x, group) with --stat."
            )
        used_stat = "sd"

    n_groups = len(groups)
    step = (
        0.55 / max(n_groups, 1)
        if x_mode == "categorical"
        else (min(np.diff(key_order)) * 0.14 if len(key_order) >= 2 else 0.15)
    )
    handles = []
    drawn_labels = []
    for j, g in enumerate(groups):
        dodge = (j - (n_groups - 1) / 2.0) * step
        xs_plot, ys_plot, lo_err, hi_err = [], [], [], []
        for k in key_order:
            vals = buckets.get((k, g), [])
            if not vals:
                continue
            if low:
                c = vals[0]
                lo_v, hi_v = bounds[(k, g)]
            else:
                c, lo_v, hi_v = _compute_stat(vals, used_stat)
                if log_y and lo_v <= 0:
                    raise ValueError("Computed lower interval bound is non-positive on a log axis.")
            xs_plot.append(k + dodge)
            ys_plot.append(c)
            lo_err.append(max(0.0, c - lo_v))
            hi_err.append(max(0.0, hi_v - c))
        if not xs_plot:
            continue
        color = _series_color(j, theme)
        if orientation == "horizontal":
            eb = ax.errorbar(
                ys_plot, xs_plot, xerr=[lo_err, hi_err], fmt=MARKERS[j % len(MARKERS)],
                color=color, ecolor=color, markeredgecolor="white", ms=6.5, lw=1.6,
                capsize=3.5, label=g,
            )
        else:
            eb = ax.errorbar(
                xs_plot, ys_plot, yerr=[lo_err, hi_err], fmt=MARKERS[j % len(MARKERS)],
                color=color, ecolor=color, markeredgecolor="white", ms=6.5, lw=1.6,
                capsize=3.5, label=g,
            )
        handles.append(eb)
        drawn_labels.append(g)

    if orientation == "horizontal":
        if x_mode == "categorical":
            _apply_categorical_ticks(ax, x_meta, "y")
            ax.invert_yaxis()
        elif x_mode == "datetime":
            _format_date_axis(ax, x_meta, "y")
        ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
        if log_y:
            _apply_log_axis(ax, "x")
    else:
        if x_mode == "categorical":
            _apply_categorical_ticks(ax, x_meta, "x")
        elif x_mode == "datetime":
            _format_date_axis(ax, x_meta, "x")
        ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
        if log_y:
            _apply_log_axis(ax, "y")
    ax.set_axisbelow(True)

    stat_text = (
        "Point estimate with supplied [low, high] interval"
        if low
        else f"{_stat_description(used_stat)} per category"
    )
    proc_text = (
        "Supplied point estimates and interval endpoints."
        if low
        else f"Aggregated repeated rows per (x, group) using {used_stat}."
    )
    return dict(handles=handles, labels=drawn_labels, missing_y=missing,
                statistic=stat_text, processing=proc_text)


def _draw_distribution(ax, rows, *, x, y, group, kind, log_y, theme, orientation, group_order):
    categories = list(dict.fromkeys(_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)))
    groups = group_order if group else [""]
    missing = 0
    cells = {(c, g): [] for c in categories for g in groups}

    for idx, row in enumerate(rows, 1):
        c = _clean_label(row[x], x, idx)
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        if log_y and val <= 0:
            raise ValueError(f"Record {idx}: a log axis requires positive values.")
        cells[(c, g)].append(val)

    n_groups = len(groups)
    slot_w = 0.72 / n_groups
    handles = []
    drawn_labels = []
    vert = orientation != "horizontal"

    for j, g in enumerate(groups):
        color = _series_color(j, theme)
        fill = _tint(color, 0.28)
        legend_handle = None
        for i, c in enumerate(categories):
            vals = np.asarray(cells[(c, g)], dtype=float)
            if len(vals) == 0:
                continue
            pos = i + (j - (n_groups - 1) / 2.0) * slot_w
            show_points = len(vals) <= 200
            if kind == "box":
                bp = ax.boxplot(
                    vals,
                    positions=[pos],
                    widths=slot_w * 0.62,
                    orientation="vertical" if vert else "horizontal",
                    whis=1.5,
                    showfliers=not show_points,
                    patch_artist=True,
                    boxprops=dict(facecolor=fill, edgecolor=color, lw=1.2),
                    medianprops=dict(color="#1b354e", lw=1.8),
                    whiskerprops=dict(color=color, lw=1.1),
                    capprops=dict(color=color, lw=1.1),
                )
                if legend_handle is None:
                    legend_handle = bp["boxes"][0]
            else:
                if len(vals) >= 2 and np.ptp(vals) > 0:
                    vp = ax.violinplot(
                        [vals],
                        positions=[pos],
                        widths=slot_w * 0.76,
                        orientation="vertical" if vert else "horizontal",
                        showmeans=False,
                        showmedians=True,
                        showextrema=False,
                    )
                    body = vp["bodies"][0]
                    body.set_facecolor(fill)
                    body.set_edgecolor(color)
                    body.set_linewidth(1.1)
                    body.set_alpha(0.95)
                    vp["cmedians"].set_color("#1b354e")
                    vp["cmedians"].set_linewidth(1.8)
                    q25, q75 = np.percentile(vals, [25, 75])
                    if vert:
                        ax.plot([pos, pos], [q25, q75], color="#1b354e", lw=3.0, solid_capstyle="round", zorder=3)
                    else:
                        ax.plot([q25, q75], [pos, pos], color="#1b354e", lw=3.0, solid_capstyle="round", zorder=3)
                    if legend_handle is None:
                        legend_handle = body
                else:
                    med = float(np.median(vals))
                    line, = ax.plot(
                        [pos - slot_w * 0.25, pos + slot_w * 0.25] if vert else [med, med],
                        [med, med] if vert else [pos - slot_w * 0.25, pos + slot_w * 0.25],
                        color=color,
                        lw=2.0,
                    )
                    if legend_handle is None:
                        legend_handle = line
            if show_points:
                jitter = pos + slot_w * 0.22 * _offsets(vals)
                if vert:
                    ax.scatter(jitter, vals, color=color, s=16, alpha=0.72,
                               edgecolors="white", linewidths=0.4, zorder=4)
                else:
                    ax.scatter(vals, jitter, color=color, s=16, alpha=0.72,
                               edgecolors="white", linewidths=0.4, zorder=4)
        if legend_handle is not None:
            handles.append(legend_handle)
            drawn_labels.append(g)

    if not handles:
        raise ValueError("No finite y observations to plot.")

    if vert:
        _apply_categorical_ticks(ax, categories, "x")
        ax.set_xlim(-0.5, len(categories) - 0.5)
        ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
        if log_y:
            _apply_log_axis(ax, "y")
    else:
        _apply_categorical_ticks(ax, categories, "y")
        ax.invert_yaxis()
        ax.set_ylim(len(categories) - 0.5, -0.5)
        ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
        if log_y:
            _apply_log_axis(ax, "x")
    ax.set_axisbelow(True)

    if kind == "box":
        stat_text = "Median, IQR (Q1–Q3), 1.5×IQR whiskers, and raw observations (when n <= 200)"
        proc_text = "Grouped raw y by (x, group). Deterministic horizontal jitter preserves exact y values."
    else:
        stat_text = "Kernel density violin, median, IQR bar, and raw observations (when n <= 200)"
        proc_text = "Grouped raw y by (x, group). Overlaid points preserve exact y values."
    return dict(handles=handles, labels=drawn_labels, missing_y=missing,
                statistic=stat_text, processing=proc_text)


def _prepare_matrix(rows, *, x, y, z, kind):
    """Build a 2D matrix from long-form (x, y, z) or raw (x, y) confusion pairs."""
    missing = 0
    x_raw = [_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)]
    y_raw = [_clean_label(r[y], y, i) for i, r in enumerate(rows, 1)]

    def _ordered_labels(vals):
        uniq = list(dict.fromkeys(vals))
        nums = [_try_finite(v) for v in uniq]
        if all(v is not None for v in nums):
            return [v for _, v in sorted(zip(nums, uniq))]
        return uniq

    x_labels = _ordered_labels(x_raw)
    y_labels = _ordered_labels(y_raw)
    if kind == "confusion":
        union = list(dict.fromkeys(y_labels + x_labels))
        x_labels = union
        y_labels = union

    x_idx = {v: i for i, v in enumerate(x_labels)}
    y_idx = {v: i for i, v in enumerate(y_labels)}
    matrix = np.full((len(y_labels), len(x_labels)), np.nan, dtype=float)

    if z is None:
        if kind != "confusion":
            raise ValueError(f"Supply --z <value_column> for {kind}.")
        matrix[:] = 0.0
        for xv, yv in zip(x_raw, y_raw, strict=True):
            matrix[y_idx[yv], x_idx[xv]] += 1.0
        source_mode = "crosstab"
    else:
        seen = set()
        for idx, (row, xv, yv) in enumerate(zip(rows, x_raw, y_raw, strict=True), 1):
            key = (yv, xv)
            if key in seen:
                raise ValueError(f"Record {idx}: duplicate ({y}, {x}) cell in {kind}.")
            seen.add(key)
            if not row[z].strip():
                missing += 1
                continue
            matrix[y_idx[yv], x_idx[xv]] = _finite_number(row[z], z, idx)
        if not np.isfinite(matrix).any():
            raise ValueError(f"No finite values in --z column {z!r}.")
        source_mode = "supplied"
    return x_labels, y_labels, matrix, missing, source_mode


def _draw_matrix(ax, x_labels, y_labels, matrix, *, kind, theme, norm, cmap,
                 highlight_opt=False, higher_is_better=True):
    masked = np.ma.masked_invalid(matrix)
    mesh = ax.pcolormesh(masked, cmap=cmap, norm=norm, edgecolors="white", linewidth=0.6)
    ax.set_facecolor("#eef2f5")
    ax.set_xticks(np.arange(len(x_labels)) + 0.5, x_labels)
    ax.set_yticks(np.arange(len(y_labels)) + 0.5, y_labels)
    ax.invert_yaxis()
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    if len(x_labels) >= 6 or max((len(s) for s in x_labels), default=0) > 8:
        for label in ax.get_xticklabels():
            label.set_rotation(30)
            label.set_ha("right")
            label.set_rotation_mode("anchor")

    ny, nx = matrix.shape
    annotate = nx <= 10 and ny <= 10
    if annotate:
        is_int = np.all(np.isnan(matrix) | (np.mod(matrix, 1) == 0))
        row_sums = np.nansum(matrix, axis=1) if kind == "confusion" else None
        fontsize = 8.5 if max(nx, ny) <= 6 else 7.5
        for i in range(ny):
            for j in range(nx):
                val = matrix[i, j]
                if not math.isfinite(val):
                    continue
                rgba = cmap(norm(val))
                txt_color = _text_color_for_rgba(rgba)
                if kind == "confusion" and is_int and row_sums[i] > 0 and max(nx, ny) <= 6:
                    pct = 100.0 * val / row_sums[i]
                    text = f"{int(round(val))}\n({pct:.0f}%)"
                elif is_int:
                    text = f"{int(round(val))}"
                else:
                    text = f"{val:.3g}"
                ax.text(j + 0.5, i + 0.5, text, ha="center", va="center",
                        color=txt_color, fontsize=fontsize)

    if highlight_opt and np.isfinite(matrix).any():
        opt_idx = int(np.nanargmax(matrix) if higher_is_better else np.nanargmin(matrix))
        oi, oj = divmod(opt_idx, nx)
        ax.plot([oj, oj + 1, oj + 1, oj, oj], [oi, oi, oi + 1, oi + 1, oi],
                color="#1b354e", lw=2.0, zorder=5)
    return mesh


def _draw_sensitivity_1d(ax, rows, *, x, y, group, low, high, stat, baseline,
                         higher_is_better, log_y, theme, x_mode, x_nums, x_meta, group_order):
    if low or stat:
        res = _draw_error_band(
            ax, rows, x=x, y=y, group=group, low=low, high=high, stat=stat,
            log_y=log_y, theme=theme, x_mode=x_mode, x_nums=x_nums, x_meta=x_meta,
            group_order=group_order,
        )
    else:
        res = _draw_line_or_scatter(
            ax, rows, x=x, y=y, group=group, low=None, high=None, kind="line",
            log_y=log_y, theme=theme, x_mode=x_mode, x_nums=x_nums, x_meta=x_meta,
            group_order=group_order,
        )
    _, y_higher = _parse_higher_is_better(higher_is_better)
    # Mark optimum on each drawn line
    opt_points = []
    for line in res["handles"]:
        xd = np.asarray(line.get_xdata(), dtype=float)
        yd = np.asarray(line.get_ydata(), dtype=float)
        valid = np.isfinite(xd) & np.isfinite(yd)
        if not valid.any():
            continue
        idx_rel = int(np.argmax(yd[valid]) if y_higher else np.argmin(yd[valid]))
        bx, by = float(xd[valid][idx_rel]), float(yd[valid][idx_rel])
        opt_points.append((bx, by))
        ax.scatter([bx], [by], s=85, marker="*", color=line.get_color(),
                   edgecolors="#1b354e", linewidths=0.7, zorder=5)
    if baseline is not None:
        bval = _try_finite(str(baseline))
        if bval is not None:
            ax.axvline(bval, color="#546c80", ls="--", lw=1.2, zorder=1)
        elif x_mode == "categorical" and str(baseline) in x_meta:
            ax.axvline(x_meta.index(str(baseline)), color="#546c80", ls="--", lw=1.2, zorder=1)
        else:
            raise ValueError(f"--baseline {baseline!r} does not match the {x} axis scale.")
    direction = "maximum" if y_higher else "minimum"
    res["statistic"] += f"; optimum marked ({direction})"
    if baseline is not None:
        res["processing"] += f" Reference baseline at {x} = {baseline}."
    return res


def _draw_ablation(ax, rows, *, x, y, low, high, stat, baseline, orientation,
                   sort_by, log_y, theme):
    if log_y:
        raise ValueError("Ablation plots use a linear axis with a zero reference line; omit --log-y.")
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for ablation, not both.")
    categories = list(dict.fromkeys(_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)))
    missing = 0
    cells = {c: [] for c in categories}
    bounds = {}
    for idx, row in enumerate(rows, 1):
        c = _clean_label(row[x], x, idx)
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        cells[c].append(val)
        if low:
            u = _finite_number(row[low], low, idx)
            v = _finite_number(row[high], high, idx)
            if not u <= val <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            if c in bounds:
                raise ValueError(f"Record {idx}: duplicate {x} with explicit bounds.")
            bounds[c] = (u, v)

    max_count = max((len(v) for v in cells.values()), default=0)
    if max_count == 0:
        raise ValueError("No finite y observations for ablation.")
    if max_count > 1 and stat is None:
        raise ValueError("Multiple rows per ablation variant. Specify --stat sd|sem|iqr|minmax.")

    items = []
    for c in categories:
        vals = cells[c]
        if not vals:
            continue
        if low:
            center = vals[0]
            lo_v, hi_v = bounds[c]
        elif stat:
            center, lo_v, hi_v = _compute_stat(vals, stat)
        else:
            center = vals[0]
            lo_v = hi_v = center
        items.append([c, center, lo_v, hi_v])

    ref_val = 0.0
    baseline_note = "Supplied values relative to zero reference"
    if baseline is not None:
        b_str = str(baseline)
        matched = [it for it in items if it[0] == b_str]
        if matched:
            ref_val = matched[0][1]
            baseline_note = f"Delta relative to baseline {b_str!r} ({ref_val:.4g})"
        else:
            num = _try_finite(b_str)
            if num is None:
                raise ValueError(f"--baseline {baseline!r} must match a variant in {x} or be a finite number.")
            ref_val = num
            baseline_note = f"Delta relative to numeric baseline {ref_val:.4g}"
        for it in items:
            it[1] -= ref_val
            it[2] -= ref_val
            it[3] -= ref_val

    if sort_by == "asc":
        items.sort(key=lambda it: it[1])
    elif sort_by == "desc":
        items.sort(key=lambda it: it[1], reverse=True)
    elif sort_by not in (None, "input"):
        raise ValueError("Choose --sort from input, asc, or desc.")

    labels = [it[0] for it in items]
    centers = np.array([it[1] for it in items], dtype=float)
    lows = np.array([it[2] for it in items], dtype=float)
    highs = np.array([it[3] for it in items], dtype=float)
    pos = np.arange(len(items), dtype=float)
    has_err = bool(low or stat)

    bar_colors = []
    for c_val in centers:
        if theme == "mono":
            bar_colors.append("#252525" if c_val >= 0 else "#777777")
        else:
            bar_colors.append("#007666" if c_val > 0 else "#b24914" if c_val < 0 else "#546c80")

    err_lo = np.maximum(0.0, centers - lows)
    err_hi = np.maximum(0.0, highs - centers)
    all_v = np.r_[centers, lows, highs, 0.0]
    lo_v, hi_v = float(np.min(all_v)), float(np.max(all_v))
    span = max(hi_v - lo_v, 1.0)
    lim_lo = 0.0 if lo_v >= 0 else lo_v - 0.12 * span
    lim_hi = 0.0 if hi_v <= 0 else hi_v + 0.12 * span

    if orientation == "horizontal":
        ax.axvline(0, color="#536577", lw=1.1, ls="--", zorder=1)
        if has_err:
            ax.barh(pos, centers, height=0.56, color=bar_colors, edgecolor="white", lw=0.6,
                    xerr=[err_lo, err_hi], error_kw=dict(ecolor="#1b354e", lw=1.1, capsize=2.5), zorder=2)
        else:
            ax.barh(pos, centers, height=0.56, color=bar_colors, edgecolor="white", lw=0.6, zorder=2)
        _apply_categorical_ticks(ax, labels, "y")
        ax.invert_yaxis()
        ax.set_xlim(lim_lo, lim_hi)
        ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
    else:
        ax.axhline(0, color="#536577", lw=1.1, ls="--", zorder=1)
        if has_err:
            ax.bar(pos, centers, width=0.56, color=bar_colors, edgecolor="white", lw=0.6,
                   yerr=[err_lo, err_hi], error_kw=dict(ecolor="#1b354e", lw=1.1, capsize=2.5), zorder=2)
        else:
            ax.bar(pos, centers, width=0.56, color=bar_colors, edgecolor="white", lw=0.6, zorder=2)
        _apply_categorical_ticks(ax, labels, "x")
        ax.set_ylim(lim_lo, lim_hi)
        ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)

    stat_text = baseline_note + (f" ({_stat_description(stat)})" if stat else "")
    proc_text = (
        f"Variant order: {sort_by or 'input'}. "
        + ("Zero reference line shown; baseline subtracted explicitly." if baseline is not None
           else "Zero reference line shown; supplied values plotted without subtraction.")
    )
    return dict(handles=[], labels=[], missing_y=missing, statistic=stat_text, processing=proc_text)


def _pareto_mask(xs, ys, x_higher, y_higher):
    u = xs if x_higher else -xs
    v = ys if y_higher else -ys
    return np.array([
        not np.any((u >= ui) & (v >= vi) & ((u > ui) | (v > vi)))
        for ui, vi in zip(u, v, strict=True)
    ])


def _draw_tradeoff(ax, rows, *, x, y, group, higher_is_better, log_y, theme):
    x_higher, y_higher = _parse_higher_is_better(higher_is_better)
    xs, ys, names = [], [], []
    missing = 0
    for idx, row in enumerate(rows, 1):
        xv = _finite_number(row[x], x, idx)
        if not row[y].strip():
            missing += 1
            continue
        yv = _finite_number(row[y], y, idx)
        if log_y and yv <= 0:
            raise ValueError(f"Record {idx}: a log axis requires positive y values.")
        xs.append(xv)
        ys.append(yv)
        if group:
            names.append(_clean_label(row[group], group, idx))
    if len(xs) < 2:
        raise ValueError("Tradeoff plot requires at least 2 finite (x, y) observations.")

    x_arr = np.array(xs, dtype=float)
    y_arr = np.array(ys, dtype=float)
    frontier = _pareto_mask(x_arr, y_arr, x_higher, y_higher)
    order = np.argsort(x_arr[frontier])
    fx, fy = x_arr[frontier][order], y_arr[frontier][order]

    f_color = "#252525" if theme == "mono" else "#007666"
    d_color = "#777777" if theme == "mono" else "#b24914"
    line, = ax.plot(fx, fy, "o--", color=f_color, ms=7.0, lw=1.5, label="Pareto frontier", zorder=3)
    handles = [line]
    labels = ["Pareto frontier"]
    if not frontier.all():
        dom = ax.scatter(x_arr[~frontier], y_arr[~frontier], color=d_color, marker="X", s=55,
                         label="Dominated", zorder=2.5)
        handles.append(dom)
        labels.append("Dominated")

    if group and len(set(names)) == len(names) and len(names) <= 15:
        for xv, yv, label, is_f in zip(x_arr, y_arr, names, frontier, strict=True):
            ax.annotate(
                label,
                (xv, yv),
                xytext=(0, 10) if is_f else (0, -13),
                textcoords="offset points",
                ha="center",
                va="bottom" if is_f else "top",
                fontsize=8.5,
                color="#1b354e",
                bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.82),
            )
    ax.margins(x=0.12, y=0.16)
    arrow = ("Better \u2197" if x_higher else "Better \u2196") if y_higher else ("Better \u2198" if x_higher else "Better \u2199")
    corner_x = 0.97 if x_higher else 0.03
    corner_y = 0.95 if y_higher else 0.05
    ax.text(
        corner_x, corner_y, arrow, transform=ax.transAxes,
        ha="right" if x_higher else "left", va="top" if y_higher else "bottom",
        fontsize=8.0, fontweight="bold", color=f_color,
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor=f_color, lw=0.7, alpha=0.92),
    )
    ax.grid(axis="both", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_y:
        _apply_log_axis(ax, "y")

    x_dir = "higher" if x_higher else "lower"
    y_dir = "higher" if y_higher else "lower"
    stat_text = f"Pareto frontier ({int(frontier.sum())}/{len(xs)} non-dominated; {x_dir} {x}, {y_dir} {y})"
    proc_text = (
        f"Non-dominated filter optimizing {x_dir} {x} and {y_dir} {y}; "
        "frontier points connected in ascending x order."
    )
    return dict(handles=handles, labels=labels, missing_y=missing,
                statistic=stat_text, processing=proc_text, show_local_legend=True)


def _draw_cleveland_dot(ax, rows, *, x, y, group, low, high, stat, sort_by, log_y, theme, group_order):
    """Horizontal Cleveland dot plot for ranked category comparison without zero-bar bloat."""
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for cleveland_dot, not both.")
    categories = list(dict.fromkeys(_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)))
    groups = group_order if group else [""]
    cells = {(c, g): [] for c in categories for g in groups}
    bounds = {}
    missing = 0
    for idx, row in enumerate(rows, 1):
        c = _clean_label(row[x], x, idx)
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        if log_y and val <= 0:
            raise ValueError(f"Record {idx}: a log axis requires positive values.")
        cells[(c, g)].append(val)
        if low:
            u = _finite_number(row[low], low, idx)
            v = _finite_number(row[high], high, idx)
            if not u <= val <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            bounds[(c, g)] = (u, v)

    if sort_by in ("asc", "desc"):
        def _cat_key(cat):
            vals = [v for g in groups for v in cells[(cat, g)]]
            return float(np.mean(vals)) if vals else math.nan
        categories = sorted(categories, key=_cat_key, reverse=(sort_by == "desc"))

    y_pos = np.arange(len(categories), dtype=float)
    for y_i in y_pos:
        ax.axhline(y_i, color="#e6edf2", lw=0.75, zorder=0)

    n_groups = len(groups)
    step = 0.45 / max(n_groups, 1)
    handles, labels = [], []
    for j, g in enumerate(groups):
        dodge = (j - (n_groups - 1) / 2.0) * step
        xs_p, ys_p, lo_e, hi_e = [], [], [], []
        for i, c in enumerate(categories):
            vals = cells[(c, g)]
            if not vals:
                continue
            if low:
                center = vals[0]
                lo_v, hi_v = bounds[(c, g)]
            elif stat:
                center, lo_v, hi_v = _compute_stat(vals, stat)
            else:
                center = float(np.mean(vals)) if len(vals) > 1 else vals[0]
                lo_v = hi_v = center
            xs_p.append(center)
            ys_p.append(i + dodge)
            lo_e.append(max(0.0, center - lo_v))
            hi_e.append(max(0.0, hi_v - center))
        if not xs_p:
            continue
        color = _series_color(j, theme)
        if low or stat:
            h = ax.errorbar(
                xs_p, ys_p, xerr=[lo_e, hi_e], fmt=MARKERS[j % len(MARKERS)],
                color=color, ecolor=color, markeredgecolor="white", ms=6.5, lw=1.4,
                capsize=2.5, label=g, zorder=3,
            )
        else:
            h = ax.scatter(
                xs_p, ys_p, color=color, marker=MARKERS[j % len(MARKERS)],
                s=44, edgecolors="white", linewidths=0.6, label=g, zorder=3,
            )
        handles.append(h)
        labels.append(g)

    _apply_categorical_ticks(ax, categories, "y")
    ax.invert_yaxis()
    ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_y:
        _apply_log_axis(ax, "x")
    stat_text = _stat_description(stat) if stat else ("Supplied point + interval" if low else "Exact category dot values")
    proc_text = f"Horizontal Cleveland dot plot; category order={sort_by or 'input'}."
    return dict(handles=handles, labels=labels, missing_y=missing, statistic=stat_text, processing=proc_text)


def _draw_forest(ax, rows, *, x, y, low, high, stat, baseline, sort_by, log_y, theme):
    """Effect-size forest plot with reference line and interval endpoints."""
    if low and stat:
        raise ValueError("Supply either --low/--high or --stat for forest plot, not both.")
    categories = list(dict.fromkeys(_clean_label(r[x], x, i) for i, r in enumerate(rows, 1)))
    cells = {c: [] for c in categories}
    bounds = {}
    missing = 0
    for idx, row in enumerate(rows, 1):
        c = _clean_label(row[x], x, idx)
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        cells[c].append(val)
        if low:
            u = _finite_number(row[low], low, idx)
            v = _finite_number(row[high], high, idx)
            if not u <= val <= v:
                raise ValueError(f"Record {idx}: check that low <= y <= high.")
            bounds[c] = (u, v)

    items = []
    for c in categories:
        vals = cells[c]
        if not vals:
            continue
        if low:
            center, (lo_v, hi_v) = vals[0], bounds[c]
        elif stat:
            center, lo_v, hi_v = _compute_stat(vals, stat)
        elif len(vals) >= 2:
            center, lo_v, hi_v = _compute_stat(vals, "sd")
        else:
            center = lo_v = hi_v = vals[0]
        items.append((c, center, lo_v, hi_v))
    if sort_by == "asc":
        items.sort(key=lambda t: t[1])
    elif sort_by == "desc":
        items.sort(key=lambda t: t[1], reverse=True)

    ref = _try_finite(str(baseline)) if baseline is not None else (1.0 if log_y else 0.0)
    if ref is None:
        ref = 0.0
    ax.axvline(ref, color="#536577", ls="--", lw=1.1, zorder=1)
    color = _series_color(0, theme)
    y_pos = np.arange(len(items), dtype=float)
    centers = np.array([t[1] for t in items], dtype=float)
    lo_e = np.maximum(0.0, centers - np.array([t[2] for t in items], dtype=float))
    hi_e = np.maximum(0.0, np.array([t[3] for t in items], dtype=float) - centers)
    ax.errorbar(
        centers, y_pos, xerr=[lo_e, hi_e], fmt="o", color=color, ecolor=color,
        markeredgecolor="white", ms=6.2, lw=1.6, capsize=3.0, zorder=3,
    )
    _apply_categorical_ticks(ax, [t[0] for t in items], "y")
    ax.invert_yaxis()
    ax.grid(axis="x", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_y:
        _apply_log_axis(ax, "x")
    stat_text = f"Effect estimate with interval (reference={ref:g})"
    proc_text = "Horizontal forest plot with explicit null/reference line; endpoints preserved."
    return dict(handles=[], labels=[], missing_y=missing, statistic=stat_text, processing=proc_text)


def _draw_ecdf(ax, rows, *, x, y, group, log_x, theme, group_order):
    """Right-continuous empirical cumulative distribution function (ECDF) step plot."""
    groups = {g: [] for g in group_order} if group else {"": []}
    missing = 0
    for idx, row in enumerate(rows, 1):
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        if log_x and val <= 0:
            raise ValueError(f"Record {idx}: a log x-axis requires positive values.")
        groups.setdefault(g, []).append(val)

    handles, labels = [], []
    counts = {}
    for j, (name, vals) in enumerate(groups.items()):
        if not vals:
            continue
        arr = np.sort(np.asarray(vals, dtype=float))
        uniq, idx_last = np.unique(arr, return_counts=True)
        cdf = np.cumsum(idx_last) / len(arr)
        color = _series_color(j, theme)
        line, = ax.step(
            uniq, cdf, where="post", color=color, lw=1.8,
            ls=LINESTYLES[j % len(LINESTYLES)], label=f"{name} (n={len(arr)})" if name else f"n={len(arr)}",
        )
        handles.append(line)
        labels.append(line.get_label())
        counts[name or "all"] = len(arr)
    if not handles:
        raise ValueError("No finite observations for ECDF.")
    ax.set_ylim(-0.02, 1.04)
    ax.grid(axis="both", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_x:
        _apply_log_axis(ax, "x")
    stat_text = f"Right-continuous empirical CDF ({', '.join(f'{k}: n={v}' for k, v in counts.items())})"
    proc_text = "Exact sorted values; tied observations collapsed into single vertical jumps."
    return dict(handles=handles, labels=labels, missing_y=missing, statistic=stat_text, processing=proc_text)


def _draw_histogram(ax, rows, *, y, group, log_x, theme, group_order):
    """Shared-bin deterministic histogram across raw observations."""
    groups = {g: [] for g in group_order} if group else {"": []}
    missing = 0
    all_vals = []
    for idx, row in enumerate(rows, 1):
        g = row[group] if group else ""
        if not row[y].strip():
            missing += 1
            continue
        val = _finite_number(row[y], y, idx)
        if log_x and val <= 0:
            raise ValueError(f"Record {idx}: a log x-axis requires positive values.")
        groups.setdefault(g, []).append(val)
        all_vals.append(val)
    if not all_vals:
        raise ValueError("No finite observations for histogram.")
    arr_all = np.asarray(all_vals, dtype=float)
    n_bins = max(5, min(25, int(math.ceil(math.sqrt(len(arr_all))))))
    if log_x:
        edges = np.geomspace(float(np.min(arr_all)), float(np.max(arr_all)), n_bins + 1)
    else:
        edges = np.linspace(float(np.min(arr_all)), float(np.max(arr_all)), n_bins + 1)
    if edges[0] == edges[-1]:
        edges = np.linspace(edges[0] - 0.5, edges[0] + 0.5, 6)

    handles, labels = [], []
    multi = sum(1 for v in groups.values() if v) > 1
    for j, (name, vals) in enumerate(groups.items()):
        if not vals:
            continue
        color = _series_color(j, theme)
        _, _, patches = ax.hist(
            vals, bins=edges, color=color, edgecolor="white", linewidth=0.6,
            alpha=0.55 if multi else 0.88, histtype="bar",
            label=f"{name} (n={len(vals)})" if name else f"n={len(vals)}",
        )
        if patches:
            handles.append(patches[0])
            labels.append(f"{name} (n={len(vals)})" if name else f"n={len(vals)}")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color="#dce5ea", linewidth=0.6)
    ax.set_axisbelow(True)
    if log_x:
        _apply_log_axis(ax, "x")
    stat_text = f"Shared-bin count histogram ({len(edges) - 1} bins, total n={len(all_vals)})"
    proc_text = "Exact raw observations binned on shared edges; zero y-baseline enforced."
    return dict(handles=handles, labels=labels, missing_y=missing, statistic=stat_text, processing=proc_text)


def _draw_time_series(ax, rows, *, x, y, group, low, high, stat, log_y, theme,
                      x_mode, x_nums, x_meta, group_order):
    """Gap-preserving time-series trajectory (auto-band when bounds/stat supplied)."""
    if low or stat:
        res = _draw_error_band(
            ax, rows, x=x, y=y, group=group, low=low, high=high, stat=stat,
            log_y=log_y, theme=theme, x_mode=x_mode, x_nums=x_nums, x_meta=x_meta,
            group_order=group_order,
        )
    else:
        res = _draw_line_or_scatter(
            ax, rows, x=x, y=y, group=group, low=None, high=None, kind="line",
            log_y=log_y, theme=theme, x_mode=x_mode, x_nums=x_nums, x_meta=x_meta,
            group_order=group_order,
        )
    res["processing"] += " Time steps are temporally ordered (not independent iid replicates)."
    return res


def render_generic_plot(fig, rows, *, x, y, z=None, group=None, facet=None,
                        low=None, high=None, kind="line", stat=None,
                        baseline=None, higher_is_better=None, orientation=None,
                        sort_by=None, log_x=False, log_y=False, xlabel=None, ylabel=None,
                        zlabel=None, title=None, theme="paper"):
    """Render any of the 13 generic plot kinds into *fig* and return manifest fields."""
    if kind not in PLOT_KINDS:
        raise ValueError(f"Choose --kind from {list(PLOT_KINDS)}.")
    if stat is not None and stat not in STATS:
        raise ValueError(f"Choose --stat from {list(STATS)}.")
    if bool(low) != bool(high):
        raise ValueError("Supply both --low and --high interval columns.")
    if orientation is not None and orientation not in ("vertical", "horizontal"):
        raise ValueError("Choose --orientation from vertical or horizontal.")

    effective_kind = kind
    effective_facet = facet
    effective_group = group
    if kind == "multi_panel":
        if effective_facet is None:
            if effective_group is None:
                raise ValueError("Supply --facet <column> (or --group) for multi_panel.")
            effective_facet = effective_group
            effective_group = None
        effective_kind = "line"

    if effective_group:
        group_order = list(dict.fromkeys(_clean_label(r[effective_group], "group", i)
                                         for i, r in enumerate(rows, 1)))
        if len(group_order) > 6 and effective_kind != "tradeoff":
            raise ValueError("Split more than six groups into panels or choose a smaller set explicitly.")
    else:
        group_order = []

    if effective_facet:
        facet_order = list(dict.fromkeys(_clean_label(r[effective_facet], "facet", i)
                                         for i, r in enumerate(rows, 1)))
        panels = [(fv, [r for r in rows if r[effective_facet] == fv]) for fv in facet_order]
    else:
        panels = [(None, rows)]

    # Matrix kinds (heatmap, confusion, 2D sensitivity)
    is_matrix = effective_kind in ("heatmap", "confusion") or (effective_kind == "sensitivity" and z is not None)
    if is_matrix:
        if effective_group:
            raise ValueError(f"Use --facet instead of --group for multi-panel {effective_kind} plots.")
        prepared = []
        total_missing = 0
        all_vals = []
        source_modes = set()
        for fv, prows in panels:
            xl, yl, mat, miss, smode = _prepare_matrix(prows, x=x, y=y, z=z, kind=effective_kind)
            prepared.append((fv, xl, yl, mat))
            total_missing += miss
            source_modes.add(smode)
            finite = mat[np.isfinite(mat)]
            if finite.size:
                all_vals.append(finite)
        merged = np.concatenate(all_vals)
        vmin, vmax = float(np.min(merged)), float(np.max(merged))
        if vmin == vmax:
            vmax = vmin + 1.0
        if effective_kind == "confusion":
            cmap = colormaps["Greys" if theme == "mono" else "Blues"]
            norm = Normalize(vmin=min(0.0, vmin), vmax=vmax)
        elif vmin < 0 < vmax and theme != "mono":
            cmap = colormaps["RdBu_r"]
            norm = TwoSlopeNorm(vmin=vmin, vcenter=0.0, vmax=vmax)
        else:
            cmap = colormaps["Greys" if theme == "mono" else "viridis"]
            norm = Normalize(vmin=vmin, vmax=vmax)

        nrows, ncols = _facet_grid_shape(len(prepared))
        if nrows > 1:
            fig.set_figheight(max(fig.get_figheight(), nrows * 2.5 + 0.9))
        axes = np.atleast_1d(fig.subplots(nrows, ncols)).ravel()
        used_axes = []
        last_mesh = None
        _, y_higher = _parse_higher_is_better(higher_is_better)
        for idx, (ax, (fv, xl, yl, mat)) in enumerate(zip(axes, prepared)):
            used_axes.append(ax)
            last_mesh = _draw_matrix(
                ax, xl, yl, mat, kind=effective_kind, theme=theme, norm=norm, cmap=cmap,
                highlight_opt=(effective_kind == "sensitivity"), higher_is_better=y_higher,
            )
            if effective_kind == "confusion":
                default_xl = x if "pred" in x.lower() else f"Predicted ({x})"
                default_yl = y if "true" in y.lower() or "actual" in y.lower() else f"True ({y})"
            else:
                default_xl, default_yl = x, y
            ax.set(xlabel=xlabel or default_xl, ylabel=ylabel or default_yl)
            if fv is not None:
                ax.set_title(f"{chr(97 + idx)}   {fv}", loc="left", fontweight="bold")
            elif title:
                ax.set_title(title)
        for ax in axes[len(prepared):]:
            ax.set_visible(False)
        if title and effective_facet:
            fig.suptitle(title, fontweight="bold")
        bar = fig.colorbar(last_mesh, ax=used_axes, pad=0.03)
        bar.set_label(zlabel or z or ("Count" if effective_kind == "confusion" else "Value"))
        bar.solids.set_rasterized(False)
        if effective_kind == "confusion":
            stat_text = (
                "Confusion matrix counts cross-tabulated from raw pairs"
                if "crosstab" in source_modes
                else f"Supplied confusion matrix values ({z})"
            )
            proc_text = "Rows = true labels, columns = predicted labels; sequential color scale."
        elif effective_kind == "sensitivity":
            stat_text = f"2D sensitivity surface ({z}) with optimum cell highlighted"
            proc_text = "Grid arranged by ordered (x, y) coordinates; missing cells masked."
        else:
            stat_text = f"Supplied matrix values ({z})"
            proc_text = "Long-form (x, y, z) mapped to 2D grid; missing cells masked."
        return dict(missing_y=total_missing, statistic=stat_text, processing=proc_text)

    # Non-matrix kinds
    x_mode, _, _ = _detect_axis_mode(rows, x)
    # If multi_panel was chosen and x has repeats within a panel/group, switch cleanly to scatter
    if kind == "multi_panel" and x_mode in ("numeric", "datetime"):
        for _, prows in panels:
            seen_gx = set()
            for r in prows:
                k = (r[effective_group] if effective_group else "", r[x])
                if k in seen_gx:
                    effective_kind = "scatter"
                    break
                seen_gx.add(k)
            if effective_kind == "scatter":
                break

    if orientation is None:
        if effective_kind == "ablation":
            eff_orient = "horizontal"
        elif effective_kind == "point_interval" and x_mode == "categorical":
            eff_orient = "horizontal"
        else:
            eff_orient = "vertical"
    else:
        eff_orient = orientation

    nrows, ncols = _facet_grid_shape(len(panels))
    if nrows > 1:
        fig.set_figheight(max(fig.get_figheight(), nrows * 2.5 + 0.9))
    share_y = len(panels) > 1 and eff_orient == "vertical"
    share_x = len(panels) > 1 and (
        (eff_orient == "horizontal") or (x_mode in ("numeric", "datetime") and effective_kind != "tradeoff")
    )
    axes = np.atleast_1d(fig.subplots(nrows, ncols, sharex=share_x, sharey=share_y)).ravel()

    total_missing = 0
    legend_handles = {}
    last_stat = ""
    last_proc = ""

    for idx, (ax, (fv, prows)) in enumerate(zip(axes, panels)):
        px_mode, px_nums, px_meta = _detect_axis_mode(prows, x)
        if effective_kind in ("line", "scatter"):
            res = _draw_line_or_scatter(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                kind=effective_kind, log_y=log_y, theme=theme,
                x_mode=px_mode, x_nums=px_nums, x_meta=px_meta, group_order=group_order,
            )
        elif effective_kind == "error_band":
            res = _draw_error_band(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, log_y=log_y, theme=theme,
                x_mode=px_mode, x_nums=px_nums, x_meta=px_meta, group_order=group_order,
            )
        elif effective_kind == "grouped_bar":
            res = _draw_grouped_bar(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, log_y=log_y, theme=theme, orientation=eff_orient,
                group_order=group_order,
            )
        elif effective_kind == "point_interval":
            res = _draw_point_interval(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, log_y=log_y, theme=theme, orientation=eff_orient,
                x_mode=px_mode, x_nums=px_nums, x_meta=px_meta, group_order=group_order,
            )
        elif effective_kind in ("box", "violin"):
            res = _draw_distribution(
                ax, prows, x=x, y=y, group=effective_group, kind=effective_kind,
                log_y=log_y, theme=theme, orientation=eff_orient, group_order=group_order,
            )
        elif effective_kind == "sensitivity":
            res = _draw_sensitivity_1d(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, baseline=baseline, higher_is_better=higher_is_better,
                log_y=log_y, theme=theme, x_mode=px_mode, x_nums=px_nums, x_meta=px_meta,
                group_order=group_order,
            )
        elif effective_kind == "ablation":
            if effective_group:
                raise ValueError("Use --facet instead of --group for multi-panel ablation plots.")
            res = _draw_ablation(
                ax, prows, x=x, y=y, low=low, high=high, stat=stat, baseline=baseline,
                orientation=eff_orient, sort_by=sort_by, log_y=log_y, theme=theme,
            )
        elif effective_kind == "tradeoff":
            res = _draw_tradeoff(
                ax, prows, x=x, y=y, group=effective_group,
                higher_is_better=higher_is_better, log_y=log_y, theme=theme,
            )
        elif effective_kind == "cleveland_dot":
            res = _draw_cleveland_dot(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, sort_by=sort_by, log_y=log_y, theme=theme, group_order=group_order,
            )
        elif effective_kind == "forest":
            res = _draw_forest(
                ax, prows, x=x, y=y, low=low, high=high, stat=stat,
                baseline=baseline, sort_by=sort_by, log_y=log_y, theme=theme,
            )
        elif effective_kind == "ecdf":
            res = _draw_ecdf(
                ax, prows, x=x, y=y, group=effective_group, log_x=log_x,
                theme=theme, group_order=group_order,
            )
        elif effective_kind == "histogram":
            res = _draw_histogram(
                ax, prows, y=y, group=effective_group, log_x=log_x,
                theme=theme, group_order=group_order,
            )
        elif effective_kind == "time_series":
            res = _draw_time_series(
                ax, prows, x=x, y=y, group=effective_group, low=low, high=high,
                stat=stat, log_y=log_y, theme=theme, x_mode=px_mode,
                x_nums=px_nums, x_meta=px_meta, group_order=group_order,
            )
        else:
            raise ValueError(f"Unsupported plot kind {effective_kind!r}.")

        total_missing += res["missing_y"]
        last_stat = res["statistic"]
        last_proc = res["processing"]
        for h, lbl in zip(res["handles"], res["labels"], strict=True):
            if lbl and lbl not in legend_handles:
                legend_handles[lbl] = h

        if log_x and effective_kind not in ("ecdf", "histogram"):
            if effective_kind not in ("line", "scatter", "error_band", "sensitivity", "tradeoff", "time_series") or px_mode != "numeric":
                raise ValueError("--log-x requires a numeric x axis on line, scatter, error_band, sensitivity, tradeoff, or time_series.")
            if any(v <= 0 for v in px_nums if v is not None):
                raise ValueError("A log x-axis requires strictly positive x values.")
            _apply_log_axis(ax, "x")

        row_idx, col_idx = divmod(idx, ncols)
        is_bottom_row = (idx + ncols >= len(panels))
        is_left_col = (col_idx == 0)
        default_y_lbl = (
            f"\u0394 {y} (vs. {baseline})"
            if (effective_kind == "ablation" and baseline is not None and not ylabel)
            else (ylabel or y)
        )
        if effective_kind == "ecdf":
            x_text = xlabel or y
            y_text = ylabel or "Empirical CDF"
        elif effective_kind == "histogram":
            x_text = xlabel or y
            y_text = ylabel or "Count"
        elif effective_kind in ("cleveland_dot", "forest") or (
            eff_orient == "horizontal" and effective_kind in ("grouped_bar", "point_interval", "box", "violin", "ablation")
        ):
            x_text = default_y_lbl
            y_text = xlabel or x
        else:
            x_text = xlabel or x
            y_text = default_y_lbl
        ax.set(
            xlabel=x_text if (not share_x or is_bottom_row) else "",
            ylabel=y_text if (not share_y or is_left_col) else "",
        )

        if fv is not None:
            ax.set_title(f"{chr(97 + idx)}   {fv}", loc="left", fontweight="bold")
        elif title:
            ax.set_title(title)

        if len(panels) == 1 and (effective_group or res.get("show_local_legend")) and legend_handles:
            _series_legend(ax, list(legend_handles.values()), list(legend_handles.keys()))

    for ax in axes[len(panels):]:
        ax.set_visible(False)

    if len(panels) > 1:
        if title:
            fig.suptitle(title, fontweight="bold")
        if legend_handles:
            _figure_legend(fig, list(legend_handles.values()), list(legend_handles.keys()))
        last_proc += f" Faceted into {len(panels)} panels by {effective_facet!r} (a–{chr(96 + len(panels))})."

    return dict(missing_y=total_missing, statistic=last_stat, processing=last_proc)
