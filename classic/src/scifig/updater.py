"""Inspect installed versions locally. Classic never downloads updates."""

from importlib import metadata

from packaging.requirements import Requirement

DISTRIBUTION = "scifig-workflow-classic"


def check_updates() -> dict:
    """Report installed versions against distribution requirements, offline."""
    try:
        requirements = metadata.requires(DISTRIBUTION) or []
    except metadata.PackageNotFoundError:
        return {"installed": False, "dependencies": {}}
    dependencies = {}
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
    return {"installed": True, "dependencies": dependencies}
