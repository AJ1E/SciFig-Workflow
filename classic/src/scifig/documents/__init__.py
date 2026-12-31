"""SciFig v3.1 Academic Document Typesetting & Verification Engine.

Provides Word 2024 native COM/OOXML automation, TeX Live LaTeX compilation,
template extraction, formatting profiles, compliance checking & auto-fix,
content-integrity diffing, OMML/LaTeX equations, three-line tables,
citations, figure placement, and page-by-page PDF layout review.

Every submodule is resolved lazily (PEP 562), so importing this package never
starts a Word process, never shells out to LaTeX and never touches the file
system.  Heavy or platform-specific modules (``word_com`` needs ``pywin32``)
therefore only fail when they are actually used.
"""
from __future__ import annotations

import importlib
from typing import Any

_SUBMODULES = (
    "word_com",
    "ooxml_utils",
    "figure_embed",
    "latex_engine",
    "template_extractor",
    "profile_schema",
    "compliance",
    "doc_diff",
    "defects",
    "equations",
    "tables",
    "citations",
    "pdf_review",
    "pipeline",
)


def __getattr__(name: str) -> Any:
    if name in _SUBMODULES:
        mod = importlib.import_module(f".{name}", __name__)
        globals()[name] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_SUBMODULES))
