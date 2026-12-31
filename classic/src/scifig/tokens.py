"""Scientific Visual Design Token System for SciFig Classic.

Implements a 3-layer W3C DTCG 2025.10-inspired design token pipeline:

1. ``primitives``  — physical ink/accent colors, pt typography scale, stroke
   hierarchy, alphas, marker sizes, mm spacing, corner radii, arrows, ratios.
2. ``semantic``    — scientific role & domain method encodings.
3. ``components``  — axis, legend, panel, annotation, confidence band,
   heatmap, network block, tensor, arrow, inset, formula, and colorbar defaults.
4. ``venues``      — 11 publication themes explicitly separating
   ``visual_reference`` from ``layout_defaults``.

Public API:
- :func:`load_design_tokens`
- :func:`scale_tokens_for_width`
- :func:`validate_tokens`
- :func:`compile_tokens`
- :func:`apply_design_tokens`
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Optional

import matplotlib as mpl
from cycler import cycler

from .colors import contrast_ratio
from .fonts import apply_fonts, get_font_profile
from .paths import CONFIG_DIR, STYLES_DIR, find_project_config, load_yaml_file

__all__ = [
    "load_design_tokens",
    "scale_tokens_for_width",
    "validate_tokens",
    "compile_tokens",
    "apply_design_tokens",
]

_DESIGN_TOKENS_PATH = CONFIG_DIR / "design_tokens.yaml"
_GLOBAL_CONFIG_PATH = CONFIG_DIR / "global.yaml"
_TOKEN_EXACT_RE = re.compile(r"^\{([A-Za-z0-9_.\-]+)\}$")
_TOKEN_INLINE_RE = re.compile(r"\{([A-Za-z0-9_.\-]+)\}")

_REQUIRED_LAYERS = ("primitives", "semantic", "components", "venues")
_REQUIRED_PRIMITIVES = (
    "color",
    "typography",
    "stroke_pt",
    "alpha",
    "marker_pt",
    "spacing_mm",
    "radius_pt",
    "arrow",
    "canvas_ratios",
)
_ACCENT_COLOR_KEYS = (
    "blue_600",
    "orange_600",
    "teal_600",
    "purple_600",
    "amber_500",
    "crimson_600",
    "alert_red",
)
_INK_COLOR_KEYS = ("ink_950", "ink_700", "ink_500")


# ---------------------------------------------------------------------------
# Internal helpers: merge, project discovery, reference resolution
# ---------------------------------------------------------------------------
def _deep_merge(base: Any, override: Any) -> Any:
    """Recursively merge two dictionaries; non-dict values are replaced."""
    if isinstance(base, dict) and isinstance(override, dict):
        out = copy.deepcopy(base)
        for key, value in override.items():
            if key in out and isinstance(out[key], dict) and isinstance(value, dict):
                out[key] = _deep_merge(out[key], value)
            else:
                out[key] = copy.deepcopy(value)
        return out
    return copy.deepcopy(override)


def _project_tokens_path(project_dir: "str | Path | None" = None) -> Optional[Path]:
    """Locate ``<project>/.scifig/tokens.yaml`` (or ``.yml``) if present."""
    if project_dir is None:
        found = find_project_config()
        if found and found.get("config_dir"):
            cfg_dir = Path(found["config_dir"])
            for fname in ("tokens.yaml", "tokens.yml"):
                candidate = cfg_dir / fname
                if candidate.is_file():
                    return candidate
        base = Path.cwd()
    else:
        base = Path(project_dir).expanduser()

    try:
        base = base.resolve()
    except OSError:
        base = base.absolute()
    if base.is_file():
        base = base.parent
    if base.name == ".scifig":
        base = base.parent

    for directory in (base, *base.parents):
        cfg_dir = directory / ".scifig"
        if not cfg_dir.is_dir():
            continue
        for fname in ("tokens.yaml", "tokens.yml"):
            candidate = cfg_dir / fname
            if candidate.is_file():
                return candidate
    return None


def _lookup_path(root: dict[str, Any], dotted_path: str) -> tuple[bool, Any]:
    cur: Any = root
    for part in dotted_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def _resolve_references(root: dict[str, Any]) -> dict[str, Any]:
    """Recursively resolve ``{path.to.token}`` references across the token tree."""
    source = copy.deepcopy(root)
    cache: dict[str, Any] = {}

    def _resolve_path(path: str, stack: set[str]) -> Any:
        if path in cache:
            return copy.deepcopy(cache[path])
        if path in stack:
            raise ValueError(f"Cyclic token reference detected at {{{path}}}.")
        found, raw_val = _lookup_path(source, path)
        if not found:
            raise KeyError(f"Unresolved design token reference: {{{path}}}")
        stack.add(path)
        resolved_val = _resolve_node(raw_val, stack)
        stack.discard(path)
        cache[path] = copy.deepcopy(resolved_val)
        return resolved_val

    def _resolve_node(node: Any, stack: set[str]) -> Any:
        if isinstance(node, dict):
            return {k: _resolve_node(v, stack) for k, v in node.items()}
        if isinstance(node, list):
            return [_resolve_node(item, stack) for item in node]
        if isinstance(node, str):
            exact = _TOKEN_EXACT_RE.match(node.strip())
            if exact:
                return _resolve_path(exact.group(1), stack)
            if "{" in node and "}" in node:
                def _sub(match: re.Match[str]) -> str:
                    val = _resolve_path(match.group(1), stack)
                    return str(val)
                return _TOKEN_INLINE_RE.sub(_sub, node)
        return node

    return _resolve_node(source, set())


def _apply_venue_overlay(tokens: dict[str, Any], venue: str) -> dict[str, Any]:
    """Overlay a venue's typography, stroke, palette, and component settings."""
    venues = tokens.get("venues", {})
    if not isinstance(venues, dict) or venue not in venues:
        available = sorted(venues) if isinstance(venues, dict) else []
        raise KeyError(f"Unknown venue {venue!r}. Available venues: {available}")

    out = copy.deepcopy(tokens)
    vspec = copy.deepcopy(venues[venue])
    vref = vspec.get("visual_reference", {}) or {}
    sub = vspec.get("layout_defaults", {}) or {}

    # Merge typography, stroke_pt, marker_pt overrides into primitives & resolved shortcuts
    if isinstance(vspec.get("typography"), dict):
        out["primitives"]["typography"] = _deep_merge(
            out["primitives"]["typography"], vspec["typography"]
        )
    if isinstance(vspec.get("stroke_pt"), dict):
        out["primitives"]["stroke_pt"] = _deep_merge(
            out["primitives"]["stroke_pt"], vspec["stroke_pt"]
        )
    if isinstance(vspec.get("marker_pt"), dict):
        out["primitives"]["marker_pt"] = _deep_merge(
            out["primitives"]["marker_pt"], vspec["marker_pt"]
        )

    scale = out["primitives"]["typography"]["scale_pt"]
    strokes = out["primitives"]["stroke_pt"]
    axis = out["components"]["axis"]
    legend = out["components"]["legend"]
    panel = out["components"]["panel"]

    spines = vref.get("spines", {}) or {}
    for side in ("top", "right", "left", "bottom"):
        if side in spines:
            axis[f"spines_{side}"] = bool(spines[side])

    grid = vref.get("grid", {}) or {}
    if "enabled" in grid:
        axis["grid_enabled"] = bool(grid["enabled"])
    if "axis" in grid:
        axis["grid_axis"] = str(grid["axis"])
    if "linestyle" in grid:
        axis["grid_linestyle"] = str(grid["linestyle"])
    if "color" in grid:
        axis["grid_color"] = str(grid["color"])
    axis["grid_stroke_pt"] = float(strokes["grid"])
    axis["spine_width_pt"] = float(strokes["axis"])
    axis["tick_major_width_pt"] = float(strokes["axis"])

    if "tick_direction" in vref:
        axis["tick_direction"] = str(vref["tick_direction"])
    if "tick_major_size_pt" in vref:
        axis["tick_major_size_pt"] = float(vref["tick_major_size_pt"])
    if "xtick_major_size_pt" in vref:
        axis["xtick_major_size_pt"] = float(vref["xtick_major_size_pt"])
    if "ytick_major_size_pt" in vref:
        axis["ytick_major_size_pt"] = float(vref["ytick_major_size_pt"])
    if "tick_top" in vref:
        axis["tick_top"] = bool(vref["tick_top"])
    if "tick_right" in vref:
        axis["tick_right"] = bool(vref["tick_right"])
    if "edgecolor" in vref:
        axis["edgecolor"] = str(vref["edgecolor"])
    if "text_color" in vref:
        axis["labelcolor"] = str(vref["text_color"])
    if "tick_color" in vref:
        axis["tick_color"] = str(vref["tick_color"])
    if "title_weight" in vref:
        axis["title_weight"] = str(vref["title_weight"])

    if "legend_frameon" in vref:
        legend["frameon"] = bool(vref["legend_frameon"])
    if "legend_edgecolor" in vref:
        legend["edgecolor"] = str(vref["legend_edgecolor"])
    legend["fontsize_pt"] = float(scale["tick"])
    panel["fontsize_pt"] = float(scale["panel"])

    # Resolve palette colors from primitives.color.palettes
    palette_name = str(vref.get("palette", "scifig_v1"))
    palettes = out["primitives"]["color"].get("palettes", {})
    palette_colors = list(
        palettes.get(palette_name)
        or palettes.get("scifig_v1")
        or ["#09699E", "#C85A17", "#1B8A6B", "#7C4D9E"]
    )

    out["active_venue"] = venue
    out["venue_spec"] = vspec
    out["resolved_venue"] = {
        "name": venue,
        "display_name": vspec.get("display_name", venue),
        "font_profile": str(vref.get("font_profile", "sans_zh")),
        "palette": palette_name,
        "palette_colors": palette_colors,
        "redundant_linestyles": bool(vref.get("redundant_linestyles", False)),
        "linestyles": list(vref.get("linestyles", [])) if vref.get("redundant_linestyles") else [],
        "default_width_mm": float((sub.get("widths_mm") or {}).get("default", 140.0)),
        "min_font_pt": float(sub.get("min_font_pt", 5.0)),
        "dpi_lineart": int(sub.get("dpi_lineart", 600)),
        "requires_alt_text": bool(sub.get("requires_alt_text", False)),
    }
    return out


# ---------------------------------------------------------------------------
# Width-responsive scaling
# ---------------------------------------------------------------------------
def scale_tokens_for_width(
    tokens: dict[str, Any],
    target_width_mm: float,
    reference_width_mm: Optional[float] = None,
) -> dict[str, Any]:
    """Scale typography, strokes, and markers smoothly for *target_width_mm*.

    Prevents mechanically pasting unchanged fonts and line widths onto
    mismatched single-column vs double-column vs poster canvases.  Uses a
    damped power law clamped to safe physical bounds so typography never drops
    below the active venue's ``min_font_pt`` (or the universal 5.0 pt floor).
    """
    target_w = float(target_width_mm)
    if target_w <= 0:
        raise ValueError(f"target_width_mm must be positive, got {target_width_mm!r}.")

    out = copy.deepcopy(tokens)
    policy = out.get("responsive_scaling", {}) or {}
    font_exp = float(policy.get("font_exponent", 0.28))
    f_lo, f_hi = [float(x) for x in policy.get("font_scale_bounds", [0.80, 1.35])]
    stroke_exp = float(policy.get("stroke_exponent", 0.25))
    s_lo, s_hi = [float(x) for x in policy.get("stroke_scale_bounds", [0.82, 1.30])]
    hard_min_font = float(policy.get("hard_min_font_pt", 5.0))
    hard_min_axis = float(policy.get("hard_min_axis_stroke_pt", 0.35))
    hard_min_grid = float(policy.get("hard_min_grid_stroke_pt", 0.25))

    resolved_venue = out.get("resolved_venue") or {}
    ref_w = float(
        reference_width_mm
        if reference_width_mm is not None
        else resolved_venue.get("default_width_mm", 140.0)
    )
    if ref_w <= 0:
        ref_w = 140.0

    venue_min_font = float(resolved_venue.get("min_font_pt", hard_min_font))
    min_font_floor = max(hard_min_font, venue_min_font)

    ratio = target_w / ref_w
    font_scale = max(f_lo, min(f_hi, ratio ** font_exp))
    stroke_scale = max(s_lo, min(s_hi, ratio ** stroke_exp))

    def _scale_font(val: float, respect_venue_min: bool = True) -> float:
        floor = min_font_floor if respect_venue_min else hard_min_font
        return round(max(floor, float(val) * font_scale), 2)

    def _scale_stroke(val: float, floor: float = hard_min_grid) -> float:
        return round(max(floor, float(val) * stroke_scale), 3)

    # Scale typography.scale_pt
    scale_pt = out["primitives"]["typography"]["scale_pt"]
    for key, val in list(scale_pt.items()):
        # 'micro' is allowed down to hard_min_font (5.0 pt) even when body min is higher
        respect_min = key != "micro"
        scale_pt[key] = _scale_font(val, respect_venue_min=respect_min)

    # Scale stroke_pt
    strokes = out["primitives"]["stroke_pt"]
    for key, val in list(strokes.items()):
        floor = hard_min_grid if key == "grid" else hard_min_axis
        strokes[key] = _scale_stroke(val, floor=floor)

    # Scale marker_pt
    markers = out["primitives"].get("marker_pt", {})
    for key, val in list(markers.items()):
        markers[key] = round(max(0.35, float(val) * stroke_scale), 2)

    # Propagate scaled sizes into components
    comps = out.get("components", {})
    if isinstance(comps.get("axis"), dict):
        ax = comps["axis"]
        ax["spine_width_pt"] = strokes["axis"]
        ax["grid_stroke_pt"] = strokes["grid"]
        ax["tick_major_width_pt"] = strokes["axis"]
        if "tick_major_size_pt" in ax:
            ax["tick_major_size_pt"] = round(float(ax["tick_major_size_pt"]) * stroke_scale, 2)
        if "tick_minor_size_pt" in ax:
            ax["tick_minor_size_pt"] = round(float(ax["tick_minor_size_pt"]) * stroke_scale, 2)
    if isinstance(comps.get("legend"), dict):
        comps["legend"]["fontsize_pt"] = scale_pt["tick"]
    if isinstance(comps.get("panel"), dict):
        comps["panel"]["fontsize_pt"] = scale_pt["panel"]
    if isinstance(comps.get("annotation"), dict):
        comps["annotation"]["fontsize_pt"] = scale_pt["tick"]
    if isinstance(comps.get("formula"), dict):
        comps["formula"]["fontsize_pt"] = scale_pt["body"]
    if isinstance(comps.get("colorbar"), dict):
        comps["colorbar"]["tick_labelsize_pt"] = scale_pt["tick"]
        comps["colorbar"]["label_fontsize_pt"] = scale_pt["label"]
        comps["colorbar"]["outline_stroke_pt"] = strokes["axis"]

    out["scaling"] = {
        "reference_width_mm": round(ref_w, 2),
        "target_width_mm": round(target_w, 2),
        "width_ratio": round(ratio, 4),
        "font_scale": round(font_scale, 4),
        "stroke_scale": round(stroke_scale, 4),
        "clamped_min_font_pt": round(min_font_floor, 2),
    }
    return out


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load_design_tokens(
    venue: Optional[str] = None,
    project_dir: "str | Path | None" = None,
    width_mm: Optional[float] = None,
) -> dict[str, Any]:
    """Load ``config/design_tokens.yaml``, merge optional project overrides
    from ``.scifig/tokens.yaml``, resolve ``{path.to.token}`` references,
    optionally apply a venue theme, and scale responsively for *width_mm*.
    """
    raw = load_yaml_file(_DESIGN_TOKENS_PATH, default={})
    if not isinstance(raw, dict) or not raw:
        raise FileNotFoundError(
            f"Design tokens file not found or empty: {_DESIGN_TOKENS_PATH}"
        )

    override_path = _project_tokens_path(project_dir)
    if override_path is not None:
        override = load_yaml_file(override_path, default={})
        if isinstance(override, dict) and override:
            raw = _deep_merge(raw, override)

    resolved = _resolve_references(raw)
    if venue is not None:
        resolved = _apply_venue_overlay(resolved, venue)

    if width_mm is not None:
        ref_w = (resolved.get("resolved_venue") or {}).get("default_width_mm", 140.0)
        if abs(float(width_mm) - float(ref_w)) > 1e-6:
            resolved = scale_tokens_for_width(resolved, target_width_mm=float(width_mm))
        else:
            resolved["scaling"] = {
                "reference_width_mm": round(float(ref_w), 2),
                "target_width_mm": round(float(width_mm), 2),
                "width_ratio": 1.0,
                "font_scale": 1.0,
                "stroke_scale": 1.0,
                "clamped_min_font_pt": float(
                    (resolved.get("resolved_venue") or {}).get("min_font_pt", 5.0)
                ),
            }
    return resolved


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def _scan_unresolved_refs(node: Any, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            sub = f"{prefix}.{k}" if prefix else str(k)
            found.extend(_scan_unresolved_refs(v, sub))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            found.extend(_scan_unresolved_refs(item, f"{prefix}[{idx}]"))
    elif isinstance(node, str) and _TOKEN_INLINE_RE.search(node):
        found.append(f"{prefix}={node}")
    return found


def validate_tokens(tokens: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate token layers, physical typography/stroke bounds, WCAG contrast
    ratios (>= 3.0 for scientific accents on white), and venue specifications.

    Returns a list of issue dicts ``{"level", "code", "path", "message"}``;
    an empty list means zero errors and zero warnings.
    """
    issues: list[dict[str, Any]] = []

    def _add(level: str, code: str, path: str, message: str) -> None:
        issues.append({"level": level, "code": code, "path": path, "message": message})

    if not isinstance(tokens, dict):
        _add("error", "INVALID_ROOT", "", "Tokens must be a dictionary.")
        return issues

    # 1. Required layers
    for layer in _REQUIRED_LAYERS:
        if layer not in tokens or not isinstance(tokens[layer], dict):
            _add("error", "MISSING_LAYER", layer, f"Required top-level layer '{layer}' is missing.")

    primitives = tokens.get("primitives") if isinstance(tokens.get("primitives"), dict) else {}
    for sub in _REQUIRED_PRIMITIVES:
        if sub not in primitives or not isinstance(primitives[sub], dict):
            _add(
                "error",
                "MISSING_PRIMITIVE",
                f"primitives.{sub}",
                f"Required primitive group 'primitives.{sub}' is missing.",
            )

    # 2. Unresolved references
    for ref in _scan_unresolved_refs(tokens):
        _add("error", "UNRESOLVED_REF", ref, f"Unresolved token reference found: {ref}")

    # 3. Physical typography bounds (min_font_pt >= 5.0)
    typo = primitives.get("typography", {}) if isinstance(primitives.get("typography"), dict) else {}
    scale_pt = typo.get("scale_pt", {}) if isinstance(typo.get("scale_pt"), dict) else {}
    venue_min_pt = float((tokens.get("resolved_venue") or {}).get("min_font_pt", 5.0))
    for name, size in scale_pt.items():
        try:
            pt = float(size)
        except (TypeError, ValueError):
            _add("error", "INVALID_FONT_PT", f"primitives.typography.scale_pt.{name}", f"Non-numeric font size: {size!r}")
            continue
        if pt < 5.0:
            _add(
                "error",
                "FONT_BELOW_PHYSICAL_MIN",
                f"primitives.typography.scale_pt.{name}",
                f"Font size {pt} pt is below universal print minimum 5.0 pt.",
            )
        elif name != "micro" and pt < venue_min_pt:
            _add(
                "warning",
                "FONT_BELOW_VENUE_MIN",
                f"primitives.typography.scale_pt.{name}",
                f"Font size {pt} pt is below active venue min_font_pt ({venue_min_pt} pt).",
            )

    # 4. Physical stroke bounds (axis_stroke_pt >= 0.25) & hierarchy
    strokes = primitives.get("stroke_pt", {}) if isinstance(primitives.get("stroke_pt"), dict) else {}
    axis_pt = strokes.get("axis")
    grid_pt = strokes.get("grid")
    focal_pt = strokes.get("focal_data")
    if axis_pt is not None:
        if float(axis_pt) < 0.25:
            _add(
                "error",
                "AXIS_STROKE_TOO_THIN",
                "primitives.stroke_pt.axis",
                f"Axis stroke {axis_pt} pt is below 0.25 pt print-visibility minimum.",
            )
    else:
        _add("error", "MISSING_AXIS_STROKE", "primitives.stroke_pt.axis", "Missing axis stroke_pt.")
    if grid_pt is not None and float(grid_pt) < 0.20:
        _add(
            "error",
            "GRID_STROKE_TOO_THIN",
            "primitives.stroke_pt.grid",
            f"Grid stroke {grid_pt} pt is below 0.20 pt print minimum.",
        )
    if axis_pt is not None and grid_pt is not None and focal_pt is not None:
        if not (float(grid_pt) < float(axis_pt) < float(focal_pt)):
            _add(
                "warning",
                "STROKE_HIERARCHY",
                "primitives.stroke_pt",
                f"Expected grid ({grid_pt}) < axis ({axis_pt}) < focal_data ({focal_pt}).",
            )

    # 5. Alpha bounds
    alphas = primitives.get("alpha", {}) if isinstance(primitives.get("alpha"), dict) else {}
    for k, v in alphas.items():
        try:
            a = float(v)
        except (TypeError, ValueError):
            _add("error", "INVALID_ALPHA", f"primitives.alpha.{k}", f"Non-numeric alpha: {v!r}")
            continue
        if not (0.0 <= a <= 1.0):
            _add("error", "ALPHA_OUT_OF_BOUNDS", f"primitives.alpha.{k}", f"Alpha {a} outside [0, 1].")

    # 6. Contrast ratios (>= 3.0 for scientific accents on paper/white; >= 4.5 for inks)
    colors = primitives.get("color", {}) if isinstance(primitives.get("color"), dict) else {}
    paper = str(colors.get("paper", "#FFFFFF"))
    for key in _ACCENT_COLOR_KEYS:
        if key not in colors:
            _add("error", "MISSING_ACCENT_COLOR", f"primitives.color.{key}", f"Missing accent color {key!r}.")
            continue
        cr = contrast_ratio(str(colors[key]), paper)
        if cr < 3.0:
            _add(
                "error",
                "ACCENT_LOW_CONTRAST",
                f"primitives.color.{key}",
                f"Accent {key} ({colors[key]}) has contrast {cr:.2f}:1 on {paper} (< 3.0:1).",
            )
    for key in _INK_COLOR_KEYS:
        if key in colors:
            cr = contrast_ratio(str(colors[key]), paper)
            if cr < 4.5:
                _add(
                    "error",
                    "INK_LOW_CONTRAST",
                    f"primitives.color.{key}",
                    f"Ink {key} ({colors[key]}) has contrast {cr:.2f}:1 on {paper} (< 4.5:1).",
                )

    # 7. Venue specifications
    venues = tokens.get("venues", {}) if isinstance(tokens.get("venues"), dict) else {}
    for vname, vspec in venues.items():
        if not isinstance(vspec, dict):
            _add("error", "INVALID_VENUE", f"venues.{vname}", "Venue definition must be a dict.")
            continue
        if "visual_reference" not in vspec:
            _add("error", "MISSING_VISUAL_REF", f"venues.{vname}.visual_reference", "Missing visual_reference block.")
        sub = vspec.get("layout_defaults")
        if not isinstance(sub, dict):
            _add("error", "MISSING_SUBMISSION_SPEC", f"venues.{vname}.layout_defaults", "Missing layout_defaults block.")
            continue
        min_f = float(sub.get("min_font_pt", 0.0))
        if min_f < 5.0:
            _add("error", "VENUE_MIN_FONT", f"venues.{vname}.layout_defaults.min_font_pt", f"min_font_pt {min_f} < 5.0 pt.")
        widths = sub.get("widths_mm") or {}
        if float(widths.get("default", 0.0)) <= 0:
            _add("error", "VENUE_WIDTH", f"venues.{vname}.layout_defaults.widths_mm.default", "Default width must be > 0.")

    return issues


# ---------------------------------------------------------------------------
# Compilers: Matplotlib (.mplstyle), D2 (.d2), Typst (.typ), Draw.io (.json)
# ---------------------------------------------------------------------------
def _strip_hash(hex_color: str) -> str:
    return str(hex_color).lstrip("#").upper()


def _format_prop_cycle(colors: list[str], linestyles: list[str]) -> str:
    color_items = ", ".join(f"'{_strip_hash(c)}'" for c in colors)
    base = f"cycler('color', [{color_items}])"
    if linestyles:
        repeated = [linestyles[i % len(linestyles)] for i in range(len(colors))]
        ls_items = []
        for item in repeated:
            s = str(item).strip()
            if s.startswith("(") and s.endswith(")"):
                ls_items.append(s)
            else:
                ls_items.append(f"'{s}'")
        return f"{base} + cycler('linestyle', [{', '.join(ls_items)}])"
    return base


def _render_mplstyle(tokens: dict[str, Any]) -> str:
    venue = tokens["active_venue"]
    rv = tokens["resolved_venue"]
    vspec = tokens["venue_spec"]
    vref = vspec.get("visual_reference", {})
    sub = vspec.get("layout_defaults", {})
    scale = tokens["primitives"]["typography"]["scale_pt"]
    strokes = tokens["primitives"]["stroke_pt"]
    markers = tokens["primitives"]["marker_pt"]
    ax = tokens["components"]["axis"]
    leg = tokens["components"]["legend"]
    widths = sub.get("widths_mm", {})

    xtick_sz = ax.get("xtick_major_size_pt", ax.get("tick_major_size_pt", 2.8))
    ytick_sz = ax.get("ytick_major_size_pt", ax.get("tick_major_size_pt", 2.8))
    prop_cycle = _format_prop_cycle(rv["palette_colors"], rv["linestyles"])

    lines = [
        f"# Compiled by SciFig Classic from config/design_tokens.yaml (venue: {venue})",
        f"# Display Name : {rv['display_name']}",
        f"# Widths (mm)  : single={widths.get('single', widths.get('default'))}, double={widths.get('double', widths.get('default'))}",
        "# Illustrative layout only",
        f"# Note         : {vref.get('inspiration', '')}",
        f"font.size: {scale['body']}",
        f"axes.titlesize: {scale['title']}",
        f"axes.labelsize: {scale['label']}",
        f"axes.titleweight: {ax.get('title_weight', 'normal')}",
        f"axes.labelweight: {ax.get('label_weight', 'normal')}",
        f"axes.titlepad: {ax.get('title_pad_pt', 7.0)}",
        f"axes.spines.top: {bool(ax.get('spines_top', False))}",
        f"axes.spines.right: {bool(ax.get('spines_right', False))}",
        f"axes.spines.left: {bool(ax.get('spines_left', True))}",
        f"axes.spines.bottom: {bool(ax.get('spines_bottom', True))}",
        f"axes.linewidth: {strokes['axis']}",
        f"axes.edgecolor: {_strip_hash(ax.get('edgecolor', '#374151'))}",
        f"axes.labelcolor: {_strip_hash(ax.get('labelcolor', '#111827'))}",
        f"text.color: {_strip_hash(ax.get('labelcolor', '#111827'))}",
        f"xtick.color: {_strip_hash(ax.get('tick_color', '#374151'))}",
        f"ytick.color: {_strip_hash(ax.get('tick_color', '#374151'))}",
        f"xtick.labelsize: {scale['tick']}",
        f"ytick.labelsize: {scale['tick']}",
        f"xtick.major.size: {xtick_sz}",
        f"ytick.major.size: {ytick_sz}",
        f"xtick.minor.size: {ax.get('tick_minor_size_pt', 1.5)}",
        f"ytick.minor.size: {ax.get('tick_minor_size_pt', 1.5)}",
        f"xtick.major.width: {strokes['axis']}",
        f"ytick.major.width: {strokes['axis']}",
        f"xtick.direction: {ax.get('tick_direction', 'out')}",
        f"ytick.direction: {ax.get('tick_direction', 'out')}",
        f"xtick.top: {bool(ax.get('tick_top', False))}",
        f"ytick.right: {bool(ax.get('tick_right', False))}",
        f"lines.linewidth: {strokes['focal_data']}",
        f"lines.markersize: {markers.get('default', 4.5)}",
        f"legend.frameon: {bool(leg.get('frameon', False))}",
        f"legend.facecolor: white",
        f"legend.edgecolor: {_strip_hash(leg.get('edgecolor', '#E5E7EB'))}",
        f"legend.framealpha: {leg.get('framealpha', 0.92)}",
        f"legend.fontsize: {leg.get('fontsize_pt', scale['tick'])}",
        f"grid.color: {_strip_hash(ax.get('grid_color', '#E5E7EB'))}",
        f"grid.linewidth: {strokes['grid']}",
        f"grid.linestyle: {ax.get('grid_linestyle', '-')}",
        f"grid.alpha: {ax.get('grid_alpha', 0.85)}",
        f"axes.grid: {bool(ax.get('grid_enabled', True))}",
        f"axes.grid.axis: {ax.get('grid_axis', 'y')}",
        f"axes.axisbelow: True",
        f"axes.prop_cycle: {prop_cycle}",
        "figure.facecolor: white",
        "axes.facecolor: white",
        "pdf.fonttype: 42",
        "ps.fonttype: 42",
        "svg.fonttype: path",
        f"savefig.dpi: {rv['dpi_lineart']}",
        "savefig.facecolor: white",
        "savefig.bbox: standard",
        "axes.unicode_minus: True",
        "",
    ]
    return "\n".join(lines)


def _render_d2_theme(tokens: dict[str, Any]) -> str:
    c = tokens["primitives"]["color"]
    st = tokens["primitives"]["stroke_pt"]
    rad = tokens["primitives"]["radius_pt"]
    sc = tokens["primitives"]["typography"]["scale_pt"]
    return f'''# Compiled by SciFig Classic from config/design_tokens.yaml
# Scientific visual design tokens for D2 architecture & algorithm diagrams

vars: {{
  d2-config: {{
    layout-engine: elk
    theme-id: 0
    pad: 24
  }}
  scifig-ink-950: "{c["ink_950"]}"
  scifig-ink-700: "{c["ink_700"]}"
  scifig-ink-500: "{c["ink_500"]}"
  scifig-ink-200: "{c["ink_200"]}"
  scifig-surface: "{c["surface_subtle"]}"
  scifig-paper: "{c["paper"]}"
  scifig-blue: "{c["blue_600"]}"
  scifig-orange: "{c["orange_600"]}"
  scifig-teal: "{c["teal_600"]}"
  scifig-purple: "{c["purple_600"]}"
  scifig-amber: "{c["amber_500"]}"
  scifig-crimson: "{c["crimson_600"]}"
  scifig-alert: "{c["alert_red"]}"
}}

classes: {{
  block: {{
    style: {{
      fill: "${{scifig-surface}}"
      stroke: "${{scifig-ink-700}}"
      stroke-width: {max(1, round(float(st["reference"]) * 1.5))}
      border-radius: {int(round(float(rad["card"])))}
      font-color: "${{scifig-ink-950}}"
      font-size: {int(round(float(sc["body"]) * 1.5))}
    }}
  }}
  proposed: {{
    style: {{
      fill: "#EBF5FA"
      stroke: "${{scifig-blue}}"
      stroke-width: {max(1, round(float(st["focal_data"]) * 1.2))}
      border-radius: {int(round(float(rad["card"])))}
      font-color: "${{scifig-ink-950}}"
      font-size: {int(round(float(sc["body"]) * 1.5))}
    }}
  }}
  baseline: {{
    style: {{
      fill: "${{scifig-paper}}"
      stroke: "${{scifig-ink-500}}"
      stroke-dash: 4
      stroke-width: {max(1, round(float(st["baseline_data"])))}
      border-radius: {int(round(float(rad["card"])))}
      font-color: "${{scifig-ink-700}}"
    }}
  }}
  tensor: {{
    style: {{
      fill: "#EEF6F3"
      stroke: "${{scifig-teal}}"
      stroke-width: 1
      border-radius: {int(round(float(rad["subtle"])))}
      font-color: "${{scifig-ink-950}}"
    }}
  }}
  alert: {{
    style: {{
      fill: "#FEF2F2"
      stroke: "${{scifig-alert}}"
      stroke-width: 2
      border-radius: {int(round(float(rad["card"])))}
      font-color: "${{scifig-alert}}"
    }}
  }}
  flow: {{
    style: {{
      stroke: "${{scifig-ink-700}}"
      stroke-width: {max(1, round(float(st["arrow"]) * 1.5))}
    }}
  }}
}}
'''


def _render_typst_tokens(tokens: dict[str, Any]) -> str:
    c = tokens["primitives"]["color"]
    st = tokens["primitives"]["stroke_pt"]
    sc = tokens["primitives"]["typography"]["scale_pt"]
    fs = tokens["primitives"]["typography"]["font_stacks"]
    def _typ_str_list(items: list[str]) -> str:
        return "(" + ", ".join(f'"{x}"' for x in items) + ")"

    def _typ_rgb_list(items: list[str]) -> str:
        return "(" + ", ".join(f'rgb("{x}")' for x in items) + ")"

    return f'''// Compiled by SciFig Classic from config/design_tokens.yaml
// Scientific Visual Design Tokens for Typst / CeTZ figures

#let colors = (
  ink-950: rgb("{c["ink_950"]}"),
  ink-700: rgb("{c["ink_700"]}"),
  ink-500: rgb("{c["ink_500"]}"),
  ink-200: rgb("{c["ink_200"]}"),
  surface-subtle: rgb("{c["surface_subtle"]}"),
  paper: rgb("{c["paper"]}"),
  blue-600: rgb("{c["blue_600"]}"),
  orange-600: rgb("{c["orange_600"]}"),
  teal-600: rgb("{c["teal_600"]}"),
  purple-600: rgb("{c["purple_600"]}"),
  amber-500: rgb("{c["amber_500"]}"),
  crimson-600: rgb("{c["crimson_600"]}"),
  alert-red: rgb("{c["alert_red"]}"),
)

#let palettes = (
  scifig-v3: {_typ_rgb_list(c["palettes"]["scifig_v3"])},
  scifig-v1: {_typ_rgb_list(c["palettes"]["scifig_v1"])},
)

#let strokes = (
  grid: {st["grid"]}pt,
  axis: {st["axis"]}pt,
  reference: {st["reference"]}pt,
  error-bar: {st["error_bar"]}pt,
  baseline-data: {st["baseline_data"]}pt,
  focal-data: {st["focal_data"]}pt,
  arrow: {st["arrow"]}pt,
)

#let font-sizes = (
  micro: {sc["micro"]}pt,
  tick: {sc["tick"]}pt,
  body: {sc["body"]}pt,
  label: {sc["label"]}pt,
  title: {sc["title"]}pt,
  panel: {sc["panel"]}pt,
)

#let fonts = (
  sans-en: {_typ_str_list(fs["sans_en"]["family"])},
  serif-en: {_typ_str_list(fs["serif_en"]["family"])},
  sans-zh: {_typ_str_list(fs["sans_zh"]["family"])},
  serif-zh: {_typ_str_list(fs["serif_zh"]["family"])},
  mono: {_typ_str_list(fs["mono"]["family"])},
)
'''


def _render_drawio_palette(tokens: dict[str, Any]) -> str:
    c = tokens["primitives"]["color"]
    sem = tokens["semantic"]
    preset_hex = [
        c["ink_950"],
        c["ink_700"],
        c["ink_500"],
        c["ink_200"],
        c["surface_subtle"],
        c["paper"],
        c["blue_600"],
        c["orange_600"],
        c["teal_600"],
        c["purple_600"],
        c["amber_500"],
        c["crimson_600"],
        c["alert_red"],
    ]
    payload = {
        "schema": "scifig-drawio-palette/3.0",
        "version": tokens.get("version", "3.0.0"),
        "updated": tokens.get("updated", "2026-12-29"),
        "presetColors": [_strip_hash(h) for h in preset_hex],
        "neutrals": {
            "ink_950": c["ink_950"],
            "ink_700": c["ink_700"],
            "ink_500": c["ink_500"],
            "ink_200": c["ink_200"],
            "surface_subtle": c["surface_subtle"],
            "paper": c["paper"],
        },
        "accents": {
            "blue_600": c["blue_600"],
            "orange_600": c["orange_600"],
            "teal_600": c["teal_600"],
            "purple_600": c["purple_600"],
            "amber_500": c["amber_500"],
            "crimson_600": c["crimson_600"],
            "alert_red": c["alert_red"],
        },
        "palettes": {
            "scifig_v1": c["palettes"]["scifig_v1"],
            "scifig_v3": c["palettes"]["scifig_v3"],
        },
        "semantic_colors": {
            k: v["color"]
            for k, v in sem.items()
            if isinstance(v, dict) and "color" in v
        },
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def compile_tokens(out_dir: "str | Path | None" = None) -> dict[str, Any]:
    """Compile ``config/design_tokens.yaml`` into Matplotlib, D2, Typst, and
    Draw.io artifacts under *out_dir* (default ``styles/compiled/``).

    """
    target_dir = Path(out_dir) if out_dir is not None else (Path("styles") / "compiled")
    target_dir.mkdir(parents=True, exist_ok=True)

    base_tokens = load_design_tokens()
    venues = base_tokens.get("venues", {})
    compiled_mpl: dict[str, str] = {}

    for venue_name in venues:
        v_tokens = load_design_tokens(venue=venue_name)
        content = _render_mplstyle(v_tokens)
        out_path = target_dir / f"{venue_name}.mplstyle"
        out_path.write_text(content, encoding="utf-8")
        compiled_mpl[venue_name] = str(out_path.resolve())

    d2_path = target_dir / "theme.d2"
    d2_path.write_text(_render_d2_theme(base_tokens), encoding="utf-8")

    typ_path = target_dir / "tokens.typ"
    typ_path.write_text(_render_typst_tokens(base_tokens), encoding="utf-8")

    drawio_path = target_dir / "drawio_palette.json"
    drawio_path.write_text(_render_drawio_palette(base_tokens), encoding="utf-8")

    return {
        "out_dir": str(target_dir.resolve()),
        "mplstyles": compiled_mpl,
        "acm_mplstyle": compiled_mpl.get("acm_inspired"),
        "d2": str(d2_path.resolve()),
        "typst": str(typ_path.resolve()),
        "drawio": str(drawio_path.resolve()),
    }


# ---------------------------------------------------------------------------
# Direct Matplotlib application
# ---------------------------------------------------------------------------
def apply_design_tokens(
    venue: str = "chinese_academic",
    width_mm: Optional[float] = None,
    cjk: Optional[bool] = None,
    project_dir: "str | Path | None" = None,
) -> dict[str, Any]:
    """Load, scale (if *width_mm* is provided), and apply design tokens
    directly to ``matplotlib.rcParams``.
    """
    tokens = load_design_tokens(venue=venue, project_dir=project_dir, width_mm=width_mm)
    rv = tokens["resolved_venue"]
    scale = tokens["primitives"]["typography"]["scale_pt"]
    strokes = tokens["primitives"]["stroke_pt"]
    markers = tokens["primitives"]["marker_pt"]
    ax = tokens["components"]["axis"]
    leg = tokens["components"]["legend"]

    global_cfg = load_yaml_file(_GLOBAL_CONFIG_PATH, default={})
    svg_fonttype = str(
        (global_cfg.get("svg_fonttype") if isinstance(global_cfg, dict) else None) or "path"
    ).strip().lower()
    if svg_fonttype not in ("path", "none"):
        svg_fonttype = "path"

    mpl.rcdefaults()
    rc = mpl.rcParams

    rc["font.size"] = float(scale["body"])
    rc["axes.titlesize"] = float(scale["title"])
    rc["axes.labelsize"] = float(scale["label"])
    rc["axes.titleweight"] = str(ax.get("title_weight", "normal"))
    rc["axes.labelweight"] = str(ax.get("label_weight", "normal"))
    rc["axes.titlepad"] = float(ax.get("title_pad_pt", 7.0))

    rc["axes.spines.top"] = bool(ax.get("spines_top", False))
    rc["axes.spines.right"] = bool(ax.get("spines_right", False))
    rc["axes.spines.left"] = bool(ax.get("spines_left", True))
    rc["axes.spines.bottom"] = bool(ax.get("spines_bottom", True))

    rc["axes.linewidth"] = float(strokes["axis"])
    rc["axes.edgecolor"] = str(ax.get("edgecolor", "#374151"))
    rc["axes.labelcolor"] = str(ax.get("labelcolor", "#111827"))
    rc["text.color"] = str(ax.get("labelcolor", "#111827"))

    rc["xtick.color"] = str(ax.get("tick_color", "#374151"))
    rc["ytick.color"] = str(ax.get("tick_color", "#374151"))
    rc["xtick.labelsize"] = float(scale["tick"])
    rc["ytick.labelsize"] = float(scale["tick"])
    rc["xtick.major.size"] = float(ax.get("xtick_major_size_pt", ax.get("tick_major_size_pt", 2.8)))
    rc["ytick.major.size"] = float(ax.get("ytick_major_size_pt", ax.get("tick_major_size_pt", 2.8)))
    rc["xtick.minor.size"] = float(ax.get("tick_minor_size_pt", 1.5))
    rc["ytick.minor.size"] = float(ax.get("tick_minor_size_pt", 1.5))
    rc["xtick.major.width"] = float(strokes["axis"])
    rc["ytick.major.width"] = float(strokes["axis"])
    rc["xtick.direction"] = str(ax.get("tick_direction", "out"))
    rc["ytick.direction"] = str(ax.get("tick_direction", "out"))
    rc["xtick.top"] = bool(ax.get("tick_top", False))
    rc["ytick.right"] = bool(ax.get("tick_right", False))

    rc["lines.linewidth"] = float(strokes["focal_data"])
    rc["lines.markersize"] = float(markers.get("default", 4.5))

    rc["legend.frameon"] = bool(leg.get("frameon", False))
    rc["legend.facecolor"] = str(leg.get("facecolor", "#FFFFFF"))
    rc["legend.edgecolor"] = str(leg.get("edgecolor", "#E5E7EB"))
    rc["legend.framealpha"] = float(leg.get("framealpha", 0.92))
    rc["legend.fontsize"] = float(leg.get("fontsize_pt", scale["tick"]))

    rc["grid.color"] = str(ax.get("grid_color", "#E5E7EB"))
    rc["grid.linewidth"] = float(strokes["grid"])
    rc["grid.linestyle"] = str(ax.get("grid_linestyle", "-"))
    rc["grid.alpha"] = float(ax.get("grid_alpha", 0.85))
    rc["axes.grid"] = bool(ax.get("grid_enabled", True))
    rc["axes.grid.axis"] = str(ax.get("grid_axis", "y"))
    rc["axes.axisbelow"] = True

    colors = list(rv["palette_colors"])
    prop_cycle = cycler(color=colors)
    if rv["linestyles"]:
        ls_parsed = []
        for s in rv["linestyles"]:
            text = str(s).strip()
            if text.startswith("(") and text.endswith(")"):
                # Safe tuple dash pattern like "(0, (3, 1, 1, 1))"
                import ast
                ls_parsed.append(ast.literal_eval(text))
            else:
                ls_parsed.append(text)
        repeated = [ls_parsed[i % len(ls_parsed)] for i in range(len(colors))]
        prop_cycle = prop_cycle + cycler(linestyle=repeated)
    rc["axes.prop_cycle"] = prop_cycle

    rc["figure.facecolor"] = str(tokens["primitives"]["color"]["paper"])
    rc["axes.facecolor"] = str(ax.get("facecolor", "#FFFFFF"))
    rc["savefig.dpi"] = int(rv["dpi_lineart"])
    rc["savefig.facecolor"] = str(tokens["primitives"]["color"]["paper"])
    rc["savefig.bbox"] = "standard"
    rc["svg.fonttype"] = svg_fonttype

    profile = rv["font_profile"]
    cjk_flag = cjk
    if cjk_flag is None:
        prof = get_font_profile(profile)
        cjk_flag = "cjk_candidates" in prof
    font_result = apply_fonts(profile, include_cjk=bool(cjk_flag))

    tokens["fonts"] = font_result
    return tokens
