"""Optional drawing backends for user-supplied D2, Typst, Draw.io, Graphviz and SVG files."""

from __future__ import annotations

from .d2_backend import compile_d2, get_d2_version, locate_d2
from .diagram import (
    build_diagram,
    detect_schematic_toolchains,
    get_drawio_version,
    get_graphviz_version,
    locate_drawio,
    locate_graphviz_dot,
)
from .svg_backend import (
    PRIMITIVES_DIR,
    SchematicCanvas,
    compile_svg,
    get_inkscape_version,
    get_svg_primitive,
    list_svg_primitives,
    locate_inkscape,
    resolve_venue_width_mm,
)
from .typst_backend import (
    CETZ_LIB_DIR,
    compile_typst,
    get_typst_font_paths,
    get_typst_version,
    locate_typst,
    probe_typst_packages,
)

__all__ = [
    # Unified dispatcher
    "build_diagram",
    "detect_schematic_toolchains",
    # Route A: D2
    "compile_d2",
    "locate_d2",
    "get_d2_version",
    # Route B: Typst / CeTZ
    "CETZ_LIB_DIR",
    "compile_typst",
    "locate_typst",
    "get_typst_version",
    "get_typst_font_paths",
    "probe_typst_packages",
    # Route C: SVG / Primitives / Inkscape
    "PRIMITIVES_DIR",
    "SchematicCanvas",
    "compile_svg",
    "list_svg_primitives",
    "get_svg_primitive",
    "locate_inkscape",
    "get_inkscape_version",
    "resolve_venue_width_mm",
    # Graphviz & Draw.io locators
    "locate_graphviz_dot",
    "get_graphviz_version",
    "locate_drawio",
    "get_drawio_version",
]
