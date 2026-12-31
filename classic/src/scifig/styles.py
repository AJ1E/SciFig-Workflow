"""Publication style registry and application for SciFig Classic.

Style metadata lives in ``registry/styles.yaml``; each entry points at a
``.mplstyle`` file under ``styles/``.  :func:`use_style` resets Matplotlib's
rcParams, optionally layers SciencePlots, loads the registry style sheet,
applies the configured font stack and palette, and returns the fully resolved
style configuration.
"""

from __future__ import annotations

import copy
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Union

import matplotlib as mpl
from cycler import cycler

from .colors import get_palette
from .fonts import apply_fonts, get_font_profile
from .paths import (
    CONFIG_DIR,
    PROJECT_ROOT,
    REGISTRY_DIR,
    get_project_settings,
    load_yaml_file,
)

__all__ = [
    "list_styles",
    "get_style_info",
    "use_style",
    "style_context",
]

_REGISTRY_PATH = REGISTRY_DIR / "styles.yaml"
_GLOBAL_CONFIG_PATH = CONFIG_DIR / "global.yaml"


# ---------------------------------------------------------------------------
# Registry access
# ---------------------------------------------------------------------------
def _load_registry() -> dict:
    data = load_yaml_file(_REGISTRY_PATH, default={})
    if not isinstance(data, dict):
        return {}
    styles = data.get("styles", {})
    return styles if isinstance(styles, dict) else {}


def list_styles() -> dict[str, dict]:
    """Return ``{style_name: metadata}`` for every registered style."""
    return copy.deepcopy(_load_registry())


def get_style_info(name: str) -> dict:
    """Return metadata for one registered style (a copy, safe to mutate)."""
    styles = _load_registry()
    if name not in styles:
        raise KeyError(
            f"Unknown style {name!r}. Available styles: {sorted(styles)}"
        )
    info = copy.deepcopy(styles[name] or {})
    info["name"] = name
    return info


# ---------------------------------------------------------------------------
# SciencePlots / project overrides
# ---------------------------------------------------------------------------
def _scienceplots_styles(base: Union[bool, str, Sequence[str], None]) -> Optional[list[str]]:
    """Translate ``scienceplots_base`` into a SciencePlots style list."""
    if base is None or base is False:
        return None
    if base is True:
        return ["science", "no-latex"]
    if isinstance(base, str):
        key = base.strip().lower()
        if key in ("", "none", "false", "off"):
            return None
        if key in ("science", "default", "true"):
            return ["science", "no-latex"]
        if key in ("ieee", "science+ieee", "science_ieee"):
            return ["science", "ieee", "no-latex"]
        if key in ("nature", "science+nature", "science_nature"):
            return ["science", "nature", "no-latex"]
        return [key, "no-latex"]
    seq = [str(s) for s in base]
    if not seq:
        return None
    if "science" in seq and "no-latex" not in seq:
        seq.append("no-latex")
    return seq


def _project_style_sheet(project_root: Optional[Path], name: str) -> Optional[Path]:
    if project_root is None:
        return None
    candidate = project_root / ".scifig" / "styles" / f"{name}.mplstyle"
    return candidate if candidate.is_file() else None


def _apply_palette_to_cycle(palette_name: str) -> tuple[Any, Optional[list[str]]]:
    """Apply a categorical palette to ``axes.prop_cycle``.

    Existing linestyle cycling from the style sheet (e.g. IEEE-inspired or
    patterned styles) is preserved and paired with the new colors.
    Returns ``(palette_result, colors_or_None)``.
    """
    palette_result = get_palette(palette_name, kind="categorical")
    if not isinstance(palette_result, (list, tuple)):
        return palette_result, None
    colors = [str(c) for c in palette_result]
    new_cycle = cycler(color=colors)

    try:
        existing = mpl.rcParams["axes.prop_cycle"]
        by_key = existing.by_key() if hasattr(existing, "by_key") else {}
    except Exception:
        by_key = {}
    linestyles = by_key.get("linestyle") if isinstance(by_key, dict) else None
    if linestyles and len(set(linestyles)) > 1:
        ls = list(linestyles)
        repeated = [ls[i % len(ls)] for i in range(len(colors))]
        new_cycle = new_cycle + cycler(linestyle=repeated)
    mpl.rcParams["axes.prop_cycle"] = new_cycle
    return palette_result, colors


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def use_style(
    name: str = "chinese_academic",
    cjk: Optional[bool] = None,
    scienceplots_base: Union[bool, str, Sequence[str], None] = None,
    svg_fonttype: Optional[str] = None,
    project_dir: "str | Path | None" = None,
) -> dict:
    """Activate a registered SciFig style on Matplotlib's global rcParams.

    Parameters
    ----------
    name:
        Style key from ``registry/styles.yaml``.
    cjk:
        ``True`` forces CJK fallback fonts into the stack (even for
        ``ieee_inspired`` / ``nature_inspired`` etc.); ``False`` disables CJK
        families; ``None`` uses the profile default (CJK for the Chinese
        profiles, Latin-only for English profiles unless the project config
        sets ``fonts.cjk: true``).
    scienceplots_base:
        Optional SciencePlots layer applied before the SciFig style sheet:
        ``True``/``"science"`` -> ``['science', 'no-latex']``;
        ``"ieee"`` -> ``['science', 'ieee', 'no-latex']``; ``"nature"`` ->
        ``['science', 'nature', 'no-latex']``; or an explicit style sequence.
    svg_fonttype:
        ``"path"`` (text outlined, cross-machine stable) or ``"none"``
        (editable text).  Defaults to the project config, then
        ``config/global.yaml``.
    project_dir:
        Optional project root to load ``.scifig/config.yaml`` and optional
        ``.scifig/styles/<name>.mplstyle`` overrides from.  When omitted, the
        upward search starts at the current working directory.

    Returns
    -------
    dict
        Resolved configuration (style metadata, font resolution, palette and
        colors, svg fonttype, widths).
    """
    info = get_style_info(name)
    project_root, project_cfg, _ = get_project_settings(project_dir)
    global_cfg = load_yaml_file(_GLOBAL_CONFIG_PATH, default={})
    if not isinstance(global_cfg, dict):
        global_cfg = {}

    # 1. Clean slate ---------------------------------------------------------
    mpl.rcdefaults()

    # 2. Optional SciencePlots layer ----------------------------------------
    science_styles = _scienceplots_styles(scienceplots_base)
    if science_styles:
        try:
            import scienceplots  # noqa: F401  (registers the style sheets)
        except Exception as exc:  # pragma: no cover - optional dependency
            raise ImportError(
                "scienceplots_base was requested but the 'scienceplots' package "
                "is not installed (pip install scienceplots)."
            ) from exc
        mpl.style.use(science_styles)

    # 3. SciFig registry style sheet ----------------------------------------
    mplstyle_rel = info.get("mplstyle")
    if not mplstyle_rel:
        raise KeyError(f"Style {name!r} has no 'mplstyle' entry in styles.yaml.")
    project_sheet = _project_style_sheet(project_root, name)
    style_path = project_sheet if project_sheet is not None else (PROJECT_ROOT / str(mplstyle_rel))
    if not style_path.is_file():
        raise FileNotFoundError(
            f"Matplotlib style sheet for {name!r} not found: {style_path}"
        )
    mpl.style.use(str(style_path))

    # 4. Fonts ---------------------------------------------------------------
    fonts_cfg = project_cfg.get("fonts") if isinstance(project_cfg.get("fonts"), dict) else {}
    profile = (
        fonts_cfg.get("profile")
        or project_cfg.get("font_profile")
        or info.get("font_profile")
        or "sans_zh"
    )
    cjk_flag = cjk
    if cjk_flag is None and "cjk" in fonts_cfg:
        cjk_flag = bool(fonts_cfg.get("cjk"))
    if cjk_flag is None:
        # Chinese profiles carry cjk_candidates and default to CJK enabled;
        # English profiles stay Latin-only unless CJK is explicitly requested.
        prof = get_font_profile(profile)
        cjk_flag = "cjk_candidates" in prof
    font_result = apply_fonts(profile, include_cjk=bool(cjk_flag))

    # 5. Palette -------------------------------------------------------------
    palette_name = (
        project_cfg.get("palette")
        or project_cfg.get("default_palette")
        or info.get("palette")
        or "scifig_v1"
    )
    palette_result, palette_colors = _apply_palette_to_cycle(str(palette_name))

    # 6. SVG font type -------------------------------------------------------
    if svg_fonttype is not None:
        resolved_svg = str(svg_fonttype).strip().lower()
    elif project_cfg.get("svg_fonttype") is not None:
        resolved_svg = str(project_cfg["svg_fonttype"]).strip().lower()
    else:
        resolved_svg = str(global_cfg.get("svg_fonttype", "path")).strip().lower()
    if resolved_svg not in ("none", "path"):
        raise ValueError(
            f"svg_fonttype must be 'path' or 'none', got {resolved_svg!r}."
        )
    mpl.rcParams["svg.fonttype"] = resolved_svg

    return {
        "name": name,
        "display_name": info.get("display_name", name),
        "description": info.get("description", ""),
        "compliance": info.get("compliance"),
        "mplstyle": str(style_path),
        "mplstyle_source": "project" if project_sheet is not None else "registry",
        "scienceplots_base": science_styles,
        "font_profile": profile,
        "fonts": font_result,
        "font_family": list(font_result["stack"]),
        "primary_font": font_result["primary"],
        "cjk_font": font_result["cjk"],
        "mathtext_fontset": font_result["mathtext"],
        "cjk": bool(cjk_flag),
        "palette": str(palette_name),
        "palette_colors": palette_colors,
        "palette_result": palette_result,
        "svg_fonttype": resolved_svg,
        "default_width_mm": info.get("default_width_mm"),
        "single_col_mm": info.get("single_col_mm"),
        "double_col_mm": info.get("double_col_mm"),
        "project_root": str(project_root) if project_root is not None else None,
    }


@contextmanager
def style_context(name: str = "chinese_academic", **kwargs: Any) -> Iterator[dict]:
    """Context manager applying :func:`use_style` and restoring rcParams after.

    Yields the resolved style configuration dict::

        with style_context("ieee_inspired", cjk=True) as cfg:
            fig, ax = plt.subplots()
            ...
    """
    with mpl.rc_context():
        cfg = use_style(name, **kwargs)
        yield cfg
