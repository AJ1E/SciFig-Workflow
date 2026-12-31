"""Reproducible figure generation with scoped styles."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("scifig-workflow")
except PackageNotFoundError:  # pragma: no cover - uninstalled source tree
    __version__ = "0.3.0"

from .diagnose import diagnose
from .provenance import verify
from .recommend import recommend
from .workflow import gallery, plot
from .audit import audit_figure, inspect_file

__all__ = [
    "diagnose",
    "recommend",
    "verify",
    "gallery",
    "plot",
    "audit_figure",
    "inspect_file",
    "__version__",
]
