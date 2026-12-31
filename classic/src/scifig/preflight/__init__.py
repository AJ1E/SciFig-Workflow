"""SciFig Classic deterministic quality preflight engine.

Provides deterministic geometry, SVG DOM/Inkscape bounding-box, PDF effective-PPI
& font embedding, and live Matplotlib data-hook verification checks.
"""

from __future__ import annotations

from .data_hooks import PreflightDataError, capture_plotted_data, verify_plotted_against_csv
from .geometry_check import check_figure_geometry
from .pdf_preflight import find_poppler_tool, preflight_pdf
from .runner import format_preflight_report, run_preflight
from .svg_geometry import find_inkscape, preflight_svg

__all__ = [
    "PreflightDataError",
    "capture_plotted_data",
    "verify_plotted_against_csv",
    "check_figure_geometry",
    "find_poppler_tool",
    "preflight_pdf",
    "find_inkscape",
    "preflight_svg",
    "run_preflight",
    "format_preflight_report",
]
