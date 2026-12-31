"""Inspect installed versions locally and back up configuration files."""
from __future__ import annotations

from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
import shutil
from typing import Any

from packaging.requirements import Requirement

from .paths import CONFIG_DIR, STYLES_DIR, get_local_dir

DISTRIBUTION = "scifig-workflow-classic"


def check_updates(*, online: bool = False) -> dict[str, Any]:
    """Report installed versions against distribution requirements, offline."""
    try:
        requirements = metadata.requires(DISTRIBUTION) or []
    except metadata.PackageNotFoundError:
        return {"installed": False, "online": online, "dependencies": {}}
    dependencies: dict[str, dict[str, Any]] = {}
    for spec in requirements:
        req = Requirement(spec)
        if req.marker and not req.marker.evaluate():
            continue
        try:
            version = metadata.version(req.name)
        except metadata.PackageNotFoundError:
            version = None
        dependencies[req.name] = {
            "version": version,
            "satisfied": version is not None and version in req.specifier,
        }
    return {"installed": True, "online": online, "dependencies": dependencies}


def backup_configs(backup_dir: str | Path | None = None) -> dict[str, Any]:
    """Create a timestamped backup of SciFig config/styles/local profiles."""
    if backup_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = get_local_dir() / "backups" / f"config_{stamp}"
    else:
        dest = Path(backup_dir)
    dest.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for label, src in (
        ("config", CONFIG_DIR),
        ("styles", STYLES_DIR),
        ("local_profiles", get_local_dir() / "profiles"),
    ):
        if src.is_dir():
            target = dest / label
            shutil.copytree(src, target, dirs_exist_ok=True)
            copied.append(label)
    return {"backup_dir": str(dest), "sections": copied}
