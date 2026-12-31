"""Installed resources for SciFig Classic.

External research projects can opt into project-local overrides by creating a
``.scifig/`` directory at (or above) the working directory with any of:

``.scifig/config.yaml``
    Project defaults (``default_style``, ``default_journal``, ``palette``,
    ``font_profile``, ``svg_fonttype``, ...).
``.scifig/colors.yaml``
    Partial overrides of :mod:`scifig.colors` (palettes / semantic styles).
``.scifig/styles/<style_name>.mplstyle``
    Optional replacement Matplotlib style sheet for a named registry style.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any, Optional

import yaml

__all__ = [
    "PROJECT_ROOT",
    "CONFIG_DIR",
    "STYLES_DIR",
    "TEMPLATES_DIR",
    "PROFILES_DIR",
    "LATEX_SMOKE_DIR",
    "SKILLS_DIR",
    "GALLERY_DIR",
    "REGISTRY_DIR",
    "ARCHIVE_DIR",
    "EXAMPLES_DIR",
    "VALIDATION_DIR",
    "DOCS_DIR",
    "ASSETS_DIR",
    "LOCAL_DIR",
    "PROJECT_CONFIG_DIRNAME",
    "find_project_config",
    "get_local_dir",
    "profile_search_dirs",
]

PROJECT_CONFIG_DIRNAME = ".scifig"

PROJECT_ROOT: Path = Path(__file__).resolve().parent / "resources"
CONFIG_DIR: Path = PROJECT_ROOT / "config"
STYLES_DIR: Path = PROJECT_ROOT / "styles"
TEMPLATES_DIR: Path = PROJECT_ROOT / "templates"
PROFILES_DIR: Path = PROJECT_ROOT / "profiles"
LATEX_SMOKE_DIR: Path = PROJECT_ROOT / "latex_smoke"
SKILLS_DIR: Path = PROJECT_ROOT / "skills"
GALLERY_DIR: Path = Path("gallery")
REGISTRY_DIR: Path = PROJECT_ROOT / "registry"
ARCHIVE_DIR: Path = PROJECT_ROOT / "archive"
EXAMPLES_DIR: Path = PROJECT_ROOT / "examples"
VALIDATION_DIR: Path = PROJECT_ROOT / "validation"
DOCS_DIR: Path = PROJECT_ROOT / "docs"
_env_assets = os.getenv("SCIFIG_ASSETS_DIR", "").strip()
ASSETS_DIR: Path = (
    Path(_env_assets).expanduser().resolve()
    if _env_assets
    else (PROJECT_ROOT / "assets")
)


def get_local_dir() -> Path:
    """Return the per-user private SciFig directory outside any Git worktree.

    Resolution priority:
    1. ``SCIFIG_LOCAL_DIR`` environment variable (when set).
    2. ``%LOCALAPPDATA%\\SciFig`` on Windows.
    3. ``~/.config/scifig`` on POSIX systems.
    """
    override = os.getenv("SCIFIG_LOCAL_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA", "").strip()
        if base:
            return Path(base) / "SciFig"
    return Path.home() / ".config" / "scifig"


LOCAL_DIR: Path = get_local_dir()


def profile_search_dirs() -> list[tuple[str, Path]]:
    """Return ordered ``(scope, directory)`` pairs for document profile lookup.

    Higher priority appears first:
    1. ``project``: ``<cwd>/.scifig/profiles``
    2. ``local_private``: ``<LOCAL_DIR>/profiles`` (outside Git)
    3. ``bundled_public``: packaged generic profiles in ``PROFILES_DIR``
    """
    return [
        ("project", Path.cwd() / PROJECT_CONFIG_DIRNAME / "profiles"),
        ("local_private", get_local_dir() / "profiles"),
        ("bundled_public", PROFILES_DIR),
    ]


# ---------------------------------------------------------------------------
# YAML helper (mtime-cached, always UTF-8)
# ---------------------------------------------------------------------------
_YAML_CACHE: dict[tuple[str, int, int], Any] = {}


def load_yaml_file(path: "str | Path", default: Any = None) -> Any:
    """Load a YAML file as UTF-8 with a small ``(path, mtime, size)`` cache.

    Returns ``default`` when the file does not exist.  Cached objects are
    deep-copied on return so callers cannot mutate shared state.
    """
    p = Path(path)
    if not p.is_file():
        return copy.deepcopy(default)
    try:
        stat = p.stat()
        key = (str(p.resolve()), stat.st_mtime_ns, stat.st_size)
    except OSError:
        key = None
    if key is not None and key in _YAML_CACHE:
        return copy.deepcopy(_YAML_CACHE[key])
    with open(p, "r", encoding="utf-8-sig") as fh:
        data = yaml.safe_load(fh)
    if data is None:
        data = copy.deepcopy(default)
    if key is not None:
        _YAML_CACHE[key] = copy.deepcopy(data)
    return data


# ---------------------------------------------------------------------------
# Project-local configuration discovery
# ---------------------------------------------------------------------------
def _first_existing(directory: Path, names: tuple[str, ...]) -> Optional[Path]:
    for name in names:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def find_project_config(start_dir: "str | Path | None" = None) -> Optional[dict]:
    """Search ``start_dir`` and its parents for a ``.scifig`` configuration.

    Parameters
    ----------
    start_dir:
        Directory (or file) to start the upward search from.  Defaults to the
        current working directory, which is *never* changed by this module.

    Returns
    -------
    dict | None
        ``None`` when no project configuration is found, otherwise a dict::

            {
                "root": Path,            # directory containing .scifig/
                "config_dir": Path,      # <root>/.scifig
                "config_path": Path | None,   # .scifig/config.yaml (or .yml)
                "colors_path": Path | None,   # .scifig/colors.yaml (or .yml)
            }
    """
    base = Path.cwd() if start_dir is None else Path(start_dir).expanduser()
    try:
        base = base.resolve()
    except OSError:
        base = base.absolute()
    if base.is_file():
        base = base.parent
    if base.name == PROJECT_CONFIG_DIRNAME:
        base = base.parent

    for directory in (base, *base.parents):
        scifig_dir = directory / PROJECT_CONFIG_DIRNAME
        if not scifig_dir.is_dir():
            continue
        config_path = _first_existing(scifig_dir, ("config.yaml", "config.yml"))
        colors_path = _first_existing(scifig_dir, ("colors.yaml", "colors.yml"))
        if config_path is not None or colors_path is not None:
            return {
                "root": directory,
                "config_dir": scifig_dir,
                "config_path": config_path,
                "colors_path": colors_path,
            }
    return None


def get_project_settings(
    project_dir: "str | Path | None" = None,
) -> tuple[Optional[Path], dict, Optional[Path]]:
    """Return ``(project_root, project_config, project_config_dir)``.

    The project is located via :func:`find_project_config`.  When
    ``project_dir`` is provided the search starts there instead of the current
    working directory, preventing one project from inheriting another's
    overrides.  Missing configuration yields ``(root_or_None, {}, dir_or_None)``.
    """
    found = find_project_config(project_dir)
    if not found:
        return None, {}, None
    cfg: Any = {}
    if found.get("config_path") is not None:
        loaded = load_yaml_file(found["config_path"], default={})
        if isinstance(loaded, dict):
            cfg = loaded
    return found["root"], cfg, found["config_dir"]
