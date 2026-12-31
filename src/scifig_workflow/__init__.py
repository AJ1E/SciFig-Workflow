"""Reproducible figure generation with scoped styles."""
from importlib.metadata import version

__version__ = version("scifig-workflow")

from .workflow import gallery, plot
from .audit import audit_figure, inspect_file

__all__ = ["gallery", "plot", "audit_figure", "inspect_file", "__version__"]
