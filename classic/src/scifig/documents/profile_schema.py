"""SciFig v3.1 — Reusable academic formatting profile schema.

A *profile* is a declarative, machine-checkable description of how an academic
document must be formatted (page setup, typography, headings, section rules,
captions/tables/equations/citations).  Profiles live as YAML files under
``documents/profiles/*.yaml`` and are consumed by:

* :mod:`scifig.documents.template_extractor` — produces profiles from real
  ``.docx`` / ``.pdf`` files.
* :mod:`scifig.documents.compliance` — checks a document against a profile and
  auto-fixes a *copy* of it.
* :mod:`scifig.documents.doc_diff` — verifies that a fix preserved content.

Design rules
------------
1. **Never silently overwrite a conflicting requirement.**  ``merge_profiles``
   resolves conflicts through an explicit precedence ladder
   (``user_explicit > official_spec > extracted_template > general_reference``)
   and *always* records every conflict in
   ``extraction_metadata.merge_conflicts`` plus a ``logging`` warning.
2. **Provenance is mandatory.**  Every field may carry an entry in
   ``extraction_metadata.field_sources`` stating where the value came from
   (``docx_ooxml`` / ``docx_direct_format`` / ``pdf_heuristic`` / ``manual`` /
   ``official_spec``) together with a confidence and an uncertainty note.
   PDF-derived values are *never* presented as exact OOXML facts.
3. **Partial profiles are legal.**  ``normalize_profile`` fills the full
   skeleton with ``None`` so downstream code can use ``.get()`` safely and so
   "not specified" is explicitly distinguishable from "specified as default".
"""

from __future__ import annotations

import copy
import datetime as _dt
import json
import logging
from pathlib import Path
from typing import Any, Iterable, Mapping, MutableMapping, Sequence

import yaml

try:  # pragma: no cover - jsonschema is a hard dependency but keep import safe
    import jsonschema
except Exception:  # pragma: no cover
    jsonschema = None  # type: ignore[assignment]

LOGGER = logging.getLogger("scifig.documents.profile_schema")

__all__ = [
    "PROFILE_CATEGORIES",
    "OFFICIAL_STATUSES",
    "SOURCE_TIERS",
    "PRECEDENCE_LADDER",
    "PROFILE_JSON_SCHEMA",
    "ProfileError",
    "ProfileValidationError",
    "profiles_dir",
    "default_profile",
    "normalize_profile",
    "validate_profile",
    "load_profile",
    "list_profiles",
    "dump_profile",
    "merge_profiles",
    "profile_tier",
    "set_field_source",
    "get_field_source",
    "iter_leaf_paths",
]

# --------------------------------------------------------------------------- #
# Enumerations
# --------------------------------------------------------------------------- #

PROFILE_CATEGORIES: tuple[str, ...] = (
    "course_paper",
    "experiment_report",
    "zh_paper",
    "zh_thesis",
    "master_thesis",
    "proposal",
    "midterm",
    "tech_report",
    "en_paper",
    "ieee",
    "acm",
    "ml_conference",
    "custom",
)

OFFICIAL_STATUSES: tuple[str, ...] = (
    "verified_official",   # verified against an official institution/publisher spec
    "general_reference",   # widely used convention, not institution-specific
    "extracted_template",  # machine-extracted from a real template document
)

#: Source tiers used by the merge precedence ladder (higher wins).
SOURCE_TIERS: dict[str, int] = {
    "general_reference": 10,
    "extracted_template": 20,
    "official_spec": 30,
    "user_explicit": 40,
}

#: Explicit, documented precedence order.
PRECEDENCE_LADDER: tuple[str, ...] = (
    "user_explicit",
    "official_spec",
    "extracted_template",
    "general_reference",
)

#: ``official_status`` -> source tier.
_STATUS_TO_TIER: dict[str, str] = {
    "verified_official": "official_spec",
    "extracted_template": "extracted_template",
    "general_reference": "general_reference",
}

_CITATION_STYLES = ("gbt7714", "ieee", "acm", "apa", "none", "custom")
_ALIGNMENTS = ("left", "center", "right", "justify", "distribute", "both", None)
_PAPER_SIZES = ("A4", "Letter", "Custom")
_ORIENTATIONS = ("portrait", "landscape")
_GRID_TYPES = ("none", "lines", "linesAndChars", "snapToChars")
_PAGE_NUM_FORMATS = (
    "arabic",
    "roman_lower",
    "roman_upper",
    "letter_lower",
    "letter_upper",
    "none",
)
_STATUS_VALUES = (
    "auto_pass",
    "visual_pass",
    "fail",
    "cannot_auto_verify",
    "needs_user_confirm",
)

# --------------------------------------------------------------------------- #
# JSON Schema (draft 2020-12)
# --------------------------------------------------------------------------- #

_FONT_BLOCK: dict[str, Any] = {
    "type": ["object", "null"],
    "additionalProperties": False,
    "properties": {
        "font_zh": {"type": ["string", "null"]},
        "font_en": {"type": ["string", "null"]},
        "size_pt": {"type": ["number", "null"], "minimum": 1, "maximum": 200},
        "bold": {"type": ["boolean", "null"]},
        "italic": {"type": ["boolean", "null"]},
        "color": {"type": ["string", "null"]},
        "alignment": {"type": ["string", "null"]},
        "line_spacing_multiple": {"type": ["number", "null"], "minimum": 0},
        "line_spacing_pt": {"type": ["number", "null"], "minimum": 0},
        "line_spacing_rule": {"type": ["string", "null"]},
        "first_line_indent_chars": {"type": ["number", "null"]},
        "first_line_indent_pt": {"type": ["number", "null"]},
        "left_indent_pt": {"type": ["number", "null"]},
        "right_indent_pt": {"type": ["number", "null"]},
        "space_before_pt": {"type": ["number", "null"]},
        "space_after_pt": {"type": ["number", "null"]},
        "keep_with_next": {"type": ["boolean", "null"]},
        "keep_lines": {"type": ["boolean", "null"]},
        "page_break_before": {"type": ["boolean", "null"]},
        "numbering_pattern": {"type": ["string", "null"]},
        "outline_level": {"type": ["integer", "null"], "minimum": 0, "maximum": 9},
    },
}

_SECTION_BLOCK: dict[str, Any] = {
    "type": ["object", "null"],
    "additionalProperties": False,
    "properties": {
        "required": {"type": ["boolean", "null"]},
        "page_numbering": {"type": ["string", "null"], "enum": list(_PAGE_NUM_FORMATS) + [None]},
        "page_number_restart": {"type": ["integer", "null"]},
        "title_page": {"type": ["boolean", "null"]},
        "page_break_before": {"type": ["boolean", "null"]},
        "odd_even_headers": {"type": ["boolean", "null"]},
        "header": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "enabled": {"type": ["boolean", "null"]},
                "text": {"type": ["string", "null"]},
                "alignment": {"type": ["string", "null"]},
                "font_zh": {"type": ["string", "null"]},
                "font_en": {"type": ["string", "null"]},
                "size_pt": {"type": ["number", "null"]},
                "bottom_border": {"type": ["boolean", "null"]},
            },
        },
        "footer": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "enabled": {"type": ["boolean", "null"]},
                "text": {"type": ["string", "null"]},
                "alignment": {"type": ["string", "null"]},
                "font_zh": {"type": ["string", "null"]},
                "font_en": {"type": ["string", "null"]},
                "size_pt": {"type": ["number", "null"]},
                "show_page_number": {"type": ["boolean", "null"]},
            },
        },
        "notes": {"type": ["string", "null"]},
    },
}

PROFILE_JSON_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "urn:scifig:document-profile",
    "title": "SciFig v3.1 Academic Document Formatting Profile",
    "type": "object",
    "required": ["profile_id", "name", "category", "official_status"],
    "additionalProperties": False,
    "properties": {
        "profile_id": {"type": "string", "minLength": 1},
        "name": {"type": "string", "minLength": 1},
        "category": {"type": "string", "enum": list(PROFILE_CATEGORIES)},
        "official_status": {"type": "string", "enum": list(OFFICIAL_STATUSES)},
        "source_url": {"type": ["string", "null"]},
        "source_year": {"type": ["integer", "null"]},
        "institution": {"type": ["string", "null"]},
        "language": {"type": ["string", "null"], "enum": ["zh", "en", "mixed", None]},
        "description": {"type": ["string", "null"]},
        "version": {"type": ["string", "null"]},
        "reference_notes": {"type": "array", "items": {"type": "string"}},
        "page": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "paper_size": {"type": ["string", "null"], "enum": list(_PAPER_SIZES) + [None]},
                "width_mm": {"type": ["number", "null"], "minimum": 50, "maximum": 1000},
                "height_mm": {"type": ["number", "null"], "minimum": 50, "maximum": 1000},
                "orientation": {"type": ["string", "null"], "enum": list(_ORIENTATIONS) + [None]},
                "margins_mm": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "top": {"type": ["number", "null"]},
                        "bottom": {"type": ["number", "null"]},
                        "left": {"type": ["number", "null"]},
                        "right": {"type": ["number", "null"]},
                    },
                },
                "gutter_mm": {"type": ["number", "null"]},
                "header_distance_mm": {"type": ["number", "null"]},
                "footer_distance_mm": {"type": ["number", "null"]},
                "columns": {"type": ["integer", "null"], "minimum": 1, "maximum": 6},
                "column_spacing_mm": {"type": ["number", "null"]},
                "doc_grid": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "type": {"type": ["string", "null"], "enum": list(_GRID_TYPES) + [None]},
                        "lines_per_page": {"type": ["integer", "null"]},
                        "line_pitch_pt": {"type": ["number", "null"]},
                        "char_space": {"type": ["integer", "null"]},
                    },
                },
            },
        },
        "typography": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "body": _FONT_BLOCK,
                "headings": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "h1": _FONT_BLOCK,
                        "h2": _FONT_BLOCK,
                        "h3": _FONT_BLOCK,
                        "h4": _FONT_BLOCK,
                    },
                },
            },
        },
        "sections": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "cover": _SECTION_BLOCK,
                "abstract_zh": _SECTION_BLOCK,
                "abstract_en": _SECTION_BLOCK,
                "toc": _SECTION_BLOCK,
                "body": _SECTION_BLOCK,
                "references": _SECTION_BLOCK,
                "appendix": _SECTION_BLOCK,
            },
        },
        "elements": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "figure_caption": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "position": {"type": ["string", "null"], "enum": ["below", "above", None]},
                        "font_zh": {"type": ["string", "null"]},
                        "font_en": {"type": ["string", "null"]},
                        "size_pt": {"type": ["number", "null"]},
                        "alignment": {"type": ["string", "null"]},
                        "bold": {"type": ["boolean", "null"]},
                        "numbering_pattern": {"type": ["string", "null"]},
                        "bilingual": {"type": ["boolean", "null"]},
                        "keep_with_next": {"type": ["boolean", "null"]},
                        "figure_keep_with_next": {"type": ["boolean", "null"]},
                    },
                },
                "table_caption": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "position": {"type": ["string", "null"], "enum": ["below", "above", None]},
                        "font_zh": {"type": ["string", "null"]},
                        "font_en": {"type": ["string", "null"]},
                        "size_pt": {"type": ["number", "null"]},
                        "alignment": {"type": ["string", "null"]},
                        "bold": {"type": ["boolean", "null"]},
                        "numbering_pattern": {"type": ["string", "null"]},
                        "bilingual": {"type": ["boolean", "null"]},
                        "keep_with_next": {"type": ["boolean", "null"]},
                    },
                },
                "table_style": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "type": {"type": ["string", "null"]},
                        "three_line": {"type": ["boolean", "null"]},
                        "top_border": {"type": ["boolean", "null"]},
                        "bottom_border": {"type": ["boolean", "null"]},
                        "header_bottom_border": {"type": ["boolean", "null"]},
                        "vertical_borders": {"type": ["boolean", "null"]},
                        "inside_horizontal_borders": {"type": ["boolean", "null"]},
                        "font_zh": {"type": ["string", "null"]},
                        "font_en": {"type": ["string", "null"]},
                        "size_pt": {"type": ["number", "null"]},
                        "alignment": {"type": ["string", "null"]},
                        "max_width": {"type": ["string", "null"]},
                    },
                },
                "equation_numbering": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "enabled": {"type": ["boolean", "null"]},
                        "pattern": {"type": ["string", "null"]},
                        "alignment": {"type": ["string", "null"]},
                        "number_font_en": {"type": ["string", "null"]},
                        "number_size_pt": {"type": ["number", "null"]},
                        "chapter_based": {"type": ["boolean", "null"]},
                    },
                },
                "citation_style": {"type": ["string", "null"], "enum": list(_CITATION_STYLES) + [None]},
                "references": {
                    "type": ["object", "null"],
                    "additionalProperties": False,
                    "properties": {
                        "font_zh": {"type": ["string", "null"]},
                        "font_en": {"type": ["string", "null"]},
                        "size_pt": {"type": ["number", "null"]},
                        "line_spacing_multiple": {"type": ["number", "null"]},
                        "hanging_indent": {"type": ["boolean", "null"]},
                        "numbering": {"type": ["string", "null"]},
                        "min_count": {"type": ["integer", "null"]},
                    },
                },
            },
        },
        "tolerances": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "margin_mm": {"type": "number", "minimum": 0},
                "page_size_mm": {"type": "number", "minimum": 0},
                "font_size_pt": {"type": "number", "minimum": 0},
                "line_spacing": {"type": "number", "minimum": 0},
                "indent_chars": {"type": "number", "minimum": 0},
                "table_width_mm": {"type": "number", "minimum": 0},
            },
        },
        "extraction_metadata": {
            "type": ["object", "null"],
            "additionalProperties": False,
            "properties": {
                "source": {
                    "type": ["string", "null"],
                    "enum": ["docx_ooxml", "pdf_heuristic", "manual", "official_spec", None],
                },
                "source_files": {"type": "array", "items": {"type": "string"}},
                "extracted_at": {"type": ["string", "null"]},
                "tool_version": {"type": ["string", "null"]},
                "confidence": {"type": ["string", "null"], "enum": ["high", "medium", "low", None]},
                "field_sources": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "source": {"type": "string"},
                            "confidence": {"type": "string"},
                            "uncertainty": {"type": ["string", "null"]},
                            "evidence": {"type": ["string", "null"]},
                        },
                    },
                },
                "uncertainties": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "path": {"type": "string"},
                            "note": {"type": "string"},
                            "severity": {"type": "string"},
                        },
                    },
                },
                "notes": {"type": "array", "items": {"type": "string"}},
                "merge_conflicts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "path": {"type": "string"},
                            "base_value": {},
                            "override_value": {},
                            "base_tier": {"type": "string"},
                            "override_tier": {"type": "string"},
                            "chosen": {"type": "string"},
                            "chosen_value": {},
                        },
                    },
                },
                "raw_evidence": {"type": ["object", "null"]},
            },
        },
    },
}


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #


class ProfileError(RuntimeError):
    """Base error for profile handling."""


class ProfileValidationError(ProfileError):
    """Raised when a profile violates :data:`PROFILE_JSON_SCHEMA`."""

    def __init__(self, message: str, errors: Sequence[Any] = ()) -> None:
        super().__init__(message)
        self.errors = list(errors)


# --------------------------------------------------------------------------- #
# Paths & defaults
# --------------------------------------------------------------------------- #


def profiles_dir() -> Path:
    """Return the bundled public document profiles directory."""
    from ..paths import PROFILES_DIR

    return PROFILES_DIR


def profile_search_dirs() -> list[tuple[str, Path]]:
    """Return ordered ``(scope, dir)`` search locations for profiles."""
    from ..paths import profile_search_dirs as _paths_profile_search_dirs

    return _paths_profile_search_dirs()


def default_profile() -> dict[str, Any]:
    """Return a fully-populated, *empty* profile skeleton.

    All leaf values are ``None`` so that "unspecified" is explicit.  This is the
    canonical shape used by :func:`normalize_profile` and by the extractor.
    """
    font_block = {
        "font_zh": None,
        "font_en": None,
        "size_pt": None,
        "bold": None,
        "italic": None,
        "color": None,
        "alignment": None,
        "line_spacing_multiple": None,
        "line_spacing_pt": None,
        "line_spacing_rule": None,
        "first_line_indent_chars": None,
        "first_line_indent_pt": None,
        "left_indent_pt": None,
        "right_indent_pt": None,
        "space_before_pt": None,
        "space_after_pt": None,
        "keep_with_next": None,
        "keep_lines": None,
        "page_break_before": None,
        "numbering_pattern": None,
        "outline_level": None,
    }
    section_block = {
        "required": None,
        "page_numbering": None,
        "page_number_restart": None,
        "title_page": None,
        "page_break_before": None,
        "odd_even_headers": None,
        "header": {
            "enabled": None,
            "text": None,
            "alignment": None,
            "font_zh": None,
            "font_en": None,
            "size_pt": None,
            "bottom_border": None,
        },
        "footer": {
            "enabled": None,
            "text": None,
            "alignment": None,
            "font_zh": None,
            "font_en": None,
            "size_pt": None,
            "show_page_number": None,
        },
        "notes": None,
    }
    return {
        "profile_id": None,
        "name": None,
        "category": "custom",
        "official_status": "general_reference",
        "source_url": None,
        "source_year": None,
        "institution": None,
        "language": None,
        "description": None,
        "version": "3.1",
        "reference_notes": [],
        "page": {
            "paper_size": None,
            "width_mm": None,
            "height_mm": None,
            "orientation": None,
            "margins_mm": {"top": None, "bottom": None, "left": None, "right": None},
            "gutter_mm": None,
            "header_distance_mm": None,
            "footer_distance_mm": None,
            "columns": None,
            "column_spacing_mm": None,
            "doc_grid": {
                "type": None,
                "lines_per_page": None,
                "line_pitch_pt": None,
                "char_space": None,
            },
        },
        "typography": {
            "body": dict(font_block),
            "headings": {f"h{i}": dict(font_block) for i in range(1, 5)},
        },
        "sections": {
            key: copy.deepcopy(section_block)
            for key in (
                "cover",
                "abstract_zh",
                "abstract_en",
                "toc",
                "body",
                "references",
                "appendix",
            )
        },
        "elements": {
            "figure_caption": {
                "position": None,
                "font_zh": None,
                "font_en": None,
                "size_pt": None,
                "alignment": None,
                "bold": None,
                "numbering_pattern": None,
                "bilingual": None,
                "keep_with_next": None,
                "figure_keep_with_next": None,
            },
            "table_caption": {
                "position": None,
                "font_zh": None,
                "font_en": None,
                "size_pt": None,
                "alignment": None,
                "bold": None,
                "numbering_pattern": None,
                "bilingual": None,
                "keep_with_next": None,
            },
            "table_style": {
                "type": None,
                "three_line": None,
                "top_border": None,
                "bottom_border": None,
                "header_bottom_border": None,
                "vertical_borders": None,
                "inside_horizontal_borders": None,
                "font_zh": None,
                "font_en": None,
                "size_pt": None,
                "alignment": None,
                "max_width": None,
            },
            "equation_numbering": {
                "enabled": None,
                "pattern": None,
                "alignment": None,
                "number_font_en": None,
                "number_size_pt": None,
                "chapter_based": None,
            },
            "citation_style": None,
            "references": {
                "font_zh": None,
                "font_en": None,
                "size_pt": None,
                "line_spacing_multiple": None,
                "hanging_indent": None,
                "numbering": None,
                "min_count": None,
            },
        },
        "tolerances": {
            "margin_mm": 1.0,
            "page_size_mm": 1.0,
            "font_size_pt": 0.26,
            "line_spacing": 0.06,
            "indent_chars": 0.3,
            "table_width_mm": 1.0,
        },
        "extraction_metadata": {
            "source": None,
            "source_files": [],
            "extracted_at": None,
            "tool_version": None,
            "confidence": None,
            "field_sources": {},
            "uncertainties": [],
            "notes": [],
            "merge_conflicts": [],
            "raw_evidence": None,
        },
    }


# --------------------------------------------------------------------------- #
# Normalisation / validation
# --------------------------------------------------------------------------- #


def _merge_into_skeleton(skeleton: MutableMapping[str, Any], data: Mapping[str, Any]) -> MutableMapping[str, Any]:
    """Recursively overlay ``data`` on ``skeleton`` keeping unknown keys out."""
    for key, value in data.items():
        if key not in skeleton:
            # Keep unknown keys: forward compatibility / raw evidence.
            skeleton[key] = copy.deepcopy(value)
            continue
        if isinstance(skeleton[key], MutableMapping) and isinstance(value, Mapping):
            _merge_into_skeleton(skeleton[key], value)
        else:
            skeleton[key] = copy.deepcopy(value)
    return skeleton


def normalize_profile(profile: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return ``profile`` overlaid on :func:`default_profile`.

    The result always has the full skeleton shape; unspecified leaves stay
    ``None``.  The input is never mutated.
    """
    skeleton = default_profile()
    if not profile:
        return skeleton
    if not isinstance(profile, Mapping):
        raise ProfileError(f"profile must be a mapping, got {type(profile)!r}")
    return dict(_merge_into_skeleton(skeleton, profile))


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    if isinstance(obj, Mapping):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    return str(obj)


def validate_profile(profile: Mapping[str, Any], *, raise_on_error: bool = True) -> tuple[bool, list[str]]:
    """Validate ``profile`` against :data:`PROFILE_JSON_SCHEMA`.

    Returns ``(ok, errors)``.  When ``raise_on_error`` is true a
    :class:`ProfileValidationError` is raised instead of returning ``False``.
    """
    errors: list[str] = []
    if jsonschema is None:  # pragma: no cover
        errors.append("jsonschema is not installed; structural validation skipped")
        return (not errors, errors)
    validator_cls = jsonschema.validators.validator_for(PROFILE_JSON_SCHEMA)
    validator = validator_cls(PROFILE_JSON_SCHEMA)
    for err in sorted(validator.iter_errors(_json_safe(profile)), key=lambda e: list(e.absolute_path)):
        path = ".".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"{path}: {err.message}")
    ok = not errors
    if not ok and raise_on_error:
        raise ProfileValidationError(
            f"profile failed schema validation ({len(errors)} problem(s)): " + "; ".join(errors[:8]),
            errors,
        )
    return ok, errors


# --------------------------------------------------------------------------- #
# Field provenance helpers
# --------------------------------------------------------------------------- #


def iter_leaf_paths(obj: Any, prefix: str = "") -> Iterable[tuple[str, Any]]:
    """Yield ``(dotted_path, value)`` for every non-container leaf."""
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            child = f"{prefix}.{key}" if prefix else str(key)
            yield from iter_leaf_paths(value, child)
    elif isinstance(obj, (list, tuple)):
        for idx, value in enumerate(obj):
            child = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
            yield from iter_leaf_paths(value, child)
    else:
        yield prefix, obj


def set_field_source(
    profile: MutableMapping[str, Any],
    path: str,
    source: str,
    *,
    confidence: str = "high",
    uncertainty: str | None = None,
    evidence: str | None = None,
) -> None:
    """Record provenance for ``path`` inside ``extraction_metadata.field_sources``."""
    meta = profile.setdefault("extraction_metadata", {})
    if not isinstance(meta, MutableMapping):  # pragma: no cover - defensive
        meta = {}
        profile["extraction_metadata"] = meta
    sources = meta.setdefault("field_sources", {})
    entry: dict[str, Any] = {"source": source, "confidence": confidence}
    if uncertainty:
        entry["uncertainty"] = uncertainty
    if evidence:
        entry["evidence"] = evidence
    sources[path] = entry


def get_field_source(profile: Mapping[str, Any], path: str) -> dict[str, Any] | None:
    """Return the provenance entry for ``path`` (or ``None``)."""
    meta = profile.get("extraction_metadata") or {}
    sources = meta.get("field_sources") or {}
    entry = sources.get(path)
    return dict(entry) if isinstance(entry, Mapping) else None


def add_uncertainty(
    profile: MutableMapping[str, Any],
    path: str,
    note: str,
    *,
    severity: str = "info",
) -> None:
    """Append a human-readable uncertainty note for ``path``."""
    meta = profile.setdefault("extraction_metadata", {})
    items = meta.setdefault("uncertainties", [])
    items.append({"path": path, "note": note, "severity": severity})


# --------------------------------------------------------------------------- #
# IO
# --------------------------------------------------------------------------- #


def _read_yaml(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if data is None:
        data = {}
    if not isinstance(data, Mapping):
        raise ProfileError(f"{path} does not contain a YAML mapping")
    return dict(data)


def load_profile(
    name_or_path: str | Path,
    *,
    normalize: bool = True,
    validate: bool = True,
) -> dict[str, Any]:
    """Load a profile by file path, file stem, or ``profile_id``.

    Resolution order:
    1. Explicit existing file path.
    2. Project-local ``.scifig/profiles/<name>.yaml``.
    3. Private user profiles ``%LOCALAPPDATA%/SciFig/profiles/<name>.yaml``
       (or ``$SCIFIG_LOCAL_DIR/profiles`` / ``~/.config/scifig/profiles``).
    4. Bundled generic public profiles in package resources.
    """
    candidate = Path(str(name_or_path)).expanduser()
    resolved: Path | None = None
    if candidate.is_file():
        resolved = candidate
    else:
        search_dirs = [d for _, d in profile_search_dirs()]
        # Include profiles_dir() in case tests monkeypatch it.
        pdir = profiles_dir()
        if pdir not in search_dirs:
            search_dirs.insert(0, pdir)
        for directory in search_dirs:
            if not directory.is_dir():
                continue
            for suffix in (".yaml", ".yml"):
                probe = directory / f"{name_or_path}{suffix}"
                if probe.is_file():
                    resolved = probe
                    break
            if resolved is not None:
                break
        if resolved is None:
            for directory in search_dirs:
                if not directory.is_dir():
                    continue
                for probe in sorted(directory.glob("*.y*ml")):
                    try:
                        data = _read_yaml(probe)
                    except Exception:  # pragma: no cover - unreadable profile
                        continue
                    if data.get("profile_id") == str(name_or_path):
                        resolved = probe
                        break
                if resolved is not None:
                    break
    if resolved is None:
        available = ", ".join(p["profile_id"] for p in list_profiles()) or "<none>"
        raise ProfileError(f"profile not found: {name_or_path!r} (available: {available})")

    raw = _read_yaml(resolved)
    if validate:
        validate_profile(raw)
    profile = normalize_profile(raw) if normalize else raw
    profile.setdefault("extraction_metadata", {})
    meta = profile["extraction_metadata"]
    if isinstance(meta, MutableMapping):
        meta.setdefault("source_files", [])
        if str(resolved) not in meta["source_files"]:
            meta["source_files"] = list(meta["source_files"]) + [str(resolved)]
    return profile


def list_profiles(directory: str | Path | None = None) -> list[dict[str, Any]]:
    """Return a summary list of every profile across configured profile directories."""
    if directory is not None:
        scopes: list[tuple[str, Path]] = [("explicit", Path(directory))]
    else:
        scopes = list(profile_search_dirs())
        pdir = profiles_dir()
        if all(d != pdir for _, d in scopes):
            scopes.insert(0, ("override", pdir))
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for scope, base in scopes:
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.y*ml")):
            try:
                data = _read_yaml(path)
            except Exception as exc:  # pragma: no cover - defensive
                LOGGER.warning("skipping unreadable profile %s: %s", path, exc)
                continue
            pid = data.get("profile_id")
            if pid and pid in seen_ids:
                continue
            if pid:
                seen_ids.add(str(pid))
            out.append(
                {
                    "path": str(path),
                    "scope": scope,
                    "profile_id": pid,
                    "name": data.get("name"),
                    "category": data.get("category"),
                    "official_status": data.get("official_status"),
                    "institution": data.get("institution"),
                    "source_year": data.get("source_year"),
                    "tier": profile_tier(data),
                }
            )
    return out


def dump_profile(profile: Mapping[str, Any], out_path: str | Path, *, validate: bool = True) -> Path:
    """Write ``profile`` to ``out_path`` as UTF-8 YAML (key order preserved)."""
    if validate:
        validate_profile(profile)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(
        _json_safe(dict(profile)),
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=110,
    )
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- #
# Merge with explicit precedence + conflict logging
# --------------------------------------------------------------------------- #


def profile_tier(profile: Mapping[str, Any]) -> str:
    """Return the source tier (``user_explicit``/``official_spec``/...)."""
    explicit = profile.get("_source_tier") or profile.get("source_tier")
    if isinstance(explicit, str) and explicit in SOURCE_TIERS:
        return explicit
    meta = profile.get("extraction_metadata") or {}
    if isinstance(meta, Mapping):
        tier = meta.get("source_tier")
        if isinstance(tier, str) and tier in SOURCE_TIERS:
            return tier
    status = profile.get("official_status")
    return _STATUS_TO_TIER.get(str(status), "general_reference")


def _tier_rank(tier: str) -> int:
    return SOURCE_TIERS.get(tier, 0)


def _values_conflict(a: Any, b: Any) -> bool:
    if a == b:
        return False
    if isinstance(a, float) and isinstance(b, (int, float)):
        return abs(a - float(b)) > 1e-9
    return True


def _set_path(target: MutableMapping[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node: Any = target
    for part in parts[:-1]:
        if not isinstance(node, MutableMapping):
            return
        node = node.setdefault(part, {})
    if isinstance(node, MutableMapping):
        node[parts[-1]] = value


def merge_profiles(
    base: Mapping[str, Any],
    override: Mapping[str, Any],
    *,
    precedence: Sequence[str] | None = None,
    on_conflict: str = "precedence",
    return_report: bool = False,
) -> dict[str, Any] | Any:
    """Merge ``override`` into ``base`` with explicit precedence + conflict log.

    Precedence ladder (default):
    ``user_explicit > official_spec > extracted_template > general_reference``.

    ``on_conflict``:
      * ``"precedence"`` (default) — the higher-tier profile wins;
      * ``"base"``  — base always wins (conflicts still logged);
      * ``"override"`` — override always wins (conflicts still logged).

    Every conflicting leaf is appended to
    ``extraction_metadata.merge_conflicts`` *and* logged at WARNING level, so a
    conflicting requirement is never silently overwritten.
    """
    if on_conflict not in {"precedence", "base", "override"}:
        raise ProfileError(f"invalid on_conflict={on_conflict!r}")
    ladder = tuple(precedence) if precedence else PRECEDENCE_LADDER
    unknown = [t for t in ladder if t not in SOURCE_TIERS]
    if unknown:
        raise ProfileError(f"unknown precedence tier(s): {unknown}")

    base_tier = profile_tier(base)
    override_tier = profile_tier(override)
    if _tier_rank(base_tier) not in {_tier_rank(t) for t in ladder} and base_tier not in ladder:
        base_tier = "general_reference"
    if override_tier not in ladder:
        override_tier = "general_reference"

    merged = copy.deepcopy(dict(normalize_profile(base)))
    override_norm = normalize_profile(override)

    conflicts: list[dict[str, Any]] = []
    override_wins_default = _tier_rank(override_tier) > _tier_rank(base_tier)

    base_leaves = dict(iter_leaf_paths(merged))
    for path, ov_value in iter_leaf_paths(override_norm):
        if path.startswith("extraction_metadata."):
            continue
        if ov_value is None:
            continue
        bv = base_leaves.get(path)
        if bv is None:
            _set_path(merged, path, ov_value)
            continue
        if not _values_conflict(bv, ov_value):
            continue
        if on_conflict == "base":
            chosen = "base"
        elif on_conflict == "override":
            chosen = "override"
        else:
            chosen = "override" if override_wins_default else "base"
        chosen_value = ov_value if chosen == "override" else bv
        conflicts.append(
            {
                "path": path,
                "base_value": bv,
                "override_value": ov_value,
                "base_tier": base_tier,
                "override_tier": override_tier,
                "chosen": chosen,
                "chosen_value": chosen_value,
            }
        )
        LOGGER.warning(
            "profile merge conflict at %s: base(%s)=%r vs override(%s)=%r -> chose %s (%r)",
            path,
            base_tier,
            bv,
            override_tier,
            ov_value,
            chosen,
            chosen_value,
        )
        if chosen == "override":
            _set_path(merged, path, ov_value)

    # Provenance: keep the winning profile's identity fields explicit.
    if override.get("profile_id"):
        merged["profile_id"] = override["profile_id"] if override_wins_default else merged.get("profile_id")
    if override.get("name") and override_wins_default:
        merged["name"] = override["name"]

    meta = merged.setdefault("extraction_metadata", {})
    if isinstance(meta, MutableMapping):
        existing = list(meta.get("merge_conflicts") or [])
        meta["merge_conflicts"] = existing + conflicts
        notes = list(meta.get("notes") or [])
        if conflicts:
            notes.append(
                f"merge_profiles: {len(conflicts)} conflict(s) resolved "
                f"(base_tier={base_tier}, override_tier={override_tier}, on_conflict={on_conflict})"
            )
        meta["notes"] = notes
        # Field provenance: mark overridden leaves.
        for conflict in conflicts:
            if conflict["chosen"] == "override":
                set_field_source(
                    merged,
                    conflict["path"],
                    override_tier,
                    confidence="medium",
                    uncertainty="chosen over conflicting base value during merge",
                    evidence=f"base({base_tier})={conflict['base_value']!r}",
                )

    if return_report:
        return {
            "profile": merged,
            "conflicts": conflicts,
            "base_tier": base_tier,
            "override_tier": override_tier,
            "on_conflict": on_conflict,
            "precedence": list(ladder),
        }
    return merged


# --------------------------------------------------------------------------- #
# Small convenience helpers used by other modules
# --------------------------------------------------------------------------- #


def profile_to_json(profile: Mapping[str, Any], *, indent: int = 2) -> str:
    """Serialise a profile to JSON (useful for CLI / reports)."""
    return json.dumps(_json_safe(dict(profile)), ensure_ascii=False, indent=indent)


def now_iso() -> str:
    """Return the current local timestamp in ISO-8601 form."""
    return _dt.datetime.now().isoformat(timespec="seconds")


def empty_check_record(rule_id: str, requirement: str) -> dict[str, Any]:
    """Return a blank compliance check record (shared shape)."""
    return {
        "rule_id": rule_id,
        "requirement": requirement,
        "actual": None,
        "status": "cannot_auto_verify",
        "page_or_location": None,
        "evidence": None,
        "suggested_fix": None,
        "recheck_status": None,
    }


CHECK_STATUSES = _STATUS_VALUES
