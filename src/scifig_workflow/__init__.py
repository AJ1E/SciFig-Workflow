"""Reproducible figure generation with scoped styles."""
from importlib.metadata import version

__version__ = version("scifig-workflow")

from .diagnose import diagnose
from .provenance import verify
from .workflow import gallery, plot
from .audit import audit_figure, inspect_file

__all__ = ["diagnose", "verify", "gallery", "plot", "audit_figure", "inspect_file", "__version__"]
