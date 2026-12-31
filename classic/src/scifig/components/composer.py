"""Publication-grade FigureComposer (fluent Python API + declarative FigureSpec) for SciFig Classic.

Seamlessly wraps SciFig Classic styles, journal widths, panel labels, clipping
diagnostics, and export provenance while adding:
- Asymmetric GridSpec panel merging (e.g., L-shaped 3-panel, left 3x1 + right full-height),
- Fluent layer composition over all 15 SciFig Classic primitives,
- Automatic label alignment (``fig.align_ylabels()`` / ``fig.align_xlabels()``),
- Unified deduplicated figure-level legend,
- Shared figure-level colorbar over tracked mappables,
- Embedded booktabs-style compact statistical summary table,
- One-call ``FigureComposer.from_spec(spec)`` declarative rendering,
- Direct ``composer.export(...)`` with optional dual-track editable + outlined SVG export.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.gridspec import GridSpec

from ..export import export_figure, sha256_file
from ..layout import (
    add_panel_labels,
    apply_clean_grid,
    check_text_clipping,
    get_journal_spec,
    mm_to_in,
)
from ..spec import load_figure_spec, validate_figure_spec
from ..styles import get_style_info, use_style
from .primitives import (
    Annotation,
    BasePrimitive,
    Inset,
    Reference,
    get_primitive,
)

__all__ = ["FigureComposer"]


def _resolve_figure_dimensions(
    style: str,
    column: Union[str, int, float],
    width_mm: Optional[float],
    height_mm: Optional[float],
    aspect: float,
) -> tuple[float, float]:
    style_info = get_style_info(style)
    journal_spec: Optional[dict] = None
    try:
        journal_spec = get_journal_spec(style)
    except FileNotFoundError:
        journal_spec = None

    if width_mm is None:
        if isinstance(column, (int, float)) and not isinstance(column, bool):
            w_mm = float(column)
        else:
            key = str(column).strip().lower().replace("-", "_").replace(" ", "_")
            widths = (
                dict(journal_spec["widths_mm"])
                if isinstance(journal_spec, dict) and isinstance(journal_spec.get("widths_mm"), dict)
                else {}
            )
            candidates = {
                "single": [widths.get("single"), style_info.get("single_col_mm"), widths.get("standard")],
                "double": [widths.get("double"), style_info.get("double_col_mm"), widths.get("standard")],
                "wide": [widths.get("wide"), widths.get("double"), style_info.get("double_col_mm")],
                "standard": [widths.get("standard"), style_info.get("default_width_mm"), widths.get("single")],
            }.get(key, [widths.get(key), style_info.get("default_width_mm"), 140.0])
            w_mm = next((float(v) for v in candidates if isinstance(v, (int, float)) and float(v) > 0), 140.0)
    else:
        w_mm = float(width_mm)

    h_mm = float(height_mm) if height_mm is not None else w_mm * float(aspect)
    if w_mm <= 0 or h_mm <= 0:
        raise ValueError(f"Figure dimensions must be positive (got {w_mm} x {h_mm} mm).")
    return w_mm, h_mm


def _load_data_source(
    ds_cfg: Mapping[str, Any],
    base_dir: Optional[Path] = None,
) -> tuple[Optional[pd.DataFrame], Optional[Path], Optional[str]]:
    """Load one ``data_sources`` entry and optionally verify SHA-256."""
    if ds_cfg.get("records") is not None:
        return pd.DataFrame(ds_cfg["records"]), None, None

    raw_path = ds_cfg.get("path")
    if not raw_path:
        return None, None, None

    p = Path(str(raw_path))
    if not p.is_absolute() and base_dir is not None:
        cand = base_dir / p
        if cand.is_file():
            p = cand
    if not p.is_file():
        raise FileNotFoundError(f"Data source '{ds_cfg.get('id')}' file not found: {p}")

    hash_warning: Optional[str] = None
    expected_sha = ds_cfg.get("sha256")
    if expected_sha:
        actual_sha = sha256_file(p)
        if str(actual_sha).lower() != str(expected_sha).strip().lower():
            hash_warning = (
                f"SHA-256 mismatch for data_source '{ds_cfg.get('id')}' ({p}): "
                f"expected {expected_sha}, got {actual_sha}."
            )

    fmt = str(ds_cfg.get("format") or p.suffix.lstrip(".")).strip().lower()
    if fmt == "tsv":
        df = pd.read_csv(p, sep="\t")
    elif fmt == "json":
        df = pd.read_json(p)
    else:
        df = pd.read_csv(p)
    return df, p, hash_warning


def _bind_dataframe_params(
    primitive_name: str,
    params: dict[str, Any],
    df: Optional[pd.DataFrame],
) -> dict[str, Any]:
    """Resolve DataFrame column names referenced inside a declarative layer."""
    if df is None:
        return params
    out = copy.deepcopy(params)

    # Primitives that accept DataFrame directly
    if primitive_name in ("Distribution", "Density"):
        if "data" not in out and "values" not in out:
            out["data"] = df
        elif isinstance(out.get("values"), str) and out["values"] in df.columns:
            out["values"] = df[out["values"]].to_numpy()
        return out

    # Direct column mapping for array-based kwargs
    col_keys = (
        "x",
        "y",
        "z",
        "y_low",
        "y_high",
        "ci_low",
        "ci_high",
        "outer_ci_low",
        "outer_ci_high",
        "yerr",
        "values",
        "estimates",
        "labels",
        "categories",
        "groups",
        "c",
        "s",
        "a",
        "b",
        "diffs",
        "truth_x",
        "truth_y",
        "obs_x",
        "obs_y",
    )
    for k in col_keys:
        val = out.get(k)
        if isinstance(val, str) and val in df.columns:
            out[k] = df[val].to_numpy()

    # Series list / dict binding
    if isinstance(out.get("series"), list):
        new_series = []
        for item in out["series"]:
            if isinstance(item, Mapping):
                sub = dict(item)
                for k in ("x", "y", "y_low", "y_high", "ci_low", "ci_high", "yerr", "values"):
                    v = sub.get(k)
                    if isinstance(v, str) and v in df.columns:
                        sub[k] = df[v].to_numpy()
                new_series.append(sub)
            else:
                new_series.append(item)
        out["series"] = new_series

    # Grouped series convenience for Line/Bar: x_col + y_col + group_col
    if primitive_name == "Line" and out.get("group_col") and out.get("y_col"):
        gcol = str(out.pop("group_col"))
        ycol = str(out.pop("y_col"))
        xcol = out.pop("x_col", None)
        lo_col = out.pop("y_low_col", None)
        hi_col = out.pop("y_high_col", None)
        series = []
        for gname, sub in df.groupby(gcol, sort=False):
            entry: dict[str, Any] = {
                "x": sub[xcol].to_numpy() if xcol and xcol in sub.columns else np.arange(len(sub)),
                "y": sub[ycol].to_numpy(),
                "label": str(gname),
                "semantic": str(gname),
            }
            if lo_col and lo_col in sub.columns and hi_col and hi_col in sub.columns:
                entry["y_low"] = sub[lo_col].to_numpy()
                entry["y_high"] = sub[hi_col].to_numpy()
            series.append(entry)
        out["series"] = series

    return out


class FigureComposer:
    """Fluent + declarative multi-panel scientific figure composer."""

    def __init__(
        self,
        venue: str = "chinese_academic",
        style: Optional[str] = None,
        width_mm: Optional[float] = None,
        height_mm: Optional[float] = None,
        aspect: float = 0.62,
        column: Union[str, int, float] = "standard",
        cjk: Optional[bool] = None,
        grid: tuple[int, int] = (1, 1),
        width_ratios: Optional[Sequence[float]] = None,
        height_ratios: Optional[Sequence[float]] = None,
        wspace: Optional[float] = None,
        hspace: Optional[float] = None,
        sharex: Union[bool, str] = False,
        sharey: Union[bool, str] = False,
        constrained_layout: Optional[bool] = None,
        title: Optional[str] = None,
    ):
        self.style_name = str(style or venue or "chinese_academic")
        self.venue = str(venue or self.style_name)
        self.style_cfg = use_style(self.style_name, cjk=cjk)

        self.width_mm, self.height_mm = _resolve_figure_dimensions(
            self.style_name, column, width_mm, height_mm, aspect
        )
        self.nrows, self.ncols = int(grid[0]), int(grid[1])
        if self.nrows < 1 or self.ncols < 1:
            raise ValueError(f"grid dimensions must be >= 1, got {grid!r}.")

        self.sharex = sharex
        self.sharey = sharey
        self.title = title

        # Avoid Matplotlib warning when both explicit wspace/hspace and constrained_layout are active
        if constrained_layout is None:
            use_cl = (wspace is None) and (hspace is None)
        else:
            use_cl = bool(constrained_layout)
        self.constrained_layout = use_cl

        self.fig: mpl.figure.Figure = plt.figure(
            figsize=(mm_to_in(self.width_mm), mm_to_in(self.height_mm)),
            constrained_layout=use_cl,
        )

        gs_kw: dict[str, Any] = {}
        if width_ratios is not None:
            gs_kw["width_ratios"] = list(width_ratios)
        if height_ratios is not None:
            gs_kw["height_ratios"] = list(height_ratios)
        if not use_cl:
            if wspace is not None:
                gs_kw["wspace"] = float(wspace)
            if hspace is not None:
                gs_kw["hspace"] = float(hspace)

        self.gs: GridSpec = self.fig.add_gridspec(self.nrows, self.ncols, **gs_kw)

        self.panels: dict[str, mpl.axes.Axes] = {}
        self.panel_order: list[str] = []
        self.panel_spans: dict[str, tuple[int, int, int, int]] = {}
        self._occupied: set[tuple[int, int]] = set()
        self._mappables: dict[str, Any] = {}
        self._helper_panels: set[str] = set()
        self.data_files: list[Path] = []
        self.provenance_warnings: list[str] = []
        self.spec_meta: dict[str, Any] = {}
        self.legend: Optional[mpl.legend.Legend] = None
        self.colorbar: Optional[mpl.colorbar.Colorbar] = None

    # -----------------------------------------------------------------------
    # Panel management & asymmetric GridSpec merging
    # -----------------------------------------------------------------------
    def _next_free_cell(self) -> tuple[int, int]:
        for r in range(self.nrows):
            for c in range(self.ncols):
                if (r, c) not in self._occupied:
                    return r, c
        raise ValueError(
            f"All cells in {self.nrows}x{self.ncols} GridSpec are already occupied."
        )

    def add_panel(
        self,
        panel_id: str,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rowspan: int = 1,
        colspan: int = 1,
        projection: Optional[str] = None,
        sharex: Optional[Union[str, mpl.axes.Axes]] = None,
        sharey: Optional[Union[str, mpl.axes.Axes]] = None,
        **panel_props: Any,
    ) -> "FigureComposer":
        """Add a panel (supporting arbitrary GridSpec ``rowspan`` / ``colspan`` merges)."""
        pid = str(panel_id)
        if pid in self.panels:
            raise ValueError(f"Panel '{pid}' already exists.")

        if row is None or col is None:
            r0, c0 = self._next_free_cell()
            row = r0 if row is None else int(row)
            col = c0 if col is None else int(col)
        else:
            row, col = int(row), int(col)

        rs, cs = int(rowspan), int(colspan)
        if row < 0 or col < 0 or row + rs > self.nrows or col + cs > self.ncols:
            raise ValueError(
                f"Panel '{pid}' span ({row}:{row + rs}, {col}:{col + cs}) exceeds "
                f"GridSpec ({self.nrows}, {self.ncols})."
            )

        subplot_kw: dict[str, Any] = {}
        if projection and str(projection).lower() != "rectilinear":
            subplot_kw["projection"] = str(projection).lower()

        # Resolve sharex / sharey
        if sharex is not None:
            subplot_kw["sharex"] = self.panels[sharex] if isinstance(sharex, str) else sharex
        elif self.sharex and self.panel_order and "projection" not in subplot_kw:
            first_ax = self.panels[self.panel_order[0]]
            if self.sharex is True or self.sharex == "all":
                subplot_kw["sharex"] = first_ax
            elif self.sharex == "col":
                for prev_id in self.panel_order:
                    if self.panel_spans[prev_id][1] == col:
                        subplot_kw["sharex"] = self.panels[prev_id]
                        break

        if sharey is not None:
            subplot_kw["sharey"] = self.panels[sharey] if isinstance(sharey, str) else sharey
        elif self.sharey and self.panel_order and "projection" not in subplot_kw:
            first_ax = self.panels[self.panel_order[0]]
            if self.sharey is True or self.sharey == "all":
                subplot_kw["sharey"] = first_ax
            elif self.sharey == "row":
                for prev_id in self.panel_order:
                    if self.panel_spans[prev_id][0] == row:
                        subplot_kw["sharey"] = self.panels[prev_id]
                        break

        spec_slice = self.gs[row : row + rs, col : col + cs]
        ax = self.fig.add_subplot(spec_slice, **subplot_kw)

        self.panels[pid] = ax
        self.panel_order.append(pid)
        self.panel_spans[pid] = (row, col, rs, cs)
        for rr in range(row, row + rs):
            for cc in range(col, col + cs):
                self._occupied.add((rr, cc))

        if panel_props:
            self.configure_panel(pid, **panel_props)
        return self

    def ax(self, panel_id: str) -> mpl.axes.Axes:
        """Return the Axes for ``panel_id`` (auto-allocating if not yet added)."""
        pid = str(panel_id)
        if pid not in self.panels:
            self.add_panel(pid)
        return self.panels[pid]

    def configure_panel(
        self,
        panel_id: str,
        title: Optional[str] = None,
        xlabel: Optional[str] = None,
        ylabel: Optional[str] = None,
        zlabel: Optional[str] = None,
        xlim: Optional[Sequence[Optional[float]]] = None,
        ylim: Optional[Sequence[Optional[float]]] = None,
        zlim: Optional[Sequence[Optional[float]]] = None,
        xscale: Optional[str] = None,
        yscale: Optional[str] = None,
        aspect: Optional[Union[str, float]] = None,
        grid: Optional[Union[bool, str]] = None,
        despine: Optional[bool] = None,
        legend: Optional[Union[bool, Mapping[str, Any]]] = None,
    ) -> "FigureComposer":
        """Configure axes properties cleanly on ``panel_id``."""
        ax = self.ax(panel_id)
        if title is not None:
            ax.set_title(str(title))
        if xlabel is not None:
            ax.set_xlabel(str(xlabel))
        if ylabel is not None:
            ax.set_ylabel(str(ylabel))
        if zlabel is not None and hasattr(ax, "set_zlabel"):
            ax.set_zlabel(str(zlabel))
        if xscale is not None:
            ax.set_xscale(str(xscale))
        if yscale is not None:
            ax.set_yscale(str(yscale))
        if xlim is not None:
            ax.set_xlim(left=xlim[0], right=xlim[1])
        if ylim is not None:
            ax.set_ylim(bottom=ylim[0], top=ylim[1])
        if zlim is not None and hasattr(ax, "set_zlim"):
            ax.set_zlim(bottom=zlim[0], top=zlim[1])
        if aspect is not None and not hasattr(ax, "set_zlim"):
            ax.set_aspect(aspect)
        if grid is not None:
            if grid is False or str(grid).lower() == "none":
                ax.grid(False)
            elif grid is True:
                apply_clean_grid(ax, axis="y")
            else:
                apply_clean_grid(ax, axis=str(grid))
        if despine is True:
            for side in ("top", "right"):
                if side in ax.spines:
                    ax.spines[side].set_visible(False)
        if legend is True:
            ax.legend(frameon=False)
        elif isinstance(legend, Mapping):
            lkw = dict(legend)
            lkw.setdefault("frameon", False)
            ax.legend(**lkw)
        return self

    # -----------------------------------------------------------------------
    # Composable layers
    # -----------------------------------------------------------------------
    def add_layer(
        self,
        panel_id: str,
        primitive: Union[str, BasePrimitive, type[BasePrimitive]],
        **kwargs: Any,
    ) -> "FigureComposer":
        """Draw a primitive layer onto ``panel_id``."""
        ax = self.ax(panel_id)
        if isinstance(primitive, BasePrimitive):
            prim = primitive
            result = prim.draw(ax, **kwargs)
        elif isinstance(primitive, type) and issubclass(primitive, BasePrimitive):
            prim = primitive(**kwargs)
            result = prim.draw(ax)
        elif isinstance(primitive, str):
            prim_cls = get_primitive(primitive)
            prim = prim_cls(**kwargs)
            result = prim.draw(ax)
        else:
            raise TypeError(f"Unsupported primitive argument: {type(primitive).__name__}")

        if prim.last_mappable is not None:
            self._mappables[str(panel_id)] = prim.last_mappable
        elif isinstance(result, Mapping) and result.get("mappable") is not None:
            self._mappables[str(panel_id)] = result["mappable"]
        return self

    def add_reference(self, panel_id: str, **kwargs: Any) -> "FigureComposer":
        return self.add_layer(panel_id, Reference(**kwargs))

    def add_annotation(self, panel_id: str, **kwargs: Any) -> "FigureComposer":
        return self.add_layer(panel_id, Annotation(**kwargs))

    def add_inset(self, panel_id: str, **kwargs: Any) -> "FigureComposer":
        return self.add_layer(panel_id, Inset(**kwargs))

    # -----------------------------------------------------------------------
    # Multi-panel polish: labels, alignment, unified legend, shared colorbar, summary table
    # -----------------------------------------------------------------------
    def add_panel_labels(
        self,
        style: str = "lowercase_bold",
        x: Union[float, Sequence[float]] = -0.10,
        y: Union[float, Sequence[float]] = 1.05,
        fontsize: Optional[float] = None,
        labels: Optional[Sequence[Optional[str]]] = None,
        exclude: Optional[Iterable[str]] = None,
    ) -> "FigureComposer":
        if str(style).strip().lower() == "none":
            return self
        excl = set(self._helper_panels) | set(exclude or ())
        target_axes = [
            self.panels[pid]
            for pid in self.panel_order
            if pid not in excl and self.panels[pid].get_visible()
        ]
        if target_axes:
            add_panel_labels(
                target_axes,
                style=style,
                x=x,
                y=y,
                fontsize=fontsize,
                labels=labels,
            )
        return self

    def align_labels(self, x: bool = True, y: bool = True) -> "FigureComposer":
        axes = [
            self.panels[pid]
            for pid in self.panel_order
            if pid not in self._helper_panels and not hasattr(self.panels[pid], "get_zlim")
        ]
        if y and axes:
            self.fig.align_ylabels(axes)
        if x and axes:
            self.fig.align_xlabels(axes)
        return self

    def add_unified_legend(
        self,
        loc: str = "outside upper center",
        bbox_to_anchor: Optional[Sequence[float]] = None,
        ncol: Optional[int] = None,
        frameon: bool = False,
        title: Optional[str] = None,
        fontsize: Optional[Union[float, str]] = None,
        deduplicate: bool = True,
        panels: Optional[Sequence[str]] = None,
        remove_panel_legends: bool = True,
    ) -> "FigureComposer":
        """Build one deduplicated figure-level legend across panels."""
        pids = list(panels) if panels is not None else [
            p for p in self.panel_order if p not in self._helper_panels
        ]
        handles: list[Any] = []
        labels: list[str] = []
        seen: set[str] = set()

        for pid in pids:
            if pid not in self.panels:
                continue
            ax = self.panels[pid]
            if remove_panel_legends and ax.get_legend() is not None:
                ax.get_legend().remove()
            h_list, l_list = ax.get_legend_handles_labels()
            for h, lbl in zip(h_list, l_list):
                if not lbl or str(lbl).startswith("_"):
                    continue
                if deduplicate and lbl in seen:
                    continue
                seen.add(lbl)
                handles.append(h)
                labels.append(lbl)

        if not handles:
            return self

        resolved_loc = str(loc)
        resolved_bbox = tuple(bbox_to_anchor) if bbox_to_anchor is not None else None

        # Prevent top-edge clipping under constrained_layout when placing legend above figure
        if self.constrained_layout:
            if resolved_bbox is None and not resolved_loc.startswith("outside "):
                if resolved_loc in ("upper center", "upper left", "upper right", "lower center"):
                    resolved_loc = f"outside {resolved_loc}"
            elif resolved_bbox is not None and len(resolved_bbox) >= 2 and float(resolved_bbox[1]) > 0.99:
                resolved_loc = f"outside {resolved_loc}" if not resolved_loc.startswith("outside ") else resolved_loc
                resolved_bbox = None
        else:
            if resolved_loc.startswith("outside "):
                resolved_loc = resolved_loc[len("outside ") :]
                if resolved_bbox is None:
                    resolved_bbox = (0.5, 0.99)

        kw: dict[str, Any] = {
            "loc": resolved_loc,
            "ncol": int(ncol) if ncol is not None else min(len(labels), 5),
            "frameon": frameon,
        }
        if resolved_bbox is not None:
            kw["bbox_to_anchor"] = resolved_bbox
        if title is not None:
            kw["title"] = str(title)
        if fontsize is not None:
            kw["fontsize"] = fontsize

        self.legend = self.fig.legend(handles, labels, **kw)
        return self

    def add_shared_colorbar(
        self,
        mappable: Any = None,
        panels: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
        location: str = "right",
        fraction: float = 0.035,
        pad: float = 0.02,
        shrink: float = 0.88,
        **cbar_kw: Any,
    ) -> "FigureComposer":
        """Attach a shared colorbar across specified (or all mappable) panels."""
        target_pids = list(panels) if panels is not None else list(self._mappables.keys())
        if mappable is None:
            for pid in target_pids:
                if pid in self._mappables:
                    mappable = self._mappables[pid]
                    break
        if mappable is None and self._mappables:
            mappable = next(iter(self._mappables.values()))
        if mappable is None:
            raise ValueError("No mappable available for shared colorbar; pass mappable explicitly.")

        target_axes = [self.panels[pid] for pid in target_pids if pid in self.panels]
        if not target_axes:
            target_axes = [self.panels[pid] for pid in self.panel_order if pid not in self._helper_panels]

        cbar = self.fig.colorbar(
            mappable,
            ax=target_axes,
            location=location,
            fraction=fraction,
            pad=pad,
            shrink=shrink,
            **cbar_kw,
        )
        if label:
            cbar.set_label(str(label))
        self.colorbar = cbar
        return self

    def add_summary_table(
        self,
        rows: Sequence[Sequence[Any]],
        col_labels: Optional[Sequence[str]] = None,
        panel_id: Optional[str] = None,
        title: Optional[str] = None,
        fontsize: float = 7.3,
        header_bg: str = "#EDF2F7",
        stripe_bg: str = "#F8FAFC",
    ) -> "FigureComposer":
        """Render a compact booktabs-style publication summary table inside a panel."""
        if panel_id is not None:
            ax = self.ax(panel_id)
            self._helper_panels.add(str(panel_id))
        else:
            pid = "__summary_table__"
            if pid not in self.panels:
                self.add_panel(pid)
            self._helper_panels.add(pid)
            ax = self.panels[pid]

        ax.set_axis_off()
        if title:
            ax.set_title(str(title), fontsize=fontsize + 0.8, fontweight="bold", pad=4)

        cell_text = [[str(v) for v in row] for row in rows]
        tbl = ax.table(
            cellText=cell_text,
            colLabels=[str(c) for c in col_labels] if col_labels is not None else None,
            loc="center",
            cellLoc="center",
            colLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(fontsize)
        tbl.scale(1.0, 1.28)

        n_rows = len(cell_text)
        for (r, c), cell in tbl.get_celld().items():
            cell.set_edgecolor("#CBD2D9")
            cell.set_linewidth(0.0)
            # Clean booktabs-inspired styling
            if col_labels is not None and r == 0:
                cell.set_facecolor(header_bg)
                cell.set_text_props(weight="bold", color="#102A43")
                cell.visible_edges = "TB"
                cell.set_edgecolor("#2B3440")
                cell.set_linewidth(0.85)
            else:
                data_r = r - 1 if col_labels is not None else r
                cell.set_facecolor(stripe_bg if (data_r % 2 == 1) else "#FFFFFF")
                cell.set_text_props(color="#2B3440")
                if data_r == n_rows - 1:
                    cell.visible_edges = "B"
                    cell.set_edgecolor("#2B3440")
                    cell.set_linewidth(0.85)
                else:
                    cell.visible_edges = "open"
        return self

    # -----------------------------------------------------------------------
    # Finalization & export
    # -----------------------------------------------------------------------
    def finalize(self) -> list[dict]:
        """Apply suptitle, align axis labels, draw canvas, and run clipping diagnostics."""
        if self.title:
            self.fig.suptitle(self.title)
        self.align_labels(x=True, y=True)
        try:
            self.fig.canvas.draw()
        except Exception:
            pass
        return check_text_clipping(self.fig)

    def export(
        self,
        out_stem: Union[str, Path],
        formats: Union[str, Iterable[str]] = ("png", "svg", "pdf"),
        dpi: int = 600,
        svg_fonttype: Optional[str] = None,
        dual_track: bool = False,
        use_inkscape: bool = False,
        data_files: Optional[Union[str, Path, Iterable[Union[str, Path]]]] = None,
        script_path: Optional[Union[str, Path]] = None,
        extra_meta: Optional[dict] = None,
        close: bool = True,
    ) -> dict[str, Any]:
        """Finalize and export via :func:`scifig.export.export_figure`.

        When ``dual_track=True``, exports BOTH an editable SVG
        (``<stem>_editable.svg`` with ``svg_fonttype="none"``) and the
        publication outlined track (``svg_fonttype="path"`` + PNG/PDF).
        """
        self.finalize()

        merged_data_files: list[Union[str, Path]] = list(self.data_files)
        if data_files is not None:
            if isinstance(data_files, (str, Path)):
                merged_data_files.append(data_files)
            else:
                merged_data_files.extend(data_files)

        meta = copy.deepcopy(self.spec_meta)
        if self.provenance_warnings:
            meta["provenance_warnings"] = list(self.provenance_warnings)
        if isinstance(extra_meta, Mapping):
            meta.update(extra_meta)

        editable_svg_path: Optional[str] = None
        if dual_track:
            stem_p = Path(out_stem)
            edit_path = stem_p.parent / f"{stem_p.name}_editable.svg"
            edit_path.parent.mkdir(parents=True, exist_ok=True)
            with mpl.rc_context({"svg.fonttype": "none"}):
                self.fig.savefig(str(edit_path), format="svg", dpi=dpi)
            editable_svg_path = str(edit_path.resolve())
            meta["editable_svg"] = editable_svg_path
            meta["dual_track"] = True
            resolved_svg_ft = svg_fonttype or "path"
        else:
            resolved_svg_ft = svg_fonttype

        result = export_figure(
            self.fig,
            out_stem=out_stem,
            formats=formats,
            dpi=dpi,
            svg_fonttype=resolved_svg_ft,
            use_inkscape=use_inkscape,
            data_files=merged_data_files or None,
            script_path=script_path,
            style_name=self.style_name,
            extra_meta=meta or None,
            close=close,
        )
        if editable_svg_path is not None:
            result["editable_svg"] = editable_svg_path
        return result

    # -----------------------------------------------------------------------
    # Declarative FigureSpec construction
    # -----------------------------------------------------------------------
    @classmethod
    def from_spec(
        cls,
        spec_or_path: Union[Mapping[str, Any], str, Path],
        data_dir: Optional[Union[str, Path]] = None,
        validate: bool = True,
    ) -> "FigureComposer":
        """Build a populated :class:`FigureComposer` directly from a FigureSpec dict or file."""
        base_dir: Optional[Path] = Path(data_dir) if data_dir is not None else None
        if isinstance(spec_or_path, (str, Path)):
            spec_path = Path(spec_or_path)
            if base_dir is None:
                base_dir = spec_path.parent
            spec = load_figure_spec(spec_path, validate=validate)
        else:
            spec = copy.deepcopy(dict(spec_or_path))
            if validate:
                validate_figure_spec(spec, raise_on_error=True)

        layout = spec.get("layout") or {}
        panels_cfg = spec.get("panels") or []

        # Infer grid dimensions if not explicitly declared
        nrows = layout.get("nrows")
        ncols = layout.get("ncols")
        if nrows is None or ncols is None:
            max_r, max_c = 1, 1
            explicit_coords = any(("row" in p or "col" in p) for p in panels_cfg)
            if explicit_coords:
                for p in panels_cfg:
                    r0 = int(p.get("row", 0))
                    c0 = int(p.get("col", 0))
                    rs = int(p.get("rowspan", 1))
                    cs = int(p.get("colspan", 1))
                    max_r = max(max_r, r0 + rs)
                    max_c = max(max_c, c0 + cs)
                nrows = int(nrows or max_r)
                ncols = int(ncols or max_c)
            else:
                n_p = max(1, len(panels_cfg))
                ncols = int(ncols or min(2, n_p))
                nrows = int(nrows or int(np.ceil(n_p / ncols)))

        composer = cls(
            venue=spec.get("venue") or spec.get("style") or "chinese_academic",
            style=spec.get("style"),
            width_mm=spec.get("width_mm"),
            height_mm=spec.get("height_mm"),
            aspect=float(spec.get("aspect") or 0.62),
            column=spec.get("column", "standard"),
            cjk=spec.get("cjk"),
            grid=(int(nrows), int(ncols)),
            width_ratios=layout.get("width_ratios"),
            height_ratios=layout.get("height_ratios"),
            wspace=layout.get("wspace"),
            hspace=layout.get("hspace"),
            sharex=layout.get("sharex", False),
            sharey=layout.get("sharey", False),
            constrained_layout=layout.get("constrained_layout"),
            title=spec.get("title"),
        )
        composer.spec_meta = {
            "schema_version": spec.get("schema_version"),
            "figure_id": spec.get("figure_id"),
            "statistical_semantics": spec.get("statistical_semantics"),
        }

        # Load data sources
        loaded_sources: dict[str, Optional[pd.DataFrame]] = {}
        for ds in spec.get("data_sources") or []:
            df, resolved_path, warn = _load_data_source(ds, base_dir=base_dir)
            loaded_sources[str(ds["id"])] = df
            if resolved_path is not None:
                composer.data_files.append(resolved_path)
            if warn:
                composer.provenance_warnings.append(warn)

        # Build panels & layers
        custom_panel_labels: list[Optional[str]] = []
        has_custom_labels = False

        for p_cfg in panels_cfg:
            pid = str(p_cfg["id"])
            if "label" in p_cfg:
                has_custom_labels = True
                custom_panel_labels.append(p_cfg["label"])
            else:
                custom_panel_labels.append(None)

            composer.add_panel(
                pid,
                row=p_cfg.get("row"),
                col=p_cfg.get("col"),
                rowspan=int(p_cfg.get("rowspan", 1)),
                colspan=int(p_cfg.get("colspan", 1)),
                projection=p_cfg.get("projection"),
            )

            for layer in p_cfg.get("layers") or []:
                prim_name = str(layer["primitive"])
                params = copy.deepcopy(layer.get("params") or layer.get("kwargs") or {})
                if layer.get("label") is not None and "label" not in params:
                    params["label"] = layer["label"]
                if layer.get("semantic") is not None and "semantic" not in params:
                    params["semantic"] = layer["semantic"]
                ds_id = layer.get("data_source")
                df = loaded_sources.get(str(ds_id)) if ds_id else None
                bound = _bind_dataframe_params(prim_name, params, df)
                composer.add_layer(pid, prim_name, **bound)

            for ref in p_cfg.get("reference_lines") or []:
                composer.add_reference(pid, **dict(ref))

            # Configure panel properties after layers so limits/scales take effect cleanly
            composer.configure_panel(
                pid,
                title=p_cfg.get("title"),
                xlabel=p_cfg.get("xlabel"),
                ylabel=p_cfg.get("ylabel"),
                zlabel=p_cfg.get("zlabel"),
                xlim=p_cfg.get("xlim"),
                ylim=p_cfg.get("ylim"),
                zlim=p_cfg.get("zlim"),
                xscale=p_cfg.get("xscale"),
                yscale=p_cfg.get("yscale"),
                aspect=p_cfg.get("aspect"),
                grid=p_cfg.get("grid"),
                despine=p_cfg.get("despine"),
                legend=p_cfg.get("legend"),
            )

            # Insets & annotations after axis limits are set
            inset_cfg = p_cfg.get("inset")
            if isinstance(inset_cfg, Mapping):
                composer.add_inset(pid, **dict(inset_cfg))
            elif isinstance(inset_cfg, list):
                for ic in inset_cfg:
                    composer.add_inset(pid, **dict(ic))

            for ann in p_cfg.get("annotations") or []:
                composer.add_annotation(pid, **dict(ann))

        # Optional summary table
        st_cfg = spec.get("summary_table")
        if isinstance(st_cfg, Mapping) and st_cfg.get("rows") is not None:
            composer.add_summary_table(**dict(st_cfg))

        # Panel labels
        p_style = layout.get("panel_label_style", "lowercase_bold")
        if p_style and str(p_style).lower() != "none" and len(panels_cfg) > 1:
            composer.add_panel_labels(
                style=str(p_style),
                x=layout.get("panel_label_x", -0.10),
                y=layout.get("panel_label_y", 1.05),
                labels=custom_panel_labels if has_custom_labels else None,
            )

        # Align labels
        if layout.get("align_ylabels", True) or layout.get("align_xlabels", True):
            composer.align_labels(
                x=bool(layout.get("align_xlabels", True)),
                y=bool(layout.get("align_ylabels", True)),
            )

        # Unified legend
        leg_cfg = spec.get("legend")
        if leg_cfg is True:
            composer.add_unified_legend()
        elif isinstance(leg_cfg, Mapping) and leg_cfg.get("enabled", True):
            lkw = {k: v for k, v in leg_cfg.items() if k != "enabled"}
            composer.add_unified_legend(**lkw)

        # Shared colorbar
        cb_cfg = spec.get("colorbar")
        if isinstance(cb_cfg, Mapping) and cb_cfg.get("enabled", True):
            ckw = {k: v for k, v in cb_cfg.items() if k != "enabled"}
            composer.add_shared_colorbar(**ckw)

        return composer
