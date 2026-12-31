"""Declarative FigureSpec loading, validation, and serialization for SciFig Classic.

Specs are lightweight YAML or JSON documents governed by
``config/figure_spec.schema.json``. Validation uses ``jsonschema`` when
installed and falls back seamlessly to a full built-in structural + semantic
validator so that SciFig works out of the box with zero extra dependencies.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Mapping, Optional, Union

import yaml

from .paths import CONFIG_DIR
from .stats_audit import UNCERTAINTY_SEMANTICS

__all__ = [
    "SCHEMA_PATH",
    "VALID_PRIMITIVES",
    "FigureSpecValidationError",
    "load_schema",
    "validate_figure_spec",
    "load_figure_spec",
    "save_figure_spec",
]

SCHEMA_PATH: Path = CONFIG_DIR / "figure_spec.schema.json"

VALID_PRIMITIVES: tuple[str, ...] = (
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
)

_VALID_SCALES = {"linear", "log", "symlog", "logit"}
_VALID_FORMATS = {"png", "svg", "pdf", "eps", "tiff", "tif"}
_VALID_PROJECTIONS = {"rectilinear", "3d", "polar"}
_VALID_SCHEMA_VERSIONS = {"3.0", "3.0.0"}
_VALID_ERROR_TYPES = {"none"} | set(UNCERTAINTY_SEMANTICS.keys())
_VALID_PANEL_STYLES = {
    "none",
    "lowercase_bold",
    "lowercase",
    "lowercase_plain",
    "lowercase_regular",
    "lowercase_paren",
    "lowercase_parentheses",
    "lowercase_paren_plain",
    "uppercase_bold",
    "uppercase",
    "uppercase_plain",
    "uppercase_regular",
    "uppercase_paren",
    "uppercase_parentheses",
    "uppercase_paren_plain",
}


class FigureSpecValidationError(ValueError):
    """Raised when a FigureSpec fails structural or semantic validation."""

    def __init__(self, errors: list[str], warnings: Optional[list[str]] = None):
        self.errors = list(errors)
        self.warnings = list(warnings or [])
        summary = "; ".join(self.errors[:5])
        if len(self.errors) > 5:
            summary += f" (+{len(self.errors) - 5} more)"
        super().__init__(f"Invalid FigureSpec: {summary}")


def load_schema() -> dict[str, Any]:
    """Load ``config/figure_spec.schema.json`` as a dict."""
    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(f"FigureSpec JSON schema not found: {SCHEMA_PATH}")
    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_positive_number(val: Any) -> bool:
    return _is_number(val) and float(val) > 0.0


def _validate_builtin(spec: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Pure-Python structural validator mirroring ``figure_spec.schema.json``."""
    errors: list[str] = []
    warnings_out: list[str] = []

    if not isinstance(spec, Mapping):
        return ["FigureSpec must be a mapping (dict)."], []

    # Required top-level fields
    for req in ("schema_version", "figure_id", "panels"):
        if req not in spec or spec[req] is None:
            errors.append(f"Missing required field: '{req}'.")

    sv = spec.get("schema_version")
    if sv is not None and str(sv) not in _VALID_SCHEMA_VERSIONS:
        errors.append(
            f"Unsupported schema_version={sv!r}; expected one of {sorted(_VALID_SCHEMA_VERSIONS)}."
        )

    fid = spec.get("figure_id")
    if fid is not None and (not isinstance(fid, str) or not fid.strip()):
        errors.append("'figure_id' must be a non-empty string.")

    for dim in ("width_mm", "height_mm", "aspect"):
        val = spec.get(dim)
        if val is not None and not _is_positive_number(val):
            errors.append(f"'{dim}' must be a positive number, got {val!r}.")

    # Data sources
    source_ids: set[str] = set()
    data_sources = spec.get("data_sources")
    if data_sources is not None:
        if not isinstance(data_sources, list):
            errors.append("'data_sources' must be a list of source objects.")
        else:
            for idx, ds in enumerate(data_sources):
                if not isinstance(ds, Mapping):
                    errors.append(f"data_sources[{idx}] must be an object.")
                    continue
                ds_id = ds.get("id")
                if not isinstance(ds_id, str) or not ds_id.strip():
                    errors.append(f"data_sources[{idx}] missing non-empty 'id'.")
                elif ds_id in source_ids:
                    errors.append(f"Duplicate data_source id '{ds_id}'.")
                else:
                    source_ids.add(ds_id)
                fmt = ds.get("format")
                if fmt is not None and fmt not in ("csv", "tsv", "json", "inline"):
                    errors.append(
                        f"data_sources[{idx}].format={fmt!r} must be one of csv/tsv/json/inline."
                    )
                if ds.get("path") and not ds.get("sha256"):
                    warnings_out.append(
                        f"data_source '{ds_id}' has path but no sha256 digest for provenance."
                    )

    # Statistical semantics
    sem = spec.get("statistical_semantics")
    if sem is not None:
        if not isinstance(sem, Mapping):
            errors.append("'statistical_semantics' must be an object.")
        else:
            et = sem.get("error_type")
            if et is not None and str(et) not in _VALID_ERROR_TYPES:
                errors.append(
                    f"statistical_semantics.error_type={et!r} invalid; "
                    f"expected one of {sorted(_VALID_ERROR_TYPES)}."
                )
            ci_lvl = sem.get("ci_level")
            if ci_lvl is not None and (not _is_number(ci_lvl) or not (0.0 < float(ci_lvl) < 1.0)):
                errors.append(
                    f"statistical_semantics.ci_level must be in (0, 1), got {ci_lvl!r}."
                )

    # Layout
    layout = spec.get("layout")
    nrows: Optional[int] = None
    ncols: Optional[int] = None
    if layout is not None:
        if not isinstance(layout, Mapping):
            errors.append("'layout' must be an object.")
        else:
            for key in ("nrows", "ncols"):
                v = layout.get(key)
                if v is not None:
                    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
                        errors.append(f"layout.{key} must be a positive integer, got {v!r}.")
                    elif key == "nrows":
                        nrows = v
                    else:
                        ncols = v
            for rk, expected_len in (("width_ratios", ncols), ("height_ratios", nrows)):
                ratios = layout.get(rk)
                if ratios is not None:
                    if not isinstance(ratios, list) or not all(_is_positive_number(r) for r in ratios):
                        errors.append(f"layout.{rk} must be a list of positive numbers.")
                    elif expected_len is not None and len(ratios) != expected_len:
                        errors.append(
                            f"layout.{rk} length ({len(ratios)}) does not match grid size ({expected_len})."
                        )
            pstyle = layout.get("panel_label_style")
            if pstyle is not None and str(pstyle).lower() not in _VALID_PANEL_STYLES:
                errors.append(
                    f"layout.panel_label_style={pstyle!r} is not recognized."
                )

    # Panels
    panels = spec.get("panels")
    if panels is not None:
        if not isinstance(panels, list) or len(panels) == 0:
            errors.append("'panels' must be a non-empty list of panel objects.")
        else:
            seen_panel_ids: set[str] = set()
            occupied: dict[tuple[int, int], str] = {}
            has_uncertainty_layer = False

            for idx, panel in enumerate(panels):
                if not isinstance(panel, Mapping):
                    errors.append(f"panels[{idx}] must be an object.")
                    continue
                pid = panel.get("id")
                if not isinstance(pid, str) or not pid.strip():
                    errors.append(f"panels[{idx}] missing non-empty string 'id'.")
                    pid = f"panel_{idx}"
                elif pid in seen_panel_ids:
                    errors.append(f"Duplicate panel id '{pid}'.")
                else:
                    seen_panel_ids.add(pid)

                proj = panel.get("projection")
                if proj is not None and proj not in _VALID_PROJECTIONS:
                    errors.append(
                        f"Panel '{pid}': invalid projection={proj!r}; expected {sorted(_VALID_PROJECTIONS)}."
                    )

                for lim_key in ("xlim", "ylim", "zlim"):
                    lim = panel.get(lim_key)
                    if lim is not None:
                        if not isinstance(lim, list) or len(lim) != 2:
                            errors.append(f"Panel '{pid}': {lim_key} must be a 2-element list.")
                        elif any(v is not None and not _is_number(v) for v in lim):
                            errors.append(f"Panel '{pid}': {lim_key} entries must be numbers or null.")

                for sc_key in ("xscale", "yscale"):
                    sc = panel.get(sc_key)
                    if sc is not None and sc not in _VALID_SCALES:
                        errors.append(
                            f"Panel '{pid}': invalid {sc_key}={sc!r}; expected {sorted(_VALID_SCALES)}."
                        )

                # GridSpec bounds & overlap check if explicit row/col given
                row = panel.get("row")
                col = panel.get("col")
                rowspan = panel.get("rowspan", 1)
                colspan = panel.get("colspan", 1)
                if row is not None or col is not None:
                    r0 = 0 if row is None else row
                    c0 = 0 if col is None else col
                    if not (isinstance(r0, int) and not isinstance(r0, bool) and r0 >= 0):
                        errors.append(f"Panel '{pid}': row must be integer >= 0.")
                    elif not (isinstance(c0, int) and not isinstance(c0, bool) and c0 >= 0):
                        errors.append(f"Panel '{pid}': col must be integer >= 0.")
                    elif not (isinstance(rowspan, int) and not isinstance(rowspan, bool) and rowspan >= 1):
                        errors.append(f"Panel '{pid}': rowspan must be integer >= 1.")
                    elif not (isinstance(colspan, int) and not isinstance(colspan, bool) and colspan >= 1):
                        errors.append(f"Panel '{pid}': colspan must be integer >= 1.")
                    else:
                        if nrows is not None and r0 + rowspan > nrows:
                            errors.append(
                                f"Panel '{pid}' row span [{r0}:{r0 + rowspan}] exceeds layout.nrows={nrows}."
                            )
                        if ncols is not None and c0 + colspan > ncols:
                            errors.append(
                                f"Panel '{pid}' col span [{c0}:{c0 + colspan}] exceeds layout.ncols={ncols}."
                            )
                        for rr in range(r0, r0 + rowspan):
                            for cc in range(c0, c0 + colspan):
                                if (rr, cc) in occupied:
                                    errors.append(
                                        f"Panel '{pid}' overlaps with panel '{occupied[(rr, cc)]}' "
                                        f"at grid cell ({rr}, {cc})."
                                    )
                                occupied[(rr, cc)] = pid

                layers = panel.get("layers", [])
                if not isinstance(layers, list):
                    errors.append(f"Panel '{pid}': 'layers' must be a list.")
                else:
                    for l_idx, layer in enumerate(layers):
                        if not isinstance(layer, Mapping):
                            errors.append(f"Panel '{pid}' layers[{l_idx}] must be an object.")
                            continue
                        prim = layer.get("primitive")
                        if prim not in VALID_PRIMITIVES:
                            errors.append(
                                f"Panel '{pid}' layers[{l_idx}]: unknown primitive={prim!r}. "
                                f"Valid: {list(VALID_PRIMITIVES)}."
                            )
                        if prim in ("Interval", "Bar", "Distribution"):
                            has_uncertainty_layer = True
                        ds_ref = layer.get("data_source")
                        if ds_ref is not None and source_ids and ds_ref not in source_ids:
                            errors.append(
                                f"Panel '{pid}' layers[{l_idx}]: references unknown data_source '{ds_ref}'."
                            )

            if has_uncertainty_layer and not sem:
                warnings_out.append(
                    "Figure uses statistical/interval layers without top-level 'statistical_semantics'; "
                    "declare error_type, unit, and sample_size for provenance."
                )

    # Output
    output = spec.get("output")
    if output is not None:
        if not isinstance(output, Mapping):
            errors.append("'output' must be an object.")
        else:
            fmts = output.get("formats")
            if fmts is not None:
                if not isinstance(fmts, list) or not fmts:
                    errors.append("output.formats must be a non-empty list.")
                else:
                    bad = [f for f in fmts if str(f).lower() not in _VALID_FORMATS]
                    if bad:
                        errors.append(
                            f"output.formats contains unsupported format(s): {bad}."
                        )
            dpi = output.get("dpi")
            if dpi is not None and (not isinstance(dpi, int) or isinstance(dpi, bool) or dpi < 72):
                errors.append(f"output.dpi must be an integer >= 72, got {dpi!r}.")
            svg_ft = output.get("svg_fonttype")
            if svg_ft is not None and svg_ft not in ("path", "none"):
                errors.append(f"output.svg_fonttype must be 'path' or 'none', got {svg_ft!r}.")

    return errors, warnings_out


def validate_figure_spec(
    spec: Mapping[str, Any],
    raise_on_error: bool = False,
) -> dict[str, Any]:
    """Validate a FigureSpec mapping against ``figure_spec.schema.json``.

    Uses ``jsonschema`` when available and augments it with SciFig semantic
    checks (panel overlap, data_source references, statistical provenance).

    Returns
    -------
    dict
        ``{"valid": bool, "errors": list[str], "warnings": list[str], "validator": str}``.
    """
    errors: list[str] = []
    warnings_out: list[str] = []
    validator_used = "builtin"

    try:
        import jsonschema  # type: ignore

        schema = load_schema()
        validator_cls = jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)
        v = validator_cls(schema)
        for err in sorted(v.iter_errors(dict(spec)), key=lambda e: list(e.path)):
            loc = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"{loc}: {err.message}")
        validator_used = "jsonschema+semantic"
    except ImportError:
        validator_used = "builtin"

    b_errors, b_warnings = _validate_builtin(spec)
    for e in b_errors:
        if e not in errors:
            errors.append(e)
    warnings_out.extend(b_warnings)

    result = {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings_out,
        "validator": validator_used,
    }
    if raise_on_error and errors:
        raise FigureSpecValidationError(errors, warnings_out)
    return result


def load_figure_spec(
    path: Union[str, Path],
    validate: bool = True,
) -> dict[str, Any]:
    """Load a FigureSpec from a YAML or JSON file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"FigureSpec file not found: {p}")

    suffix = p.suffix.lower()
    with open(p, "r", encoding="utf-8-sig") as fh:
        if suffix == ".json":
            data = json.load(fh)
        elif suffix in (".yaml", ".yml"):
            data = yaml.safe_load(fh)
        else:
            raw = fh.read()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                data = yaml.safe_load(raw)

    if not isinstance(data, dict):
        raise FigureSpecValidationError([f"FigureSpec file {p} did not parse to a mapping."])

    if validate:
        validate_figure_spec(data, raise_on_error=True)

    return copy.deepcopy(data)


def save_figure_spec(
    spec: Mapping[str, Any],
    path: Union[str, Path],
    validate: bool = True,
) -> Path:
    """Serialize a FigureSpec dict to YAML or JSON."""
    data = copy.deepcopy(dict(spec))
    if validate:
        validate_figure_spec(data, raise_on_error=True)

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    suffix = p.suffix.lower()

    if suffix == ".json":
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    else:
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            yaml.safe_dump(
                data,
                fh,
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False,
            )
    return p.resolve()
