"""SciFig Classic composable visualization primitives and multi-panel FigureComposer."""

from __future__ import annotations

from .composer import FigureComposer
from .primitives import (
    PRIMITIVE_REGISTRY,
    Annotation,
    Bar,
    BasePrimitive,
    Contour,
    Density,
    Diagram,
    Distribution,
    Facet,
    Heatmap,
    Inset,
    Interval,
    Line,
    Reference,
    Scatter,
    Scene3D,
    Trajectory,
    get_primitive,
)

__all__ = [
    "FigureComposer",
    "BasePrimitive",
    "Line",
    "Scatter",
    "Bar",
    "Interval",
    "Distribution",
    "Density",
    "Heatmap",
    "Contour",
    "Trajectory",
    "Reference",
    "Annotation",
    "Facet",
    "Inset",
    "Diagram",
    "Scene3D",
    "PRIMITIVE_REGISTRY",
    "get_primitive",
]
