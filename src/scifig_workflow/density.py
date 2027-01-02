"""Information-overload inspection and safe automatic reflow for live figures.

The inspector measures a *live* Matplotlib figure without mutating it and turns
the measurements into an explainable overload score.  Every threshold in
:data:`DENSITY_PROFILES` is an **engineering heuristic** calibrated against
common publication layouts; none of them is a scientific law.

The reflow helper only performs provably non-semantic layout work:

* consolidating legends that are proven identical (same labels and same
  colours/linestyles/markers) into one shared figure legend,
* moving an inside legend that covers data out of the plot area,
* resizing the canvas to a requested print width while keeping text readable.

Every data array is snapshotted before and after the reflow and compared
bit-for-bit; a mismatch raises :class:`RuntimeError`.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.collections import LineCollection, PathCollection, PolyCollection, QuadMesh
from matplotlib.colors import to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer, StemContainer
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Bbox

from .audit import _axes_labels, _figure_legends, _labels, _legends, _visible_axes, audit_figure

__all__ = [
    "DENSITY_PROFILES",
    "inspect_density",
    "propose_refactors",
    "apply_safe_reflow",
]

CALIBRATION_NOTE = (
    "All density thresholds are calibrated engineering heuristics tuned against common "
    "publication layouts (single/double column, systems and ML venues). They are not "
    "scientific laws: treat every finding as a review prompt, not as ground truth."
)

# --------------------------------------------------------------------------- #
# Profiles
# --------------------------------------------------------------------------- #

_BASE_PROFILE = {
    "calibration_status": "engineering_heuristic",
    # structural load
    "max_panels": 6,
    "severe_panels": 12,
    "warn_series_per_panel": 6,
    "severe_series_per_panel": 10,
    "max_distinct_colors": 8,
    "severe_distinct_colors": 14,
    "max_legends": 2,
    "severe_repeated_legends": 3,
    # text load
    "warn_words_per_cm2": 1.2,
    "severe_words_per_cm2": 2.6,
    "warn_text_area_fraction": 0.30,
    "severe_text_area_fraction": 0.46,
    "warn_tick_labels_per_10mm": 2.5,
    "severe_tick_labels_per_10mm": 4.5,
    "max_undefined_abbreviations": 2,
    "severe_undefined_abbreviations": 6,
    "max_internal_experiment_ids": 0,
    "warn_duplicate_text_fraction": 0.25,
    "severe_duplicate_text_fraction": 0.50,
    # legibility
    "min_effective_font_pt": 7.0,
    "warn_effective_font_pt": 8.0,
    "max_fractional_digits": 4,
    "warn_overlaps": 0,
    "severe_overlaps": 6,
    "min_effective_data_area_ratio": 0.35,
    "severe_effective_data_area_ratio": 0.16,
    # semantics
    "max_mixed_metrics": 0,
    "max_independent_claims": 2,
    "max_statistical_definition_conflicts": 0,
    "single_column_width_mm": 95.0,
    "max_single_column_grid_columns": 2,
    "tier_thresholds": {"moderate": 25.0, "overloaded": 50.0, "severe": 75.0},
    "weights": {
        "series_load": 12.0,
        "panel_load": 6.0,
        "legend_duplication": 10.0,
        "legend_overlap": 5.0,
        "color_load": 8.0,
        "text_density": 6.0,
        "text_area": 4.0,
        "tick_density": 5.0,
        "overlap": 10.0,
        "internal_ids": 8.0,
        "abbreviations": 5.0,
        "font_legibility": 8.0,
        "decimals": 3.0,
        "panel_label_order": 3.0,
        "mixed_metrics": 3.0,
        "stat_conflicts": 2.0,
        "redundant_encoding": 2.0,
        "single_column_grid": 2.0,
        "reading_difficulty": 3.0,
        "duplicate_text": 2.0,
        "data_area": 3.0,
    },
}


def _profile(**overrides):
    merged = {key: (dict(value) if isinstance(value, dict) else value)
              for key, value in _BASE_PROFILE.items()}
    weights = overrides.pop("weights", None)
    tiers = overrides.pop("tier_thresholds", None)
    for key, value in overrides.items():
        merged[key] = value
    if weights:
        merged["weights"].update(weights)
    if tiers:
        merged["tier_thresholds"].update(tiers)
    merged["calibration_status"] = "engineering_heuristic"
    return merged


DENSITY_PROFILES = {
    "default": _profile(),
    "single_column": _profile(
        max_panels=4, severe_panels=8,
        warn_series_per_panel=5, severe_series_per_panel=8,
        max_distinct_colors=6, severe_distinct_colors=10,
        max_legends=1,
        warn_words_per_cm2=1.5, severe_words_per_cm2=3.0,
        warn_tick_labels_per_10mm=2.8, severe_tick_labels_per_10mm=5.0,
    ),
    "double_column": _profile(
        max_panels=8, severe_panels=14,
        warn_series_per_panel=7, severe_series_per_panel=12,
        max_distinct_colors=9, severe_distinct_colors=15,
        warn_words_per_cm2=1.1, severe_words_per_cm2=2.4,
    ),
    "systems_dense": _profile(
        max_panels=12, severe_panels=18,
        warn_series_per_panel=8, severe_series_per_panel=14,
        max_distinct_colors=10, severe_distinct_colors=16,
        max_legends=2,
        warn_words_per_cm2=1.8, severe_words_per_cm2=3.4,
        warn_text_area_fraction=0.36, severe_text_area_fraction=0.52,
        min_effective_font_pt=6.5, warn_effective_font_pt=7.0,
        max_undefined_abbreviations=4, severe_undefined_abbreviations=8,
        max_independent_claims=3,
    ),
    "chinese_a4_146_5": _profile(
        max_panels=8, severe_panels=14,
        warn_series_per_panel=6, severe_series_per_panel=10,
        max_distinct_colors=8, severe_distinct_colors=13,
        warn_words_per_cm2=2.2, severe_words_per_cm2=4.0,
        warn_text_area_fraction=0.34, severe_text_area_fraction=0.50,
        min_effective_font_pt=6.5, warn_effective_font_pt=7.0,
        max_undefined_abbreviations=3,
    ),
    "nature": _profile(
        max_panels=6, severe_panels=10,
        warn_series_per_panel=5, severe_series_per_panel=8,
        max_distinct_colors=6, severe_distinct_colors=10,
        max_legends=1,
        max_undefined_abbreviations=1, severe_undefined_abbreviations=4,
        min_effective_font_pt=7.0, warn_effective_font_pt=7.5,
        max_independent_claims=1,
    ),
    "ieee": _profile(
        max_panels=6, severe_panels=12,
        warn_series_per_panel=6, severe_series_per_panel=10,
        max_distinct_colors=8, severe_distinct_colors=12,
        max_legends=1,
        min_effective_font_pt=8.0, warn_effective_font_pt=9.0,
        single_column_width_mm=95.0,
    ),
    "ml_conference": _profile(
        max_panels=12, severe_panels=18,
        warn_series_per_panel=8, severe_series_per_panel=14,
        max_distinct_colors=10, severe_distinct_colors=16,
        max_legends=2,
        warn_words_per_cm2=1.6, severe_words_per_cm2=3.2,
        max_undefined_abbreviations=4, severe_undefined_abbreviations=8,
        max_independent_claims=3,
    ),
}


def _resolve_profile(profile, policy):
    if isinstance(profile, dict):
        base = dict(profile)
        base.setdefault("calibration_status", "engineering_heuristic")
        resolved = {key: (dict(value) if isinstance(value, dict) else value)
                    for key, value in _BASE_PROFILE.items()}
        resolved.update(base)
    else:
        if profile not in DENSITY_PROFILES:
            known = ", ".join(sorted(DENSITY_PROFILES))
            raise ValueError(f"Unknown density profile {profile!r}. Known profiles: {known}")
        resolved = {key: (dict(value) if isinstance(value, dict) else value)
                    for key, value in DENSITY_PROFILES[profile].items()}
    if policy:
        for key, value in policy.items():
            if isinstance(value, dict) and isinstance(resolved.get(key), dict):
                merged = dict(resolved[key])
                merged.update(value)
                resolved[key] = merged
            else:
                resolved[key] = value
    resolved.setdefault("calibration_status", "engineering_heuristic")
    return resolved


# --------------------------------------------------------------------------- #
# Lexical resources
# --------------------------------------------------------------------------- #

_CJK_RE = re.compile(
    "[\u2e80-\u2fdf\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
    "\uf900-\ufaff\uac00-\ud7af]"
)
_LATIN_WORD_RE = re.compile(r"[^\W\d_]+")
_ABBREV_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{1,}(?![A-Za-z0-9])")
_INLINE_DEFINITION_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9 \-/]{2,})\(\s*([A-Z][A-Z0-9]{1,})\s*\)"
)
_DECIMAL_RE = re.compile(r"(?<![\d.])[+-]?\d*\.\d+(?![\d.])")
_SCIENTIFIC_RE = re.compile(r"\d\s*[eE]\s*[+-]?\d|×\s*10|10\s*\^|\\times\s*10")
_PVALUE_RE = re.compile(r"\bp\s*[<>=≤≥]\s*0?[.,]?\d", re.IGNORECASE)
_DATE_RE = re.compile(
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}/\d{1,2}/\d{2,4}"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b",
    re.IGNORECASE,
)
_NUMERIC_LIKE_RE = re.compile(r"[+-]?[\d\s.,:;eE+\-×%°/]+")

_SI_UNITS = {
    "S", "MS", "US", "NS", "PS", "FS", "HZ", "KHZ", "MHZ", "GHZ", "THZ",
    "MM", "CM", "KM", "UM", "NM", "PM", "DM", "KG", "MG", "UG", "NG", "G",
    "MOL", "MMOL", "UMOL", "NMOL", "PA", "KPA", "MPA", "GPA", "HPA",
    "MV", "UV", "KV", "MA", "UA", "NA", "MW", "KW", "GW", "UW", "DB", "DBM",
    "EV", "MEV", "KEV", "GEV", "TEV", "J", "KJ", "MJ", "NJ", "W", "WH", "KWH",
    "N", "KN", "MN", "V", "A", "K", "C", "F", "T", "H", "LM", "LX", "BQ",
    "GY", "SV", "MSV", "USV", "NSV", "RPM", "FPS", "PPI", "DPI",
    "B", "KB", "MB", "GB", "TB", "PB", "EB", "BIT", "BITS", "MBPS", "GBPS",
    "KBPS", "M2", "M3", "CM2", "CM3", "MM2", "MM3", "KM2", "KMH", "MPH",
    "DEG", "RAD", "SR", "PPM", "PPB", "PPT", "L", "ML", "UL", "DL", "NL",
    "MIN", "MAX", "AVG", "SEC", "HR", "YR", "STD", "SEM", "SD", "CI", "IQR",
    "SE", "MAD", "CV", "ANOVA",
}

_WELL_KNOWN_TERMS = {
    "CPU", "GPU", "TPU", "NPU", "API", "URL", "URI", "HTTP", "HTTPS", "JSON",
    "CSV", "TSV", "XML", "YAML", "PDF", "PNG", "SVG", "TIFF", "EPS", "RGB",
    "RGBA", "CMYK", "IEEE", "ACM", "ISO", "SI", "DNA", "RNA", "PCR", "MRI",
    "CT", "ECG", "EEG", "EMG", "GPS", "GNSS", "RADAR", "LIDAR", "PID", "FFT",
    "DFT", "SVD", "PCA", "MSE", "RMSE", "MAE", "MAPE", "AUC", "ROC", "SOTA",
    "RAM", "SSD", "HDD", "USB", "TCP", "UDP", "IP", "LAN", "WAN", "OS", "UI",
    "UX", "ID", "OK", "NA", "TBD", "TODO", "NOTE", "FIG", "FIGS", "TABLE",
    "EQ", "REF", "VS", "ETC", "EG", "IE", "AI", "ML", "DL", "NLP", "LLM",
    "A4", "A3", "B5", "Q1", "Q2", "Q3", "Q4", "II", "III", "IV", "VI", "VII",
    "VIII", "IX", "XI", "XII", "USA", "UK", "EU", "CN", "US", "ASCII",
}

_DEFAULT_ALLOWLIST = _SI_UNITS | _WELL_KNOWN_TERMS

_INTERNAL_ID_PATTERNS = (
    r"\b(?:exp|experiment|run|trial|test[_\-]?case|testcase|case|cfg|config"
    r"|variant|var|solver|model|baseline|ckpt|checkpoint|sweep|seed|job|task"
    r"|fold|split)(?:[_\-][a-z0-9]+)*[_\-]?\d+[a-z0-9]*\b",
    r"\b[a-z0-9]+(?:[_\-][a-z0-9]+)*[_\-](?:old|new|tmp|temp|final|debug|bak"
    r"|backup|copy|legacy|deprecated|obsolete|wip|draft)(?:[_\-][a-z0-9]+)*\b",
    r"\bv\d+(?:[_\-][a-z0-9]+)*[_\-](?:final|tmp|old|new|rc\d*|beta|alpha|debug)\b",
    r"\b(?:trial|run|exp|test)[_\-](?:debug|tmp|final|old|new)\b",
    r"\b[a-z]+[_\-](?:tmp|debug|bak|backup|wip|draft)\b",
)
_INTERNAL_ID_RE = re.compile("|".join(_INTERNAL_ID_PATTERNS), re.IGNORECASE)

_STAT_TOKENS = {
    "SD": re.compile(r"\bSD\b|\bstd\.?\b|\bstandard deviation\b", re.IGNORECASE),
    "SEM": re.compile(r"\bSEM\b|\bs\.e\.m\.|\bstandard error\b", re.IGNORECASE),
    "CI": re.compile(r"\bCI\b|\bconfidence interval\b", re.IGNORECASE),
    "IQR": re.compile(r"\bIQR\b|\binterquartile\b", re.IGNORECASE),
    "SE": re.compile(r"\bSE\b", re.IGNORECASE),
    "MAD": re.compile(r"\bMAD\b|\bmedian absolute deviation\b", re.IGNORECASE),
}

_UNIT_FAMILIES = (
    ("time", {"s", "ms", "us", "ns", "ps", "fs", "sec", "secs", "second", "seconds",
              "min", "mins", "minute", "minutes", "h", "hr", "hrs", "hour", "hours",
              "day", "days", "year", "years", "yr"}),
    ("data_rate", {"b/s", "kb/s", "mb/s", "gb/s", "tb/s", "bps", "kbps", "mbps",
                   "gbps", "tbps", "mbps", "b", "kb", "mb", "gb", "tb", "bit", "bits",
                   "byte", "bytes", "kib", "mib", "gib"}),
    ("ratio", {"%", "percent", "percentage", "ratio", "x", "×", "fold", "speedup",
               "normalized", "relative", "fraction"}),
    ("count", {"count", "counts", "#", "n", "items", "samples", "events", "requests",
               "queries", "operations", "ops"}),
    ("frequency", {"hz", "khz", "mhz", "ghz", "thz"}),
    ("energy", {"w", "mw", "kw", "gw", "uw", "j", "kj", "mj", "wh", "kwh"}),
    ("temperature", {"°c", "c", "k", "°f", "f", "celsius", "kelvin"}),
    ("currency", {"$", "usd", "eur", "cny", "rmb", "¥", "€"}),
    ("length", {"m", "mm", "cm", "km", "um", "nm", "inch", "inches", "ft"}),
    ("mass", {"kg", "g", "mg", "ug", "ng", "lb"}),
    ("angle", {"deg", "degree", "degrees", "rad", "radian", "radians"}),
)

_PANEL_LABEL_PATTERNS = (
    re.compile(r"^\(\s*([A-Za-z])\s*\)"),
    re.compile(r"^\[\s*([A-Za-z])\s*\]"),
    re.compile(r"^([A-Za-z])\s*[.)]\s+"),
    re.compile(r"^([A-Za-z])\s*[—–-]\s+"),
    re.compile(r"^([A-Za-z])\s*$"),
)

_OVERLAP_CODES = {"text_overlap", "mark_overlap", "mark_rim", "line_overlap"}


# --------------------------------------------------------------------------- #
# Small numeric helpers
# --------------------------------------------------------------------------- #

def _ramp(value, low, high):
    """0 below *low*, 1 at or above *high*, linear in between."""
    if value is None:
        return 0.0
    if high <= low:
        return 1.0 if value >= high else 0.0
    return float(min(1.0, max(0.0, (value - low) / (high - low))))


def _ramp_down(value, good, bad):
    """0 at or above *good*, 1 at or below *bad*."""
    if value is None:
        return 0.0
    if bad >= good:
        return 1.0 if value <= bad else 0.0
    return float(min(1.0, max(0.0, (good - value) / (good - bad))))


def _native(value):
    """Convert numpy scalars/arrays into JSON-friendly Python objects."""
    if isinstance(value, dict):
        return {str(key): _native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_native(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        value = float(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    if isinstance(value, np.ndarray):
        return _native(value.tolist())
    return value


def _rect(box):
    return (float(box.x0), float(box.y0), float(box.x1), float(box.y1))


def _intersect(first, second):
    x0 = max(first[0], second[0])
    y0 = max(first[1], second[1])
    x1 = min(first[2], second[2])
    y1 = min(first[3], second[3])
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def _union_area(rects):
    """Exact area of the union of axis-aligned rectangles."""
    clean = [r for r in rects if r[2] > r[0] and r[3] > r[1]]
    if not clean:
        return 0.0
    xs = sorted({r[0] for r in clean} | {r[2] for r in clean})
    area = 0.0
    for left, right in zip(xs, xs[1:]):
        column = [r for r in clean if r[0] <= left and r[2] >= right]
        if not column:
            continue
        spans = sorted((r[1], r[3]) for r in column)
        covered = 0.0
        start, end = spans[0]
        for low, high in spans[1:]:
            if low <= end:
                end = max(end, high)
            else:
                covered += end - start
                start, end = low, high
        covered += end - start
        area += covered * (right - left)
    return float(area)


def _covered_area(rects, covers):
    """Area of the union of *rects* minus the part hidden by *covers*."""
    base = _union_area(rects)
    if base <= 0 or not covers:
        return base
    clipped = []
    for cover in covers:
        for rect in rects:
            hit = _intersect(cover, rect)
            if hit is not None:
                clipped.append(hit)
    return float(max(0.0, base - _union_area(clipped)))


def _word_counts(text):
    cjk = len(_CJK_RE.findall(text))
    stripped = _CJK_RE.sub(" ", text)
    latin = len(_LATIN_WORD_RE.findall(stripped))
    chars = len(re.sub(r"\s+", "", text))
    return cjk + latin, chars


def _fingerprint(array):
    data = np.asanyarray(array)
    try:
        return (str(data.dtype), data.shape, data.tobytes())
    except (TypeError, ValueError):  # object arrays (dates, categories)
        return (str(data.dtype), data.shape, repr(data.tolist()))


# --------------------------------------------------------------------------- #
# Figure traversal
# --------------------------------------------------------------------------- #

def _render(fig, renderer=None, rgba=None):
    if renderer is not None and rgba is not None:
        return renderer, np.asarray(rgba)
    created = RendererAgg(*fig.bbox.size, fig.dpi)
    fig.draw(created)
    return created, np.asarray(created.buffer_rgba())


def _is_colorbar(ax):
    return getattr(ax, "_colorbar", None) is not None or ax.get_label() == "<colorbar>"


def _is_secondary(ax):
    return type(ax).__name__ == "SecondaryAxis"


def _same_panel(first, second):
    if not np.allclose(first.bbox.extents, second.bbox.extents, atol=1.5):
        return False
    twinned = getattr(first, "_twinned_axes", None)
    if twinned is not None and twinned.joined(first, second):
        return True
    return (first.get_shared_x_axes().joined(first, second)
            or first.get_shared_y_axes().joined(first, second))


def _classify_axes(fig):
    """Split visible axes into panels, insets, colorbars and secondary axes."""
    entries = list(_visible_axes(fig.axes))
    by_name = {name: ax for name, ax in entries}
    candidates = []
    insets = []
    colorbars = 0
    secondaries = 0
    for name, ax in entries:
        if _is_colorbar(ax):
            colorbars += 1
            continue
        if _is_secondary(ax):
            secondaries += 1
            continue
        if ".child_axes" in name:
            insets.append((name, ax))
            continue
        candidates.append((name, ax))

    parent = list(range(len(candidates)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            if _same_panel(candidates[i][1], candidates[j][1]):
                root_i, root_j = find(i), find(j)
                if root_i != root_j:
                    parent[max(root_i, root_j)] = min(root_i, root_j)

    groups = {}
    for index, (name, ax) in enumerate(candidates):
        groups.setdefault(find(index), []).append((name, ax))

    panels = []
    for members in groups.values():
        panels.append(dict(
            name=members[0][0],
            names=[item[0] for item in members],
            axes=[item[1] for item in members],
            bbox=members[0][1].bbox,
        ))
    return by_name, panels, insets, colorbars, secondaries


def _grid_layout(panels):
    """Return (rows, columns, row-major panel order)."""
    if not panels:
        return 0, 0, []
    boxes = [panel["bbox"] for panel in panels]
    tol_y = max(1.0, 0.5 * float(np.median([box.height for box in boxes])))
    tol_x = max(1.0, 0.5 * float(np.median([box.width for box in boxes])))
    order = sorted(range(len(panels)), key=lambda i: (-boxes[i].y0, boxes[i].x0))
    rows = []
    for index in order:
        centre = (boxes[index].y0 + boxes[index].y1) / 2
        for row in rows:
            if abs(row["centre"] - centre) <= tol_y:
                row["members"].append(index)
                break
        else:
            rows.append(dict(centre=centre, members=[index]))
    rows.sort(key=lambda row: -row["centre"])
    ordered = []
    for row in rows:
        ordered.extend(sorted(row["members"],
                              key=lambda i: (boxes[i].x0 + boxes[i].x1) / 2))
    centres = sorted((box.x0 + box.x1) / 2 for box in boxes)
    columns = 1
    for left, right in zip(centres, centres[1:]):
        if right - left > tol_x:
            columns += 1
    return len(rows), columns, ordered


def _role(name):
    if "legend" in name:
        return "legend"
    if ".tick[" in name:
        return "tick"
    if "axis.offset" in name:
        return "axis_offset"
    if re.search(r"axis\.label$", name):
        return "axis_label"
    if "title" in name:
        return "title"
    if ".text[" in name:
        return "annotation"
    return "figure_text"


def _dimension(name):
    match = re.search(r"\.([xyz])axis\.", name)
    return match.group(1) if match else None


def _text_entry(name, text, ax, renderer):
    value = text.get_text().strip()
    if not value or not text.get_visible() or text.get_alpha() == 0:
        return None
    if isinstance(text, Annotation) and not text._check_xy(renderer):
        return None
    box = Text.get_window_extent(text, renderer)
    if not np.isfinite(box.extents).all():
        return None
    return dict(name=name, text=text, value=value, ax=ax, role=_role(name),
                dimension=_dimension(name), box=box,
                fontsize=float(text.get_fontsize()))


def _text_entries(fig, axes_by_name, renderer):
    entries = []
    for name, text in _labels(fig, "figure"):
        entry = _text_entry(name, text, None, renderer)
        if entry is not None:
            entries.append(entry)
    for ax_name, ax in axes_by_name.items():
        for name, text in _axes_labels(ax, ax_name):
            entry = _text_entry(name, text, ax, renderer)
            if entry is not None:
                entries.append(entry)
    return entries


def _all_legends(fig, axes_by_name):
    items = []
    for name, legend in _figure_legends(fig):
        items.append((name, legend, None))
    for ax_name, ax in axes_by_name.items():
        for name, legend in _legends(ax, ax_name):
            items.append((name, legend, ax))
    return items


# --------------------------------------------------------------------------- #
# Series extraction
# --------------------------------------------------------------------------- #

def _label_of(artist):
    if artist is None or not hasattr(artist, "get_label"):
        return ""
    label = artist.get_label()
    if not isinstance(label, str) or not label or label.startswith("_"):
        return ""
    return label.strip()


def _rgba_of(artist):
    if artist is None:
        return None
    try:
        if isinstance(artist, Line2D):
            colour = artist.get_color()
        elif hasattr(artist, "get_facecolor"):
            colour = np.asarray(artist.get_facecolor())
            colour = colour[0] if colour.ndim > 1 else colour
        elif hasattr(artist, "get_edgecolor"):
            colour = np.asarray(artist.get_edgecolor())
            colour = colour[0] if colour.ndim > 1 else colour
        else:
            return None
        rgba = to_rgba(colour, getattr(artist, "get_alpha", lambda: None)())
    except (ValueError, TypeError, IndexError):
        return None
    return tuple(round(float(channel), 3) for channel in rgba)


def _marker_of(artist):
    if isinstance(artist, Line2D):
        marker = artist.get_marker()
        if marker in (None, "", " ", "None", "none"):
            return None
        return str(marker)
    if isinstance(artist, PathCollection):
        paths = artist.get_paths()
        if not paths:
            return None
        vertices = np.round(np.asarray(paths[0].vertices, dtype=float), 3)
        digest = hashlib.sha1(np.ascontiguousarray(vertices).tobytes()).hexdigest()[:12]
        return f"path:{digest}"
    return None


def _linestyle_of(artist):
    if isinstance(artist, Line2D):
        return str(artist.get_linestyle())
    return None


def _is_continuous(artist):
    return (getattr(artist, "get_array", None) is not None
            and artist.get_array() is not None
            and getattr(artist, "get_cmap", None) is not None)


def _band_data(artist, ax):
    if not isinstance(artist, PolyCollection) or artist.get_transform() != ax.transData:
        return None
    paths = artist.get_paths()
    if not paths:
        return None
    vertices = np.asarray(paths[0].vertices, dtype=float)
    if vertices.ndim != 2 or vertices.shape[1] < 2 or len(vertices) < 3:
        return None
    return vertices[:, 0], vertices[:, 1]


def _series_units(axes):
    """Logical data series of one panel (twins merged, containers counted once)."""
    units = []
    for ax in axes:
        claimed = set()
        for container in ax.containers:
            if isinstance(container, ErrorbarContainer):
                kind = "errorbar"
                members = []
                for item in container.lines:
                    members.extend(item if isinstance(item, (list, tuple)) else [item])
            elif isinstance(container, BarContainer):
                kind = "bar"
                members = list(container.patches)
            elif isinstance(container, StemContainer):
                kind = "stem"
                members = []
                for item in container.lines:
                    members.extend(item if isinstance(item, (list, tuple)) else [item])
            else:
                continue
            for member in members:
                claimed.add(id(member))
            artist = members[0] if members else None
            units.append(dict(kind=kind, ax=ax, artist=artist,
                              label=_label_of(container) or _label_of(artist),
                              color=_rgba_of(artist), marker=_marker_of(artist),
                              linestyle=_linestyle_of(artist), continuous=False,
                              band=None))

        for line in ax.lines:
            if id(line) in claimed or not line.get_visible():
                continue
            if line.get_transform() != ax.transData:
                continue  # axhline/axvline and other reference guides
            if len(line.get_xdata(orig=False)) == 0:
                continue
            units.append(dict(kind="line", ax=ax, artist=line, label=_label_of(line),
                              color=_rgba_of(line), marker=_marker_of(line),
                              linestyle=_linestyle_of(line), continuous=False,
                              band=None))

        for collection in ax.collections:
            if id(collection) in claimed or not collection.get_visible():
                continue
            if isinstance(collection, PathCollection):
                if collection.get_offset_transform() != ax.transData:
                    continue
                if not len(collection.get_offsets()):
                    continue
                kind = "scatter"
            elif isinstance(collection, PolyCollection):
                kind = "band"
            elif isinstance(collection, QuadMesh):
                kind = "mesh"
            elif isinstance(collection, LineCollection):
                if not _label_of(collection):
                    continue  # reference guides and raw error bars
                kind = "lines"
            else:
                if not _label_of(collection):
                    continue
                kind = "collection"
            units.append(dict(kind=kind, ax=ax, artist=collection,
                              label=_label_of(collection), color=_rgba_of(collection),
                              marker=_marker_of(collection), linestyle=None,
                              continuous=_is_continuous(collection),
                              band=_band_data(collection, ax)))

        for image in ax.images:
            if not image.get_visible():
                continue
            units.append(dict(kind="image", ax=ax, artist=image, label=_label_of(image),
                              color=None, marker=None, linestyle=None, continuous=True,
                              band=None))

    _merge_bands(units)
    return units


def _merge_bands(units):
    """Fold a fill_between band into the line it decorates (1 band != 1 series)."""
    lines = [unit for unit in units if unit["kind"] == "line"]
    for band in [unit for unit in units if unit["kind"] == "band"]:
        band_label = band["label"]
        for line in lines:
            if line["ax"] is not band["ax"]:
                continue
            if band_label and line["label"] and band_label == line["label"]:
                band["merged_into"] = line
                break
            data = band["band"]
            if data is None:
                continue
            band_x, band_y = data
            try:
                line_x = np.asarray(line["artist"].get_xdata(orig=False), dtype=float)
                line_y = np.asarray(line["artist"].get_ydata(orig=False), dtype=float)
            except (TypeError, ValueError):
                continue
            if line_x.size == 0 or line_y.size != line_x.size:
                continue
            unique = np.unique(np.round(band_x, 6))
            if unique.size != line_x.size or not np.allclose(np.sort(unique),
                                                             np.sort(np.round(line_x, 6))):
                continue
            if line_y.min() < band_y.min() - 1e-9 or line_y.max() > band_y.max() + 1e-9:
                continue
            band["merged_into"] = line
            break
    return units


def _counted_units(units):
    return [unit for unit in units if unit.get("merged_into") is None]


# --------------------------------------------------------------------------- #
# Legends
# --------------------------------------------------------------------------- #

def _legend_handles(legend):
    handles = getattr(legend, "legend_handles", None)
    if handles is None:
        handles = getattr(legend, "legendHandles", [])
    return list(handles)


def _legend_items(legend):
    return [(handle, text.get_text().strip())
            for handle, text in zip(_legend_handles(legend), legend.get_texts())]


def _handle_style(handle):
    return (_rgba_of(handle), _marker_of(handle), _linestyle_of(handle))


def _legend_signature(legend):
    items = []
    for handle, label in _legend_items(legend):
        items.append((label,) + _handle_style(handle))
    return tuple(sorted(items, key=lambda item: (item[0], str(item[1:]))))


def _legend_stats(legends):
    signatures = {}
    for name, legend, _ax in legends:
        signatures.setdefault(_legend_signature(legend), []).append(name)
    item_total = sum(len(_legend_items(legend)) for _name, legend, _ax in legends)
    unique_labels = {label for _name, legend, _ax in legends
                     for _handle, label in _legend_items(legend) if label}
    duplicates = sum(len(names) - 1 for names in signatures.values() if len(names) > 1)
    groups = [dict(labels=[item[0] for item in signature], count=len(names), legends=names)
              for signature, names in signatures.items() if len(names) > 1]
    return dict(
        legend_count=len(legends),
        legend_item_count=item_total,
        legend_unique_item_count=len(unique_labels),
        repeated_legend_count=duplicates,
        legend_duplicate_groups=groups,
        legend_signatures=signatures,
    )


# --------------------------------------------------------------------------- #
# Lexical detection
# --------------------------------------------------------------------------- #

def _defined_terms(plan, allowlist_terms):
    defined = set()
    sources = []
    if plan:
        for key in ("caption", "figure_caption", "title"):
            value = plan.get(key)
            if isinstance(value, str):
                sources.append(value)
        for key in ("defined_terms", "abbreviations", "glossary", "terms"):
            value = plan.get(key)
            if isinstance(value, dict):
                defined.update(str(item).upper() for item in value)
            elif isinstance(value, (list, tuple, set)):
                defined.update(str(item).upper() for item in value)
            elif isinstance(value, str):
                sources.append(value)
    for source in sources:
        defined.update(_ABBREV_RE.findall(source))
        for _phrase, acronym in _INLINE_DEFINITION_RE.findall(source):
            defined.add(acronym)
    allowlist = {str(item).upper() for item in (allowlist_terms or ())}
    return defined, allowlist


def _scan_abbreviations(entries, plan, allowlist_terms):
    defined, allowlist = _defined_terms(plan, allowlist_terms)
    inline = set()
    for entry in entries:
        for _phrase, acronym in _INLINE_DEFINITION_RE.findall(entry["value"]):
            inline.add(acronym)
    detected = []
    for entry in entries:
        if _NUMERIC_LIKE_RE.fullmatch(entry["value"]):
            continue
        for token in _ABBREV_RE.findall(entry["value"]):
            if token not in detected:
                detected.append(token)
    undefined = [token for token in detected
                 if token not in _DEFAULT_ALLOWLIST
                 and token not in allowlist
                 and token not in defined
                 and token not in inline]
    return dict(abbreviation_count=len(detected),
                abbreviations_detected=detected,
                undefined_abbreviation_count=len(undefined),
                undefined_abbreviations=undefined)


def _scan_internal_ids(entries, allowlist_terms):
    allowlist = [str(item).lower() for item in (allowlist_terms or ())]
    found = []
    for entry in entries:
        if _NUMERIC_LIKE_RE.fullmatch(entry["value"]):
            continue
        for match in _INTERNAL_ID_RE.findall(entry["value"]):
            token = match if isinstance(match, str) else match[0]
            lowered = token.lower()
            if any(term == lowered or term in lowered or lowered in term for term in allowlist):
                continue
            if token not in found:
                found.append(token)
    return dict(internal_experiment_id_count=len(found),
                internal_experiment_ids=found)


def _scan_decimals(entries):
    offenders = []
    groups = {}
    for entry in entries:
        if entry["role"] not in ("tick", "annotation", "legend"):
            continue
        value = entry["value"]
        if _SCIENTIFIC_RE.search(value) or _PVALUE_RE.search(value) or _DATE_RE.search(value):
            continue
        matches = _DECIMAL_RE.findall(value)
        if not matches:
            continue
        digits = max(len(match.split(".")[1]) for match in matches)
        key = (id(entry["ax"]), entry["role"], entry["dimension"])
        groups.setdefault(key, []).append((entry["name"], digits))
        if digits > 4:
            offenders.append((entry["name"], value))
    inconsistent = []
    for key, items in groups.items():
        counts = {digits for _name, digits in items}
        if len(items) >= 3 and len(counts) > 1 and max(counts) >= 2:
            inconsistent.append(items[0][0])
            offenders.append((items[0][0], f"inconsistent precision in {len(items)} labels"))
    return dict(excessive_decimal_count=len(offenders),
                excessive_decimal_examples=[name for name, _value in offenders[:12]],
                excessive_decimal_values=[value for _name, value in offenders[:12]],
                inconsistent_precision_groups=inconsistent)


def _scan_statistics(entries, plan):
    if plan:
        declared = plan.get("statistical_definition_conflicts")
        if isinstance(declared, int):
            return dict(statistical_definition_conflict_count=max(0, declared),
                        statistical_definitions_detected=[], source="plan")
        declared = plan.get("statistical_definitions")
        if isinstance(declared, (list, tuple, set, dict)):
            names = [str(item) for item in declared]
            return dict(statistical_definition_conflict_count=max(0, len(set(names)) - 1),
                        statistical_definitions_detected=sorted(set(names)), source="plan")
    detected = []
    for entry in entries:
        if entry["role"] not in ("legend", "annotation", "title", "axis_label", "figure_text"):
            continue
        for token, pattern in _STAT_TOKENS.items():
            if pattern.search(entry["value"]) and token not in detected:
                detected.append(token)
    return dict(statistical_definition_conflict_count=max(0, len(detected) - 1),
                statistical_definitions_detected=detected, source="figure")


def _panel_label(panel, entries, renderer):
    candidates = [entry for entry in entries
                  if entry["role"] == "title" and entry["ax"] in panel["axes"]]
    for entry in candidates:
        label = _match_panel_label(entry["value"])
        if label:
            return label
    box = panel["bbox"]
    for entry in entries:
        if entry["role"] != "annotation" or entry["ax"] not in panel["axes"]:
            continue
        centre = entry["box"].get_points().mean(axis=0)
        inside = (box.x0 <= centre[0] <= box.x1 and box.y0 <= centre[1] <= box.y1)
        if not inside:
            continue
        top_left = (centre[0] <= box.x0 + 0.4 * box.width
                    and centre[1] >= box.y0 + 0.6 * box.height)
        if not top_left:
            continue
        label = _match_panel_label(entry["value"])
        if label:
            return label
    return None


def _match_panel_label(value):
    text = value.strip()
    for pattern in _PANEL_LABEL_PATTERNS:
        match = pattern.match(text)
        if match:
            return match.group(1)
    return None


def _unit_family(label):
    if not label:
        return None
    candidates = []
    for match in re.findall(r"\(([^)]*)\)|\[([^\]]*)\]", label):
        candidates.extend(part for part in match if part)
    tail = re.split(r"[,(]", label)[-1].strip()
    if tail and tail != label.strip():
        candidates.append(tail)
    for candidate in candidates:
        token = candidate.strip().lower().replace(" ", "")
        if not token:
            continue
        for family, units in _UNIT_FAMILIES:
            if token in units:
                return family
    return None


def _mixed_metrics(panels, entries, plan):
    families = {}
    for panel in panels:
        for ax in panel["axes"]:
            for entry in entries:
                if entry["ax"] is ax and entry["role"] == "axis_label" \
                        and entry["dimension"] == "y":
                    family = _unit_family(entry["value"])
                    if family:
                        families.setdefault(family, []).append(panel["name"])
    declared = False
    if plan:
        declared = bool(plan.get("synthesis") or plan.get("declared_synthesis")
                        or plan.get("mixed_metrics_allowed") or plan.get("combines_metrics"))
    count = len(families) if len(families) > 1 else 0
    return dict(mixed_unrelated_metrics=count,
                mixed_metric_families=sorted(families),
                mixed_metrics_declared=declared)


# --------------------------------------------------------------------------- #
# Plan helpers
# --------------------------------------------------------------------------- #

def _plan_claims(plan):
    if not plan:
        return []
    for key in ("independent_claims", "claims", "independent_claim_count"):
        value = plan.get(key)
        if isinstance(value, int):
            return [f"claim_{i}" for i in range(value)]
        if isinstance(value, (list, tuple)):
            return [item if isinstance(item, str) else str(item.get("claim", item))
                    for item in value]
    return []


def _plan_conditions(plan):
    if not plan:
        return None
    for key in ("experimental_conditions", "conditions", "experimental_condition_count"):
        value = plan.get(key)
        if isinstance(value, int):
            return value
        if isinstance(value, (list, tuple, set)):
            return len(value)
    return None


def _claim_linkage(plan, panels, entries):
    claims = _plan_claims(plan)
    if not plan or not claims:
        return None
    explicit = plan.get("panel_claims")
    if isinstance(explicit, dict):
        linked = 0
        for index, panel in enumerate(panels):
            if panel["name"] in explicit or str(index) in explicit or index in explicit:
                linked += 1
        return linked / len(panels) if panels else None
    claim_tokens = [set(_LATIN_WORD_RE.findall(claim.lower())) for claim in claims]
    linked = 0
    for panel in panels:
        titles = [entry["value"].lower() for entry in entries
                  if entry["ax"] in panel["axes"] and entry["role"] == "title"]
        tokens = set()
        for title in titles:
            tokens.update(_LATIN_WORD_RE.findall(title))
        if any(tokens & claim for claim in claim_tokens):
            linked += 1
    return linked / len(panels) if panels else None


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #

def _components(metrics, profile, exempt):
    weights = profile["weights"]
    ceiling = 2.0
    parts = {}

    def add(name, penalty, raw, detail=""):
        parts[name] = dict(raw=raw, penalty=round(float(penalty), 4),
                           weight=float(weights.get(name, 0.0)),
                           points=round(float(penalty) * float(weights.get(name, 0.0)), 4),
                           detail=detail)

    def crowded(name, penalty, raw, detail, severe):
        """Overcrowding penalties are suppressed for coherent small multiples."""
        if exempt and raw < ceiling * severe:
            add(name, 0.0, raw, detail + " (suppressed: coherent small multiples)")
        else:
            add(name, penalty, raw, detail)

    crowded("series_load",
            _ramp(metrics["max_series_per_panel"], profile["warn_series_per_panel"],
                  profile["severe_series_per_panel"]),
            metrics["max_series_per_panel"], "max logical series in one panel",
            profile["severe_series_per_panel"])
    crowded("panel_load",
            _ramp(metrics["panel_count"], profile["max_panels"], profile["severe_panels"]),
            metrics["panel_count"], "visible primary panels", profile["severe_panels"])
    add("legend_duplication",
        _ramp(metrics["repeated_legend_count"], 0, profile["severe_repeated_legends"]),
        metrics["repeated_legend_count"], "redundant legend copies")
    add("legend_overlap", float(metrics["legend_data_overlap_fraction"]),
        metrics["legend_data_overlap_fraction"], "legends covering data")
    crowded("color_load",
            _ramp(metrics["distinct_color_count"], profile["max_distinct_colors"],
                  profile["severe_distinct_colors"]),
            metrics["distinct_color_count"], "distinct semantic series colours",
            profile["severe_distinct_colors"])
    crowded("text_density",
            _ramp(metrics["words_per_cm2"], profile["warn_words_per_cm2"],
                  profile["severe_words_per_cm2"]),
            metrics["words_per_cm2"], "words per cm2", profile["severe_words_per_cm2"])
    crowded("text_area",
            _ramp(metrics["text_area_fraction"], profile["warn_text_area_fraction"],
                  profile["severe_text_area_fraction"]),
            metrics["text_area_fraction"], "text bbox area / figure area",
            profile["severe_text_area_fraction"])
    crowded("tick_density",
            _ramp(metrics["tick_label_density"], profile["warn_tick_labels_per_10mm"],
                  profile["severe_tick_labels_per_10mm"]),
            metrics["tick_label_density"], "tick labels per 10 mm",
            profile["severe_tick_labels_per_10mm"])
    add("overlap", _ramp(metrics["overlap_count"], profile["warn_overlaps"],
                         profile["severe_overlaps"]),
        metrics["overlap_count"], "text/mark overlaps reported by audit_figure")
    add("internal_ids", _ramp(metrics["internal_experiment_id_count"], 0, 2),
        metrics["internal_experiment_id_count"], "internal development identifiers")
    add("abbreviations",
        _ramp(metrics["undefined_abbreviation_count"], profile["max_undefined_abbreviations"],
              profile["severe_undefined_abbreviations"]),
        metrics["undefined_abbreviation_count"], "undefined abbreviations")
    add("font_legibility",
        _ramp_down(metrics["effective_font_pt_min"], profile["warn_effective_font_pt"],
                   profile["min_effective_font_pt"]),
        metrics["effective_font_pt_min"], "smallest effective font size")
    add("decimals", _ramp(metrics["excessive_decimal_count"], 0, 3),
        metrics["excessive_decimal_count"], "over-precise numeric labels")
    add("panel_label_order", 0.0 if metrics["panel_label_order_ok"] else 1.0,
        metrics["panel_label_order_ok"], "row-major panel label monotonicity")
    add("mixed_metrics", _ramp(metrics["mixed_unrelated_metrics"], 0, 2),
        metrics["mixed_unrelated_metrics"], "incompatible y-axis metric families")
    add("stat_conflicts", _ramp(metrics["statistical_definition_conflict_count"], 0, 2),
        metrics["statistical_definition_conflict_count"], "conflicting error definitions")
    add("redundant_encoding", 0.0 if metrics["redundant_encoding_ok"] else 1.0,
        metrics["redundant_encoding_ok"], "colour-only encoding in multi-series panels")
    add("single_column_grid", 1.0 if metrics["single_column_grid_violation"] else 0.0,
        metrics["single_column_grid_violation"], "grid too wide for a single column")
    crowded("reading_difficulty", metrics["cross_panel_reading_difficulty"],
            metrics["cross_panel_reading_difficulty"], "cross-panel reading difficulty", 1.0)
    crowded("duplicate_text",
            _ramp(metrics["duplicate_text_fraction"], profile["warn_duplicate_text_fraction"],
                  profile["severe_duplicate_text_fraction"]),
            metrics["duplicate_text_fraction"], "repeated label strings",
            profile["severe_duplicate_text_fraction"])
    crowded("data_area",
            _ramp_down(metrics["effective_data_area_ratio"],
                       profile["min_effective_data_area_ratio"],
                       profile["severe_effective_data_area_ratio"]),
            metrics["effective_data_area_ratio"], "usable data area / figure area",
            profile["severe_effective_data_area_ratio"])
    return parts


def _tier(score, profile):
    thresholds = profile["tier_thresholds"]
    if score >= thresholds["severe"]:
        return "severe"
    if score >= thresholds["overloaded"]:
        return "overloaded"
    if score >= thresholds["moderate"]:
        return "moderate"
    return "clean"


def _finding(code, severity, metric, value, threshold, message, obj):
    return dict(code=code, severity=severity, metric=metric, value=value,
                threshold=threshold, message=message, object=obj)


def _findings(metrics, profile, exempt):
    findings = []
    ceiling = 2.0

    def crowded_ok(value, severe):
        return exempt and value < ceiling * severe

    if metrics["panel_count"] > profile["max_panels"] \
            and not crowded_ok(metrics["panel_count"], profile["severe_panels"]):
        findings.append(_finding(
            "panel_count_high", "warning", "panel_count", metrics["panel_count"],
            profile["max_panels"],
            f"{metrics['panel_count']} panels exceed the {profile['max_panels']}-panel "
            "comfort limit. Consider small multiples with a shared legend.",
            "figure"))

    if metrics["max_series_per_panel"] > profile["warn_series_per_panel"] \
            and not crowded_ok(metrics["max_series_per_panel"],
                               profile["severe_series_per_panel"]):
        severe = metrics["max_series_per_panel"] > profile["severe_series_per_panel"]
        findings.append(_finding(
            "series_overload", "error" if severe else "warning", "max_series_per_panel",
            metrics["max_series_per_panel"], profile["warn_series_per_panel"],
            f"A panel carries {metrics['max_series_per_panel']} logical series "
            f"(comfort limit {profile['warn_series_per_panel']}). Facet or aggregate.",
            "figure"))

    if metrics["repeated_legend_count"] > 0:
        findings.append(_finding(
            "legend_duplication", "warning", "repeated_legend_count",
            metrics["repeated_legend_count"], 0,
            f"{metrics['repeated_legend_count']} legend(s) repeat an identical legend. "
            "Consolidate into one shared figure legend.",
            "figure"))

    if metrics["legend_data_overlap_fraction"] > 0:
        findings.append(_finding(
            "legend_data_overlap", "warning", "legend_data_overlap_fraction",
            metrics["legend_data_overlap_fraction"], 0.0,
            "Legend boxes cover data. Move them outside the plot area or use direct labels.",
            "figure"))

    if metrics["distinct_color_count"] > profile["max_distinct_colors"] \
            and not crowded_ok(metrics["distinct_color_count"],
                               profile["severe_distinct_colors"]):
        findings.append(_finding(
            "color_overload", "warning", "distinct_color_count",
            metrics["distinct_color_count"], profile["max_distinct_colors"],
            f"{metrics['distinct_color_count']} distinct series colours exceed the "
            f"{profile['max_distinct_colors']}-colour comfort limit.",
            "figure"))

    if metrics["words_per_cm2"] > profile["warn_words_per_cm2"] \
            and not crowded_ok(metrics["words_per_cm2"], profile["severe_words_per_cm2"]):
        findings.append(_finding(
            "text_density_high", "warning", "words_per_cm2", metrics["words_per_cm2"],
            profile["warn_words_per_cm2"],
            f"Text density is {metrics['words_per_cm2']:.2f} words/cm2 "
            f"(comfort limit {profile['warn_words_per_cm2']}). Move detail to the caption.",
            "figure"))

    if metrics["text_area_fraction"] > profile["warn_text_area_fraction"] \
            and not crowded_ok(metrics["text_area_fraction"],
                               profile["severe_text_area_fraction"]):
        findings.append(_finding(
            "text_area_high", "suggestion", "text_area_fraction",
            metrics["text_area_fraction"], profile["warn_text_area_fraction"],
            f"Text occupies {metrics['text_area_fraction']:.0%} of the canvas.",
            "figure"))

    if metrics["tick_label_density"] > profile["warn_tick_labels_per_10mm"] \
            and not crowded_ok(metrics["tick_label_density"],
                               profile["severe_tick_labels_per_10mm"]):
        findings.append(_finding(
            "tick_density_high", "warning", "tick_label_density",
            metrics["tick_label_density"], profile["warn_tick_labels_per_10mm"],
            f"{metrics['tick_label_density']:.2f} tick labels per 10 mm. Thin the ticks.",
            "figure"))

    if metrics["overlap_count"] > profile["warn_overlaps"]:
        findings.append(_finding(
            "text_or_mark_overlap", "error" if metrics["overlap_count"] > profile["severe_overlaps"]
            else "warning", "overlap_count", metrics["overlap_count"],
            profile["warn_overlaps"],
            f"{metrics['overlap_count']} text/mark overlap(s) detected by audit_figure.",
            "figure"))

    if metrics["internal_experiment_id_count"] > profile["max_internal_experiment_ids"]:
        findings.append(_finding(
            "internal_experiment_id", "error", "internal_experiment_id_count",
            metrics["internal_experiment_id_count"], profile["max_internal_experiment_ids"],
            "Internal development identifiers are visible: "
            + ", ".join(metrics["internal_experiment_ids"][:8]),
            "figure"))

    if metrics["undefined_abbreviation_count"] > profile["max_undefined_abbreviations"]:
        findings.append(_finding(
            "undefined_abbreviation", "warning", "undefined_abbreviation_count",
            metrics["undefined_abbreviation_count"], profile["max_undefined_abbreviations"],
            "Undefined abbreviations: " + ", ".join(metrics["undefined_abbreviations"][:8]),
            "figure"))

    font_min = metrics["effective_font_pt_min"]
    if font_min is not None and font_min < profile["warn_effective_font_pt"] - 0.05:
        severe = font_min < profile["min_effective_font_pt"] - 0.05
        thresh = profile["min_effective_font_pt"] if severe else profile["warn_effective_font_pt"]
        findings.append(_finding(
            "font_too_small", "error" if severe else "warning", "effective_font_pt_min",
            font_min, thresh,
            f"Smallest effective text is {font_min:.1f} pt at the "
            f"placed width (target >= {thresh} pt).",
            "figure"))

    if metrics["excessive_decimal_count"] > 0:
        findings.append(_finding(
            "excessive_decimals", "warning", "excessive_decimal_count",
            metrics["excessive_decimal_count"], profile["max_fractional_digits"],
            f"{metrics['excessive_decimal_count']} label(s) use more than "
            f"{profile['max_fractional_digits']} fractional digits or inconsistent precision.",
            "figure"))

    if not metrics["panel_label_order_ok"]:
        findings.append(_finding(
            "panel_label_order", "error", "panel_label_order_ok", False, True,
            "Panel labels are not in row-major order: "
            + "|".join(metrics["panel_labels_detected"]),
            "figure"))

    if metrics["mixed_unrelated_metrics"] > profile["max_mixed_metrics"] \
            and not metrics["mixed_metrics_declared"]:
        findings.append(_finding(
            "mixed_unrelated_metrics", "warning", "mixed_unrelated_metrics",
            metrics["mixed_unrelated_metrics"], profile["max_mixed_metrics"],
            "Incompatible y-axis metrics are mixed without a declared synthesis: "
            + ", ".join(metrics["mixed_metric_families"]),
            "figure"))

    if metrics["statistical_definition_conflict_count"] > profile["max_statistical_definition_conflicts"]:
        findings.append(_finding(
            "statistical_definition_conflict", "warning",
            "statistical_definition_conflict_count",
            metrics["statistical_definition_conflict_count"],
            profile["max_statistical_definition_conflicts"],
            "Conflicting error definitions: "
            + ", ".join(metrics["statistical_definitions_detected"]),
            "figure"))

    if not metrics["redundant_encoding_ok"]:
        findings.append(_finding(
            "redundant_encoding_missing", "suggestion", "redundant_encoding_ok", False, True,
            "Multi-series panels rely on colour alone. Add linestyle or marker redundancy.",
            "figure"))

    if metrics["single_column_grid_violation"]:
        findings.append(_finding(
            "single_column_grid_violation", "warning", "single_column_grid_violation",
            True, False,
            f"A {metrics['grid_columns']}-column numeric grid is placed at "
            f"{metrics['placed_width_mm']:.1f} mm, which is too narrow for a single column.",
            "figure"))

    if metrics["duplicate_text_fraction"] > profile["warn_duplicate_text_fraction"] \
            and not crowded_ok(metrics["duplicate_text_fraction"],
                               profile["severe_duplicate_text_fraction"]):
        findings.append(_finding(
            "duplicate_text", "suggestion", "duplicate_text_fraction",
            metrics["duplicate_text_fraction"], profile["warn_duplicate_text_fraction"],
            f"{metrics['duplicate_text_fraction']:.0%} of label strings are repeats.",
            "figure"))

    if metrics["effective_data_area_ratio"] < profile["min_effective_data_area_ratio"] \
            and not crowded_ok(metrics["effective_data_area_ratio"],
                               profile["severe_effective_data_area_ratio"]):
        findings.append(_finding(
            "low_data_area", "suggestion", "effective_data_area_ratio",
            metrics["effective_data_area_ratio"], profile["min_effective_data_area_ratio"],
            f"Only {metrics['effective_data_area_ratio']:.0%} of the canvas is usable data area.",
            "figure"))

    if metrics["independent_claim_count"] is not None \
            and metrics["independent_claim_count"] > profile["max_independent_claims"]:
        findings.append(_finding(
            "claim_overload", "warning", "independent_claim_count",
            metrics["independent_claim_count"], profile["max_independent_claims"],
            f"The plan declares {metrics['independent_claim_count']} independent claims "
            f"(comfort limit {profile['max_independent_claims']}). Split the figure.",
            "figure"))

    return findings


# --------------------------------------------------------------------------- #
# Public API: inspection
# --------------------------------------------------------------------------- #

def inspect_density(fig, *, plan=None, width_mm=None, profile="default",
                    chart_family="auto", policy=None, allowlist_terms=None,
                    renderer=None, rgba=None):
    """Measure the information load of a live figure without mutating it."""
    resolved = _resolve_profile(profile, policy)
    renderer, buffer = _render(fig, renderer, rgba)

    axes_by_name, panels, insets, colorbars, secondaries = _classify_axes(fig)
    entries = _text_entries(fig, axes_by_name, renderer)
    legends = _all_legends(fig, axes_by_name)
    legend_stats = _legend_stats(legends)
    rows, columns, order = _grid_layout(panels)

    fig_box = fig.bbox
    fig_area = max(float(fig_box.width) * float(fig_box.height), 1e-9)
    current_width_mm = float(fig.get_figwidth()) * 25.4
    current_height_mm = float(fig.get_figheight()) * 25.4
    placed_width_mm = float(width_mm) if width_mm else current_width_mm
    scale = placed_width_mm / current_width_mm if current_width_mm else 1.0
    placed_height_mm = current_height_mm * scale
    placed_area_cm2 = max(placed_width_mm * placed_height_mm / 100.0, 1e-9)

    # --- series, colours, markers ------------------------------------------
    panel_units = []
    for panel in panels:
        panel["units"] = _series_units(panel["axes"])
        panel_units.append(panel["units"])
    series_per_panel = [len(_counted_units(units)) for units in panel_units]
    all_units = [unit for units in panel_units for unit in _counted_units(units)]

    colours = []
    for unit in all_units:
        if unit["continuous"] or unit["color"] is None:
            continue
        rgba_value = unit["color"]
        if rgba_value[3] == 0:
            continue
        if min(rgba_value[:3]) >= 0.97:  # near-white filler, not a semantic colour
            continue
        if rgba_value not in colours:
            colours.append(rgba_value)
    markers = []
    for unit in all_units:
        if unit["marker"] and unit["marker"] not in markers:
            markers.append(unit["marker"])

    # --- consistency across sibling panels ---------------------------------
    observations = []
    for index, units in enumerate(panel_units):
        for unit in _counted_units(units):
            if unit["label"]:
                observations.append((index, unit["label"], unit["color"], unit["marker"]))
    color_consistency, marker_consistency, collisions = _mapping_consistency(observations)
    linkage = _claim_linkage(plan, panels, entries)
    if len(panels) <= 1 or not observations:
        coherence = None
        coherence_basis = "unavailable"
    else:
        consistency = color_consistency
        if any(obs[3] for obs in observations):
            consistency = 0.6 * color_consistency + 0.4 * marker_consistency
        if collisions:
            consistency *= max(0.0, 1.0 - 0.5 * min(1.0, collisions / max(1, len(observations))))
        if linkage is not None:
            coherence = float(min(1.0, max(0.0, 0.75 * consistency + 0.25 * linkage)))
            coherence_basis = "panels+plan"
        else:
            coherence = float(min(1.0, max(0.0, consistency)))
            coherence_basis = "panels_only"

    # --- text metrics -------------------------------------------------------
    words = 0
    chars = 0
    text_rects = []
    font_sizes = []
    for entry in entries:
        entry_words, entry_chars = _word_counts(entry["value"])
        words += entry_words
        chars += entry_chars
        clipped = _intersect(_rect(entry["box"]), _rect(fig_box))
        if clipped is not None:
            text_rects.append(clipped)
        font_sizes.append(entry["fontsize"] * scale)
    text_area_fraction = _union_area(text_rects) / fig_area

    tick_density = 0.0
    px_to_mm = placed_width_mm / float(fig_box.width) if fig_box.width else 0.0
    tick_groups = {}
    for entry in entries:
        if entry["role"] == "tick" and entry["ax"] is not None:
            tick_groups.setdefault((id(entry["ax"]), entry["dimension"]), []).append(entry)
    for (ax_id, dimension), group in tick_groups.items():
        ax = group[0]["ax"]
        length_px = ax.bbox.width if dimension == "x" else ax.bbox.height
        length_mm = length_px * px_to_mm
        if length_mm <= 0:
            continue
        tick_density = max(tick_density, len(group) / (length_mm / 10.0))

    labels_for_duplicates = []
    for entry in entries:
        if entry["role"] in ("tick", "axis_offset"):
            continue
        value = re.sub(r"\s+", " ", entry["value"]).strip().casefold()
        if not value or _NUMERIC_LIKE_RE.fullmatch(value):
            continue
        labels_for_duplicates.append(value)
    if labels_for_duplicates:
        unique = len(set(labels_for_duplicates))
        duplicate_fraction = (len(labels_for_duplicates) - unique) / len(labels_for_duplicates)
    else:
        duplicate_fraction = 0.0

    # --- overlaps and geometry ---------------------------------------------
    audit_issues = audit_figure(fig, _renderer=renderer, _buffer=buffer)
    overlap_issues = [issue for issue in audit_issues if issue["code"] in _OVERLAP_CODES]
    overlap_objects = {issue["object"] for issue in overlap_issues}

    panel_rects = [_rect(panel["bbox"]) for panel in panels]
    covers = []
    legend_overlapping = 0
    for name, legend, _ax in legends:
        if not legend.get_visible() or legend.get_alpha() == 0:
            continue
        box = _rect(legend.get_window_extent(renderer))
        inside = any(_intersect(box, rect) is not None for rect in panel_rects)
        implicated = any(name in obj for obj in overlap_objects)
        if inside or implicated:
            legend_overlapping += 1
        frame = legend.get_frame()
        if legend.get_frame_on() and frame.get_facecolor()[3] > 0:
            covers.append(box)
    for entry in entries:
        patch = entry["text"].get_bbox_patch()
        if patch is None or not patch.get_visible():
            continue
        if patch.get_facecolor()[3] <= 0 and patch.get_edgecolor()[3] <= 0:
            continue
        covers.append(_rect(patch.get_window_extent(renderer)))
    effective_data_area = _covered_area(panel_rects, covers) / fig_area

    # --- panel labels -------------------------------------------------------
    detected = []
    for index in order:
        label = _panel_label(panels[index], entries, renderer)
        if label:
            detected.append(label)
    order_ok, order_status = _label_order(detected)

    # --- semantics ----------------------------------------------------------
    abbreviations = _scan_abbreviations(entries, plan, allowlist_terms)
    internal_ids = _scan_internal_ids(entries, allowlist_terms)
    decimals = _scan_decimals(entries)
    statistics = _scan_statistics(entries, plan)
    mixed = _mixed_metrics(panels, entries, plan)

    redundant_ok = _redundant_encoding(panel_units)
    single_column_violation = _single_column_violation(
        panels, entries, placed_width_mm, resolved)
    reading_difficulty = _reading_difficulty(
        color_consistency, marker_consistency, order_ok, detected, panel_units, order)

    # --- claims and conditions ---------------------------------------------
    claims = _plan_claims(plan)
    if plan and claims:
        claim_count = len(claims)
        claim_verification = "plan_declared"
    elif plan:
        claim_count = 0
        claim_verification = "plan_declared"
    else:
        claim_count = None
        claim_verification = "unverified"
    conditions = _plan_conditions(plan)
    if conditions is None:
        titles = []
        for panel in panels:
            for entry in entries:
                if entry["ax"] in panel["axes"] and entry["role"] == "title":
                    value = re.sub(r"\s+", " ", entry["value"]).strip().casefold()
                    if value and value not in titles:
                        titles.append(value)
        conditions = len(titles) or len(panels)

    inner_labels = _inner_axis_labels(panels, entries, rows, columns, order)

    metrics = dict(
        panel_count=len(panels),
        inset_count=len(insets),
        colorbar_count=colorbars,
        secondary_axis_count=secondaries,
        grid_rows=rows,
        grid_columns=columns,
        panel_semantic_coherence=coherence,
        panel_semantic_coherence_basis=coherence_basis,
        color_mapping_consistency=color_consistency,
        marker_mapping_consistency=marker_consistency,
        plan_claim_linkage=linkage,
        independent_claim_count=claim_count,
        independent_claim_verification=claim_verification,
        experimental_condition_count=conditions,
        series_per_panel=series_per_panel,
        max_series_per_panel=max(series_per_panel) if series_per_panel else 0,
        legend_count=legend_stats["legend_count"],
        legend_item_count=legend_stats["legend_item_count"],
        legend_unique_item_count=legend_stats["legend_unique_item_count"],
        repeated_legend_count=legend_stats["repeated_legend_count"],
        legend_duplicate_groups=legend_stats["legend_duplicate_groups"],
        distinct_color_count=len(colours),
        marker_type_count=len(markers),
        abbreviation_count=abbreviations["abbreviation_count"],
        abbreviations_detected=abbreviations["abbreviations_detected"],
        undefined_abbreviation_count=abbreviations["undefined_abbreviation_count"],
        undefined_abbreviations=abbreviations["undefined_abbreviations"],
        internal_experiment_id_count=internal_ids["internal_experiment_id_count"],
        internal_experiment_ids=internal_ids["internal_experiment_ids"],
        text_word_count=words,
        text_char_count=chars,
        words_per_cm2=words / placed_area_cm2,
        text_area_fraction=text_area_fraction,
        tick_label_density=tick_density,
        duplicate_text_fraction=duplicate_fraction,
        overlap_count=len(overlap_issues),
        overlap_codes=sorted({issue["code"] for issue in overlap_issues}),
        effective_data_area_ratio=effective_data_area,
        excessive_decimal_count=decimals["excessive_decimal_count"],
        excessive_decimal_examples=decimals["excessive_decimal_examples"],
        legend_data_overlap_fraction=(legend_overlapping / len(legends)) if legends else 0.0,
        mixed_unrelated_metrics=mixed["mixed_unrelated_metrics"],
        mixed_metric_families=mixed["mixed_metric_families"],
        mixed_metrics_declared=mixed["mixed_metrics_declared"],
        cross_panel_reading_difficulty=reading_difficulty,
        panel_label_order_ok=order_ok,
        panel_label_order_status=order_status,
        panel_labels_detected=detected,
        effective_font_pt_min=min(font_sizes) if font_sizes else None,
        effective_font_pt_p10=float(np.percentile(font_sizes, 10)) if font_sizes else None,
        statistical_definition_conflict_count=statistics["statistical_definition_conflict_count"],
        statistical_definitions_detected=statistics["statistical_definitions_detected"],
        redundant_encoding_ok=redundant_ok,
        single_column_grid_violation=single_column_violation,
        inner_axis_label_count=inner_labels,
        placed_width_mm=placed_width_mm,
        placed_height_mm=placed_height_mm,
        current_width_mm=current_width_mm,
        width_scale=scale,
    )

    exemptions = _exemptions(metrics, resolved, claim_verification)
    exempt = bool(exemptions)
    components = _components(metrics, resolved, exempt)
    total_weight = sum(part["weight"] for part in components.values()) or 1.0
    score = 100.0 * sum(part["points"] for part in components.values()) / total_weight
    findings = _findings(metrics, resolved, exempt)

    report = dict(metrics)
    report.update(
        profile=profile if isinstance(profile, str) else "custom",
        chart_family=chart_family,
        chart_family_detected=_detect_family(all_units),
        calibration_status=resolved["calibration_status"],
        calibration_note=CALIBRATION_NOTE,
        complexity_score=round(float(score), 2),
        components=components,
        tier=_tier(score, resolved),
        exemptions_applied=exemptions,
        findings=findings,
        audit_issue_codes=sorted({issue["code"] for issue in audit_issues}),
        policy_overrides=sorted(policy) if policy else [],
    )
    return _native(report)


def _mapping_consistency(observations):
    by_label = {}
    for _index, label, colour, marker in observations:
        by_label.setdefault(label, []).append((colour, marker))
    color_scores = []
    marker_scores = []
    for pairs in by_label.values():
        colours = [colour for colour, _marker in pairs if colour is not None]
        markers = [marker for _colour, marker in pairs if marker is not None]
        if colours:
            color_scores.append(max(colours.count(value) for value in set(colours)) / len(colours))
        if markers:
            marker_scores.append(max(markers.count(value) for value in set(markers)) / len(markers))
    color_consistency = float(np.mean(color_scores)) if color_scores else 1.0
    marker_consistency = float(np.mean(marker_scores)) if marker_scores else 1.0
    colour_to_labels = {}
    for _index, label, colour, _marker in observations:
        if colour is None:
            continue
        colour_to_labels.setdefault(colour, set()).add(label)
    collisions = sum(1 for labels in colour_to_labels.values() if len(labels) > 1)
    return color_consistency, marker_consistency, collisions


def _label_order(labels):
    if not labels:
        return True, "no_labels"
    if len(set(labels)) != len(labels):
        return False, "duplicate_labels"
    cases = {label.isupper() for label in labels}
    if len(cases) > 1:
        return False, "mixed_case_labels"
    values = [ord(label) for label in labels]
    if any(later <= earlier for earlier, later in zip(values, values[1:])):
        return False, "out_of_order"
    return True, "ok"


def _redundant_encoding(panel_units):
    for units in panel_units:
        lines = [unit for unit in _counted_units(units)
                 if unit["kind"] in ("line", "errorbar", "scatter", "stem")]
        if len(lines) < 2:
            continue
        styles = {unit["linestyle"] for unit in lines}
        shapes = {unit["marker"] for unit in lines}
        if len(styles) > 1 or len(shapes) > 1:
            continue
        return False
    return True


def _single_column_violation(panels, entries, placed_width_mm, profile):
    if placed_width_mm > profile["single_column_width_mm"]:
        return False
    numeric_columns = 0
    by_column = {}
    boxes = [panel["bbox"] for panel in panels]
    if not boxes:
        return False
    tol_x = max(1.0, 0.5 * float(np.median([box.width for box in boxes])))
    for panel in panels:
        centre = (panel["bbox"].x0 + panel["bbox"].x1) / 2
        for key in by_column:
            if abs(key - centre) <= tol_x:
                by_column[key].append(panel)
                break
        else:
            by_column[centre] = [panel]
    for members in by_column.values():
        numeric = False
        for panel in members:
            for entry in entries:
                if entry["ax"] in panel["axes"] and entry["role"] == "tick" \
                        and entry["dimension"] == "x":
                    try:
                        float(entry["value"].replace(",", ""))
                    except ValueError:
                        continue
                    numeric = True
                    break
            if numeric:
                break
        if numeric:
            numeric_columns += 1
    return numeric_columns >= profile["max_single_column_grid_columns"] + 1


def _reading_difficulty(color_consistency, marker_consistency, order_ok, labels,
                        panel_units, order):
    transitions = 0.0
    signatures = []
    for units in panel_units:
        signature = frozenset(
            (unit["color"], unit["marker"], unit["linestyle"])
            for unit in _counted_units(units))
        signatures.append(signature)
    if len(signatures) > 1:
        ordered = [signatures[index] for index in order]
        changes = sum(1 for first, second in zip(ordered, ordered[1:]) if first != second)
        transitions = changes / (len(ordered) - 1)
    duplicate = 1.0 if len(set(labels)) != len(labels) else 0.0
    score = (0.40 * (1.0 - color_consistency)
             + 0.15 * (1.0 - marker_consistency)
             + 0.25 * (0.0 if order_ok else 1.0)
             + 0.10 * duplicate
             + 0.10 * transitions)
    return float(min(1.0, max(0.0, score)))


def _inner_axis_labels(panels, entries, rows, columns, order):
    """Count axis labels that sit on inner panels instead of the outer edges."""
    if len(panels) < 2 or not entries:
        return 0
    boxes = [panel["bbox"] for panel in panels]
    tol_y = max(1.0, 0.5 * float(np.median([box.height for box in boxes])))
    tol_x = max(1.0, 0.5 * float(np.median([box.width for box in boxes])))

    row_of = {}
    row_centres = []
    centres_y = [((box.y0 + box.y1) / 2, index) for index, box in enumerate(boxes)]
    for centre, index in sorted(centres_y, reverse=True):
        for row, reference in enumerate(row_centres):
            if abs(reference - centre) <= tol_y:
                row_of[index] = row
                break
        else:
            row_centres.append(centre)
            row_of[index] = len(row_centres) - 1

    col_of = {}
    col_centres = []
    centres_x = [((box.x0 + box.x1) / 2, index) for index, box in enumerate(boxes)]
    for centre, index in sorted(centres_x):
        for column, reference in enumerate(col_centres):
            if abs(reference - centre) <= tol_x:
                col_of[index] = column
                break
        else:
            col_centres.append(centre)
            col_of[index] = len(col_centres) - 1

    last_row = max(row_of.values()) if row_of else 0
    inner = 0
    for entry in entries:
        if entry["role"] != "axis_label" or entry["ax"] is None:
            continue
        for index, panel in enumerate(panels):
            if entry["ax"] not in panel["axes"]:
                continue
            if entry["dimension"] == "y" and col_of.get(index, 0) != 0:
                inner += 1
            elif entry["dimension"] == "x" and row_of.get(index, last_row) != last_row:
                inner += 1
    return inner


def _detect_family(units):
    kinds = {unit["kind"] for unit in units}
    if not kinds:
        return "empty"
    if kinds <= {"line", "errorbar", "band"}:
        return "line"
    if kinds <= {"scatter", "band"}:
        return "scatter"
    if kinds <= {"bar"}:
        return "bar"
    if kinds & {"mesh", "image"}:
        return "heatmap"
    return "mixed"


def _exemptions(metrics, profile, claim_verification):
    """Explain why a dense figure is still readable (anti-false-positive rule)."""
    if metrics["panel_count"] < 2:
        return []
    reasons = []
    if metrics["repeated_legend_count"] > 0 or metrics["legend_count"] > profile["max_legends"]:
        return []
    reasons.append(dict(
        code="shared_legend",
        reason="One shared legend covers every panel; no legend is duplicated.",
        evidence=dict(legend_count=metrics["legend_count"],
                      repeated_legend_count=metrics["repeated_legend_count"])))
    if metrics["panel_semantic_coherence"] is None \
            or metrics["panel_semantic_coherence"] < 0.85:
        return []
    reasons.append(dict(
        code="consistent_method_mapping",
        reason="Method colours and markers are identical across all sibling panels.",
        evidence=dict(panel_semantic_coherence=metrics["panel_semantic_coherence"],
                      color_mapping_consistency=metrics["color_mapping_consistency"],
                      marker_mapping_consistency=metrics["marker_mapping_consistency"])))
    if metrics["effective_font_pt_min"] is None \
            or metrics["effective_font_pt_min"] < profile["min_effective_font_pt"]:
        return []
    reasons.append(dict(
        code="readable_effective_font",
        reason="Smallest effective text stays at or above the minimum print size.",
        evidence=dict(effective_font_pt_min=metrics["effective_font_pt_min"],
                      minimum=profile["min_effective_font_pt"])))
    if metrics["overlap_count"] > 0:
        return []
    reasons.append(dict(
        code="no_overlaps",
        reason="audit_figure reports no text, mark or legend overlaps.",
        evidence=dict(overlap_count=0)))
    if metrics["internal_experiment_id_count"] > 0:
        return []
    reasons.append(dict(
        code="no_internal_identifiers",
        reason="No internal development identifiers are visible.",
        evidence=dict(internal_experiment_id_count=0)))
    if not metrics["panel_label_order_ok"]:
        return []
    reasons.append(dict(
        code="panel_label_order",
        reason="Panel labels follow row-major order without duplicates.",
        evidence=dict(panel_labels_detected=metrics["panel_labels_detected"])))
    if metrics["undefined_abbreviation_count"] > profile["max_undefined_abbreviations"]:
        return []
    reasons.append(dict(
        code="no_undefined_abbreviations",
        reason="Abbreviations are defined, allowlisted or absent.",
        evidence=dict(undefined_abbreviation_count=metrics["undefined_abbreviation_count"])))
    if metrics["mixed_unrelated_metrics"] > 0 and not metrics["mixed_metrics_declared"]:
        return []
    reasons.append(dict(
        code="single_metric_family",
        reason="Panels share one metric family; no undeclared synthesis.",
        evidence=dict(mixed_unrelated_metrics=metrics["mixed_unrelated_metrics"])))
    if metrics["statistical_definition_conflict_count"] > 0:
        return []
    reasons.append(dict(
        code="consistent_statistics",
        reason="Error-bar definitions do not conflict across panels.",
        evidence=dict(statistical_definition_conflict_count=0)))
    if not metrics["redundant_encoding_ok"]:
        return []
    reasons.append(dict(
        code="redundant_encoding",
        reason="Multi-series panels encode methods with more than colour alone.",
        evidence=dict(redundant_encoding_ok=True)))
    if metrics["inner_axis_label_count"] > 0:
        return []
    reasons.append(dict(
        code="outer_edge_labels",
        reason="Axis labels sit on the outer edges only; inner panels stay clean.",
        evidence=dict(inner_axis_label_count=0)))
    if metrics["single_column_grid_violation"]:
        return []
    reasons.append(dict(
        code="grid_fits_placement",
        reason="The grid fits the placed print width.",
        evidence=dict(grid_columns=metrics["grid_columns"],
                      placed_width_mm=metrics["placed_width_mm"])))
    if claim_verification == "plan_declared":
        if (metrics["independent_claim_count"] or 0) > profile["max_independent_claims"]:
            return []
        reasons.append(dict(
            code="coherent_primary_claim",
            reason="The plan declares a coherent primary claim for the matrix.",
            evidence=dict(independent_claim_count=metrics["independent_claim_count"])))
    else:
        reasons.append(dict(
            code="coherent_primary_claim_unverified",
            reason="No plan was supplied; structural coherence is verified but the claim "
                   "count is unverified, so no claim-overload penalty is applied.",
            evidence=dict(independent_claim_verification=claim_verification)))
    reasons.append(dict(
        code="small_multiples_matrix",
        reason="Coherent high-density small multiples: panel-count and overcrowding "
               "findings are suppressed to avoid false positives.",
        evidence=dict(panel_count=metrics["panel_count"],
                      grid_rows=metrics["grid_rows"],
                      grid_columns=metrics["grid_columns"])))
    return reasons


# --------------------------------------------------------------------------- #
# Public API: proposals
# --------------------------------------------------------------------------- #

_SAFE_ACTIONS = {"consolidate_shared_legend", "reflow_layout_for_width"}


def _proposal(action, *, safe_auto, reason, metrics, steps, priority="medium",
              evidence_required=None):
    # Only provably non-semantic layout work may run automatically.
    safe_auto = bool(safe_auto) and action in _SAFE_ACTIONS
    return dict(
        action=action,
        safe_auto=bool(safe_auto),
        requires_user_confirmation=not safe_auto,
        before_after_evidence_required=not safe_auto,
        priority=priority,
        reason=reason,
        trigger_metrics=metrics,
        steps=list(steps),
        evidence_required=evidence_required or (
            [] if safe_auto else ["before/after render at the placed print width",
                                  "data-invariant check"]),
    )


def propose_refactors(density_report, *, plan=None):
    """Turn a density report into concrete, actionable refactoring proposals."""
    metrics = density_report
    proposals = []
    seen = set()

    def push(action, **kwargs):
        if action in seen:
            return
        seen.add(action)
        proposals.append(_proposal(action, **kwargs))

    exempt = bool(metrics.get("exemptions_applied"))
    exempt_note = (" (suppressed for a coherent small-multiples matrix)"
                   if exempt else "")

    if metrics.get("repeated_legend_count", 0) > 0:
        push("consolidate_shared_legend", safe_auto=True, priority="high",
             reason=f"{metrics['repeated_legend_count']} legend(s) are proven identical "
                    "across panels.",
             metrics=dict(repeated_legend_count=metrics["repeated_legend_count"],
                          legend_count=metrics.get("legend_count")),
             steps=["Group per-panel legends by (label, colour, linestyle, marker).",
                    "Replace each duplicate group with one figure legend above or below "
                    "the panel grid.",
                    "Re-run inspect_density and confirm repeated_legend_count == 0."])

    if metrics.get("legend_data_overlap_fraction", 0) > 0:
        push("reflow_layout_for_width", safe_auto=True, priority="high",
             reason="Legend boxes cover data frames or data points.",
             metrics=dict(legend_data_overlap_fraction=metrics["legend_data_overlap_fraction"],
                          overlap_count=metrics.get("overlap_count")),
             steps=["Move the offending legend outside the axes data area.",
                    "Keep the legend order identical to the plotted series order.",
                    "Verify with audit_figure that no mark_overlap/line_overlap remains."])

    font_min = metrics.get("effective_font_pt_min")
    min_pt = 7.0
    if font_min is not None and font_min < min_pt:
        push("reflow_layout_for_width", safe_auto=True, priority="high",
             reason=f"Smallest effective text is {font_min:.1f} pt at the placed width.",
             metrics=dict(effective_font_pt_min=font_min,
                          placed_width_mm=metrics.get("placed_width_mm")),
             steps=["Resize the canvas to the placed print width so text is no longer "
                    "scaled down.",
                    "Lift any text below the minimum readable size.",
                    "Re-measure effective_font_pt_min and overlap_count."])

    if metrics.get("effective_data_area_ratio", 1.0) < 0.35 and not exempt:
        push("reflow_layout_for_width", safe_auto=True, priority="medium",
             reason="Usable data area is a small fraction of the canvas.",
             metrics=dict(effective_data_area_ratio=metrics["effective_data_area_ratio"]),
             steps=["Remove decorative frames and shrink oversized legends.",
                    "Re-run the layout engine and re-measure the data area ratio."])

    if metrics.get("single_column_grid_violation"):
        push("facet_small_multiples", safe_auto=False, priority="high",
             reason="A wide numeric grid is placed in a single column.",
             metrics=dict(grid_columns=metrics.get("grid_columns"),
                          placed_width_mm=metrics.get("placed_width_mm")),
             steps=["Reflow the grid into fewer columns or move it to a double-column "
                    "placement.",
                    "Keep method colours and markers identical across facets.",
                    "Provide before/after renders at the placed width."])

    if metrics.get("panel_count", 0) > 6 and not exempt:
        push("facet_small_multiples", safe_auto=False, priority="high",
             reason=f"{metrics['panel_count']} panels in one figure" + exempt_note,
             metrics=dict(panel_count=metrics["panel_count"],
                          grid_rows=metrics.get("grid_rows"),
                          grid_columns=metrics.get("grid_columns")),
             steps=["Group panels that share an axis into a small-multiples matrix.",
                    "Share one legend and one colour mapping across the matrix.",
                    "Show before/after renders and confirm the claim count is unchanged."])
        push("split_main_auxiliary", safe_auto=False, priority="medium",
             reason="The figure carries more than one primary message.",
             metrics=dict(panel_count=metrics["panel_count"],
                          independent_claim_count=metrics.get("independent_claim_count")),
             steps=["Keep the panels that support the primary claim in the main figure.",
                    "Move auxiliary or diagnostic panels to the supplement.",
                    "Record which panels moved and why."])

    if metrics.get("max_series_per_panel", 0) > 6 and not exempt:
        push("facet_small_multiples", safe_auto=False, priority="high",
             reason=f"A panel carries {metrics['max_series_per_panel']} logical series.",
             metrics=dict(max_series_per_panel=metrics["max_series_per_panel"],
                          series_per_panel=metrics.get("series_per_panel")),
             steps=["Split the series across facets that share x and y scales.",
                    "Or aggregate the series into fewer, more meaningful groups.",
                    "Provide before/after renders plus the aggregation rule."])
        push("switch_chart_type", safe_auto=False, priority="medium",
             reason="Line/point overload can often be reduced by changing the encoding.",
             metrics=dict(max_series_per_panel=metrics["max_series_per_panel"]),
             steps=["Evaluate a heatmap, grouped bar or summary-band encoding.",
                    "Confirm the new encoding preserves the claim and the data.",
                    "Show before/after renders and the data mapping."])

    if metrics.get("distinct_color_count", 0) > 8 and not exempt:
        push("redistribute_visual_hierarchy", safe_auto=False, priority="medium",
             reason=f"{metrics['distinct_color_count']} distinct series colours compete.",
             metrics=dict(distinct_color_count=metrics["distinct_color_count"]),
             steps=["Reserve the strongest colour for the focal series.",
                    "Desaturate or grey out context series.",
                    "Check the result under colour-vision-deficiency simulation."])

    if not metrics.get("redundant_encoding_ok", True):
        push("redistribute_visual_hierarchy", safe_auto=False, priority="medium",
             reason="Multi-series panels encode methods with colour only.",
             metrics=dict(redundant_encoding_ok=False),
             steps=["Add linestyle or marker redundancy per method.",
                    "Verify the mapping is identical across all panels."])

    if metrics.get("internal_experiment_id_count", 0) > 0:
        push("replace_internal_ids", safe_auto=False, priority="high",
             reason="Internal development identifiers are visible to readers.",
             metrics=dict(internal_experiment_id_count=metrics["internal_experiment_id_count"],
                          internal_experiment_ids=metrics.get("internal_experiment_ids")),
             steps=["Map every internal identifier to a reader-facing name.",
                    "Keep the mapping in the provenance record, not in the figure.",
                    "Re-run inspect_density and confirm the count is zero."])

    if metrics.get("undefined_abbreviation_count", 0) > 2:
        push("move_details_to_caption", safe_auto=False, priority="medium",
             reason=f"{metrics['undefined_abbreviation_count']} abbreviations are undefined.",
             metrics=dict(undefined_abbreviation_count=metrics["undefined_abbreviation_count"],
                          undefined_abbreviations=metrics.get("undefined_abbreviations")),
             steps=["Expand each abbreviation on first use or define it in the caption.",
                    "Remove abbreviations that are not needed for the claim."])

    if metrics.get("excessive_decimal_count", 0) > 0:
        push("move_exact_numbers_to_table", safe_auto=False, priority="medium",
             reason="Labels carry more precision than a reader can use.",
             metrics=dict(excessive_decimal_count=metrics["excessive_decimal_count"],
                          excessive_decimal_examples=metrics.get("excessive_decimal_examples")),
             steps=["Round labels to the precision that supports the claim.",
                    "Move the exact values into a table or the supplement."])

    if metrics.get("duplicate_text_fraction", 0) > 0.25 and not exempt:
        push("use_direct_labels", safe_auto=False, priority="medium",
             reason=f"{metrics['duplicate_text_fraction']:.0%} of label strings repeat.",
             metrics=dict(duplicate_text_fraction=metrics["duplicate_text_fraction"]),
             steps=["Replace repeated legend entries with direct labels on the series.",
                    "Keep one label per series and remove the duplicates."])

    if metrics.get("words_per_cm2", 0) > 1.2 and not exempt:
        push("move_details_to_caption", safe_auto=False, priority="medium",
             reason=f"Text density is {metrics['words_per_cm2']:.2f} words/cm2.",
             metrics=dict(words_per_cm2=metrics["words_per_cm2"],
                          text_area_fraction=metrics.get("text_area_fraction")),
             steps=["Move secondary annotations into the caption.",
                    "Shorten axis labels and remove redundant titles."])
        push("move_secondary_to_supplement", safe_auto=False, priority="low",
             reason="Secondary detail competes with the primary claim.",
             metrics=dict(words_per_cm2=metrics["words_per_cm2"]),
             steps=["Move secondary panels or annotations to the supplement.",
                    "Reference the supplement from the caption."])

    if metrics.get("tick_label_density", 0) > 2.5 and not exempt:
        push("move_exact_numbers_to_table", safe_auto=False, priority="low",
             reason=f"{metrics['tick_label_density']:.2f} tick labels per 10 mm.",
             metrics=dict(tick_label_density=metrics["tick_label_density"]),
             steps=["Reduce tick count or rotate/shorten tick labels.",
                    "Move exact tick values into a table when precision matters."])

    if metrics.get("mixed_unrelated_metrics", 0) > 0 and not metrics.get("mixed_metrics_declared"):
        push("split_main_auxiliary", safe_auto=False, priority="high",
             reason="Incompatible y-axis metrics are mixed without a declared synthesis.",
             metrics=dict(mixed_unrelated_metrics=metrics["mixed_unrelated_metrics"],
                          mixed_metric_families=metrics.get("mixed_metric_families")),
             steps=["Split the metrics into separate panels or figures.",
                    "Or declare the synthesis explicitly in the plan and caption."])

    if metrics.get("statistical_definition_conflict_count", 0) > 0:
        push("move_details_to_caption", safe_auto=False, priority="medium",
             reason="Error-bar definitions conflict across the figure.",
             metrics=dict(statistical_definition_conflict_count=(
                 metrics["statistical_definition_conflict_count"]),
                 statistical_definitions_detected=metrics.get("statistical_definitions_detected")),
             steps=["Pick one error definition per figure and state it in the caption.",
                    "Remove conflicting SD/SEM/CI/IQR labels."])

    if not metrics.get("panel_label_order_ok", True):
        push("fix_panel_label_order", safe_auto=False, priority="high",
             reason="Panel labels are not in row-major order or are duplicated.",
             metrics=dict(panel_labels_detected=metrics.get("panel_labels_detected"),
                          panel_label_order_status=metrics.get("panel_label_order_status")),
             steps=["Relabel panels in row-major order (a, b, c ... or A, B, C ...).",
                    "Remove duplicated labels.",
                    "Confirm monotonicity with inspect_density."])

    if plan and plan.get("required_actions"):
        for action in plan["required_actions"]:
            push(str(action), safe_auto=False, priority="medium",
                 reason="Requested by the supplied plan.",
                 metrics=dict(plan_requested=True),
                 steps=["Follow the plan instruction and provide before/after evidence."])

    return proposals


# --------------------------------------------------------------------------- #
# Public API: safe reflow
# --------------------------------------------------------------------------- #

def _snapshot_data(fig):
    snapshot = {}
    for name, ax in _visible_axes(fig.axes):
        for index, line in enumerate(ax.lines):
            snapshot[(name, "line", index)] = (
                _fingerprint(line.get_xdata(orig=True)),
                _fingerprint(line.get_ydata(orig=True)))
        for index, collection in enumerate(ax.collections):
            entry = []
            if hasattr(collection, "get_offsets"):
                entry.append(_fingerprint(collection.get_offsets()))
            if hasattr(collection, "get_array") and collection.get_array() is not None:
                entry.append(_fingerprint(collection.get_array()))
            if hasattr(collection, "get_paths"):
                entry.append(tuple(_fingerprint(path.vertices) for path in collection.get_paths()))
            snapshot[(name, "collection", index)] = tuple(entry)
        for index, patch in enumerate(ax.patches):
            snapshot[(name, "patch", index)] = _fingerprint(
                np.array([patch.get_x(), patch.get_y(), patch.get_width(), patch.get_height()],
                         dtype=float))
        for index, image in enumerate(ax.images):
            array = image.get_array()
            snapshot[(name, "image", index)] = _fingerprint(array) if array is not None else None
    return snapshot


def _snapshots_equal(before, after):
    if set(before) != set(after):
        return False
    return all(before[key] == after[key] for key in before)


def _legend_fontsize(legend):
    texts = legend.get_texts()
    return float(texts[0].get_fontsize()) if texts else None


def _consolidate_legends(fig):
    actions = []
    axes_by_name = {name: ax for name, ax in _visible_axes(fig.axes)}
    legends = [(name, legend, ax) for name, legend, ax in _all_legends(fig, axes_by_name)
               if ax is not None]
    if len(legends) < 2:
        return actions
    groups = {}
    for name, legend, ax in legends:
        groups.setdefault(_legend_signature(legend), []).append((name, legend, ax))
    for signature, members in groups.items():
        if len(members) < 2:
            continue
        handles = _legend_handles(members[0][1])
        labels = [label for _handle, label in _legend_items(members[0][1])]
        if not handles or not labels:
            continue
        fontsize = _legend_fontsize(members[0][1])
        for name, legend, _ax in members:
            legend.remove()
        created = _add_shared_legend(fig, handles, labels, fontsize)
        actions.append(dict(
            action="consolidate_shared_legend", safe_auto=True,
            removed=[name for name, _legend, _ax in members],
            created=created,
            labels=labels,
            message=f"Merged {len(members)} identical legends into one shared figure legend.",
        ))
    return actions


def _add_shared_legend(fig, handles, labels, fontsize=None):
    engine = fig.get_layout_engine()
    ncol = min(len(labels), 4)
    extra = {} if fontsize is None else dict(fontsize=fontsize)
    if type(engine).__name__ == "ConstrainedLayoutEngine":
        fig.legend(handles, labels, loc="outside upper center", ncol=ncol, **extra)
        return "figure.legend(loc='outside upper center')"
    fig.legend(handles, labels, loc="upper center",
               bbox_to_anchor=(0.5, 1.0), ncol=ncol, **extra)
    renderer = RendererAgg(*fig.bbox.size, fig.dpi)
    fig.draw(renderer)
    legend = fig.legends[-1]
    box = legend.get_window_extent(renderer)
    extra_inches = (box.height + renderer.points_to_pixels(6)) / fig.dpi
    if extra_inches > 0:
        _grow_canvas_top(fig, extra_inches)
    legend.set_bbox_to_anchor((0.5, 1.0), transform=fig.transFigure)
    return "figure.legend(loc='upper center', canvas grown)"


def _grow_canvas_top(fig, extra_inches):
    """Add canvas height at the top without moving any axes in absolute terms."""
    width, height = fig.get_size_inches()
    new_height = height + extra_inches
    positions = {}
    for ax in fig.axes:
        if ax.get_axes_locator() is not None:
            continue
        positions[ax] = ax.get_position()
    fig.set_size_inches(width, new_height, forward=True)
    ratio = height / new_height
    for ax, box in positions.items():
        ax.set_position(Bbox.from_extents(box.x0, box.y0 * ratio, box.x1, box.y1 * ratio))
    return new_height


def _move_overlapping_legends(fig):
    actions = []
    axes_by_name, panels, _insets, _bars, _secondary = _classify_axes(fig)
    renderer = RendererAgg(*fig.bbox.size, fig.dpi)
    fig.draw(renderer)
    panel_rects = [_rect(panel["bbox"]) for panel in panels]
    for name, legend, ax in _all_legends(fig, axes_by_name):
        if ax is None or not legend.get_visible():
            continue
        box = _rect(legend.get_window_extent(renderer))
        if not any(_intersect(box, rect) is not None for rect in panel_rects):
            continue
        handles = _legend_handles(legend)
        labels = [label for _handle, label in _legend_items(legend)]
        if not handles:
            continue
        fontsize = _legend_fontsize(legend)
        frame_on = legend.get_frame_on()
        legend.remove()
        extra = {} if fontsize is None else dict(fontsize=fontsize)
        ax.legend(handles, labels, loc="lower right", bbox_to_anchor=(1.0, 1.02),
                  ncol=min(len(labels), 4), frameon=frame_on, **extra)
        actions.append(dict(
            action="move_legend_outside", safe_auto=True, object=name,
            message="Moved a legend that covered the data area above the axes.",
        ))
    return actions


def _reflow_canvas(fig, target_width_mm, min_font_pt, authored_min=None):
    actions = []
    current_width_mm = float(fig.get_figwidth()) * 25.4
    current_height_mm = float(fig.get_figheight()) * 25.4
    if current_width_mm <= 0:
        return actions
    scale = float(target_width_mm) / current_width_mm
    if authored_min is None:
        sizes = [float(text.get_fontsize()) for text in _all_text_artists(fig)
                 if text.get_visible() and text.get_text().strip()]
        authored_min = min(sizes) if sizes else min_font_pt
    if authored_min * scale >= min_font_pt:
        return actions

    factor = max(1.0, min_font_pt / authored_min)
    new_width_mm = float(target_width_mm)
    aspect_height = current_height_mm * scale
    breathing_height = current_height_mm * factor
    new_height_mm = max(aspect_height, min(breathing_height, 2.2 * new_width_mm))
    fig.set_size_inches(new_width_mm / 25.4, new_height_mm / 25.4, forward=True)

    bumped = 0
    for text in _all_text_artists(fig):
        if text.get_fontsize() < min_font_pt:
            text.set_fontsize(min_font_pt)
            bumped += 1
    actions.append(dict(
        action="resize_canvas", safe_auto=True,
        message=(f"Resized the canvas from {current_width_mm:.1f} mm to "
                 f"{new_width_mm:.1f} mm so text is no longer scaled below "
                 f"{min_font_pt:.1f} pt."),
        before=dict(width_mm=current_width_mm, height_mm=current_height_mm,
                    effective_font_pt_min=authored_min * scale),
        after=dict(width_mm=new_width_mm, height_mm=new_height_mm,
                   effective_font_pt_min=authored_min * factor),
        fonts_bumped=bumped,
    ))
    return actions


def _all_text_artists(fig):
    texts = list(fig.texts)
    for _name, ax in _visible_axes(fig.axes):
        texts.extend(ax.texts)
        texts.extend([ax.title, ax._left_title, ax._right_title])
        texts.extend([ax.xaxis.label, ax.yaxis.label, ax.xaxis.get_offset_text(),
                      ax.yaxis.get_offset_text()])
        for axis in (ax.xaxis, ax.yaxis):
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                texts.extend([tick.label1, tick.label2])
    for legend in fig.legends:
        texts.extend(legend.get_texts())
        texts.append(legend.get_title())
    for _name, ax in _visible_axes(fig.axes):
        for legend in ax.get_children():
            if isinstance(legend, Legend):
                texts.extend(legend.get_texts())
                texts.append(legend.get_title())
    seen = set()
    unique = []
    for text in texts:
        if id(text) in seen:
            continue
        seen.add(id(text))
        unique.append(text)
    return unique


def apply_safe_reflow(fig, *, target_width_mm=None, consolidate_legends=True,
                      fix_legend_overlap=True, min_font_pt=7.0):
    """Apply strictly non-semantic layout improvements and verify data invariance."""
    before = inspect_density(fig, width_mm=target_width_mm)
    snapshot = _snapshot_data(fig)
    sizes = [float(text.get_fontsize()) for text in _all_text_artists(fig)
             if text.get_visible() and text.get_text().strip()]
    authored_min = min(sizes) if sizes else float(min_font_pt)
    actions = []

    if consolidate_legends:
        actions.extend(_consolidate_legends(fig))
    if fix_legend_overlap:
        actions.extend(_move_overlapping_legends(fig))
    if target_width_mm:
        actions.extend(_reflow_canvas(fig, float(target_width_mm), float(min_font_pt),
                                      authored_min))

    after_snapshot = _snapshot_data(fig)
    if not _snapshots_equal(snapshot, after_snapshot):
        raise RuntimeError(
            "Safe reflow changed plotted data arrays; the reflow was aborted and the "
            "figure must be restored from the caller's copy."
        )

    after = inspect_density(fig, width_mm=target_width_mm)
    return dict(
        actions_applied=actions,
        before_metrics=before,
        after_metrics=after,
        data_invariant_preserved=True,
        complexity_score_before=before["complexity_score"],
        complexity_score_after=after["complexity_score"],
        tier_before=before["tier"],
        tier_after=after["tier"],
    )
