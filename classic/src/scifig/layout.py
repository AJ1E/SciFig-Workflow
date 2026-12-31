"""Journal-aware figure layout, panel labels and layout diagnostics for SciFig Classic.

All sizes are specified in millimetres (the convention used by publisher
guidelines and ``config/journals/*.yaml``) and converted to inches only at
the Matplotlib boundary.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

from .paths import CONFIG_DIR, load_yaml_file
from .styles import get_style_info, use_style

__all__ = [
    "mm_to_in",
    "in_to_mm",
    "get_journal_spec",
    "setup_figure",
    "add_panel_labels",
    "apply_clean_grid",
    "add_zero_line",
    "check_text_clipping",
]

_JOURNALS_DIR = CONFIG_DIR / "journals"

_PANEL_STYLES = {
    "lowercase_bold": ("lower", True, False),
    "lowercase": ("lower", False, False),
    "lowercase_plain": ("lower", False, False),
    "lowercase_regular": ("lower", False, False),
    "lowercase_paren": ("lower", True, True),
    "lowercase_parentheses": ("lower", True, True),
    "lowercase_paren_plain": ("lower", False, True),
    "uppercase_bold": ("upper", True, False),
    "uppercase": ("upper", False, False),
    "uppercase_plain": ("upper", False, False),
    "uppercase_regular": ("upper", False, False),
    "uppercase_paren": ("upper", True, True),
    "uppercase_parentheses": ("upper", True, True),
    "uppercase_paren_plain": ("upper", False, True),
}


# ---------------------------------------------------------------------------
# Unit conversion
# ---------------------------------------------------------------------------
def mm_to_in(mm: float) -> float:
    """Convert millimetres to inches."""
    return float(mm) / 25.4


def in_to_mm(inches: float) -> float:
    """Convert inches to millimetres."""
    return float(inches) * 25.4


# ---------------------------------------------------------------------------
# Journal specifications
# ---------------------------------------------------------------------------
def get_journal_spec(journal: str = "chinese_academic") -> dict:
    """Load ``config/journals/<journal>.yaml`` as a dict.

    ``journal`` may also be a direct path to a YAML file.
    """
    key = str(journal).strip()
    if not key:
        raise ValueError("journal must be a non-empty name or YAML path.")

    direct = Path(key).expanduser()
    if direct.is_file():
        path = direct
    else:
        name = key if key.lower().endswith((".yaml", ".yml")) else f"{key}.yaml"
        path = _JOURNALS_DIR / name
        if not path.is_file():
            available = sorted(
                p.stem for p in _JOURNALS_DIR.glob("*.yaml")
            ) if _JOURNALS_DIR.is_dir() else []
            raise FileNotFoundError(
                f"Unknown journal spec {journal!r}. Available: {available}"
            )
    data = load_yaml_file(path, default=None)
    if not isinstance(data, dict):
        raise ValueError(f"Journal spec {path} did not parse to a mapping.")
    return copy.deepcopy(data)


# ---------------------------------------------------------------------------
# Figure setup
# ---------------------------------------------------------------------------
def _resolve_width_mm(
    column: Union[str, int, float],
    journal_spec: Optional[dict],
    style_info: dict,
) -> float:
    if isinstance(column, (int, float)) and not isinstance(column, bool):
        width = float(column)
        if width <= 0:
            raise ValueError("column width must be positive.")
        return width

    key = str(column).strip().lower().replace("-", "_").replace(" ", "_")
    widths: dict = {}
    if isinstance(journal_spec, dict) and isinstance(journal_spec.get("widths_mm"), dict):
        widths = dict(journal_spec["widths_mm"])

    def _from_style(field: str) -> Optional[float]:
        value = style_info.get(field)
        return float(value) if isinstance(value, (int, float)) else None

    def _first(*values: Any) -> Optional[float]:
        for value in values:
            if isinstance(value, (int, float)):
                return float(value)
        return None

    if key in ("standard", "default"):
        width = _first(widths.get("standard"), widths.get("single"), _from_style("default_width_mm"))
    elif key in ("single", "single_column", "one_column", "col1"):
        width = _first(widths.get("single"), _from_style("single_col_mm"), widths.get("standard"))
    elif key in ("double", "double_column", "two_column", "full", "col2"):
        width = _first(widths.get("double"), _from_style("double_col_mm"), widths.get("standard"), widths.get("single"))
    elif key in ("wide", "full_width"):
        width = _first(widths.get("wide"), widths.get("double"), _from_style("double_col_mm"), widths.get("standard"), widths.get("single"))
    elif key in ("one_half", "onehalf", "1_5", "1.5", "medium"):
        width = _first(widths.get("one_half"), widths.get("double"), widths.get("standard"), widths.get("single"))
    else:
        raise ValueError(
            f"Unknown column {column!r}. Use 'standard', 'single', 'double', 'wide', "
            "'one_half', a numeric width in mm, or a key from the journal widths_mm."
        )
    if width is None or width <= 0:
        if key in widths and isinstance(widths[key], (int, float)):
            width = float(widths[key])
    if width is None or width <= 0:
        raise ValueError(f"Could not resolve a positive width for column={column!r}.")
    return float(width)


def setup_figure(
    nrows: int = 1,
    ncols: int = 1,
    width_mm: Optional[float] = None,
    height_mm: Optional[float] = None,
    aspect: float = 0.62,
    style: str = "chinese_academic",
    column: Union[str, int, float] = "standard",
    cjk: Optional[bool] = None,
    constrained_layout: bool = False,
    **subplots_kw: Any,
):
    """Create a figure whose size is defined in millimetres.

    Applies *style* via :func:`scifig.styles.use_style` before creating the
    figure.  When ``width_mm`` is omitted it is resolved from the journal spec
    matching *style* (or the registry widths when no journal spec exists) and
    the requested *column*.  When ``height_mm`` is omitted it is
    ``width_mm * aspect``.

    Returns ``(fig, axs)`` exactly as ``matplotlib.pyplot.subplots`` does.
    """
    style_info = get_style_info(style)
    use_style(style, cjk=cjk)

    journal_spec: Optional[dict] = None
    try:
        journal_spec = get_journal_spec(style)
    except FileNotFoundError:
        journal_spec = None

    if width_mm is None:
        width_mm = _resolve_width_mm(column, journal_spec, style_info)
    else:
        width_mm = float(width_mm)
        if width_mm <= 0:
            raise ValueError("width_mm must be positive.")

    if height_mm is None:
        ratio = 0.62 if aspect is None else float(aspect)
        if ratio <= 0:
            raise ValueError("aspect must be positive.")
        height_mm = width_mm * ratio
    else:
        height_mm = float(height_mm)
        if height_mm <= 0:
            raise ValueError("height_mm must be positive.")

    figsize = (mm_to_in(width_mm), mm_to_in(height_mm))
    # Never forward figsize twice; the mm-derived size is authoritative.
    subplots_kw.pop("figsize", None)

    fig, axs = plt.subplots(
        nrows=nrows,
        ncols=ncols,
        figsize=figsize,
        constrained_layout=constrained_layout,
        **subplots_kw,
    )
    return fig, axs


# ---------------------------------------------------------------------------
# Panel labels
# ---------------------------------------------------------------------------
def _index_to_letters(index: int, upper: bool = False) -> str:
    """0 -> 'a', 25 -> 'z', 26 -> 'aa' (Excel-style after z)."""
    n = int(index) + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr((ord("A") if upper else ord("a")) + rem))
    return "".join(reversed(chars))


def _flatten_axes(axs: Any) -> list:
    if isinstance(axs, mpl.axes.Axes):
        return [axs]
    if isinstance(axs, np.ndarray):
        flat = axs.ravel()
    elif isinstance(axs, (list, tuple)):
        flat = []
        for item in axs:
            if isinstance(item, (list, tuple, np.ndarray)):
                flat.extend(np.asarray(item, dtype=object).ravel().tolist())
            else:
                flat.append(item)
    else:
        try:
            flat = list(np.asarray(axs, dtype=object).ravel())
        except Exception:
            flat = [axs]
    return [ax for ax in flat if isinstance(ax, mpl.axes.Axes)]


def add_panel_labels(
    axs: Any,
    style: str = "lowercase_bold",
    x: Union[float, Sequence[float]] = -0.12,
    y: Union[float, Sequence[float]] = 1.06,
    fontsize: Optional[float] = None,
    labels: Optional[Sequence[Optional[str]]] = None,
) -> list:
    """Add aligned panel labels (``a``, ``(a)``, ``A`` ...) to axes.

    Labels are placed in axes-fraction coordinates with ``ha="left"`` and
    ``va="bottom"``, outside clipping.  ``x``/``y`` may be scalars or
    per-panel sequences.  ``labels`` overrides the generated text (use ``None``
    or ``""`` to skip an individual panel).

    Returns the list of created ``matplotlib.text.Text`` artists.
    """
    style_key = str(style).strip().lower()
    if style_key not in _PANEL_STYLES:
        raise ValueError(
            f"Unknown panel label style {style!r}. Supported: {sorted(_PANEL_STYLES)}"
        )
    case, bold, paren = _PANEL_STYLES[style_key]

    axes_list = _flatten_axes(axs)
    n = len(axes_list)
    if n == 0:
        return []

    if labels is not None:
        label_list = list(labels)
        if len(label_list) != n:
            raise ValueError(
                f"labels has {len(label_list)} entries but {n} axes were given."
            )
    else:
        label_list = [
            (_index_to_letters(i, upper=(case == "upper"))) for i in range(n)
        ]
    if paren:
        label_list = [
            (f"({lab})" if isinstance(lab, str) and lab and not lab.startswith(("(", "[")) else lab)
            for lab in label_list
        ]

    def _per_axis(value: Union[float, Sequence[float]], name: str) -> list[float]:
        if np.isscalar(value):
            return [float(value)] * n
        vals = list(value)  # type: ignore[arg-type]
        if len(vals) != n:
            raise ValueError(f"{name} has {len(vals)} entries but {n} axes were given.")
        return [float(v) for v in vals]

    xs = _per_axis(x, "x")
    ys = _per_axis(y, "y")

    if fontsize is None:
        raw = mpl.rcParams.get("axes.titlesize", 10.0)
        try:
            fontsize = float(raw)
        except (TypeError, ValueError):
            fontsize = 10.0

    weight = "bold" if bold else "normal"
    artists = []
    for ax, label, xi, yi in zip(axes_list, label_list, xs, ys):
        if label is None or label == "":
            continue
        txt = ax.text(
            xi,
            yi,
            str(label),
            transform=ax.transAxes,
            fontsize=fontsize,
            fontweight=weight,
            ha="left",
            va="bottom",
            clip_on=False,
        )
        artists.append(txt)
    return artists


# ---------------------------------------------------------------------------
# Small ax helpers
# ---------------------------------------------------------------------------
def apply_clean_grid(ax: Any, axis: str = "y", color: str = "#DFE6EB", lw: float = 0.5):
    """Draw a light background grid on *axis* (``"x"``, ``"y"`` or ``"both"``)."""
    key = str(axis).strip().lower()
    if key in ("h", "horizontal"):
        key = "y"
    elif key in ("v", "vertical"):
        key = "x"
    if key not in ("x", "y", "both"):
        raise ValueError(f"axis must be 'x', 'y' or 'both', got {axis!r}.")
    ax.set_axisbelow(True)
    ax.grid(True, axis=key, color=color, linewidth=lw)
    return ax


def add_zero_line(
    ax: Any,
    orientation: str = "h",
    color: str = "#48596B",
    lw: float = 0.85,
):
    """Add a horizontal or vertical reference line at zero."""
    key = str(orientation).strip().lower()
    if key in ("h", "horizontal", "y"):
        return ax.axhline(0.0, color=color, linewidth=lw, zorder=1.5)
    if key in ("v", "vertical", "x"):
        return ax.axvline(0.0, color=color, linewidth=lw, zorder=1.5)
    raise ValueError(
        f"orientation must be 'h'/'horizontal' or 'v'/'vertical', got {orientation!r}."
    )


# ---------------------------------------------------------------------------
# Text clipping / overlap diagnostics
# ---------------------------------------------------------------------------
def _short(text: str, limit: int = 60) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 3] + "..."


def check_text_clipping(fig: Any) -> list[dict]:
    """Inspect visible text artists for clipping outside the figure or overlap.

    All non-empty, visible Text artists are measured after drawing the canvas
    and compared against ``fig.bbox``.
    Returns a list of warning dicts, each with ``type`` (``"clipped"`` or
    ``"overlap"``), a human-readable ``message`` and bounding-box details in
    display pixels.  An empty list means no issues were detected.
    """
    warnings_out: list[dict] = []

    try:
        fig.canvas.draw()
    except Exception:
        pass

    renderer = None
    try:
        get_renderer = getattr(fig.canvas, "get_renderer", None)
        if callable(get_renderer):
            renderer = get_renderer()
    except Exception:
        renderer = None

    try:
        fig_bbox = fig.bbox
    except Exception:
        return warnings_out

    # Identify hidden/off-range tick labels that Matplotlib creates outside view limits
    hidden_tick_ids: set[int] = set()
    for ax in getattr(fig, "axes", []):
        try:
            ax_off = (not ax.get_visible()) or (not getattr(ax, "axison", True))
            for axis_obj, lim_fn in ((ax.xaxis, ax.get_xlim), (ax.yaxis, ax.get_ylim)):
                lo, hi = sorted(float(v) for v in lim_fn())
                span = max(abs(hi - lo), 1e-12)
                eps = span * 1e-6
                for tick in list(axis_obj.get_major_ticks()) + list(axis_obj.get_minor_ticks()):
                    loc = float(tick.get_loc())
                    in_view = (lo - eps) <= loc <= (hi + eps)
                    tick_vis = tick.get_visible() and axis_obj.get_visible() and (not ax_off)
                    if not (tick_vis and in_view and getattr(tick, "label1On", True)):
                        hidden_tick_ids.add(id(tick.label1))
                    if not (tick_vis and in_view and getattr(tick, "label2On", False)):
                        hidden_tick_ids.add(id(tick.label2))
        except Exception:
            continue

    texts: list[tuple[Any, str, Any]] = []
    seen: set[int] = set()
    try:
        found = fig.findobj(mpl.text.Text)
    except Exception:
        found = []
    for t in found:
        try:
            if id(t) in seen or id(t) in hidden_tick_ids:
                continue
            seen.add(id(t))
            if not t.get_visible():
                continue
            axes = getattr(t, "axes", None)
            if axes is not None and not axes.get_visible():
                continue
            raw = t.get_text()
            if not isinstance(raw, str) or not raw.strip():
                continue
            bbox = (
                t.get_window_extent(renderer=renderer)
                if renderer is not None
                else t.get_window_extent()
            )
            if bbox is None or bbox.width <= 0 or bbox.height <= 0:
                continue
            texts.append((t, raw, bbox))
        except Exception:
            continue

    # 1. Clipping against figure bounds -------------------------------------
    tolerance_px = 0.5
    for _t, raw, bbox in texts:
        overflow = {
            "left": max(0.0, float(fig_bbox.x0 - bbox.x0)),
            "right": max(0.0, float(bbox.x1 - fig_bbox.x1)),
            "bottom": max(0.0, float(fig_bbox.y0 - bbox.y0)),
            "top": max(0.0, float(bbox.y1 - fig_bbox.y1)),
        }
        if any(v > tolerance_px for v in overflow.values()):
            snippet = _short(raw)
            worst = max(overflow, key=overflow.get)
            warnings_out.append(
                {
                    "type": "clipped",
                    "severity": "warning",
                    "text": snippet,
                    "overflow_px": {k: round(v, 2) for k, v in overflow.items()},
                    "bbox_px": [
                        round(float(bbox.x0), 2),
                        round(float(bbox.y0), 2),
                        round(float(bbox.x1), 2),
                        round(float(bbox.y1), 2),
                    ],
                    "message": (
                        f"Text may be clipped at the {worst} edge of the figure "
                        f"({overflow[worst]:.1f} px outside): '{snippet}'"
                    ),
                }
            )

    # 2. Pairwise text overlap ----------------------------------------------
    n = len(texts)
    for i in range(n):
        _ti, raw_i, bi = texts[i]
        for j in range(i + 1, n):
            _tj, raw_j, bj = texts[j]
            ox = min(bi.x1, bj.x1) - max(bi.x0, bj.x0)
            if ox <= 1.0:
                continue
            oy = min(bi.y1, bj.y1) - max(bi.y0, bj.y0)
            if oy <= 1.0:
                continue
            overlap_area = float(ox * oy)
            smaller_area = float(min(bi.width * bi.height, bj.width * bj.height))
            if smaller_area <= 0:
                continue
            if overlap_area < 0.12 * smaller_area:
                continue
            si, sj = _short(raw_i, 40), _short(raw_j, 40)
            warnings_out.append(
                {
                    "type": "overlap",
                    "severity": "warning",
                    "texts": [si, sj],
                    "overlap_px": [round(float(ox), 2), round(float(oy), 2)],
                    "bboxes_px": [
                        [
                            round(float(bi.x0), 2),
                            round(float(bi.y0), 2),
                            round(float(bi.x1), 2),
                            round(float(bi.y1), 2),
                        ],
                        [
                            round(float(bj.x0), 2),
                            round(float(bj.y0), 2),
                            round(float(bj.x1), 2),
                            round(float(bj.y1), 2),
                        ],
                    ],
                    "message": (
                        f"Text elements overlap ({ox:.1f} x {oy:.1f} px): "
                        f"'{si}' and '{sj}'"
                    ),
                }
            )

    return warnings_out
