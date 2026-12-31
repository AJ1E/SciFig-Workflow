"""Font resolution, application and glyph coverage checks for SciFig Classic.

Font profiles and glyph verification strings live in ``config/fonts.yaml``.
All functions probe fonts that are actually installed on the host through
Matplotlib's font manager, so nothing here assumes a particular OS.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Optional

import matplotlib as mpl

from .paths import CONFIG_DIR, load_yaml_file

__all__ = [
    "get_font_profile",
    "resolve_font_stack",
    "apply_fonts",
    "check_font_glyphs",
    "list_installed_scientific_fonts",
]

_FONTS_CONFIG_PATH = CONFIG_DIR / "fonts.yaml"

# Required glyph probes (the full YAML sets are additionally reported under
# "extended" by check_font_glyphs).
_REQUIRED_GREEK = "αβγμσΔΣ"
_REQUIRED_MATH = "±×÷≤≥≈∞−"

_DEFAULT_GLYPHS: dict[str, str] = {
    "chinese": "实验结果配对均值差置信区间时间序列误差对比",
    "english": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    "greek": "αβγδεζηθλμνξπρστφχψωΓΔΘΛΞΠΣΦΨΩ",
    "math": "+−×÷±≤≥≈≠∞∑∏√∂∇∈∉⊂∪∩",
}

_VALID_MATHTEXT = {"dejavusans", "dejavuserif", "cm", "stix", "stixsans", "custom"}

# Extra well-known scientific / CJK families probed by
# list_installed_scientific_fonts() in addition to those in fonts.yaml.
_EXTRA_SCIENTIFIC_FONTS: tuple[str, ...] = (
    "Helvetica",
    "Liberation Sans",
    "Liberation Serif",
    "Liberation Mono",
    "Nimbus Sans",
    "Nimbus Roman",
    "Noto Sans",
    "Noto Serif",
    "Noto Sans CJK SC",
    "Noto Serif CJK SC",
    "Noto Sans CJK JP",
    "Noto Sans CJK TC",
    "Source Han Sans SC",
    "Source Han Serif SC",
    "Source Han Sans CN",
    "Source Han Serif CN",
    "PingFang SC",
    "Hiragino Sans GB",
    "STHeiti",
    "STSong",
    "STKaiti",
    "STFangsong",
    "FangSong",
    "KaiTi",
    "DengXian",
    "MS Gothic",
    "MS Mincho",
    "Yu Gothic",
    "Meiryo",
    "Malgun Gothic",
    "Cambria",
    "Cambria Math",
    "Calibri",
    "Georgia",
    "Garamond",
    "Palatino Linotype",
    "Book Antiqua",
    "STIX Two Text",
    "STIXGeneral",
    "STIXNonUnicode",
    "cmr10",
    "DejaVu Sans",
    "DejaVu Serif",
    "DejaVu Sans Mono",
    "Arial",
    "Times New Roman",
    "Courier New",
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _load_fonts_config() -> dict:
    data = load_yaml_file(_FONTS_CONFIG_PATH, default={})
    return data if isinstance(data, dict) else {}


def _installed_lookup() -> dict[str, str]:
    """Case-insensitive map ``lower(family) -> canonical family name``."""
    from matplotlib import font_manager as fm

    lookup: dict[str, str] = {}
    try:
        names = fm.fontManager.get_font_names()
    except Exception:  # pragma: no cover - extremely old / broken font cache
        names = []
    for name in names:
        if isinstance(name, str) and name.strip():
            lookup.setdefault(name.casefold(), name)
    return lookup


def get_font_profile(profile: str = "sans_zh") -> dict:
    """Return a copy of the named font profile from ``config/fonts.yaml``."""
    cfg = _load_fonts_config()
    profiles = cfg.get("profiles", {}) or {}
    if profile not in profiles:
        raise KeyError(
            f"Unknown font profile {profile!r}. Available profiles: {sorted(profiles)}"
        )
    prof = profiles[profile] or {}
    out = dict(prof)
    out["primary"] = list(prof.get("primary", []) or [])
    if "cjk_candidates" in prof:
        out["cjk_candidates"] = list(prof.get("cjk_candidates", []) or [])
    out["mathtext_fontset"] = prof.get("mathtext_fontset", "dejavusans")
    out["name"] = profile
    return out


def _effective_cjk_candidates(profiles: dict, profile_name: str, profile: dict) -> list[str]:
    """CJK fallback candidates for *profile*.

    Profiles without an explicit ``cjk_candidates`` list (the English stacks)
    inherit the matching Chinese stack's candidates: serif profiles use the
    serif CJK list, sans profiles use the sans CJK list.
    """
    explicit = profile.get("cjk_candidates")
    if explicit:
        return list(explicit)
    is_serif = "serif" in profile_name.lower()
    fallback_profile = "serif_zh" if is_serif else "sans_zh"
    fallback = (profiles.get(fallback_profile) or {}).get("cjk_candidates") or []
    if fallback:
        return list(fallback)
    return list((profiles.get("sans_zh") or {}).get("cjk_candidates") or [])


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def resolve_font_stack(profile: str = "sans_zh", include_cjk: bool = True) -> list[str]:
    """Resolve *profile* to an ordered list of installed font family names.

    Primary fonts keep the order declared in ``config/fonts.yaml``.  When
    ``include_cjk`` is true, installed CJK candidates are appended as fallback
    families so Chinese glyphs render even in English-first stacks.  When it is
    false, CJK-only families are excluded from the stack.
    """
    cfg = _load_fonts_config()
    profiles = cfg.get("profiles", {}) or {}
    if profile not in profiles:
        raise KeyError(
            f"Unknown font profile {profile!r}. Available profiles: {sorted(profiles)}"
        )
    prof = profiles[profile] or {}
    installed = _installed_lookup()

    cjk_names = _effective_cjk_candidates(profiles, profile, prof)
    cjk_keys = {name.casefold() for name in cjk_names}

    stack: list[str] = []

    def _append(family: str) -> None:
        canonical = installed.get(str(family).casefold())
        if canonical and canonical not in stack:
            stack.append(canonical)

    primary = list(prof.get("primary", []) or [])
    primary_only: list[str] = []
    for family in primary:
        canonical = installed.get(str(family).casefold())
        if canonical and canonical not in primary_only:
            primary_only.append(canonical)
        if not include_cjk and str(family).casefold() in cjk_keys:
            continue
        _append(family)

    if include_cjk:
        for family in cjk_names:
            _append(family)
    elif not stack:
        # A profile consisting solely of CJK primaries still needs a usable
        # fallback when include_cjk=False.
        for canonical in primary_only:
            if canonical not in stack:
                stack.append(canonical)

    return stack


def apply_fonts(profile: str = "sans_zh", include_cjk: bool = True) -> dict:
    """Apply a font profile to the current Matplotlib ``rcParams``.

    Sets ``font.family`` to the resolved fallback stack, selects
    ``mathtext.fontset``, embeds TrueType fonts in PDF/PS (``fonttype=42``)
    and enables the proper Unicode minus sign.

    Returns a dict with the resolved ``primary``, ``cjk`` and ``mathtext``
    fonts together with the full ``stack`` and ``profile`` name.
    """
    cfg = _load_fonts_config()
    profiles = cfg.get("profiles", {}) or {}
    if profile not in profiles:
        raise KeyError(
            f"Unknown font profile {profile!r}. Available profiles: {sorted(profiles)}"
        )
    prof = profiles[profile] or {}

    stack = resolve_font_stack(profile, include_cjk=include_cjk)
    if not stack:
        warnings.warn(
            f"No fonts from profile {profile!r} were found; falling back to 'DejaVu Sans'.",
            RuntimeWarning,
            stacklevel=2,
        )
        stack = ["DejaVu Sans"]

    mathtext = str(prof.get("mathtext_fontset", "dejavusans"))
    if mathtext not in _VALID_MATHTEXT:
        warnings.warn(
            f"Unknown mathtext fontset {mathtext!r}; using 'dejavusans'.",
            RuntimeWarning,
            stacklevel=2,
        )
        mathtext = "dejavusans"

    rc = mpl.rcParams
    rc["font.family"] = list(stack)
    rc["mathtext.fontset"] = mathtext
    rc["pdf.fonttype"] = 42
    rc["ps.fonttype"] = 42
    rc["axes.unicode_minus"] = True

    cjk_font: Optional[str] = None
    if include_cjk:
        installed = _installed_lookup()
        for family in _effective_cjk_candidates(profiles, profile, prof):
            canonical = installed.get(str(family).casefold())
            if canonical:
                cjk_font = canonical
                break
        if cjk_font is None:
            # The primary stack itself may contain a CJK family.
            cjk_keys = {
                name.casefold()
                for name in _effective_cjk_candidates(profiles, profile, prof)
            }
            cjk_font = next((f for f in stack if f.casefold() in cjk_keys), None)

    return {
        "profile": profile,
        "stack": list(stack),
        "primary": stack[0],
        "cjk": cjk_font,
        "mathtext": mathtext,
        "mathtext_fontset": mathtext,
        "include_cjk": bool(include_cjk),
        "pdf_fonttype": 42,
        "ps_fonttype": 42,
        "axes_unicode_minus": True,
    }


def _find_font_path(font_name: str) -> Optional[Path]:
    """Locate the font file for *font_name* without falling back to default."""
    from matplotlib import font_manager as fm

    try:
        path = fm.findfont(fm.FontProperties(family=font_name), fallback_to_default=False)
        if path:
            return Path(path)
    except Exception:
        pass
    # Fallback: scan the font list directly (handles unusual weight naming).
    target = font_name.casefold()
    candidates = []
    for entry in fm.fontManager.ttflist:
        if getattr(entry, "name", "").casefold() == target:
            candidates.append(entry)
    if candidates:
        candidates.sort(key=lambda e: (getattr(e, "weight", 0) not in (400, "normal", "regular"), getattr(e, "style", "") != "normal"))
        return Path(candidates[0].fname)
    return None


def _glyph_category(tested: str, cmap: dict) -> dict:
    tested_chars = list(dict.fromkeys(tested))
    missing = [ch for ch in tested_chars if ord(ch) not in cmap]
    total = len(tested_chars)
    covered = total - len(missing)
    return {
        "tested": tested,
        "total": total,
        "covered": covered,
        "coverage": round(covered / total, 4) if total else 1.0,
        "missing": missing,
        "passed": len(missing) == 0,
    }


def check_font_glyphs(font_name: Optional[str] = None) -> dict:
    """Inspect a font's glyph coverage with fontTools.

    Parameters
    ----------
    font_name:
        Font family to inspect.  Defaults to the first family in the current
        ``font.family`` rcParam (i.e. the last font applied via
        :func:`apply_fonts`).

    Returns
    -------
    dict
        Structured coverage report::

            {
              "font": str,
              "path": str | None,
              "installed": bool,
              "categories": {
                  "chinese": {tested, total, covered, coverage, missing, passed},
                  "english": {...},
                  "greek":   {...},   # α β γ μ σ Δ Σ
                  "math":    {...},   # ± × ÷ ≤ ≥ ≈ ∞ −
              },
              "extended": {"greek": {...}, "math": {...}},  # full YAML probes
              "missing": [chars missing from any core category],
              "passed": bool,  # all four core categories fully covered
            }
    """
    cfg = _load_fonts_config()
    verify = cfg.get("glyph_verification_chars") or {}
    chinese = str(verify.get("chinese") or _DEFAULT_GLYPHS["chinese"])
    english = str(verify.get("english") or _DEFAULT_GLYPHS["english"])
    ext_greek = str(verify.get("greek") or _DEFAULT_GLYPHS["greek"])
    ext_math = str(verify.get("math") or _DEFAULT_GLYPHS["math"])

    if font_name is None:
        family = mpl.rcParams.get("font.family", ["DejaVu Sans"])
        if isinstance(family, str):
            family = [family]
        font_name = family[0] if family else "DejaVu Sans"
    font_name = str(font_name)

    report: dict[str, Any] = {
        "font": font_name,
        "path": None,
        "installed": False,
        "categories": {},
        "extended": {},
        "missing": [],
        "passed": False,
    }

    path = _find_font_path(font_name)
    if path is None or not path.is_file():
        report["error"] = f"Font {font_name!r} is not installed or cannot be located."
        return report

    report["path"] = str(path)
    report["installed"] = True

    try:
        from fontTools.ttLib import TTFont

        tt_kwargs: dict[str, Any] = {"lazy": True}
        if path.suffix.lower() in {".ttc", ".otc"}:
            tt_kwargs["fontNumber"] = 0
        try:
            font = TTFont(str(path), **tt_kwargs)
        except TypeError:
            tt_kwargs.pop("fontNumber", None)
            font = TTFont(str(path), **tt_kwargs)
        try:
            cmap = font.getBestCmap() or {}
        finally:
            try:
                font.close()
            except Exception:
                pass
    except Exception as exc:  # corrupt font file, unsupported format, ...
        report["error"] = f"Failed to read font with fontTools: {exc}"
        return report

    if not cmap:
        report["error"] = "Font contains no usable Unicode cmap table."
        return report

    categories = {
        "chinese": _glyph_category(chinese, cmap),
        "english": _glyph_category(english, cmap),
        "greek": _glyph_category(_REQUIRED_GREEK, cmap),
        "math": _glyph_category(_REQUIRED_MATH, cmap),
    }
    report["categories"] = categories
    report["extended"] = {
        "greek": _glyph_category(ext_greek, cmap),
        "math": _glyph_category(ext_math, cmap),
    }
    missing: list[str] = []
    for cat in categories.values():
        for ch in cat["missing"]:
            if ch not in missing:
                missing.append(ch)
    report["missing"] = missing
    report["passed"] = all(cat["passed"] for cat in categories.values())
    return report


def list_installed_scientific_fonts() -> dict[str, bool]:
    """Return ``{font_family: installed_on_this_host}`` for key fonts.

    Covers every family named in ``config/fonts.yaml`` plus a curated list of
    common scientific, publisher and CJK families.
    """
    cfg = _load_fonts_config()
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(name: Any) -> None:
        if not isinstance(name, str):
            return
        key = name.casefold()
        if key and key not in seen:
            seen.add(key)
            candidates.append(name)

    for prof in (cfg.get("profiles") or {}).values():
        if not isinstance(prof, dict):
            continue
        for fam in prof.get("primary", []) or []:
            _add(fam)
        for fam in prof.get("cjk_candidates", []) or []:
            _add(fam)
    for fam in _EXTRA_SCIENTIFIC_FONTS:
        _add(fam)

    installed = _installed_lookup()
    return {name: (name.casefold() in installed) for name in candidates}
