"""Scientific color system for SciFig Classic.

Loads ``config/colors.yaml`` and deep-merges optional project overrides from
``<project>/.scifig/colors.yaml``.  Provides categorical palettes, continuous
colormaps (including ``cmc.*`` via cmcrameri, ``cet_*`` via colorcet, and
``tol.*`` / ``tol_*`` via ``tol_colors`` when installed), semantic method
encodings, contrast checks and colour-vision previews. Simulation matrices
are provided at runtime by colorspacious (Machado et al., 2009).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Iterable, Optional

import numpy as np

from .paths import CONFIG_DIR, find_project_config, load_yaml_file

__all__ = [
    "get_palette",
    "list_palettes",
    "get_tol_palette",
    "get_semantic_style",
    "load_semantic_map",
    "contrast_ratio",
    "machado_2009_matrix",
    "simulate_cvd_rgb",
    "simulate_cvd_image",
]

_GLOBAL_COLORS_PATH = CONFIG_DIR / "colors.yaml"

_KIND_ALIASES = {
    "categorical": "categorical",
    "cat": "categorical",
    "qualitative": "categorical",
    "sequential": "sequential",
    "seq": "sequential",
    "diverging": "diverging",
    "div": "diverging",
    "cyclic": "cyclic",
    "cyc": "cyclic",
}

_CVD_TYPES = (
    "deuteranomaly",
    "protanomaly",
    "tritanomaly",
    "deuteranopia",
    "protanopia",
    "tritanopia",
    "achromatomaly",
    "achromatopsia",
)

_DICHROMACY_TO_ANOMALY = {
    "protanopia": "protanomaly",
    "deuteranopia": "deuteranomaly",
    "tritanopia": "tritanomaly",
}

_SEMANTIC_REQUIRED = {"color", "linestyle", "marker", "lw", "label"}

# ---------------------------------------------------------------------------
# Config loading / merging
# ---------------------------------------------------------------------------
def _deep_merge(base: Any, override: Any) -> Any:
    """Recursively merge dicts; every other type is replaced by *override*."""
    if isinstance(base, dict) and isinstance(override, dict):
        out = copy.deepcopy(base)
        for key, value in override.items():
            if key in out and isinstance(out[key], dict) and isinstance(value, dict):
                out[key] = _deep_merge(out[key], value)
            else:
                out[key] = copy.deepcopy(value)
        return out
    return copy.deepcopy(override)


def _project_colors_path(project_dir: "str | Path | None" = None) -> Optional[Path]:
    if project_dir is None:
        found = find_project_config()
        return Path(found["colors_path"]) if found and found.get("colors_path") else None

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
        for fname in ("colors.yaml", "colors.yml"):
            candidate = cfg_dir / fname
            if candidate.is_file():
                return candidate
    return None


def _load_colors_config(project_dir: "str | Path | None" = None) -> dict:
    """Global ``colors.yaml`` deep-merged with optional project overrides."""
    cfg = load_yaml_file(_GLOBAL_COLORS_PATH, default={})
    if not isinstance(cfg, dict):
        cfg = {}
    override_path = _project_colors_path(project_dir)
    if override_path is not None:
        override = load_yaml_file(override_path, default={})
        if isinstance(override, dict) and override:
            cfg = _deep_merge(cfg, override)
    if not isinstance(cfg.get("palettes"), dict):
        cfg["palettes"] = {}
    if not isinstance(cfg.get("semantic_defaults"), dict):
        cfg["semantic_defaults"] = {}
    return cfg


# ---------------------------------------------------------------------------
# tol-colors bridge
# ---------------------------------------------------------------------------
def _try_import_tol_colors() -> Any:
    try:
        import tol_colors as tc

        return tc
    except Exception:
        return None


def _strip_tol_prefix(name: str) -> str:
    lower = name.lower()
    if lower.startswith("tol.") or lower.startswith("tol_"):
        return name[4:]
    if lower.startswith("paul_tol_"):
        return name[9:]
    return name


def get_tol_palette(name: str = "muted", kind: str = "categorical") -> Any:
    """Resolve a named palette from the separately installed tol-colors package."""
    short = _strip_tol_prefix(str(name).strip())
    kind_key = _KIND_ALIASES.get(str(kind).strip().lower(), "categorical")
    tc = _try_import_tol_colors()

    if tc is None:
        raise ImportError("Install tol-colors to request this palette.")
    from matplotlib.colors import Colormap, to_hex

    key = short.replace("-", "_")
    value = getattr(tc, key, None) if key.isidentifier() and not key.startswith("_") else None
    if kind_key == "categorical" and isinstance(value, (list, tuple)):
        return [to_hex(c) for c in value]
    if kind_key != "categorical" and isinstance(value, Colormap):
        return value
    raise KeyError(f"Unknown {kind_key} tol-colors palette {name!r}.")


# ---------------------------------------------------------------------------
# Colormap resolution
# ---------------------------------------------------------------------------
def _resolve_colormap(spec: str) -> Any:
    """Resolve a colormap specification to a Matplotlib ``Colormap`` or None."""
    import matplotlib as mpl

    spec = str(spec)
    if spec.startswith("cmc."):
        try:
            import cmcrameri  # noqa: F401  (registers cmc.* colormaps)

            if spec in mpl.colormaps:
                return mpl.colormaps[spec]
            # Case-insensitive fallback (e.g. "cmc.romao" -> "cmc.romaO").
            target = spec.casefold()
            for cmap_name in mpl.colormaps:
                if cmap_name.startswith("cmc.") and cmap_name.casefold() == target:
                    return mpl.colormaps[cmap_name]
        except Exception:
            pass
        return mpl.colormaps[spec] if spec in mpl.colormaps else None

    if spec.startswith("cet_"):
        try:
            import colorcet as cc

            short = spec[4:]
            lower_map = {str(k).casefold(): k for k in cc.cm.keys()}
            candidates = [
                spec,
                short,
                f"CET_{short}",
                short.upper(),
                f"CET_{short.upper()}",
            ]
            for cand in candidates:
                if cand in cc.cm:
                    return cc.cm[cand]
                key = cand.casefold()
                if key in lower_map:
                    return cc.cm[lower_map[key]]
        except Exception:
            pass
        return mpl.colormaps[spec] if spec in mpl.colormaps else None

    if spec.lower().startswith(("tol.", "tol_", "paul_tol_")):
        try:
            return get_tol_palette(spec, "sequential")
        except (ImportError, KeyError):
            return None

    if spec in mpl.colormaps:
        return mpl.colormaps[spec]
    return None


# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------
def get_palette(name: str = "scifig_v1", kind: str = "categorical") -> Any:
    """Return a palette by name and kind.

    * ``kind="categorical"`` returns a ``list[str]`` of hex colors.
    * Continuous kinds (``sequential``, ``diverging``, ``cyclic``) return a
      Matplotlib ``Colormap`` object when it can be resolved (``cmc.*`` needs
      cmcrameri, ``cet_*`` needs colorcet, ``tol.*`` uses ``tol-colors`` when
      installed); otherwise the raw colormap name / spec string from the YAML
      is returned so callers can handle it.
    """
    cfg = _load_colors_config()
    kind_key = _KIND_ALIASES.get(str(kind).strip().lower())
    if kind_key is None:
        raise ValueError(
            f"Unknown palette kind {kind!r}. Expected one of {sorted(set(_KIND_ALIASES.values()))}."
        )
    palettes = cfg.get("palettes", {})
    entries = palettes.get(kind_key, {})
    if isinstance(entries, dict) and name in entries:
        entry = entries[name]
        colors = entry.get("colors") if isinstance(entry, dict) else entry

        if kind_key == "categorical":
            if not isinstance(colors, (list, tuple)) or not colors:
                raise ValueError(f"Categorical palette {name!r} has no color list.")
            return [str(c) for c in colors]

        if isinstance(colors, (list, tuple)):
            return [str(c) for c in colors]
        spec = str(colors)
        resolved = _resolve_colormap(spec)
        return resolved if resolved is not None else spec

    # Bridge explicit tol.* / tol_* names to tol-colors
    if str(name).lower().startswith(("tol.", "tol_", "paul_tol_")):
        return get_tol_palette(name, kind=kind_key)

    available = sorted(entries) if isinstance(entries, dict) else []
    raise KeyError(
        f"Unknown {kind_key} palette {name!r}. Available: {available}"
    )


def list_palettes() -> dict[str, list[str]]:
    """Return all palette names grouped by kind (``categorical``, ``sequential``, ...)."""
    cfg = _load_colors_config()
    palettes = cfg.get("palettes", {})
    out: dict[str, list[str]] = {}
    for kind, entries in palettes.items():
        if isinstance(entries, dict):
            out[str(kind)] = list(entries.keys())
    return out


# ---------------------------------------------------------------------------
# Semantic encodings
# ---------------------------------------------------------------------------
def load_semantic_map(project_dir: "str | Path | None" = None) -> dict[str, dict]:
    """Return the fully merged semantic style map, including project overrides.

    Project entries are merged key-by-key on top of the global defaults, so a
    project can override just ``KF: {color: "#..."}`` without redefining
    linestyle/marker/lw/label.  An entry may also declare ``extends: <other>``
    to inherit from another semantic key before applying its own fields.
    """
    cfg = _load_colors_config(project_dir)
    raw = cfg.get("semantic_defaults", {})
    if not isinstance(raw, dict):
        return {}

    resolved: dict[str, dict] = {}
    resolving: set[str] = set()

    def _resolve(key: str) -> dict:
        if key in resolved:
            return resolved[key]
        if key in resolving:  # cyclic extends guard
            return {}
        resolving.add(key)
        entry = raw.get(key)
        if not isinstance(entry, dict):
            entry = {"color": entry} if isinstance(entry, str) else {}
        entry = copy.deepcopy(entry)
        parent_key = entry.pop("extends", None)
        base: dict = {}
        if isinstance(parent_key, str):
            target = parent_key if parent_key in raw else _casefold_key(raw, parent_key)
            if target is not None:
                base = copy.deepcopy(_resolve(target))
        merged = {**base, **entry}
        merged.setdefault("linestyle", "-")
        merged.setdefault("marker", "none")
        merged.setdefault("lw", 1.3)
        merged.setdefault("label", key)
        merged.setdefault("color", "#09699E")
        resolving.discard(key)
        resolved[key] = merged
        return merged

    for key in raw:
        _resolve(key)
    return resolved


def _casefold_key(mapping: dict, key: str) -> Optional[str]:
    target = key.casefold()
    for candidate in mapping:
        if str(candidate).casefold() == target:
            return candidate
    return None


def get_semantic_style(key: str, project_dir: "str | Path | None" = None) -> dict:
    """Return the semantic style dict for *key* (e.g. ``"truth"``, ``"EKF"``).

    The result always contains ``color``, ``linestyle``, ``marker``, ``lw``
    and ``label`` plus any extra fields such as ``alpha``.  Lookup falls back
    to a case-insensitive match (``"kf"`` -> ``"KF"``).
    """
    semantics = load_semantic_map(project_dir)
    if str(key).casefold() == "akf" and "AKF" not in semantics:
        return {**copy.deepcopy(semantics["adaptive_filter"]), "label": "AKF"}
    if key in semantics:
        return copy.deepcopy(semantics[key])
    actual = _casefold_key(semantics, str(key))
    if actual is not None:
        return copy.deepcopy(semantics[actual])
    raise KeyError(
        f"Unknown semantic style {key!r}. Available: {sorted(semantics)}"
    )


# ---------------------------------------------------------------------------
# Accessibility
# ---------------------------------------------------------------------------
def _srgb_channel_to_linear(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _relative_luminance(color: str) -> float:
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(str(color))
    lin = [_srgb_channel_to_linear(float(c)) for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(hex1: str, hex2: str = "#FFFFFF") -> float:
    """WCAG 2.1 contrast ratio between two colors (range 1.0 to 21.0)."""
    l1 = _relative_luminance(hex1)
    l2 = _relative_luminance(hex2)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return float((lighter + 0.05) / (darker + 0.05))


# ---------------------------------------------------------------------------
# CVD previews (Machado et al., 2009 + ITU-R BT.709 grayscale)
# ---------------------------------------------------------------------------
def _srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    return np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    arr = np.clip(arr, 0.0, 1.0)
    return np.where(arr <= 0.0031308, arr * 12.92, 1.055 * (arr ** (1.0 / 2.4)) - 0.055)


def _to_uint8(arr: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)


def machado_2009_matrix(cvd_type: str, severity: float = 100.0) -> np.ndarray:
    """Return the 3x3 Machado, Oliveira, & Fernandes (2009) linear-sRGB
    CVD simulation matrix for *cvd_type* at *severity* in ``[0, 100]``.

    Supports ``"protanomaly"``, ``"deuteranomaly"``, ``"tritanomaly"`` (and
    their full-dichromacy aliases ``"protanopia"``, ``"deuteranopia"``,
    ``"tritanopia"`` which evaluate at severity 100).
    """
    kind = str(cvd_type).strip().lower()
    if kind in _DICHROMACY_TO_ANOMALY:
        kind = _DICHROMACY_TO_ANOMALY[kind]
        sev = 100.0
    else:
        sev = float(severity)
    if kind not in _DICHROMACY_TO_ANOMALY.values():
        raise ValueError(
            f"Machado (2009) matrix not defined for {cvd_type!r}. "
            f"Expected one of {sorted(_DICHROMACY_TO_ANOMALY.values())} or dichromacy aliases."
        )
    if not (0.0 <= sev <= 100.0):
        raise ValueError(f"severity must be in [0, 100], got {severity!r}.")

    from colorspacious.cvd import machado_et_al_2009_matrix

    return np.array(machado_et_al_2009_matrix(kind, sev), dtype=np.float64, copy=True)


def simulate_cvd_rgb(
    rgb: np.ndarray,
    cvd_type: str,
    severity: float = 100.0,
) -> np.ndarray:
    """Simulate colour-vision deficiency or Rec. 709 grayscale on an sRGB
    array in ``[0, 1]`` with trailing channel dimension 3.
    """
    arr = np.asarray(rgb, dtype=np.float64)
    if arr.shape[-1] != 3:
        raise ValueError(f"Expected array with last dimension 3, got shape {arr.shape}.")

    kind = str(cvd_type).strip().lower()
    linear = _srgb_to_linear(np.clip(arr, 0.0, 1.0))

    if kind in ("grayscale", "achromatopsia"):
        lum = 0.2126 * linear[..., 0] + 0.7152 * linear[..., 1] + 0.0722 * linear[..., 2]
        gray = _linear_to_srgb(lum)
        return np.repeat(gray[..., np.newaxis], 3, axis=-1)

    if kind == "achromatomaly":
        sev = float(severity)
        if not (0.0 <= sev <= 100.0):
            raise ValueError(f"severity must be in [0, 100], got {severity!r}.")
        lum = 0.2126 * linear[..., 0] + 0.7152 * linear[..., 1] + 0.0722 * linear[..., 2]
        lum_rgb = np.repeat(lum[..., np.newaxis], 3, axis=-1)
        # Standard partial monochromacy blend (0.618 at full severity)
        blend = 0.618 * (sev / 100.0)
        sim_lin = (1.0 - blend) * linear + blend * lum_rgb
        return _linear_to_srgb(sim_lin)

    mat = machado_2009_matrix(kind, severity=severity)
    sim_lin = np.einsum("...j,ij->...i", linear, mat)
    return _linear_to_srgb(sim_lin)


def _load_rgb_float(img: Any) -> np.ndarray:
    """Convert a PIL image to an ``(H, W, 3)`` float array in [0, 1].

    Transparent images are alpha-composited over white, matching the white
    figure backgrounds used by SciFig.
    """
    from PIL import Image

    has_alpha = img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    )
    if has_alpha:
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, rgba)
    rgb = img.convert("RGB")
    return np.asarray(rgb, dtype=np.float64) / 255.0


def simulate_cvd_image(
    img_path: "str | Path",
    out_dir: "str | Path",
    types: Iterable[str] = ("deuteranomaly", "protanomaly", "tritanomaly", "grayscale"),
    severity: float = 100.0,
) -> dict[str, str]:
    """Write colour-vision-deficiency preview PNGs for an image.

    CVD types use Machado, Oliveira, & Fernandes (2009) linear-sRGB 3x3
    matrices at configurable *severity* (``0..100``, default ``100.0``).
    ``"grayscale"`` converts to linear-light ITU-R BT.709 luminance.  PNGs are
    written to *out_dir* as ``<stem>__<type>.png``.

    Returns ``{type: absolute_output_path}``.
    """
    from PIL import Image

    src = Path(img_path)
    if not src.is_file():
        raise FileNotFoundError(f"Image not found: {src}")
    if isinstance(types, str):
        types = (types,)
    type_list = [str(t).strip().lower() for t in types]
    if not type_list:
        raise ValueError("types must contain at least one simulation type.")
    allowed = set(_CVD_TYPES) | {"grayscale"}
    unknown = [t for t in type_list if t not in allowed]
    if unknown:
        raise ValueError(
            f"Unknown CVD simulation type(s): {unknown}. Supported: {sorted(allowed)}"
        )

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    with Image.open(src) as im:
        rgb = _load_rgb_float(im)

    results: dict[str, str] = {}
    for cvd_type in type_list:
        out_path = out / f"{src.stem}__{cvd_type}.png"
        simulated = simulate_cvd_rgb(rgb, cvd_type=cvd_type, severity=severity)
        preview = Image.fromarray(_to_uint8(simulated), mode="RGB")
        preview.save(out_path, format="PNG", optimize=True)
        results[cvd_type] = str(out_path.resolve())
    return results
