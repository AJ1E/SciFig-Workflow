"""15 publication-grade composable visual primitives for SciFig Classic.

Every primitive inherits from :class:`BasePrimitive`, works directly on a
Matplotlib ``Axes`` (or ``Figure`` for ``Facet`` / ``Scene3D`` companion
layouts), integrates with :mod:`scifig.colors`, :mod:`scifig.stats`, and
:mod:`scifig.layout`, and can be invoked either imperatively::

    Line(x=t, y=val, semantic="EKF", direct_label=True).draw(ax)
    Line.plot(ax, x=t, y=val, semantic="EKF")

or declaratively via :class:`scifig.components.FigureComposer` and
``FigureSpec``.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Optional, Sequence, Union

import matplotlib as mpl
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_hex, to_rgba
from matplotlib.ticker import MaxNLocator
from scipy import stats as _scipy_stats

from ..colors import contrast_ratio, get_palette, get_semantic_style
from ..layout import add_zero_line, apply_clean_grid
from ..stats import bootstrap_ci, ecdf_xy, paired_bootstrap_diff

__all__ = [
    "BasePrimitive",
    "Line",
    "Scatter",
    "Bar",
    "Interval",
    "Distribution",
    "Density",
    "Heatmap",
    "Contour",
    "Trajectory",
    "Reference",
    "Annotation",
    "Facet",
    "Inset",
    "Diagram",
    "Scene3D",
    "PRIMITIVE_REGISTRY",
    "get_primitive",
]

_DEFAULT_HATCHES = ("", "///", "...", "xxx", "\\\\\\", "+++", "---")
_DEFAULT_MARKERS = ("o", "s", "^", "D", "v", "P", "X", "*")
_DEFAULT_LINESTYLES = ("-", "--", "-.", ":", (0, (5, 1)), (0, (3, 1, 1, 1)))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _palette_colors(name: str = "scifig_v1") -> list[str]:
    try:
        cols = get_palette(name, kind="categorical")
        if isinstance(cols, list) and cols:
            return cols
    except Exception:
        pass
    return ["#09699E", "#B84F0B", "#1B8A6B", "#7C4D9E", "#C48A1A", "#576373", "#B03060"]


def _resolve_cmap(name: Union[str, mpl.colors.Colormap], kind: str = "sequential") -> Any:
    if isinstance(name, mpl.colors.Colormap):
        return name
    try:
        resolved = get_palette(str(name), kind=kind)
        if isinstance(resolved, mpl.colors.Colormap):
            return resolved
        if isinstance(resolved, str) and resolved in mpl.colormaps:
            return mpl.colormaps[resolved]
    except Exception:
        pass
    if str(name) in mpl.colormaps:
        return mpl.colormaps[str(name)]
    return mpl.colormaps["RdBu_r" if kind == "diverging" else "viridis"]


def _resolve_style(
    semantic: Optional[str] = None,
    color: Optional[str] = None,
    linestyle: Optional[str] = None,
    marker: Optional[str] = None,
    lw: Optional[float] = None,
    alpha: Optional[float] = None,
    label: Optional[str] = None,
    index: int = 0,
    palette: str = "scifig_v1",
) -> dict[str, Any]:
    """Merge semantic map defaults with explicit overrides and palette fallback."""
    colors = _palette_colors(palette)
    style: dict[str, Any] = {
        "color": colors[index % len(colors)],
        "linestyle": "-",
        "marker": "none",
        "lw": 1.35,
        "alpha": 1.0,
        "label": None,
    }
    if semantic:
        try:
            sem = get_semantic_style(semantic)
            style.update(sem)
        except KeyError:
            if label is None:
                style["label"] = semantic
    if color is not None:
        style["color"] = color
    if linestyle is not None:
        style["linestyle"] = linestyle
    if marker is not None:
        style["marker"] = marker
    if lw is not None:
        style["lw"] = float(lw)
    if alpha is not None:
        style["alpha"] = float(alpha)
    if label is not None:
        style["label"] = label
    return style


def _adaptive_text_color(rgba: Any) -> str:
    """Choose #111111 or #FFFFFF with highest WCAG contrast against ``rgba``."""
    hex_bg = to_hex(to_rgba(rgba), keep_alpha=False)
    c_dark = contrast_ratio("#111111", hex_bg)
    c_light = contrast_ratio("#FFFFFF", hex_bg)
    return "#111111" if c_dark >= c_light else "#FFFFFF"


def _to_1d(vals: Any) -> np.ndarray:
    return np.asarray(vals, dtype=float).ravel()


def _finite_1d(vals: Any) -> np.ndarray:
    arr = _to_1d(vals)
    return arr[np.isfinite(arr)]


def _normalize_grouped_samples(
    data: Any,
    labels: Optional[Sequence[str]] = None,
    value_col: Optional[str] = None,
    group_col: Optional[str] = None,
) -> tuple[list[str], list[np.ndarray]]:
    """Normalize dict / list-of-arrays / DataFrame into ``(group_names, arrays)``."""
    if isinstance(data, pd.DataFrame):
        if group_col and value_col:
            names, arrays = [], []
            for g, sub in data.groupby(group_col, sort=False):
                names.append(str(g))
                arrays.append(_finite_1d(sub[value_col].to_numpy()))
            return names, arrays
        if value_col:
            return [str(value_col)], [_finite_1d(data[value_col].to_numpy())]
        num_cols = [c for c in data.columns if pd.api.types.is_numeric_dtype(data[c])]
        return [str(c) for c in num_cols], [_finite_1d(data[c].to_numpy()) for c in num_cols]

    if isinstance(data, Mapping):
        names = [str(k) for k in data.keys()]
        arrays = [_finite_1d(v) for v in data.values()]
        return names, arrays

    if isinstance(data, (list, tuple)) and len(data) > 0 and isinstance(
        data[0], (list, tuple, np.ndarray, pd.Series)
    ):
        arrays = [_finite_1d(v) for v in data]
        names = (
            [str(l) for l in labels]
            if labels is not None
            else [f"G{i + 1}" for i in range(len(arrays))]
        )
        return names, arrays

    arr = _finite_1d(data)
    name = str(labels[0]) if labels else "Sample"
    return [name], [arr]


def _safe_kde_grid(
    arr: np.ndarray,
    n_grid: int = 160,
    cut: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate Gaussian KDE strictly bounded by ``cut`` (0.0 => [min, max])."""
    finite = _finite_1d(arr)
    if finite.size == 0:
        return np.array([0.0, 1.0]), np.array([0.0, 0.0])
    lo, hi = float(np.min(finite)), float(np.max(finite))
    if hi - lo <= 1e-12 or finite.size < 2:
        xs = np.linspace(lo - 0.5, hi + 0.5, max(n_grid, 16))
        ys = np.exp(-0.5 * ((xs - lo) / 0.1) ** 2)
        return xs, ys
    std = float(np.std(finite, ddof=1))
    pad = cut * std if cut > 0 else 0.0
    xs = np.linspace(lo - pad, hi + pad, n_grid)
    try:
        kde = _scipy_stats.gaussian_kde(finite)
        ys = np.asarray(kde(xs), dtype=float)
    except Exception:
        # Degenerate covariance fallback (e.g., many ties)
        hist, edges = np.histogram(finite, bins=min(20, max(5, finite.size // 2)), density=True)
        centers = 0.5 * (edges[:-1] + edges[1:])
        ys = np.interp(xs, centers, hist, left=0.0, right=0.0)
    return xs, np.maximum(ys, 0.0)


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------
class BasePrimitive:
    """Base class for all SciFig Classic composable visual primitives."""

    name: str = "BasePrimitive"

    def __init__(self, **params: Any):
        self.params: dict[str, Any] = dict(params)
        self.last_mappable: Any = None
        self.last_artists: dict[str, Any] = {}

    def draw(self, target: Any, **overrides: Any) -> dict[str, Any]:
        """Render the primitive onto ``target`` (Axes or Figure)."""
        raise NotImplementedError

    def __call__(self, target: Any, **overrides: Any) -> dict[str, Any]:
        return self.draw(target, **overrides)

    @classmethod
    def plot(cls, target: Any, **kwargs: Any) -> dict[str, Any]:
        """Convenience one-shot classmethod: ``Primitive.plot(ax, ...)``."""
        return cls(**kwargs).draw(target)

    def _merged_params(self, overrides: dict[str, Any]) -> dict[str, Any]:
        merged = dict(self.params)
        merged.update(overrides)
        return merged


# ---------------------------------------------------------------------------
# 1. Line
# ---------------------------------------------------------------------------
class Line(BasePrimitive):
    """Multi-series or single-series line plot with error bands, markevery, and direct end-labels."""

    name = "Line"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        palette = p.get("palette", "scifig_v1")
        direct_label = bool(p.get("direct_label", False))
        band_alpha = float(p.get("band_alpha", 0.18))
        markevery_default = p.get("markevery", None)
        markersize_default = float(p.get("markersize", 4.2))
        zorder_base = float(p.get("zorder", 2.5))

        series_input = p.get("series")
        series_list: list[dict[str, Any]] = []
        if series_input is not None:
            if isinstance(series_input, Mapping):
                for key, val in series_input.items():
                    if isinstance(val, Mapping):
                        item = dict(val)
                        item.setdefault("label", str(key))
                        item.setdefault("semantic", str(key))
                    else:
                        item = {"x": p.get("x"), "y": val, "label": str(key), "semantic": str(key)}
                    series_list.append(item)
            else:
                series_list = [dict(s) for s in series_input]
        else:
            series_list = [p]

        lines = []
        bands = []
        end_labels: list[tuple[float, float, str, str]] = []

        for idx, item in enumerate(series_list):
            y = _to_1d(item["y"])
            x = _to_1d(item["x"]) if item.get("x") is not None else np.arange(y.size, dtype=float)
            st = _resolve_style(
                semantic=item.get("semantic"),
                color=item.get("color"),
                linestyle=item.get("linestyle"),
                marker=item.get("marker"),
                lw=item.get("lw", item.get("linewidth")),
                alpha=item.get("alpha"),
                label=item.get("label"),
                index=idx,
                palette=palette,
            )

            me = item.get("markevery", markevery_default)
            if me == "auto" and x.size > 0:
                me = max(1, int(round(x.size / 10)))

            plot_kw: dict[str, Any] = {
                "color": st["color"],
                "linestyle": st["linestyle"],
                "linewidth": st["lw"],
                "alpha": st["alpha"],
                "label": st["label"],
                "zorder": float(item.get("zorder", zorder_base + idx * 0.05)),
            }
            if st["marker"] and str(st["marker"]).lower() != "none":
                plot_kw["marker"] = st["marker"]
                plot_kw["markersize"] = float(item.get("markersize", markersize_default))
                plot_kw["markeredgecolor"] = item.get("markeredgecolor", "white")
                plot_kw["markeredgewidth"] = float(item.get("markeredgewidth", 0.45))
                if me is not None:
                    plot_kw["markevery"] = me

            (ln,) = ax.plot(x, y, **plot_kw)
            lines.append(ln)

            # Error band
            y_low = item.get("y_low", item.get("ci_low"))
            y_high = item.get("y_high", item.get("ci_high"))
            yerr = item.get("yerr")
            if y_low is None and y_high is None and yerr is not None:
                ye = _to_1d(yerr)
                y_low, y_high = y - ye, y + ye
            if y_low is not None and y_high is not None:
                band = ax.fill_between(
                    x,
                    _to_1d(y_low),
                    _to_1d(y_high),
                    color=st["color"],
                    alpha=float(item.get("band_alpha", band_alpha)),
                    linewidth=0.0,
                    zorder=plot_kw["zorder"] - 0.5,
                )
                bands.append(band)

            if (direct_label or item.get("direct_label")) and st.get("label") and x.size > 0:
                valid = np.isfinite(x) & np.isfinite(y)
                if np.any(valid):
                    end_labels.append((float(x[valid][-1]), float(y[valid][-1]), str(st["label"]), str(st["color"])))

        label_artists = []
        if end_labels:
            # Spread overlapping endpoint y positions cleanly in data coordinates
            end_labels.sort(key=lambda t: t[1])
            ymin, ymax = ax.get_ylim()
            yspan = max(ymax - ymin, 1e-9)
            min_gap = 0.055 * yspan
            adjusted_y = [t[1] for t in end_labels]
            for i in range(1, len(adjusted_y)):
                if adjusted_y[i] - adjusted_y[i - 1] < min_gap:
                    adjusted_y[i] = adjusted_y[i - 1] + min_gap
            xmin, xmax = ax.get_xlim()
            xspan = max(xmax - xmin, 1e-9)
            x_pad = 0.018 * xspan
            ax.set_xlim(xmin, xmax + 0.16 * xspan)
            for (ex, _ey, lbl, col), ay in zip(end_labels, adjusted_y):
                txt = ax.text(
                    ex + x_pad,
                    ay,
                    lbl,
                    color=col,
                    va="center",
                    ha="left",
                    fontsize=float(p.get("direct_label_fontsize", 7.8)),
                    fontweight="bold",
                    clip_on=False,
                )
                label_artists.append(txt)

        self.last_artists = {"lines": lines, "bands": bands, "direct_labels": label_artists}
        return self.last_artists


# ---------------------------------------------------------------------------
# 2. Scatter
# ---------------------------------------------------------------------------
class Scatter(BasePrimitive):
    """Grouped scatter with overlap control, OLS/LOESS trend + CI, and hexbin fallback."""

    name = "Scatter"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        x = _to_1d(p["x"])
        y = _to_1d(p["y"])
        groups = p.get("groups")
        palette = p.get("palette", "scifig_v1")
        alpha = float(p.get("alpha", 0.72))
        s = p.get("s", p.get("size", 24.0))
        edgecolor = p.get("edgecolors", p.get("edgecolor", "white"))
        lw = float(p.get("linewidths", p.get("lw", 0.45)))
        hexbin = bool(p.get("hexbin", False))
        hexbin_threshold = int(p.get("hexbin_threshold", 2000))
        trend = p.get("trend")  # None, "ols", "loess"
        ci_level = float(p.get("ci", 0.95))

        mask = np.isfinite(x) & np.isfinite(y)
        x_f, y_f = x[mask], y[mask]

        artists: dict[str, Any] = {"scatters": [], "trends": [], "mappable": None}

        if hexbin or (groups is None and p.get("c") is None and x_f.size >= hexbin_threshold):
            cmap = _resolve_cmap(p.get("cmap", "viridis"), kind="sequential")
            hb = ax.hexbin(
                x_f,
                y_f,
                gridsize=int(p.get("gridsize", 28)),
                cmap=cmap,
                mincnt=int(p.get("mincnt", 1)),
                linewidths=0.15,
                zorder=2.0,
            )
            self.last_mappable = hb
            artists["mappable"] = hb
            artists["hexbin"] = hb
        elif groups is not None:
            g_arr = np.asarray(groups)[mask]
            uniq = list(dict.fromkeys(g_arr.tolist()))
            colors = _palette_colors(palette)
            for idx, gval in enumerate(uniq):
                gm = g_arr == gval
                st = _resolve_style(semantic=str(gval), index=idx, palette=palette)
                mk = st["marker"] if st["marker"] != "none" else _DEFAULT_MARKERS[idx % len(_DEFAULT_MARKERS)]
                sc = ax.scatter(
                    x_f[gm],
                    y_f[gm],
                    s=s if np.isscalar(s) else np.asarray(s)[mask][gm],
                    color=st["color"] if st.get("color") else colors[idx % len(colors)],
                    marker=mk,
                    alpha=alpha,
                    edgecolors=edgecolor,
                    linewidths=lw,
                    label=str(gval),
                    zorder=2.5,
                )
                artists["scatters"].append(sc)
        else:
            c_vals = p.get("c")
            kw: dict[str, Any] = {
                "s": s if np.isscalar(s) else np.asarray(s)[mask],
                "alpha": alpha,
                "edgecolors": edgecolor,
                "linewidths": lw,
                "label": p.get("label"),
                "zorder": 2.5,
            }
            if c_vals is not None:
                kw["c"] = np.asarray(c_vals)[mask]
                kw["cmap"] = _resolve_cmap(p.get("cmap", "viridis"), kind="sequential")
            else:
                st = _resolve_style(semantic=p.get("semantic"), color=p.get("color"), palette=palette)
                kw["color"] = st["color"]
                if st["marker"] and str(st["marker"]).lower() != "none":
                    kw["marker"] = st["marker"]
            sc = ax.scatter(x_f, y_f, **kw)
            artists["scatters"].append(sc)
            if c_vals is not None:
                self.last_mappable = sc
                artists["mappable"] = sc

        # Optional trend fit + CI
        if trend and x_f.size >= 3:
            trend_key = str(trend).strip().lower()
            order = np.argsort(x_f)
            xs, ys = x_f[order], y_f[order]
            x_grid = np.linspace(float(xs[0]), float(xs[-1]), 140)
            trend_color = p.get("trend_color", "#2B3440")

            if trend_key == "ols":
                res = _scipy_stats.linregress(xs, ys)
                y_hat = res.slope * x_grid + res.intercept
                resid = ys - (res.slope * xs + res.intercept)
                dof = max(1, xs.size - 2)
                s_err = math.sqrt(float(np.sum(resid**2)) / dof)
                t_crit = float(_scipy_stats.t.ppf(0.5 + ci_level / 2.0, dof))
                x_mean = float(np.mean(xs))
                ss_x = max(float(np.sum((xs - x_mean) ** 2)), 1e-12)
                half_w = t_crit * s_err * np.sqrt(1.0 / xs.size + ((x_grid - x_mean) ** 2) / ss_x)
                (ln,) = ax.plot(
                    x_grid,
                    y_hat,
                    color=trend_color,
                    lw=1.5,
                    label=p.get("trend_label", f"OLS ($R^2={res.rvalue**2:.2f}$)"),
                    zorder=3.2,
                )
                band = ax.fill_between(
                    x_grid,
                    y_hat - half_w,
                    y_hat + half_w,
                    color=trend_color,
                    alpha=0.14,
                    linewidth=0.0,
                    zorder=3.0,
                )
                artists["trends"].append({"line": ln, "band": band, "r": res.rvalue, "r2": res.rvalue**2, "p": res.pvalue})
            elif trend_key == "loess":
                frac = float(p.get("loess_frac", 0.55))
                try:
                    from statsmodels.nonparametric.smoothers_lowess import lowess

                    sm = lowess(ys, xs, frac=frac, return_sorted=True)
                    gx, gy = sm[:, 0], sm[:, 1]
                except Exception:
                    deg = min(3, max(1, xs.size - 1))
                    coef = np.polyfit(xs, ys, deg=deg)
                    gx, gy = x_grid, np.polyval(coef, x_grid)
                (ln,) = ax.plot(
                    gx,
                    gy,
                    color=trend_color,
                    lw=1.5,
                    label=p.get("trend_label", "LOESS"),
                    zorder=3.2,
                )
                artists["trends"].append({"line": ln})

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 3. Bar
# ---------------------------------------------------------------------------
class Bar(BasePrimitive):
    """Grouped, horizontal, or waterfall bar chart with zero-baseline enforcement and hatch redundancy."""

    name = "Bar"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        categories = [str(c) for c in p.get("categories", p.get("x", []))]
        orientation = str(p.get("orientation", "v")).strip().lower()
        waterfall = bool(p.get("waterfall", False))
        use_hatch = bool(p.get("use_hatch", False))
        enforce_zero = bool(p.get("enforce_zero_baseline", True))
        value_labels = bool(p.get("value_labels", False))
        value_fmt = str(p.get("value_fmt", "{:.2f}"))
        palette = p.get("palette", "scifig_v1")
        colors = _palette_colors(palette)

        artists: dict[str, Any] = {"containers": [], "labels": []}

        if waterfall:
            vals = _to_1d(p["values"])
            n = vals.size
            if not categories:
                categories = [f"Step {i + 1}" for i in range(n)]
            is_total = list(p.get("is_total", [False] * n))
            starts = np.zeros(n, dtype=float)
            cum = 0.0
            for i in range(n):
                if is_total[i]:
                    starts[i] = 0.0
                    vals[i] = cum if vals[i] == 0 else vals[i]
                else:
                    starts[i] = cum
                    cum += vals[i]
            pos_color = p.get("pos_color", colors[2] if len(colors) > 2 else "#1B8A6B")
            neg_color = p.get("neg_color", colors[1] if len(colors) > 1 else "#B84F0B")
            tot_color = p.get("total_color", colors[0])
            bar_cols = [
                tot_color if is_total[i] else (pos_color if vals[i] >= 0 else neg_color)
                for i in range(n)
            ]
            x_idx = np.arange(n, dtype=float)
            width = float(p.get("width", 0.58))
            cont = ax.bar(
                x_idx,
                vals,
                bottom=starts,
                width=width,
                color=bar_cols,
                edgecolor="#2B3440",
                linewidth=0.6,
                zorder=2.5,
            )
            artists["containers"].append(cont)
            # Cumulative connector hairlines
            for i in range(n - 1):
                lvl = starts[i] + vals[i]
                ax.plot(
                    [x_idx[i] + width / 2.0, x_idx[i + 1] - width / 2.0],
                    [lvl, lvl],
                    color="#7B8794",
                    linestyle=":",
                    lw=0.8,
                    zorder=2.0,
                )
            ax.set_xticks(x_idx)
            ax.set_xticklabels(categories)
            if value_labels:
                for i in range(n):
                    top = starts[i] + vals[i]
                    va = "bottom" if vals[i] >= 0 else "top"
                    ax.text(
                        x_idx[i],
                        top,
                        value_fmt.format(vals[i]),
                        ha="center",
                        va=va,
                        fontsize=7.5,
                    )
            if enforce_zero:
                y0, y1 = ax.get_ylim()
                ax.set_ylim(min(0.0, y0), max(0.0, y1))
            self.last_artists = artists
            return artists

        # Standard / grouped bar
        series_in = p.get("series")
        series_list: list[dict[str, Any]] = []
        if series_in is not None:
            if isinstance(series_in, Mapping):
                for k, v in series_in.items():
                    if isinstance(v, Mapping):
                        item = dict(v)
                        item.setdefault("label", str(k))
                    else:
                        item = {"values": v, "label": str(k)}
                    series_list.append(item)
            else:
                series_list = [dict(s) for s in series_in]
        else:
            series_list = [
                {
                    "values": p.get("values", p.get("y")),
                    "yerr": p.get("yerr"),
                    "ci_low": p.get("ci_low"),
                    "ci_high": p.get("ci_high"),
                    "label": p.get("label"),
                    "color": p.get("color"),
                    "semantic": p.get("semantic"),
                    "hatch": p.get("hatch"),
                }
            ]

        n_series = len(series_list)
        n_cats = _to_1d(series_list[0]["values"]).size
        if not categories:
            categories = [f"C{i + 1}" for i in range(n_cats)]

        base_pos = np.arange(n_cats, dtype=float)
        group_width = float(p.get("group_width", 0.76))
        bar_w = group_width / max(n_series, 1)
        capsize = float(p.get("capsize", 2.5))

        for s_idx, item in enumerate(series_list):
            vals = _to_1d(item["values"])
            offset = (s_idx - (n_series - 1) / 2.0) * bar_w
            pos = base_pos + offset

            st = _resolve_style(
                semantic=item.get("semantic"),
                color=item.get("color"),
                label=item.get("label"),
                index=s_idx,
                palette=palette,
            )
            hatch = item.get("hatch")
            if hatch is None and use_hatch:
                hatch = _DEFAULT_HATCHES[s_idx % len(_DEFAULT_HATCHES)]

            err_arg = item.get("yerr")
            if err_arg is None and item.get("ci_low") is not None and item.get("ci_high") is not None:
                lo = np.maximum(0.0, vals - _to_1d(item["ci_low"]))
                hi = np.maximum(0.0, _to_1d(item["ci_high"]) - vals)
                err_arg = np.vstack([lo, hi])

            err_kw = {"elinewidth": 0.9, "ecolor": "#2B3440", "capsize": capsize, "capthick": 0.8}
            bar_kw: dict[str, Any] = {
                "color": st["color"],
                "edgecolor": "#2B3440",
                "linewidth": 0.55,
                "label": st["label"],
                "zorder": 2.5,
                "error_kw": err_kw,
            }
            if hatch:
                bar_kw["hatch"] = hatch

            if orientation.startswith("h"):
                cont = ax.barh(pos, vals, height=bar_w * 0.92, xerr=err_arg, **bar_kw)
            else:
                cont = ax.bar(pos, vals, width=bar_w * 0.92, yerr=err_arg, **bar_kw)
            artists["containers"].append(cont)

            if value_labels:
                for i, v in enumerate(vals):
                    if not math.isfinite(float(v)):
                        continue
                    extra = 0.0
                    if err_arg is not None:
                        ea = np.asarray(err_arg, dtype=float)
                        extra = float(ea[1, i] if ea.ndim == 2 else ea[i])
                    if orientation.startswith("h"):
                        txt = ax.text(
                            v + extra,
                            pos[i],
                            " " + value_fmt.format(v),
                            va="center",
                            ha="left",
                            fontsize=7.3,
                        )
                    else:
                        txt = ax.text(
                            pos[i],
                            v + extra,
                            value_fmt.format(v),
                            va="bottom",
                            ha="center",
                            fontsize=7.3,
                        )
                    artists["labels"].append(txt)

        if orientation.startswith("h"):
            ax.set_yticks(base_pos)
            ax.set_yticklabels(categories)
            if enforce_zero:
                x0, x1 = ax.get_xlim()
                ax.set_xlim(min(0.0, x0), max(0.0, x1) * 1.08)
        else:
            ax.set_xticks(base_pos)
            ax.set_xticklabels(categories)
            if enforce_zero:
                y0, y1 = ax.get_ylim()
                ax.set_ylim(min(0.0, y0), max(0.0, y1) * 1.08)

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 4. Interval (forest plot, paired Gardner-Altman diff, dual-layer CI, exact table)
# ---------------------------------------------------------------------------
class Interval(BasePrimitive):
    """Forest plot, dual-layer CI (e.g. iid + block bootstrap), paired diff, and exact numeric table."""

    name = "Interval"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        mode = str(p.get("mode", "forest")).strip().lower()
        ref_value = p.get("ref_value", 0.0)
        palette = p.get("palette", "scifig_v1")
        colors = _palette_colors(palette)
        show_table = bool(p.get("show_table", True))
        table_fmt = str(p.get("table_fmt", "{est:+.2f} [{lo:+.2f}, {hi:+.2f}]"))

        artists: dict[str, Any] = {"points": [], "bars": [], "table_texts": []}

        if mode == "paired_diff":
            # Compute paired differences from a, b or use precomputed diffs
            if p.get("diffs") is not None:
                diffs = _finite_1d(p["diffs"])
            else:
                a = _to_1d(p["a"])
                b = _to_1d(p["b"])
                valid = np.isfinite(a) & np.isfinite(b)
                diffs = a[valid] - b[valid]
            est, lo, hi = paired_bootstrap_diff(
                diffs,
                np.zeros_like(diffs),
                n_resamples=int(p.get("n_resamples", 5000)),
                ci=float(p.get("ci", 0.95)),
                seed=int(p.get("seed", 42)),
            )
            rng = np.random.default_rng(int(p.get("seed", 42)))
            jitter = rng.uniform(-0.14, 0.14, size=diffs.size)
            accent = p.get("color", colors[0])
            ax.scatter(
                diffs,
                jitter,
                s=20,
                color=accent,
                alpha=0.55,
                edgecolors="white",
                linewidths=0.4,
                zorder=2.5,
                label="Paired diffs",
            )
            # Half-violin density of paired diffs above
            xs, ys = _safe_kde_grid(diffs, cut=0.0)
            if np.max(ys) > 0:
                ys_norm = ys / np.max(ys) * 0.35
                ax.fill_between(xs, 0.18, 0.18 + ys_norm, color=accent, alpha=0.22, linewidth=0)
                ax.plot(xs, 0.18 + ys_norm, color=accent, lw=1.0)
            excludes_ref = (ref_value is not None) and (lo > ref_value or hi < ref_value)
            ax.plot([lo, hi], [-0.26, -0.26], color=accent, lw=2.2, zorder=3.5)
            ax.scatter(
                [est],
                [-0.26],
                s=46,
                facecolor=accent if excludes_ref else "white",
                edgecolor=accent,
                linewidths=1.4,
                zorder=4.0,
                label=p.get("label", f"Mean Δ = {est:+.2f} [{lo:+.2f}, {hi:+.2f}]"),
            )
            if ref_value is not None:
                ax.axvline(float(ref_value), color="#48596B", linestyle="--", lw=0.9, zorder=1.5)
            ax.set_yticks([-0.26, 0.0])
            ax.set_yticklabels(["95% CI", "Pairs"])
            ax.set_ylim(-0.48, 0.62)
            self.last_artists = {
                "estimate": est,
                "ci_low": lo,
                "ci_high": hi,
                "excludes_ref": excludes_ref,
            }
            return self.last_artists

        # Forest & dual_layer modes
        labels = [str(l) for l in p["labels"]]
        est = _to_1d(p["estimates"])
        ci_lo = _to_1d(p["ci_low"])
        ci_hi = _to_1d(p["ci_high"])
        outer_lo = _to_1d(p["outer_ci_low"]) if p.get("outer_ci_low") is not None else None
        outer_hi = _to_1d(p["outer_ci_high"]) if p.get("outer_ci_high") is not None else None

        n = est.size
        y_pos = np.arange(n, dtype=float)[::-1]  # top-to-bottom reading order

        if ref_value is not None:
            ax.axvline(float(ref_value), color="#48596B", linestyle="--", lw=0.9, zorder=1.5)

        sig_color = p.get("sig_color", colors[0])
        ns_color = p.get("nonsig_color", "#576373")
        outer_color = p.get("outer_color", colors[1] if len(colors) > 1 else "#B84F0B")
        row_colors = p.get("colors")

        for i in range(n):
            yi = y_pos[i]
            excludes_ref = (ref_value is not None) and (ci_lo[i] > ref_value or ci_hi[i] < ref_value)
            col = row_colors[i] if row_colors is not None else (sig_color if excludes_ref else ns_color)

            # Optional outer layer (e.g., circular block bootstrap CI)
            if outer_lo is not None and outer_hi is not None:
                o_ln = ax.plot(
                    [outer_lo[i], outer_hi[i]],
                    [yi, yi],
                    color=outer_color,
                    lw=1.15,
                    alpha=0.85,
                    zorder=2.4,
                    label=p.get("outer_label", "Block bootstrap 95% CI") if i == 0 else None,
                )[0]
                ax.plot(
                    [outer_lo[i], outer_lo[i]],
                    [yi - 0.14, yi + 0.14],
                    color=outer_color,
                    lw=1.0,
                    zorder=2.4,
                )
                ax.plot(
                    [outer_hi[i], outer_hi[i]],
                    [yi - 0.14, yi + 0.14],
                    color=outer_color,
                    lw=1.0,
                    zorder=2.4,
                )
                artists["bars"].append(o_ln)

            # Primary CI
            ln = ax.plot(
                [ci_lo[i], ci_hi[i]],
                [yi, yi],
                color=col,
                lw=2.0,
                zorder=3.0,
                label=p.get("inner_label") if (i == 0 and p.get("inner_label")) else None,
            )[0]
            artists["bars"].append(ln)

            # Filled vs hollow marker (filled => CI excludes ref_value)
            pt = ax.scatter(
                [est[i]],
                [yi],
                s=float(p.get("markersize", 38.0)),
                facecolor=col if excludes_ref else "white",
                edgecolor=col,
                linewidths=1.35,
                zorder=3.5,
            )
            artists["points"].append(pt)

        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels)

        all_lo = np.concatenate([ci_lo, outer_lo]) if outer_lo is not None else ci_lo
        all_hi = np.concatenate([ci_hi, outer_hi]) if outer_hi is not None else ci_hi
        xmin = float(np.nanmin(all_lo))
        xmax = float(np.nanmax(all_hi))
        if ref_value is not None:
            xmin = min(xmin, float(ref_value))
            xmax = max(xmax, float(ref_value))
        span = max(xmax - xmin, 1e-6)

        if show_table:
            formatted_rows = [
                table_fmt.format(est=est[i], lo=ci_lo[i], hi=ci_hi[i]) for i in range(n)
            ]
            max_chars = max((len(s) for s in formatted_rows), default=16)
            # Reserve generous non-overlapping right-hand table region
            table_pad = max(0.88, 0.042 * max_chars)
            table_x = xmax + 0.10 * span
            ax.set_xlim(xmin - 0.08 * span, xmax + (0.14 + table_pad) * span)
            table_hdr = p.get("table_header", "Est. [95% CI]")
            if table_hdr:
                ax.set_ylim(-0.6, n - 0.02)
                ax.text(
                    table_x,
                    n - 0.32,
                    table_hdr,
                    ha="left",
                    va="bottom",
                    fontsize=float(p.get("table_fontsize", 7.0)),
                    fontweight="bold",
                    family="monospace",
                    color="#2B3440",
                )
            else:
                ax.set_ylim(-0.6, n - 0.4)
            for i, txt_str in enumerate(formatted_rows):
                t = ax.text(
                    table_x,
                    y_pos[i],
                    txt_str,
                    ha="left",
                    va="center",
                    fontsize=float(p.get("table_fontsize", 7.0)),
                    family="monospace",
                    color="#2B3440",
                )
                artists["table_texts"].append(t)
        else:
            ax.set_ylim(-0.6, n - 0.4)
            ax.set_xlim(xmin - 0.08 * span, xmax + 0.08 * span)

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 5. Distribution (raincloud, boxplot+jitter, violin cut=0, beeswarm, ridgeline, quantile dotplot)
# ---------------------------------------------------------------------------
class Distribution(BasePrimitive):
    """Distribution primitive: raincloud, boxplot_jitter, violin (cut=0), beeswarm, ridgeline, quantile_dotplot."""

    name = "Distribution"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        kind = str(p.get("kind", "raincloud")).strip().lower()
        orientation = str(p.get("orientation", "v")).strip().lower()
        palette = p.get("palette", "scifig_v1")
        colors = _palette_colors(palette)
        seed = int(p.get("seed", 42))
        rng = np.random.default_rng(seed)

        names, arrays = _normalize_grouped_samples(
            p.get("data", p.get("values")),
            labels=p.get("labels"),
            value_col=p.get("value_col"),
            group_col=p.get("group_col"),
        )
        n_groups = len(arrays)
        positions = np.arange(n_groups, dtype=float)
        artists: dict[str, Any] = {"kind": kind, "groups": names}

        if kind == "ridgeline":
            overlap = float(p.get("overlap", 0.55))
            global_min = min(float(np.min(a)) for a in arrays if a.size)
            global_max = max(float(np.max(a)) for a in arrays if a.size)
            xs = np.linspace(global_min, global_max, 200)
            step = 1.0 - overlap * 0.45
            yticks = []
            for idx, (name, arr) in enumerate(zip(names, arrays)):
                base_y = (n_groups - 1 - idx) * step
                yticks.append(base_y)
                if arr.size == 0:
                    continue
                gx, gy = _safe_kde_grid(arr, cut=0.0)
                gy_interp = np.interp(xs, gx, gy, left=0.0, right=0.0)
                ymax = float(np.max(gy_interp))
                height = (gy_interp / ymax * 0.85) if ymax > 0 else gy_interp
                col = colors[idx % len(colors)]
                ax.fill_between(xs, base_y, base_y + height, color=col, alpha=0.55, zorder=2.0 + idx * 0.2)
                ax.plot(xs, base_y + height, color=col, lw=1.2, zorder=2.1 + idx * 0.2)
                ax.plot([global_min, global_max], [base_y, base_y], color="white", lw=1.0, zorder=2.15 + idx * 0.2)
                med = float(np.median(arr))
                med_h = float(np.interp(med, xs, height))
                ax.plot([med, med], [base_y, base_y + med_h], color="#2B3440", lw=1.0, linestyle="--", zorder=2.2 + idx * 0.2)
            ax.set_yticks(yticks)
            ax.set_yticklabels(names)
            self.last_artists = artists
            return artists

        if kind == "quantile_dotplot":
            n_dots = int(p.get("n_dots", 20))
            n_bins = int(p.get("n_bins", max(6, int(round(math.sqrt(n_dots) * 2.2)))))
            probs = (np.arange(n_dots, dtype=float) + 0.5) / float(n_dots)
            for idx, (name, arr) in enumerate(zip(names, arrays)):
                if arr.size == 0:
                    continue
                col = colors[idx % len(colors)]
                qvals = np.quantile(arr, probs)
                lo, hi = float(np.min(qvals)), float(np.max(qvals))
                span = max(hi - lo, 1e-9)
                bin_idx = np.floor((qvals - lo) / span * (n_bins - 1e-6)).astype(int)
                bin_centers = lo + (np.arange(n_bins) + 0.5) / n_bins * span
                counts: dict[int, int] = {}
                xs_d, ys_d = [], []
                for b in bin_idx:
                    c = counts.get(int(b), 0)
                    counts[int(b)] = c + 1
                    if orientation.startswith("h"):
                        xs_d.append(bin_centers[int(b)])
                        ys_d.append(positions[idx] + c * 0.085)
                    else:
                        xs_d.append(positions[idx] + (c - 0.5) * 0.055)
                        ys_d.append(bin_centers[int(b)])
                ax.scatter(
                    xs_d,
                    ys_d,
                    s=float(p.get("dot_size", 26.0)),
                    color=col,
                    edgecolors="white",
                    linewidths=0.45,
                    alpha=0.9,
                    zorder=3.0,
                    label=name if n_groups > 1 else None,
                )
            if orientation.startswith("h"):
                ax.set_yticks(positions)
                ax.set_yticklabels(names)
            else:
                ax.set_xticks(positions)
                ax.set_xticklabels(names)
            self.last_artists = artists
            return artists

        for idx, (name, arr) in enumerate(zip(names, arrays)):
            if arr.size == 0:
                continue
            pos = positions[idx]
            col = colors[idx % len(colors)]
            q25, med, q75 = (float(v) for v in np.percentile(arr, [25.0, 50.0, 75.0]))
            est_m, ci_lo, ci_hi = bootstrap_ci(arr, np.mean, n_resamples=1000, seed=seed + idx)

            if kind == "raincloud":
                # Half-KDE on right/top (+), jittered raw points on left/bottom (-), box/CI on center
                gx, gy = _safe_kde_grid(arr, cut=0.0)
                gy_s = (gy / max(float(np.max(gy)), 1e-12)) * 0.32
                jit = rng.uniform(-0.28, -0.09, size=arr.size)
                if orientation.startswith("h"):
                    ax.fill_between(gx, pos + 0.05, pos + 0.05 + gy_s, color=col, alpha=0.35, linewidth=0)
                    ax.plot(gx, pos + 0.05 + gy_s, color=col, lw=1.1)
                    ax.scatter(arr, pos + jit, s=14, color=col, alpha=0.55, edgecolors="white", linewidths=0.3, zorder=2.5)
                    ax.plot([q25, q75], [pos, pos], color="#2B3440", lw=3.2, solid_capstyle="round", zorder=3.5)
                    ax.scatter([med], [pos], s=26, color="white", edgecolor="#2B3440", lw=1.0, zorder=4.0)
                    ax.plot([ci_lo, ci_hi], [pos - 0.05, pos - 0.05], color=col, lw=1.4, zorder=3.6)
                else:
                    ax.fill_betweenx(gx, pos + 0.05, pos + 0.05 + gy_s, color=col, alpha=0.35, linewidth=0)
                    ax.plot(pos + 0.05 + gy_s, gx, color=col, lw=1.1)
                    ax.scatter(pos + jit, arr, s=14, color=col, alpha=0.55, edgecolors="white", linewidths=0.3, zorder=2.5)
                    ax.plot([pos, pos], [q25, q75], color="#2B3440", lw=3.2, solid_capstyle="round", zorder=3.5)
                    ax.scatter([pos], [med], s=26, color="white", edgecolor="#2B3440", lw=1.0, zorder=4.0)
                    ax.plot([pos - 0.05, pos - 0.05], [ci_lo, ci_hi], color=col, lw=1.4, zorder=3.6)

            elif kind in ("boxplot_jitter", "boxplot"):
                bp = ax.boxplot(
                    [arr],
                    positions=[pos],
                    widths=0.36,
                    vert=not orientation.startswith("h"),
                    showfliers=False,
                    patch_artist=True,
                    boxprops={"facecolor": col, "alpha": 0.25, "edgecolor": col, "linewidth": 1.1},
                    medianprops={"color": "#2B3440", "linewidth": 1.6},
                    whiskerprops={"color": col, "linewidth": 1.0},
                    capprops={"color": col, "linewidth": 1.0},
                )
                jit = rng.uniform(-0.14, 0.14, size=arr.size)
                if orientation.startswith("h"):
                    ax.scatter(arr, pos + jit, s=15, color=col, alpha=0.65, edgecolors="white", linewidths=0.35, zorder=3.0)
                else:
                    ax.scatter(pos + jit, arr, s=15, color=col, alpha=0.65, edgecolors="white", linewidths=0.35, zorder=3.0)
                artists.setdefault("boxplots", []).append(bp)

            elif kind == "violin":
                # Strictly clipped to observed data range (cut=0)
                gx, gy = _safe_kde_grid(arr, cut=0.0)
                gy_s = (gy / max(float(np.max(gy)), 1e-12)) * 0.34
                if orientation.startswith("h"):
                    ax.fill_between(gx, pos - gy_s, pos + gy_s, color=col, alpha=0.38, edgecolor=col, lw=1.0)
                    ax.plot([q25, q75], [pos, pos], color="#2B3440", lw=3.0, solid_capstyle="round", zorder=3.5)
                    ax.scatter([med], [pos], s=24, color="white", edgecolor="#2B3440", lw=1.0, zorder=4.0)
                else:
                    ax.fill_betweenx(gx, pos - gy_s, pos + gy_s, color=col, alpha=0.38, edgecolor=col, lw=1.0)
                    ax.plot([pos, pos], [q25, q75], color="#2B3440", lw=3.0, solid_capstyle="round", zorder=3.5)
                    ax.scatter([pos], [med], s=24, color="white", edgecolor="#2B3440", lw=1.0, zorder=4.0)

            elif kind == "beeswarm":
                sorted_v = np.sort(arr)
                span = max(float(sorted_v[-1] - sorted_v[0]), 1e-9)
                dy = span * 0.045
                dx_step = 0.045
                offsets = np.zeros(sorted_v.size, dtype=float)
                placed: list[tuple[float, float]] = []
                for i, val in enumerate(sorted_v):
                    cand = 0.0
                    step_idx = 0
                    while any(abs(val - pv) < dy and abs(cand - po) < dx_step * 0.95 for pv, po in placed):
                        step_idx += 1
                        sign = 1.0 if (step_idx % 2 == 1) else -1.0
                        cand = sign * ((step_idx + 1) // 2) * dx_step
                        if abs(cand) > 0.34:
                            break
                    offsets[i] = cand
                    placed.append((float(val), cand))
                if orientation.startswith("h"):
                    ax.scatter(sorted_v, pos + offsets, s=18, color=col, alpha=0.75, edgecolors="white", linewidths=0.35, zorder=2.5)
                    ax.plot([med, med], [pos - 0.25, pos + 0.25], color="#2B3440", lw=1.8, zorder=3.5)
                else:
                    ax.scatter(pos + offsets, sorted_v, s=18, color=col, alpha=0.75, edgecolors="white", linewidths=0.35, zorder=2.5)
                    ax.plot([pos - 0.25, pos + 0.25], [med, med], color="#2B3440", lw=1.8, zorder=3.5)
            else:
                raise ValueError(
                    f"Unknown Distribution kind={kind!r}. Choose from "
                    "'raincloud', 'boxplot_jitter', 'violin', 'beeswarm', 'ridgeline', 'quantile_dotplot'."
                )

        if orientation.startswith("h"):
            ax.set_yticks(positions)
            ax.set_yticklabels(names)
            ax.set_ylim(-0.55, n_groups - 0.45)
        else:
            ax.set_xticks(positions)
            ax.set_xticklabels(names)
            ax.set_xlim(-0.55, n_groups - 0.45)

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 6. Density (KDE overlay, ECDF with P50/P95, hist+KDE, tail-exceedance)
# ---------------------------------------------------------------------------
class Density(BasePrimitive):
    """Density & cumulative primitive: kde, ecdf (with P50/P95), hist_kde, tail_exceedance."""

    name = "Density"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        kind = str(p.get("kind", "kde")).strip().lower()
        palette = p.get("palette", "scifig_v1")
        colors = _palette_colors(palette)

        names, arrays = _normalize_grouped_samples(
            p.get("data", p.get("values")),
            labels=p.get("labels"),
            value_col=p.get("value_col"),
            group_col=p.get("group_col"),
        )
        artists: dict[str, Any] = {"curves": [], "kind": kind}

        if kind == "ecdf":
            quantiles = tuple(p.get("quantiles", (0.50, 0.95)))
            for idx, (name, arr) in enumerate(zip(names, arrays)):
                if arr.size == 0:
                    continue
                col = colors[idx % len(colors)]
                ls = _DEFAULT_LINESTYLES[idx % len(_DEFAULT_LINESTYLES)]
                xs, ys = ecdf_xy(arr)
                (ln,) = ax.step(xs, ys, where="post", color=col, linestyle=ls, lw=1.5, label=name, zorder=3.0)
                artists["curves"].append(ln)
                if idx == 0 or bool(p.get("all_quantile_lines", False)):
                    for q in quantiles:
                        qv = float(np.quantile(arr, q))
                        ax.axhline(q, color="#9AA5B1", linestyle=":", lw=0.75, zorder=1.5)
                        ax.axvline(qv, color=col, linestyle="--", lw=0.8, alpha=0.7, zorder=1.8)
                        ax.scatter([qv], [q], s=22, color=col, zorder=3.5)
                        ax.text(
                            qv,
                            min(0.98, q + 0.03),
                            f" P{int(round(q * 100))}={qv:.2g}",
                            fontsize=7.0,
                            color=col,
                            ha="left",
                            va="bottom",
                        )
            ax.set_ylim(0.0, 1.04)
            self.last_artists = artists
            return artists

        if kind == "tail_exceedance":
            arr = arrays[0]
            col = p.get("color", colors[0])
            tail_col = p.get("tail_color", colors[1] if len(colors) > 1 else "#B84F0B")
            direction = str(p.get("tail", "right")).strip().lower()
            threshold = p.get("threshold")
            if threshold is None:
                threshold = float(np.quantile(arr, 0.90 if direction == "right" else 0.10))
            threshold = float(threshold)

            gx, gy = _safe_kde_grid(arr, cut=0.0)
            ax.fill_between(gx, 0.0, gy, color=col, alpha=0.18, linewidth=0)
            (ln,) = ax.plot(gx, gy, color=col, lw=1.5, label=names[0], zorder=3.0)
            if direction == "left":
                tmask = gx <= threshold
                prob = float(np.mean(arr <= threshold))
                lbl = f"P(X ≤ {threshold:.2g}) = {prob:.1%}"
            else:
                tmask = gx >= threshold
                prob = float(np.mean(arr >= threshold))
                lbl = f"P(X ≥ {threshold:.2g}) = {prob:.1%}"
            ax.fill_between(gx[tmask], 0.0, gy[tmask], color=tail_col, alpha=0.45, label=lbl, zorder=2.5)
            ax.axvline(threshold, color=tail_col, linestyle="--", lw=1.0, zorder=3.2)
            artists["curves"].append(ln)
            artists["exceedance_prob"] = prob
            self.last_artists = artists
            return artists

        # kde or hist_kde
        bins = p.get("bins", "auto")
        cut = float(p.get("cut", 0.0))
        for idx, (name, arr) in enumerate(zip(names, arrays)):
            if arr.size == 0:
                continue
            col = colors[idx % len(colors)]
            ls = _DEFAULT_LINESTYLES[idx % len(_DEFAULT_LINESTYLES)]
            if kind == "hist_kde":
                ax.hist(
                    arr,
                    bins=bins,
                    density=True,
                    color=col,
                    alpha=0.25,
                    edgecolor="white",
                    linewidth=0.45,
                    zorder=2.0,
                )
            gx, gy = _safe_kde_grid(arr, cut=cut)
            if kind == "kde" and bool(p.get("fill", True)):
                ax.fill_between(gx, 0.0, gy, color=col, alpha=0.16, linewidth=0, zorder=2.0)
            (ln,) = ax.plot(gx, gy, color=col, linestyle=ls, lw=1.5, label=name, zorder=3.0)
            artists["curves"].append(ln)
            if bool(p.get("show_median", False)):
                ax.axvline(float(np.median(arr)), color=col, linestyle=":", lw=0.9, zorder=2.5)

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 7. Heatmap (correlation lower-tri, confusion matrix, 2D param grid, adaptive contrast)
# ---------------------------------------------------------------------------
class Heatmap(BasePrimitive):
    """Heatmap primitive: matrix, correlation (lower-tri), confusion (% + count), param_grid (best cell)."""

    name = "Heatmap"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        mode = str(p.get("mode", "matrix")).strip().lower()
        mat_in = p.get("matrix", p.get("data"))
        if isinstance(mat_in, pd.DataFrame):
            xlabels = p.get("xlabels", [str(c) for c in mat_in.columns])
            ylabels = p.get("ylabels", [str(i) for i in mat_in.index])
            mat = mat_in.to_numpy(dtype=float)
        else:
            mat = np.asarray(mat_in, dtype=float)
            xlabels = p.get("xlabels")
            ylabels = p.get("ylabels")

        nrows, ncols = mat.shape
        display_mat = mat.copy()
        annot_texts: list[list[Optional[str]]] = [[None] * ncols for _ in range(nrows)]
        annotate = bool(p.get("annotate", True))
        fmt = p.get("fmt", "{:.2f}")

        if mode == "correlation":
            cmap = _resolve_cmap(p.get("cmap", "vik"), kind="diverging")
            vmin = float(p.get("vmin", -1.0))
            vmax = float(p.get("vmax", 1.0))
            lower_tri = bool(p.get("lower_triangle", True))
            if lower_tri:
                mask = np.triu(np.ones_like(display_mat, dtype=bool), k=1)
                display_mat = np.ma.array(display_mat, mask=mask)
            for i in range(nrows):
                for j in range(ncols):
                    if lower_tri and j > i:
                        continue
                    if np.isfinite(mat[i, j]):
                        annot_texts[i][j] = fmt.format(mat[i, j])
        elif mode == "confusion":
            cmap = _resolve_cmap(p.get("cmap", "davos"), kind="sequential")
            row_sums = np.maximum(mat.sum(axis=1, keepdims=True), 1e-12)
            norm_mat = mat / row_sums * 100.0
            display_mat = norm_mat
            vmin = float(p.get("vmin", 0.0))
            vmax = float(p.get("vmax", 100.0))
            for i in range(nrows):
                for j in range(ncols):
                    annot_texts[i][j] = f"{norm_mat[i, j]:.1f}%\n({int(round(mat[i, j]))})"
        else:
            kind_cmap = "diverging" if p.get("center") is not None else "sequential"
            default_cmap = "vik" if kind_cmap == "diverging" else "batlow"
            cmap = _resolve_cmap(p.get("cmap", default_cmap), kind=kind_cmap)
            finite_vals = mat[np.isfinite(mat)]
            if p.get("center") is not None and finite_vals.size:
                c0 = float(p["center"])
                rad = max(float(np.max(np.abs(finite_vals - c0))), 1e-9)
                vmin = float(p.get("vmin", c0 - rad))
                vmax = float(p.get("vmax", c0 + rad))
            else:
                vmin = float(p.get("vmin", np.min(finite_vals) if finite_vals.size else 0.0))
                vmax = float(p.get("vmax", np.max(finite_vals) if finite_vals.size else 1.0))
            for i in range(nrows):
                for j in range(ncols):
                    if np.isfinite(mat[i, j]):
                        annot_texts[i][j] = fmt.format(mat[i, j])

        im = ax.imshow(
            display_mat,
            cmap=cmap,
            vmin=vmin,
            vmax=vmax,
            aspect=p.get("aspect", "auto"),
            interpolation="nearest",
        )
        ax.grid(False)
        self.last_mappable = im

        # Subtle cell gridlines
        ax.set_xticks(np.arange(ncols))
        ax.set_yticks(np.arange(nrows))
        if xlabels is not None:
            ax.set_xticklabels([str(x) for x in xlabels], rotation=float(p.get("xtick_rotation", 0)))
        if ylabels is not None:
            ax.set_yticklabels([str(y) for y in ylabels])

        # Adaptive text contrast
        text_artists = []
        if annotate:
            norm = im.norm
            fontsize = float(p.get("annot_fontsize", 7.2))
            for i in range(nrows):
                for j in range(ncols):
                    txt = annot_texts[i][j]
                    if txt is None:
                        continue
                    cell_val = float(display_mat[i, j]) if not np.ma.is_masked(display_mat[i, j]) else 0.0
                    rgba = im.cmap(norm(cell_val))
                    tcol = _adaptive_text_color(rgba)
                    t = ax.text(
                        j,
                        i,
                        txt,
                        ha="center",
                        va="center",
                        color=tcol,
                        fontsize=fontsize,
                        fontweight="normal",
                    )
                    text_artists.append(t)

        # Best cell highlight for param_grid
        best_pos = None
        if mode == "param_grid" or p.get("highlight_best"):
            best_mode = str(p.get("best", p.get("highlight_best", "max"))).strip().lower()
            valid_mask = np.isfinite(mat)
            if np.any(valid_mask):
                if best_mode == "min":
                    flat_idx = int(np.nanargmin(mat))
                else:
                    flat_idx = int(np.nanargmax(mat))
                bi, bj = divmod(flat_idx, ncols)
                best_pos = (bi, bj)
                rect = mpatches.Rectangle(
                    (bj - 0.5, bi - 0.5),
                    1.0,
                    1.0,
                    fill=False,
                    edgecolor=p.get("best_edgecolor", "#B84F0B"),
                    linewidth=2.0,
                    zorder=5.0,
                )
                ax.add_patch(rect)

        cbar = None
        if bool(p.get("colorbar", False)):
            cbar = ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            if p.get("cbar_label"):
                cbar.set_label(str(p["cbar_label"]))

        self.last_artists = {
            "mappable": im,
            "texts": text_artists,
            "best_cell": best_pos,
            "colorbar": cbar,
        }
        return self.last_artists


# ---------------------------------------------------------------------------
# 8. Contour
# ---------------------------------------------------------------------------
class Contour(BasePrimitive):
    """Filled contour + labeled isolines + optional extremum marker."""

    name = "Contour"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        X = np.asarray(p["X"], dtype=float)
        Y = np.asarray(p["Y"], dtype=float)
        Z = np.asarray(p["Z"], dtype=float)
        levels = p.get("levels", 12)
        cmap = _resolve_cmap(p.get("cmap", "batlow"), kind="sequential")

        cf = ax.contourf(X, Y, Z, levels=levels, cmap=cmap, alpha=float(p.get("alpha", 0.92)), zorder=1.5)
        self.last_mappable = cf

        line_levels = p.get("line_levels", 6)
        cs = ax.contour(
            X,
            Y,
            Z,
            levels=line_levels,
            colors=p.get("line_color", "#1F2933"),
            linewidths=float(p.get("lw", 0.65)),
            alpha=0.75,
            zorder=2.5,
        )
        if bool(p.get("label_isolines", True)):
            ax.clabel(cs, inline=True, fontsize=float(p.get("clabel_fontsize", 6.8)), fmt=p.get("fmt", "%.2g"))

        extrema: dict[str, Any] = {}
        mark_ext = p.get("mark_extremum")
        if mark_ext:
            mode = str(mark_ext).strip().lower()
            if mode in ("min", "both"):
                idx = np.unravel_index(int(np.nanargmin(Z)), Z.shape)
                ax.scatter([X[idx]], [Y[idx]], marker="*", s=75, color="#FFFFFF", edgecolor="#111111", lw=0.8, zorder=4.0, label="Min")
                extrema["min"] = (float(X[idx]), float(Y[idx]), float(Z[idx]))
            if mode in ("max", "both"):
                idx = np.unravel_index(int(np.nanargmax(Z)), Z.shape)
                ax.scatter([X[idx]], [Y[idx]], marker="P", s=65, color="#B84F0B", edgecolor="white", lw=0.8, zorder=4.0, label="Max")
                extrema["max"] = (float(X[idx]), float(Y[idx]), float(Z[idx]))

        cbar = None
        if bool(p.get("colorbar", False)):
            cbar = ax.figure.colorbar(cf, ax=ax, fraction=0.046, pad=0.04)
            if p.get("cbar_label"):
                cbar.set_label(str(p["cbar_label"]))

        self.last_artists = {"mappable": cf, "contourf": cf, "contour": cs, "extrema": extrema, "colorbar": cbar}
        return self.last_artists


# ---------------------------------------------------------------------------
# 9. Trajectory (2D equal-aspect truth/obs/estimates + chi2 covariance ellipses + arrows)
# ---------------------------------------------------------------------------
class Trajectory(BasePrimitive):
    """Equal-aspect 2D trajectory with semantic filter styles, chi2 covariance ellipses, and directional arrows."""

    name = "Trajectory"

    @staticmethod
    def _add_cov_ellipse(
        ax: mpl.axes.Axes,
        cx: float,
        cy: float,
        cov: np.ndarray,
        conf: float = 0.95,
        color: str = "#09699E",
        alpha: float = 0.16,
        lw: float = 0.9,
    ) -> mpatches.Ellipse:
        cov2 = np.asarray(cov, dtype=float)
        if cov2.shape != (2, 2):
            raise ValueError(f"2D covariance matrix must have shape (2, 2), got {cov2.shape}.")
        eigvals, eigvecs = np.linalg.eigh(cov2)
        order = np.argsort(eigvals)[::-1]
        eigvals = np.maximum(eigvals[order], 0.0)
        eigvecs = eigvecs[:, order]
        scale = math.sqrt(float(_scipy_stats.chi2.ppf(conf, df=2)))
        width = 2.0 * scale * math.sqrt(float(eigvals[0]))
        height = 2.0 * scale * math.sqrt(float(eigvals[1]))
        angle = math.degrees(math.atan2(float(eigvecs[1, 0]), float(eigvecs[0, 0])))
        ell = mpatches.Ellipse(
            (cx, cy),
            width=width,
            height=height,
            angle=angle,
            facecolor=to_rgba(color, alpha),
            edgecolor=color,
            linewidth=lw,
            zorder=2.2,
        )
        ax.add_patch(ell)
        return ell

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        palette = p.get("palette", "scifig_v1")
        artists: dict[str, Any] = {"lines": [], "ellipses": [], "arrows": []}

        # Observations (noisy scatter)
        if p.get("obs_x") is not None and p.get("obs_y") is not None:
            st = _resolve_style(semantic="observation", palette=palette)
            ax.scatter(
                _to_1d(p["obs_x"]),
                _to_1d(p["obs_y"]),
                s=float(p.get("obs_size", 10.0)),
                color=st["color"],
                alpha=float(st.get("alpha", 0.55)),
                label=p.get("obs_label", st["label"]),
                zorder=1.8,
            )

        # Truth curve
        if p.get("truth_x") is not None and p.get("truth_y") is not None:
            tx, ty = _to_1d(p["truth_x"]), _to_1d(p["truth_y"])
            st = _resolve_style(semantic="truth", palette=palette)
            (ln,) = ax.plot(tx, ty, color=st["color"], linestyle=st["linestyle"], lw=st["lw"], label=p.get("truth_label", st["label"]), zorder=3.5)
            artists["lines"].append(ln)
            if bool(p.get("show_start_end", True)) and tx.size >= 2:
                ax.scatter([tx[0]], [ty[0]], marker="o", s=34, color="#1B8A6B", edgecolor="white", lw=0.6, zorder=4.2, label="Start")
                ax.scatter([tx[-1]], [ty[-1]], marker="s", s=34, color="#B03060", edgecolor="white", lw=0.6, zorder=4.2, label="End")
            if bool(p.get("show_direction", True)) and tx.size >= 6:
                n_arrows = int(p.get("n_arrows", 3))
                idxs = np.linspace(tx.size // (n_arrows + 1), tx.size - 2, n_arrows, dtype=int)
                for ii in idxs:
                    arr = ax.annotate(
                        "",
                        xy=(tx[ii + 1], ty[ii + 1]),
                        xytext=(tx[ii], ty[ii]),
                        arrowprops={"arrowstyle": "-|>", "color": st["color"], "lw": 1.0, "mutation_scale": 9},
                        zorder=3.8,
                    )
                    artists["arrows"].append(arr)

        # Estimated trajectories
        estimates = p.get("estimates", {})
        if isinstance(estimates, Mapping):
            est_items = [(k, v) for k, v in estimates.items()]
        else:
            est_items = [(item.get("label", f"Est {i + 1}"), item) for i, item in enumerate(estimates)]

        for idx, (name, item) in enumerate(est_items):
            ex, ey = _to_1d(item["x"]), _to_1d(item["y"])
            st = _resolve_style(
                semantic=item.get("semantic", str(name)),
                color=item.get("color"),
                linestyle=item.get("linestyle"),
                lw=item.get("lw"),
                label=item.get("label", str(name)),
                index=idx,
                palette=palette,
            )
            (ln,) = ax.plot(ex, ey, color=st["color"], linestyle=st["linestyle"], lw=st["lw"], label=st["label"], zorder=3.0 + idx * 0.05)
            artists["lines"].append(ln)

        # 2D covariance ellipses: list of (cx, cy, cov2x2[, color]) or dicts
        conf = float(p.get("ellipse_conf", 0.95))
        for cov_spec in p.get("covariances", []):
            if isinstance(cov_spec, Mapping):
                cx, cy = float(cov_spec["x"]), float(cov_spec["y"])
                cov_m = np.asarray(cov_spec["cov"], dtype=float)
                col = cov_spec.get("color", "#09699E")
                c_conf = float(cov_spec.get("conf", conf))
            else:
                cx, cy, cov_m = float(cov_spec[0]), float(cov_spec[1]), np.asarray(cov_spec[2], dtype=float)
                col = cov_spec[3] if len(cov_spec) > 3 else "#09699E"
                c_conf = conf
            artists["ellipses"].append(self._add_cov_ellipse(ax, cx, cy, cov_m, conf=c_conf, color=col))

        if bool(p.get("equal_aspect", True)):
            ax.set_aspect("equal", adjustable=str(p.get("adjustable", "datalim")))

        if p.get("zoom_xlim") is not None and p.get("zoom_ylim") is not None:
            artists["inset"] = Inset(
                bounds=p.get("inset_bounds", [0.58, 0.08, 0.38, 0.38]),
                xlim=p["zoom_xlim"],
                ylim=p["zoom_ylim"],
                replay_parent=True,
            ).draw(ax)

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 10. Reference (zero lines, thresholds, event spans, causal cutoff wall, diagonal/scaling)
# ---------------------------------------------------------------------------
class Reference(BasePrimitive):
    """Reference lines, shaded event spans, causal cutoff walls, and diagonal/scaling curves."""

    name = "Reference"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        kind = str(p.get("kind", "zero_h")).strip().lower()
        color = p.get("color", "#48596B")
        lw = float(p.get("lw", 0.9))
        ls = p.get("linestyle", "--")
        label = p.get("label")
        text = p.get("text")
        artist: Any = None

        if kind in ("zero_h", "zero_horizontal"):
            artist = add_zero_line(ax, orientation="h", color=color, lw=lw)
        elif kind in ("zero_v", "zero_vertical"):
            artist = add_zero_line(ax, orientation="v", color=color, lw=lw)
        elif kind == "hline":
            y = float(p["y"])
            artist = ax.axhline(y, color=color, linestyle=ls, lw=lw, label=label, zorder=1.6)
            if text:
                x0, x1 = ax.get_xlim()
                ax.text(x1, y, f" {text}", va="bottom", ha="right", fontsize=7.2, color=color)
        elif kind == "vline":
            x = float(p["x"])
            artist = ax.axvline(x, color=color, linestyle=ls, lw=lw, label=label, zorder=1.6)
            if text:
                y0, y1 = ax.get_ylim()
                ax.text(x, y1, f" {text}", va="top", ha="left", fontsize=7.2, color=color)
        elif kind == "vspan":
            x0, x1 = float(p["xmin"]), float(p["xmax"])
            artist = ax.axvspan(x0, x1, color=p.get("color", "#D9E2EC"), alpha=float(p.get("alpha", 0.35)), label=label, zorder=0.8)
            if text:
                y0, y1 = ax.get_ylim()
                ax.text(0.5 * (x0 + x1), y1 - 0.03 * (y1 - y0), str(text), ha="center", va="top", fontsize=7.0, color="#334E68")
        elif kind == "hspan":
            y0, y1 = float(p["ymin"]), float(p["ymax"])
            artist = ax.axhspan(y0, y1, color=p.get("color", "#D9E2EC"), alpha=float(p.get("alpha", 0.35)), label=label, zorder=0.8)
            if text:
                x0, x1 = ax.get_xlim()
                ax.text(x1 - 0.02 * (x1 - x0), 0.5 * (y0 + y1), str(text), ha="right", va="center", fontsize=7.0, color="#334E68")
        elif kind == "causal_wall":
            x = float(p["x"])
            wall_col = p.get("color", "#B03060")
            artist = ax.axvline(x, color=wall_col, linestyle="--", lw=1.25, zorder=3.0, label=label)
            x0, x1 = ax.get_xlim()
            if x1 > x:
                ax.axvspan(x, x1, color=wall_col, alpha=0.06, zorder=0.5)
            y0, y1 = ax.get_ylim()
            left_txt = p.get("left_label", "← Historical / Train")
            right_txt = p.get("right_label", "Forecast / Test →")
            pad = 0.02 * max(x1 - x0, 1e-9)
            ax.text(x - pad, y1 - 0.04 * (y1 - y0), left_txt, ha="right", va="top", fontsize=7.0, color="#48596B")
            ax.text(x + pad, y1 - 0.04 * (y1 - y0), right_txt, ha="left", va="top", fontsize=7.0, color=wall_col, fontweight="bold")
        elif kind == "diagonal":
            x0, x1 = ax.get_xlim()
            y0, y1 = ax.get_ylim()
            lo = min(x0, y0)
            hi = max(x1, y1)
            artist = ax.plot([lo, hi], [lo, hi], color=color, linestyle=ls, lw=lw, label=label or "y = x", zorder=1.5)[0]
        elif kind == "scaling":
            coeff = float(p.get("coeff", 1.0))
            power = float(p.get("power", 1.0))
            x0, x1 = ax.get_xlim()
            xs = np.linspace(max(x0, 1e-6) if power != int(power) else x0, x1, 100)
            artist = ax.plot(xs, coeff * (xs**power), color=color, linestyle=ls, lw=lw, label=label or f"$y \\propto x^{{{power}}}$", zorder=1.5)[0]
        else:
            raise ValueError(f"Unknown Reference kind={kind!r}.")

        self.last_artists = {"artist": artist, "kind": kind}
        return self.last_artists


# ---------------------------------------------------------------------------
# 11. Annotation (callout, direct_label, adjustText batch, stat_box)
# ---------------------------------------------------------------------------
class Annotation(BasePrimitive):
    """Annotations: hairline callout, direct label, adjustText non-overlapping batch, stat summary box."""

    name = "Annotation"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        kind = str(p.get("kind", "callout")).strip().lower()
        fontsize = float(p.get("fontsize", 7.6))
        color = p.get("color", "#2B3440")
        artists: dict[str, Any] = {"kind": kind, "texts": []}

        if kind == "callout":
            xy = tuple(p["xy"])
            xytext = tuple(p["xytext"])
            ann = ax.annotate(
                str(p["text"]),
                xy=xy,
                xytext=xytext,
                fontsize=fontsize,
                color=color,
                ha=p.get("ha", "left"),
                va=p.get("va", "center"),
                arrowprops={
                    "arrowstyle": p.get("arrowstyle", "-|>"),
                    "color": p.get("arrow_color", "#48596B"),
                    "lw": float(p.get("arrow_lw", 0.75)),
                    "shrinkA": 2,
                    "shrinkB": 3,
                    "connectionstyle": p.get("connectionstyle", "arc3,rad=0.12"),
                },
                bbox=p.get("bbox"),
                zorder=5.0,
            )
            artists["texts"].append(ann)

        elif kind == "direct_label":
            txt = ax.text(
                float(p["x"]),
                float(p["y"]),
                str(p["text"]),
                color=color,
                fontsize=fontsize,
                fontweight=p.get("fontweight", "bold"),
                ha=p.get("ha", "left"),
                va=p.get("va", "center"),
                zorder=5.0,
            )
            artists["texts"].append(txt)

        elif kind == "adjust_batch":
            items = p.get("items", [])
            text_objs = []
            xs, ys = [], []
            for item in items:
                xi, yi = float(item["x"]), float(item["y"])
                xs.append(xi)
                ys.append(yi)
                t = ax.text(
                    xi,
                    yi,
                    str(item["text"]),
                    fontsize=float(item.get("fontsize", fontsize)),
                    color=item.get("color", color),
                    zorder=5.0,
                )
                text_objs.append(t)
            if text_objs:
                try:
                    from adjustText import adjust_text

                    adjust_text(
                        text_objs,
                        x=xs,
                        y=ys,
                        ax=ax,
                        arrowprops={"arrowstyle": "-", "color": "#829AB1", "lw": 0.6},
                        expand=(1.15, 1.25),
                    )
                except Exception:
                    pass
            artists["texts"] = text_objs

        elif kind == "stat_box":
            lines = p.get("lines")
            if lines is None and p.get("stats") is not None:
                stats_map = p["stats"]
                lines = [f"{k}: {v}" for k, v in stats_map.items()]
            body = "\n".join(str(l) for l in (lines or [p.get("text", "")]))
            loc_map = {
                "upper right": (0.97, 0.96, "right", "top"),
                "upper left": (0.03, 0.96, "left", "top"),
                "lower right": (0.97, 0.04, "right", "bottom"),
                "lower left": (0.03, 0.04, "left", "bottom"),
            }
            loc = str(p.get("loc", "upper right")).strip().lower()
            rx, ry, ha, va = loc_map.get(loc, (0.97, 0.96, "right", "top"))
            txt = ax.text(
                rx,
                ry,
                body,
                transform=ax.transAxes,
                ha=ha,
                va=va,
                fontsize=float(p.get("fontsize", 7.2)),
                color="#1F2933",
                bbox={
                    "boxstyle": "round,pad=0.35",
                    "facecolor": "#F8FAFC",
                    "edgecolor": "#CBD2D9",
                    "linewidth": 0.7,
                    "alpha": 0.94,
                },
                zorder=5.5,
            )
            artists["texts"].append(txt)
        else:
            raise ValueError(f"Unknown Annotation kind={kind!r}.")

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# 12. Facet (small-multiples grid builder with shared axes & unified legend)
# ---------------------------------------------------------------------------
class Facet(BasePrimitive):
    """Small-multiples grid builder on a Figure or SubplotSpec with shared axes and single legend."""

    name = "Facet"

    def draw(self, target: Any, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        facets: list[tuple[str, Any]] = []
        raw_facets = p.get("facets", {})
        if isinstance(raw_facets, Mapping):
            facets = [(str(k), v) for k, v in raw_facets.items()]
        else:
            facets = [(str(item.get("title", f"F{i + 1}")), item) for i, item in enumerate(raw_facets)]

        n = len(facets)
        if n == 0:
            return {"axes": []}

        ncols = int(p.get("ncols", min(3, n)))
        nrows = int(p.get("nrows", math.ceil(n / ncols)))
        sharex = bool(p.get("sharex", True))
        sharey = bool(p.get("sharey", True))
        draw_fn: Optional[Callable[[mpl.axes.Axes, str, Any], Any]] = p.get("draw_fn")
        primitive_name = p.get("primitive")

        if isinstance(target, mpl.figure.Figure):
            gs = target.add_gridspec(nrows, ncols, wspace=float(p.get("wspace", 0.18)), hspace=float(p.get("hspace", 0.28)))
            fig = target
        elif isinstance(target, mpl.axes.Axes):
            fig = target.figure
            spec = target.get_subplotspec()
            target.set_visible(False)
            gs = spec.subgridspec(nrows, ncols, wspace=float(p.get("wspace", 0.18)), hspace=float(p.get("hspace", 0.28)))
        else:
            raise TypeError("Facet target must be a Matplotlib Figure or Axes.")

        axes: list[mpl.axes.Axes] = []
        first_ax = None
        for idx, (title, payload) in enumerate(facets):
            r, c = divmod(idx, ncols)
            kw: dict[str, Any] = {}
            if first_ax is not None:
                if sharex:
                    kw["sharex"] = first_ax
                if sharey:
                    kw["sharey"] = first_ax
            ax = fig.add_subplot(gs[r, c], **kw)
            if first_ax is None:
                first_ax = ax
            axes.append(ax)

            if callable(draw_fn):
                draw_fn(ax, title, payload)
            elif primitive_name:
                prim_cls = get_primitive(str(primitive_name))
                layer_kw = dict(payload) if isinstance(payload, Mapping) else {"values": payload}
                layer_kw.pop("title", None)
                prim_cls(**layer_kw).draw(ax)

            ax.set_title(title, fontsize=float(p.get("title_fontsize", 8.5)))
            apply_clean_grid(ax, axis="y")
            if sharex and r < nrows - 1 and (idx + ncols < n):
                ax.tick_params(labelbottom=False)
            if sharey and c > 0:
                ax.tick_params(labelleft=False)
            if p.get("xlabel") and (r == nrows - 1 or idx + ncols >= n):
                ax.set_xlabel(str(p["xlabel"]))
            if p.get("ylabel") and c == 0:
                ax.set_ylabel(str(p["ylabel"]))

        legend_obj = None
        if bool(p.get("unified_legend", True)):
            handles, labels = [], []
            seen: set[str] = set()
            for ax in axes:
                h, l = ax.get_legend_handles_labels()
                for hi, li in zip(h, l):
                    if li and not li.startswith("_") and li not in seen:
                        seen.add(li)
                        handles.append(hi)
                        labels.append(li)
            if handles:
                legend_obj = fig.legend(
                    handles,
                    labels,
                    loc=p.get("legend_loc", "upper center"),
                    bbox_to_anchor=p.get("legend_bbox", (0.5, 1.02)),
                    ncol=int(p.get("legend_ncol", min(len(labels), 5))),
                    frameon=False,
                )

        self.last_artists = {"axes": axes, "legend": legend_obj}
        return self.last_artists


# ---------------------------------------------------------------------------
# 13. Inset (zoomed inset axes with box & dual connectors)
# ---------------------------------------------------------------------------
class Inset(BasePrimitive):
    """Zoomed inset axes with crisp frame, dual connectors, and auto-fitted readable ticks."""

    name = "Inset"

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        bounds = list(p.get("bounds", [0.55, 0.52, 0.40, 0.40]))
        xlim = p.get("xlim")
        ylim = p.get("ylim")
        replay_parent = bool(p.get("replay_parent", True))
        layers = p.get("layers", [])

        axins = ax.inset_axes(bounds)
        axins.set_facecolor(p.get("facecolor", "#FFFFFF"))

        if replay_parent and not layers:
            for ln in ax.get_lines():
                axins.plot(
                    ln.get_xdata(),
                    ln.get_ydata(),
                    color=ln.get_color(),
                    linestyle=ln.get_linestyle(),
                    linewidth=ln.get_linewidth(),
                    marker=ln.get_marker(),
                    markevery=ln.get_markevery(),
                    markersize=max(2.5, ln.get_markersize() * 0.75),
                    alpha=ln.get_alpha(),
                )
            for col in ax.collections:
                offsets = col.get_offsets()
                if offsets is not None and len(offsets) > 0:
                    fc = col.get_facecolors()
                    color = fc[0] if len(fc) > 0 else "#576373"
                    axins.scatter(offsets[:, 0], offsets[:, 1], s=8, color=color, alpha=0.6)

        for layer in layers:
            if isinstance(layer, BasePrimitive):
                layer.draw(axins)
            elif isinstance(layer, Mapping):
                prim_cls = get_primitive(str(layer["primitive"]))
                kw = dict(layer.get("params") or layer.get("kwargs") or {})
                prim_cls(**kw).draw(axins)

        if xlim is not None:
            axins.set_xlim(float(xlim[0]), float(xlim[1]))
        if ylim is not None:
            axins.set_ylim(float(ylim[0]), float(ylim[1]))

        nbins = int(p.get("nbins", 3))
        axins.xaxis.set_major_locator(MaxNLocator(nbins=nbins))
        axins.yaxis.set_major_locator(MaxNLocator(nbins=nbins))
        axins.tick_params(labelsize=float(p.get("tick_fontsize", 6.5)), length=2.2, pad=1.5)
        for sp in axins.spines.values():
            sp.set_edgecolor(p.get("edgecolor", "#48596B"))
            sp.set_linewidth(0.75)

        indicator = None
        if bool(p.get("indicate_zoom", True)):
            indicator = ax.indicate_inset_zoom(
                axins,
                edgecolor=p.get("edgecolor", "#48596B"),
                alpha=0.75,
                linewidth=0.75,
            )

        self.last_artists = {"inset_ax": axins, "indicator": indicator}
        return self.last_artists


# ---------------------------------------------------------------------------
# 14. Diagram (programmatic vector architecture blocks, tensor stacks, matrix slices, connectors)
# ---------------------------------------------------------------------------
class Diagram(BasePrimitive):
    """Programmatic editable-vector schematic primitive (blocks, tensors, 5x5 slices, operators, connectors)."""

    name = "Diagram"

    @staticmethod
    def draw_stage_container(
        ax: mpl.axes.Axes,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str = "",
        facecolor: str = "#F0F4F8",
        edgecolor: str = "#829AB1",
        zorder: float = 0.8,
    ) -> mpatches.FancyBboxPatch:
        box = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor=facecolor,
            edgecolor=edgecolor,
            linestyle="--",
            linewidth=0.95,
            zorder=zorder,
        )
        ax.add_patch(box)
        if title:
            ax.text(
                x + 0.08,
                y + h - 0.08,
                title,
                ha="left",
                va="top",
                fontsize=7.6,
                fontweight="bold",
                color="#334E68",
                zorder=zorder + 0.2,
            )
        return box

    @staticmethod
    def draw_rounded_block(
        ax: mpl.axes.Axes,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str,
        subtitle: str = "",
        facecolor: str = "#E6F1F8",
        edgecolor: str = "#09699E",
        text_color: str = "#102A43",
        fontsize: float = 8.0,
        zorder: float = 2.0,
    ) -> mpatches.FancyBboxPatch:
        box = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor=facecolor,
            edgecolor=edgecolor,
            linewidth=1.15,
            zorder=zorder,
        )
        ax.add_patch(box)
        if subtitle:
            ax.text(
                x + w / 2.0,
                y + h * 0.62,
                title,
                ha="center",
                va="center",
                fontsize=fontsize,
                fontweight="bold",
                color=text_color,
                zorder=zorder + 0.3,
            )
            ax.text(
                x + w / 2.0,
                y + h * 0.28,
                subtitle,
                ha="center",
                va="center",
                fontsize=max(6.2, fontsize - 1.3),
                color="#486581",
                zorder=zorder + 0.3,
            )
        else:
            ax.text(
                x + w / 2.0,
                y + h / 2.0,
                title,
                ha="center",
                va="center",
                fontsize=fontsize,
                fontweight="bold",
                color=text_color,
                zorder=zorder + 0.3,
            )
        return box

    @staticmethod
    def draw_tensor_stack(
        ax: mpl.axes.Axes,
        x: float,
        y: float,
        w: float = 0.65,
        h: float = 0.85,
        depth: int = 4,
        label: str = "",
        facecolor: str = "#D9EFE8",
        edgecolor: str = "#1B8A6B",
        zorder: float = 2.0,
    ) -> list[mpatches.Rectangle]:
        dx, dy = 0.06, 0.05
        patches = []
        for i in range(depth - 1, -1, -1):
            rect = mpatches.Rectangle(
                (x + i * dx, y + i * dy),
                w,
                h,
                facecolor=facecolor,
                edgecolor=edgecolor,
                linewidth=0.95,
                alpha=0.92 - i * 0.08,
                zorder=zorder + (depth - i) * 0.05,
            )
            ax.add_patch(rect)
            patches.append(rect)
        if label:
            ax.text(
                x + w / 2.0 + (depth - 1) * dx * 0.5,
                y - 0.12,
                label,
                ha="center",
                va="top",
                fontsize=7.0,
                color="#2B3440",
                zorder=zorder + 1.0,
            )
        return patches

    @staticmethod
    def draw_matrix_slice(
        ax: mpl.axes.Axes,
        x: float,
        y: float,
        size: float = 0.75,
        rows: int = 5,
        cols: int = 5,
        highlight_cells: Optional[Sequence[tuple[int, int]]] = None,
        base_color: str = "#F4F7FA",
        highlight_color: str = "#09699E",
        edgecolor: str = "#52606D",
        label: str = "",
        zorder: float = 2.0,
    ) -> list[mpatches.Rectangle]:
        hi_set = set(tuple(c) for c in (highlight_cells or [(i, i) for i in range(min(rows, cols))]))
        cw = size / cols
        ch = size / rows
        cells = []
        for r in range(rows):
            for c in range(cols):
                fc = highlight_color if (r, c) in hi_set else base_color
                rect = mpatches.Rectangle(
                    (x + c * cw, y + (rows - 1 - r) * ch),
                    cw,
                    ch,
                    facecolor=fc,
                    edgecolor=edgecolor,
                    linewidth=0.5,
                    alpha=0.85 if (r, c) in hi_set else 1.0,
                    zorder=zorder,
                )
                ax.add_patch(rect)
                cells.append(rect)
        if label:
            ax.text(x + size / 2.0, y - 0.12, label, ha="center", va="top", fontsize=7.0, color="#2B3440")
        return cells

    @staticmethod
    def draw_operator_node(
        ax: mpl.axes.Axes,
        cx: float,
        cy: float,
        radius: float = 0.18,
        symbol: str = "⊕",
        facecolor: str = "#FFFFFF",
        edgecolor: str = "#2B3440",
        fontsize: float = 10.0,
        zorder: float = 3.0,
    ) -> mpatches.Circle:
        circ = mpatches.Circle(
            (cx, cy),
            radius=radius,
            facecolor=facecolor,
            edgecolor=edgecolor,
            linewidth=1.15,
            zorder=zorder,
        )
        ax.add_patch(circ)
        ax.text(
            cx,
            cy,
            symbol,
            ha="center",
            va="center",
            fontsize=fontsize,
            fontweight="bold",
            color=edgecolor,
            zorder=zorder + 0.2,
        )
        return circ

    @staticmethod
    def draw_connector(
        ax: mpl.axes.Axes,
        start: tuple[float, float],
        end: tuple[float, float],
        route: str = "straight",
        color: str = "#334E68",
        lw: float = 1.1,
        linestyle: str = "-",
        label: str = "",
        zorder: float = 2.5,
    ) -> Any:
        x0, y0 = float(start[0]), float(start[1])
        x1, y1 = float(end[0]), float(end[1])
        if route == "orthogonal":
            xm = 0.5 * (x0 + x1)
            ax.plot([x0, xm, xm], [y0, y0, y1], color=color, lw=lw, linestyle=linestyle, zorder=zorder)
            arr = ax.annotate(
                "",
                xy=(x1, y1),
                xytext=(xm, y1),
                arrowprops={"arrowstyle": "-|>", "color": color, "lw": lw, "linestyle": linestyle, "shrinkA": 0, "shrinkB": 0},
                zorder=zorder,
            )
            lx, ly = xm, 0.5 * (y0 + y1)
        elif route == "hv":
            ax.plot([x0, x1], [y0, y0], color=color, lw=lw, linestyle=linestyle, zorder=zorder)
            arr = ax.annotate(
                "",
                xy=(x1, y1),
                xytext=(x1, y0),
                arrowprops={"arrowstyle": "-|>", "color": color, "lw": lw, "linestyle": linestyle, "shrinkA": 0, "shrinkB": 0},
                zorder=zorder,
            )
            lx, ly = x1, 0.5 * (y0 + y1)
        else:
            arr = ax.annotate(
                "",
                xy=(x1, y1),
                xytext=(x0, y0),
                arrowprops={"arrowstyle": "-|>", "color": color, "lw": lw, "linestyle": linestyle, "shrinkA": 1, "shrinkB": 1},
                zorder=zorder,
            )
            lx, ly = 0.5 * (x0 + x1), 0.5 * (y0 + y1)

        if label:
            ax.text(lx, ly + 0.08, label, ha="center", va="bottom", fontsize=6.8, color=color)
        return arr

    def draw(self, ax: mpl.axes.Axes, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        elements = p.get("elements", [])
        drawn = []

        for elem in elements:
            etype = str(elem.get("type", "rounded_block")).strip().lower()
            ek = {k: v for k, v in elem.items() if k != "type"}
            if etype == "stage_container":
                drawn.append(self.draw_stage_container(ax, **ek))
            elif etype == "rounded_block":
                drawn.append(self.draw_rounded_block(ax, **ek))
            elif etype == "tensor_stack":
                drawn.append(self.draw_tensor_stack(ax, **ek))
            elif etype == "matrix_slice":
                drawn.append(self.draw_matrix_slice(ax, **ek))
            elif etype == "operator_node":
                drawn.append(self.draw_operator_node(ax, **ek))
            elif etype == "connector":
                drawn.append(self.draw_connector(ax, **ek))
            else:
                raise ValueError(f"Unknown Diagram element type={etype!r}.")

        if p.get("xlim") is not None:
            ax.set_xlim(*p["xlim"])
        if p.get("ylim") is not None:
            ax.set_ylim(*p["ylim"])
        ax.set_aspect("equal")
        ax.set_axis_off()
        self.last_artists = {"elements": drawn}
        return self.last_artists


# ---------------------------------------------------------------------------
# 15. Scene3D (fixed camera 3D trajectory/surface/scatter/ellipsoid + 2D projection)
# ---------------------------------------------------------------------------
class Scene3D(BasePrimitive):
    """Fixed-camera 3D scene (trajectory, surface, scatter, 3D covariance ellipsoid) with 2D projection support."""

    name = "Scene3D"

    @staticmethod
    def draw_projection_2d(
        ax2d: mpl.axes.Axes,
        x: Any,
        y: Any,
        z: Any,
        plane: str = "xz",
        color: str = "#09699E",
        lw: float = 1.1,
        label: Optional[str] = None,
    ) -> Any:
        """Render a quantitative 2D companion projection of 3D coordinates."""
        plane_key = str(plane).strip().lower()
        xa, ya, za = _to_1d(x), _to_1d(y), _to_1d(z)
        mapping = {"xy": (xa, ya), "xz": (xa, za), "yz": (ya, za)}
        if plane_key not in mapping:
            raise ValueError(f"plane must be 'xy', 'xz', or 'yz', got {plane!r}.")
        u, v = mapping[plane_key]
        (ln,) = ax2d.plot(u, v, color=color, lw=lw, label=label)
        return ln

    def draw(self, ax: Any, **overrides: Any) -> dict[str, Any]:
        p = self._merged_params(overrides)
        mode = str(p.get("mode", "trajectory")).strip().lower()
        elev = float(p.get("elev", 24.0))
        azim = float(p.get("azim", -55.0))
        palette = p.get("palette", "scifig_v1")
        colors = _palette_colors(palette)

        # Clean publication 3D panes
        try:
            ax.view_init(elev=elev, azim=azim)
            for axis_obj in (ax.xaxis, ax.yaxis, ax.zaxis):
                axis_obj.pane.fill = False
                axis_obj.pane.set_edgecolor("#CBD2D9")
            ax.grid(True, color="#E4E7EB", linewidth=0.5)
        except Exception:
            pass

        artists: dict[str, Any] = {"mode": mode}

        if mode == "trajectory":
            x, y, z = _to_1d(p["x"]), _to_1d(p["y"]), _to_1d(p["z"])
            col = p.get("color", colors[0])
            (ln,) = ax.plot(x, y, z, color=col, lw=float(p.get("lw", 1.25)), label=p.get("label"))
            artists["line"] = ln
            if bool(p.get("floor_projection", True)) and z.size > 0:
                zmin = float(np.min(z)) - 0.08 * max(float(np.max(z) - np.min(z)), 1e-6)
                ax.plot(x, y, np.full_like(z, zmin), color="#9AA5B1", lw=0.75, alpha=0.6)
            if p.get("projection_ax") is not None:
                self.draw_projection_2d(
                    p["projection_ax"],
                    x,
                    y,
                    z,
                    plane=p.get("projection_plane", "xz"),
                    color=col,
                    label=p.get("label"),
                )

        elif mode == "surface":
            X = np.asarray(p["X"], dtype=float)
            Y = np.asarray(p["Y"], dtype=float)
            Z = np.asarray(p["Z"], dtype=float)
            cmap = _resolve_cmap(p.get("cmap", "batlow"), kind="sequential")
            surf = ax.plot_surface(
                X,
                Y,
                Z,
                cmap=cmap,
                linewidth=0.2,
                edgecolor="#48596B",
                alpha=float(p.get("alpha", 0.90)),
                antialiased=True,
            )
            self.last_mappable = surf
            artists["mappable"] = surf
            artists["surface"] = surf

        elif mode == "scatter":
            x, y, z = _to_1d(p["x"]), _to_1d(p["y"]), _to_1d(p["z"])
            c_vals = p.get("c")
            if c_vals is not None:
                sc = ax.scatter(
                    x,
                    y,
                    z,
                    c=np.asarray(c_vals),
                    cmap=_resolve_cmap(p.get("cmap", "viridis"), kind="sequential"),
                    s=float(p.get("s", 18.0)),
                    alpha=float(p.get("alpha", 0.80)),
                    depthshade=True,
                )
                self.last_mappable = sc
                artists["mappable"] = sc
            else:
                sc = ax.scatter(
                    x,
                    y,
                    z,
                    color=p.get("color", colors[0]),
                    s=float(p.get("s", 18.0)),
                    alpha=float(p.get("alpha", 0.80)),
                    label=p.get("label"),
                )
            artists["scatter"] = sc

        elif mode == "ellipsoid":
            center = np.asarray(p.get("center", [0.0, 0.0, 0.0]), dtype=float)
            cov = np.asarray(p["cov"], dtype=float)
            if cov.shape != (3, 3):
                raise ValueError(f"3D covariance matrix must be (3, 3), got {cov.shape}.")
            conf = float(p.get("conf", 0.95))
            scale = math.sqrt(float(_scipy_stats.chi2.ppf(conf, df=3)))
            eigvals, eigvecs = np.linalg.eigh(cov)
            radii = scale * np.sqrt(np.maximum(eigvals, 0.0))
            u = np.linspace(0.0, 2.0 * np.pi, 36)
            v = np.linspace(0.0, np.pi, 24)
            xs = np.outer(np.cos(u), np.sin(v)) * radii[0]
            ys = np.outer(np.sin(u), np.sin(v)) * radii[1]
            zs = np.outer(np.ones_like(u), np.cos(v)) * radii[2]
            pts = np.stack([xs, ys, zs], axis=-1) @ eigvecs.T + center
            col = p.get("color", colors[0])
            wf = ax.plot_surface(
                pts[..., 0],
                pts[..., 1],
                pts[..., 2],
                color=col,
                alpha=float(p.get("alpha", 0.25)),
                edgecolor=col,
                linewidth=0.25,
            )
            artists["ellipsoid"] = wf
        else:
            raise ValueError(f"Unknown Scene3D mode={mode!r}.")

        if p.get("xlabel"):
            ax.set_xlabel(str(p["xlabel"]))
        if p.get("ylabel"):
            ax.set_ylabel(str(p["ylabel"]))
        if p.get("zlabel"):
            ax.set_zlabel(str(p["zlabel"]))

        self.last_artists = artists
        return artists


# ---------------------------------------------------------------------------
# Primitive registry
# ---------------------------------------------------------------------------
PRIMITIVE_REGISTRY: dict[str, type[BasePrimitive]] = {
    "Line": Line,
    "Scatter": Scatter,
    "Bar": Bar,
    "Interval": Interval,
    "Distribution": Distribution,
    "Density": Density,
    "Heatmap": Heatmap,
    "Contour": Contour,
    "Trajectory": Trajectory,
    "Reference": Reference,
    "Annotation": Annotation,
    "Facet": Facet,
    "Inset": Inset,
    "Diagram": Diagram,
    "Scene3D": Scene3D,
}


def get_primitive(name: str) -> type[BasePrimitive]:
    """Resolve a primitive class by exact or case-insensitive name."""
    if name in PRIMITIVE_REGISTRY:
        return PRIMITIVE_REGISTRY[name]
    low = str(name).strip().lower()
    for k, cls in PRIMITIVE_REGISTRY.items():
        if k.lower() == low:
            return cls
    raise KeyError(
        f"Unknown primitive {name!r}. Available: {sorted(PRIMITIVE_REGISTRY)}"
    )
