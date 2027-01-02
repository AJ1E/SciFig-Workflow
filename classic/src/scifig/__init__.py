"""SciFig Classic. Optional workflows are imported on demand."""

from __future__ import annotations

import importlib
from typing import Any

__version__ = "4.0.0"

from .colors import (
    contrast_ratio,
    get_palette,
    get_semantic_style,
    list_palettes,
    load_semantic_map,
    simulate_cvd_image,
)
from .export import export_figure, save_figure, sha256_file
from .fonts import (
    apply_fonts,
    check_font_glyphs,
    get_font_profile,
    list_installed_scientific_fonts,
    resolve_font_stack,
)
from .layout import (
    add_panel_labels,
    add_zero_line,
    apply_clean_grid,
    check_text_clipping,
    get_journal_spec,
    in_to_mm,
    mm_to_in,
    setup_figure,
)
from .paths import (
    ARCHIVE_DIR,
    ASSETS_DIR,
    CONFIG_DIR,
    DOCS_DIR,
    EXAMPLES_DIR,
    GALLERY_DIR,
    LATEX_SMOKE_DIR,
    LOCAL_DIR,
    PROFILES_DIR,
    PROJECT_ROOT,
    REGISTRY_DIR,
    SKILLS_DIR,
    STYLES_DIR,
    TEMPLATES_DIR,
    VALIDATION_DIR,
    find_project_config,
    get_local_dir,
    profile_search_dirs,
)
from .stats import (
    bootstrap_ci,
    ecdf_xy,
    holm_bonferroni,
    paired_bootstrap_diff,
    performance_profile,
    probability_of_improvement,
    summarize_seeds,
)
from .styles import (
    get_style_info,
    list_styles,
    style_context,
    use_style,
)

__all__ = [
    "__version__",
    # paths
    "PROJECT_ROOT",
    "CONFIG_DIR",
    "STYLES_DIR",
    "TEMPLATES_DIR",
    "SKILLS_DIR",
    "GALLERY_DIR",
    "REGISTRY_DIR",
    "ARCHIVE_DIR",
    "EXAMPLES_DIR",
    "VALIDATION_DIR",
    "DOCS_DIR",
    "ASSETS_DIR",
    "find_project_config",
    # fonts
    "get_font_profile",
    "resolve_font_stack",
    "apply_fonts",
    "check_font_glyphs",
    "list_installed_scientific_fonts",
    # colors
    "get_palette",
    "list_palettes",
    "get_semantic_style",
    "load_semantic_map",
    "contrast_ratio",
    "simulate_cvd_image",
    # styles
    "list_styles",
    "get_style_info",
    "use_style",
    "style_context",
    # layout
    "mm_to_in",
    "in_to_mm",
    "get_journal_spec",
    "setup_figure",
    "add_panel_labels",
    "apply_clean_grid",
    "add_zero_line",
    "check_text_clipping",
    # export
    "sha256_file",
    "export_figure",
    "save_figure",
    # stats
    "bootstrap_ci",
    "paired_bootstrap_diff",
    "holm_bonferroni",
    "ecdf_xy",
    "performance_profile",
    "probability_of_improvement",
    "summarize_seeds",
]

# Optional workflow modules that may live alongside these core modules.
_LAZY_SUBMODULES = (
    "audit",
    "updater",
    "project_init",
    "gallery",
    "cli",
    "tokens",
    "recommend",
    "stats_audit",
    "spec",
    "components",
    "backends",
    "preflight",
    "reference",
    "blind_review",
    "domains",
    # v3.1: academic-document typesetting & verification engine.
    "documents",
)


def __getattr__(name: str) -> Any:
    """Lazily import optional SciFig submodules (PEP 562)."""
    if name in _LAZY_SUBMODULES:
        module = importlib.import_module(f".{name}", __name__)
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_SUBMODULES))
