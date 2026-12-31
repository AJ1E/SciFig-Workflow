"""Automated figure quality audit and 100-point rubric system for SciFig Classic.

This module provides *machine-checkable* audits only. Automated checks never
claim that a figure has passed visual / scientific / statistical review: every
category that requires human judgement is explicitly marked as pending in
``needs_visual_review`` and in the rubric breakdown.

Public API
----------
- :func:`audit_data_csv` — inspect a CSV data file (SHA256, shape, NaN/Inf,
  duplicates, summary stats, required columns, custom assertions).
- :func:`audit_figure` — inspect all sibling outputs of a figure stem
  (``.png`` / ``.tif`` / ``.svg`` / ``.pdf`` / ``.meta.json``), run optional
  CVD simulations, and compute the 100-point rubric with hard-fail veto.
- :func:`format_audit_report` — render the audit result as Markdown or as a
  rich terminal report.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from PIL import Image

# ---------------------------------------------------------------------------
# Paths: align with scifig.paths when available, fall back to repo layout.
# ---------------------------------------------------------------------------
try:  # pragma: no cover - depends on sibling modules being present
    from .paths import (  # type: ignore
        CONFIG_DIR,
        GALLERY_DIR,
        PROJECT_ROOT,
        REGISTRY_DIR,
        STYLES_DIR,
        TEMPLATES_DIR,
    )
except Exception:  # pragma: no cover - standalone fallback
    PROJECT_ROOT = Path(__file__).resolve().parents[2]
    CONFIG_DIR = PROJECT_ROOT / "config"
    STYLES_DIR = PROJECT_ROOT / "styles"
    TEMPLATES_DIR = PROJECT_ROOT / "templates"
    GALLERY_DIR = PROJECT_ROOT / "gallery"
    REGISTRY_DIR = PROJECT_ROOT / "registry"

PROJECT_ROOT = Path(PROJECT_ROOT)
CONFIG_DIR = Path(CONFIG_DIR)
STYLES_DIR = Path(STYLES_DIR)
TEMPLATES_DIR = Path(TEMPLATES_DIR)
GALLERY_DIR = Path(GALLERY_DIR)
REGISTRY_DIR = Path(REGISTRY_DIR)

FIGURE_EXTENSIONS = ("png", "tif", "tiff", "svg", "pdf", "eps")
RASTER_EXTENSIONS = ("png", "tif", "tiff")
CVD_KINDS = ("deuteranomaly", "protanomaly", "tritanomaly", "grayscale")

DEFAULT_WEIGHTS: dict[str, float] = {
    "data_accuracy": 25,
    "scientific_expression": 20,
    "visual_design": 15,
    "typography_layout": 10,
    "statistical_rigor": 10,
    "accessibility": 5,
    "export_quality": 5,
    "reproducibility": 10,
}

DEFAULT_THRESHOLDS = {
    "pass_threshold": 90,
    "target_key_figure": 95,
    "revise_below": 85,
}

# Categories that always require a human / visual / domain review.
MANUAL_CATEGORIES = {
    "data_accuracy": (
        "Cross-check every plotted value against the raw CSV / table / text claims "
        "(independent recomputation), verify CI semantics (SD/SE/95% CI), sample size n, "
        "units, rounding, zero baseline, sorting and method names."
    ),
    "scientific_expression": (
        "Domain review: does the figure answer the stated research question, show the "
        "right comparison and uncertainty, avoid misleading encodings, and match its caption?"
    ),
    "visual_design": (
        "Open the rendered PNG/PDF at 100% and at final column width: check Chinese "
        "garbling, font consistency, clipping, overlap, legend occlusion, line density, "
        "whitespace, panel alignment and color clashes."
    ),
    "typography_layout": (
        "Verify readability at final column width: minimum font size, tick/label "
        "consistency, true minus signs, consistent decimal places and units."
    ),
    "statistical_rigor": (
        "Review statistical methodology: error-bar definition, n and seeds, test choice, "
        "multiple-comparison correction, axis transforms (log/symlog) and missing-value handling."
    ),
    "accessibility": (
        "Actually open the CVD / grayscale previews and confirm categories remain "
        "distinguishable via redundant encoding (linestyle / marker / direct labels)."
    ),
}


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------
def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml

        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_safe(obj: Any) -> Any:
    """Recursively convert numpy / pandas / Path values to JSON-safe builtins."""
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    return obj


def _round_or_none(value: Any, ndigits: int = 4) -> float | None:
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(val) or math.isinf(val):
        return None
    return round(val, ndigits)


def _audit_settings() -> tuple[dict[str, float], dict[str, float]]:
    cfg = _load_yaml(CONFIG_DIR / "global.yaml")
    audit_cfg = cfg.get("audit") if isinstance(cfg.get("audit"), dict) else {}
    weights = dict(DEFAULT_WEIGHTS)
    raw_weights = audit_cfg.get("weights") if isinstance(audit_cfg.get("weights"), dict) else {}
    for key, val in raw_weights.items():
        try:
            weights[key] = float(val)
        except (TypeError, ValueError):
            pass
    thresholds = dict(DEFAULT_THRESHOLDS)
    for key in thresholds:
        if key in audit_cfg:
            try:
                thresholds[key] = float(audit_cfg[key])
            except (TypeError, ValueError):
                pass
    return weights, thresholds


def _load_journal(journal: str | None) -> dict[str, Any]:
    if not journal:
        return {}
    path = CONFIG_DIR / "journals" / f"{journal}.yaml"
    data = _load_yaml(path)
    if data:
        data.setdefault("_path", str(path))
        data.setdefault("_id", journal)
    return data


# ---------------------------------------------------------------------------
# CSV data audit
# ---------------------------------------------------------------------------
_NUMERIC_OPS = {">", ">=", "<", "<=", "==", "!=", "min", "max", "between", "abs_max", "abs_le", "abs_lt"}


def _describe_value(v: Any) -> str:
    try:
        if isinstance(v, (float, np.floating)):
            return f"{float(v):.6g}"
    except Exception:
        pass
    text = str(v)
    return text if len(text) <= 40 else text[:37] + "..."


def _eval_assertion(df: pd.DataFrame, spec: Any, index: int) -> dict[str, Any]:
    """Evaluate one custom assertion against a DataFrame.

    Supported forms:
    - callable: ``fn(df) -> bool`` (raising is a failure; ``None`` counts as pass)
    - ``(description, callable)`` tuple
    - string: pandas ``df.query(expr)`` that must match every row
    - dict with ``column`` + ``op`` (``not_null``, ``unique``, ``in``, ``not_in``,
      ``between``, ``>``, ``>=``, ``<``, ``<=``, ``==``, ``!=``, ``abs_max``,
      ``abs_lt``, ``positive``, ``non_negative``, ``no_inf``, ``min``, ``max``,
      ``count_min``, ``mean_min``, ``mean_max``) and ``value`` (or ``min``/``max``)
    - dict with ``min_rows`` / ``max_rows`` / ``row_count``
    - dict with ``columns`` + ``op: present`` (all listed columns must exist)
    - dict with ``expr`` / ``expression`` (+ optional ``expect: any``)
    """
    out: dict[str, Any] = {"index": index, "description": "", "ok": True, "detail": ""}

    # -- callable / tuple --------------------------------------------------
    if isinstance(spec, tuple) and len(spec) == 2:
        desc, fn = spec
        out["description"] = str(desc)
        if not callable(fn):
            out["ok"] = False
            out["detail"] = "tuple assertion's second element is not callable"
            return out
        try:
            res = fn(df)
            out["ok"] = True if res is None else bool(res)
            out["detail"] = "passed" if out["ok"] else "callable returned False"
        except Exception as exc:  # noqa: BLE001
            out["ok"] = False
            out["detail"] = f"{type(exc).__name__}: {exc}"
        return out

    if callable(spec):
        out["description"] = getattr(spec, "__name__", "callable assertion")
        try:
            res = spec(df)
            out["ok"] = True if res is None else bool(res)
            out["detail"] = "passed" if out["ok"] else "callable returned False"
        except Exception as exc:  # noqa: BLE001
            out["ok"] = False
            out["detail"] = f"{type(exc).__name__}: {exc}"
        return out

    if isinstance(spec, str):
        out["description"] = f"query: {spec}"
        try:
            sub = df.query(spec)
            out["ok"] = len(sub) == len(df)
            out["detail"] = "all rows satisfy expression" if out["ok"] else f"{len(df) - len(sub)} of {len(df)} rows failed"
        except Exception as exc:  # noqa: BLE001
            out["ok"] = False
            out["detail"] = f"expression error: {exc}"
        return out

    if not isinstance(spec, dict):
        out["ok"] = False
        out["detail"] = f"unsupported assertion type: {type(spec).__name__}"
        return out

    # -- dict assertions ---------------------------------------------------
    column = spec.get("column", spec.get("col"))
    op = spec.get("op", spec.get("operator", spec.get("rule")))
    desc = spec.get("description") or spec.get("message") or spec.get("name")

    # row-count assertions
    if column is None and op is None and ("min_rows" in spec or "max_rows" in spec or "row_count" in spec):
        n = len(df)
        ok = True
        bits = []
        if "row_count" in spec:
            try:
                ok = ok and n == int(spec["row_count"])
                bits.append(f"rows == {spec['row_count']}")
            except (TypeError, ValueError):
                ok = False
                bits.append("invalid row_count")
        if "min_rows" in spec:
            try:
                ok = ok and n >= int(spec["min_rows"])
                bits.append(f"rows >= {spec['min_rows']}")
            except (TypeError, ValueError):
                ok = False
                bits.append("invalid min_rows")
        if "max_rows" in spec:
            try:
                ok = ok and n <= int(spec["max_rows"])
                bits.append(f"rows <= {spec['max_rows']}")
            except (TypeError, ValueError):
                ok = False
                bits.append("invalid max_rows")
        out["description"] = desc or "; ".join(bits)
        out["ok"] = ok
        out["detail"] = f"actual rows = {n}"
        return out

    # column-presence assertions
    if column is None and isinstance(spec.get("columns"), (list, tuple)):
        cols = [str(c) for c in spec["columns"]]
        missing = [c for c in cols if c not in df.columns]
        out["description"] = desc or f"columns present: {cols}"
        out["ok"] = not missing
        out["detail"] = "all present" if not missing else f"missing: {missing}"
        return out

    # expression assertions
    expr = spec.get("expr", spec.get("expression"))
    if column is None and expr:
        expect = str(spec.get("expect", "all")).lower()
        out["description"] = desc or f"query: {expr}"
        try:
            sub = df.query(str(expr))
            if expect == "any":
                out["ok"] = len(sub) > 0
                out["detail"] = f"{len(sub)} matching row(s)"
            elif expect == "none":
                out["ok"] = len(sub) == 0
                out["detail"] = f"{len(sub)} matching row(s) (expected none)"
            else:
                out["ok"] = len(sub) == len(df)
                out["detail"] = f"{len(sub)}/{len(df)} rows satisfy expression"
        except Exception as exc:  # noqa: BLE001
            out["ok"] = False
            out["detail"] = f"expression error: {exc}"
        return out

    if column is None:
        out["description"] = desc or "assertion"
        out["ok"] = False
        out["detail"] = "assertion dict requires 'column', 'columns', 'expr', or row-count keys"
        return out

    column = str(column)
    op_raw = str(op or "").strip()
    op_norm = op_raw.lower().replace(" ", "")
    value = spec.get("value", spec.get("threshold"))
    if op is None and value is None and ("min" in spec or "max" in spec):
        op_norm = "between"
    if op_norm == "" and value is not None:
        op_norm = "=="

    out["description"] = desc or f"{column} {op_raw or op_norm} {value if value is not None else ''}".strip()

    if column not in df.columns:
        out["ok"] = False
        out["detail"] = f"column '{column}' not found"
        return out

    series = df[column]
    numeric = pd.to_numeric(series, errors="coerce")

    def _fail_detail(mask_fail: pd.Series) -> str:
        n_fail = int(mask_fail.sum())
        if n_fail == 0:
            return f"all {len(series)} value(s) satisfy"
        examples = series[mask_fail].head(3).tolist()
        return f"{n_fail} of {len(series)} value(s) failed; examples: {[_describe_value(v) for v in examples]}"

    try:
        if op_norm in {"not_null", "non_null", "notna", "no_nan"}:
            mask_fail = series.isna()
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm == "unique":
            dup = series[series.duplicated(keep=False)]
            out["ok"] = dup.empty
            out["detail"] = "all values unique" if dup.empty else f"duplicated values: {sorted(set(map(str, dup.tolist())))[:5]}"
            return out

        if op_norm in {"in", "isin"}:
            allowed = value if isinstance(value, (list, tuple, set)) else spec.get("values", [])
            mask_fail = ~series.isin(list(allowed))
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm in {"not_in", "notin"}:
            allowed = value if isinstance(value, (list, tuple, set)) else spec.get("values", [])
            mask_fail = series.isin(list(allowed))
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm == "between":
            low = spec.get("min", spec.get("low"))
            high = spec.get("max", spec.get("high"))
            inclusive = bool(spec.get("inclusive", True))
            if low is None and high is None:
                out["ok"] = False
                out["detail"] = "between requires 'min' and/or 'max'"
                return out
            ok_mask = pd.Series(True, index=series.index)
            if low is not None:
                ok_mask &= numeric >= float(low) if inclusive else numeric > float(low)
            if high is not None:
                ok_mask &= numeric <= float(high) if inclusive else numeric < float(high)
            mask_fail = ~ok_mask
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm in {"abs_max", "abs_le", "abs<="}:
            if value is None:
                out["ok"] = False
                out["detail"] = "abs_max requires 'value'"
                return out
            mask_fail = ~(numeric.abs() <= float(value))
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm in {"abs_lt", "abs<"}:
            if value is None:
                out["ok"] = False
                out["detail"] = "abs_lt requires 'value'"
                return out
            mask_fail = ~(numeric.abs() < float(value))
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm == "positive":
            mask_fail = ~(numeric > 0)
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm in {"non_negative", "nonnegative"}:
            mask_fail = ~(numeric >= 0)
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        if op_norm == "no_inf":
            mask_fail = ~np.isfinite(numeric.fillna(0).to_numpy(dtype=float))
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(pd.Series(mask_fail, index=series.index))
            return out

        if op_norm in {"count_min", "min_count", "count"}:
            if value is None:
                out["ok"] = False
                out["detail"] = "count_min requires 'value'"
                return out
            n_nonnull = int(series.notna().sum())
            out["ok"] = n_nonnull >= int(value)
            out["detail"] = f"non-null count = {n_nonnull} (required >= {value})"
            return out

        if op_norm in {"mean_min", "mean_max"}:
            if value is None:
                out["ok"] = False
                out["detail"] = f"{op_norm} requires 'value'"
                return out
            mean_val = numeric.mean()
            if pd.isna(mean_val):
                out["ok"] = False
                out["detail"] = "no numeric values"
                return out
            if op_norm == "mean_min":
                out["ok"] = float(mean_val) >= float(value)
            else:
                out["ok"] = float(mean_val) <= float(value)
            out["detail"] = f"mean = {float(mean_val):.6g}"
            return out

        if op_norm in _NUMERIC_OPS:
            if value is None:
                out["ok"] = False
                out["detail"] = f"operator '{op_raw}' requires 'value'"
                return out
            if op_norm in {"min", "max"}:
                # "min: 0" -> all values >= 0; "max: 1" -> all values <= 1
                cmp_op = ">=" if op_norm == "min" else "<="
            else:
                cmp_op = op_norm
            # String comparison for equality/inequality on non-numeric columns
            if cmp_op in {"==", "!="} and not pd.api.types.is_numeric_dtype(series):
                target = str(value)
                eq = series.astype(str) == target
                mask_fail = ~eq if cmp_op == "==" else eq
            else:
                try:
                    threshold = float(value)
                except (TypeError, ValueError):
                    out["ok"] = False
                    out["detail"] = f"non-numeric threshold {value!r} for numeric column"
                    return out
                if cmp_op == ">":
                    mask_fail = ~(numeric > threshold)
                elif cmp_op == ">=":
                    mask_fail = ~(numeric >= threshold)
                elif cmp_op == "<":
                    mask_fail = ~(numeric < threshold)
                elif cmp_op == "<=":
                    mask_fail = ~(numeric <= threshold)
                elif cmp_op == "==":
                    mask_fail = ~(numeric == threshold)
                else:  # "!="
                    mask_fail = ~(numeric != threshold)
            out["ok"] = not bool(mask_fail.any())
            out["detail"] = _fail_detail(mask_fail)
            return out

        out["ok"] = False
        out["detail"] = f"unknown operator '{op_raw}'"
        return out
    except Exception as exc:  # noqa: BLE001
        out["ok"] = False
        out["detail"] = f"{type(exc).__name__}: {exc}"
        return out


def audit_data_csv(
    csv_path: str | Path,
    required_cols: Sequence[str] | None = None,
    assertions: Sequence[Any] | None = None,
) -> dict[str, Any]:
    """Audit a CSV data file and return a structured, JSON-safe report.

    Checks: file existence, SHA256 + byte size, row/column counts, NaN/Inf
    counts, duplicate rows, numeric summary statistics, required columns and
    custom assertions. A missing/unreadable file, missing required column, or
    failed assertion sets ``veto=True`` (data errors veto the whole figure).
    """
    path = Path(csv_path)
    result: dict[str, Any] = {
        "kind": "data_csv",
        "path": str(path),
        "exists": False,
        "ok": False,
        "veto": False,
        "errors": [],
        "warnings": [],
        "sha256": None,
        "bytes": 0,
        "rows": 0,
        "cols": 0,
        "columns": [],
        "dtypes": {},
        "nan_counts": {},
        "inf_counts": {},
        "total_nan": 0,
        "total_inf": 0,
        "duplicate_rows": 0,
        "missing_required_cols": [],
        "required_cols": list(required_cols) if required_cols else [],
        "summary": {},
        "assertions": [],
        "assertions_passed": 0,
        "assertions_failed": 0,
    }

    if not path.exists() or not path.is_file():
        msg = f"Data file not found: {path}"
        result["errors"].append(msg)
        result["veto"] = True
        result["assertions_failed"] = len(assertions or [])
        return result

    result["exists"] = True
    result["bytes"] = path.stat().st_size
    result["sha256"] = _sha256_file(path)
    if result["bytes"] == 0:
        msg = f"Data file is empty (0 bytes): {path}"
        result["errors"].append(msg)
        result["veto"] = True
        return result

    try:
        df = pd.read_csv(path)
    except Exception as exc:  # noqa: BLE001
        msg = f"Failed to parse CSV {path}: {type(exc).__name__}: {exc}"
        result["errors"].append(msg)
        result["veto"] = True
        return result

    result["rows"] = int(len(df))
    result["cols"] = int(len(df.columns))
    result["columns"] = [str(c) for c in df.columns]
    result["dtypes"] = {str(c): str(df[c].dtype) for c in df.columns}

    # NaN / Inf
    nan_counts = {str(c): int(df[c].isna().sum()) for c in df.columns}
    result["nan_counts"] = nan_counts
    result["total_nan"] = int(sum(nan_counts.values()))

    inf_counts: dict[str, int] = {}
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            arr = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
            n_inf = int(np.isinf(arr).sum())
            if n_inf:
                inf_counts[str(col)] = n_inf
    result["inf_counts"] = inf_counts
    result["total_inf"] = int(sum(inf_counts.values()))

    # Duplicate rows
    try:
        result["duplicate_rows"] = int(df.duplicated().sum())
    except Exception:  # noqa: BLE001
        result["duplicate_rows"] = 0

    if result["total_nan"]:
        result["warnings"].append(
            f"NaN values present in {result['total_nan']} cell(s): "
            + ", ".join(f"{k}={v}" for k, v in nan_counts.items() if v)
        )
    if result["total_inf"]:
        result["warnings"].append(
            f"Inf values present in {result['total_inf']} cell(s): "
            + ", ".join(f"{k}={v}" for k, v in inf_counts.items())
        )
    if result["duplicate_rows"]:
        result["warnings"].append(f"{result['duplicate_rows']} duplicate row(s) detected")

    # Required columns
    missing = [str(c) for c in (required_cols or []) if str(c) not in set(result["columns"])]
    result["missing_required_cols"] = missing
    if missing:
        result["errors"].append(f"Missing required column(s): {missing}")

    # Numeric summary statistics
    summary: dict[str, Any] = {}
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            s = pd.to_numeric(df[col], errors="coerce")
            s_finite = s.replace([np.inf, -np.inf], np.nan).dropna()
            summary[str(col)] = {
                "count": int(s.notna().sum()),
                "mean": _round_or_none(s_finite.mean()),
                "std": _round_or_none(s_finite.std(ddof=1)) if len(s_finite) > 1 else None,
                "min": _round_or_none(s_finite.min()) if len(s_finite) else None,
                "median": _round_or_none(s_finite.median()) if len(s_finite) else None,
                "max": _round_or_none(s_finite.max()) if len(s_finite) else None,
            }
    result["summary"] = summary

    # Custom assertions
    assertion_results: list[dict[str, Any]] = []
    for idx, spec in enumerate(assertions or []):
        assertion_results.append(_eval_assertion(df, spec, idx))
    result["assertions"] = assertion_results
    result["assertions_passed"] = sum(1 for a in assertion_results if a["ok"])
    result["assertions_failed"] = sum(1 for a in assertion_results if not a["ok"])
    for a in assertion_results:
        if not a["ok"]:
            result["errors"].append(f"Assertion failed [{a['index']}] {a['description']}: {a['detail']}")

    result["veto"] = bool(
        result["missing_required_cols"] or result["assertions_failed"] or not result["exists"]
    )
    result["ok"] = not result["veto"] and not result["errors"]
    return _json_safe(result)


# ---------------------------------------------------------------------------
# Figure inspection helpers
# ---------------------------------------------------------------------------
def _resolve_stem(path_or_stem: str | Path) -> tuple[Path, Path]:
    """Return (original_path, stem_path) for a figure path or stem."""
    p = Path(path_or_stem)
    original = p
    name = p.name
    lower = name.lower()
    if lower.endswith(".meta.json"):
        return original, p.with_name(name[: -len(".meta.json")])
    if lower.endswith(".json") and p.exists():
        return original, p.with_suffix("")
    if p.suffix.lower() in {".png", ".tif", ".tiff", ".svg", ".pdf", ".eps", ".jpg", ".jpeg", ".meta"}:
        return original, p.with_suffix("")
    if p.is_dir():
        for ext in ("png", "svg", "pdf"):
            found = sorted(p.glob(f"*.{ext}"))
            if found:
                return original, found[0].with_suffix("")
    return original, p


def _inspect_raster(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "non_empty": path.stat().st_size > 0,
        "valid": False,
        "format": None,
        "width_px": None,
        "height_px": None,
        "mode": None,
        "dpi_x": None,
        "dpi_y": None,
        "dpi": None,
        "width_mm": None,
        "height_mm": None,
        "error": None,
    }
    if info["bytes"] == 0:
        info["error"] = "file is empty (0 bytes)"
        return info
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            info["format"] = im.format
            info["width_px"], info["height_px"] = int(im.size[0]), int(im.size[1])
            info["mode"] = im.mode
            dpi = im.info.get("dpi")
            if isinstance(dpi, (tuple, list)) and len(dpi) >= 2:
                dx, dy = float(dpi[0]), float(dpi[1])
                if dx > 0 and dy > 0:
                    info["dpi_x"], info["dpi_y"] = round(dx, 3), round(dy, 3)
                    info["dpi"] = round(min(dx, dy), 3)
            elif isinstance(dpi, (int, float)) and dpi > 0:
                info["dpi_x"] = info["dpi_y"] = round(float(dpi), 3)
                info["dpi"] = round(float(dpi), 3)
        if info["dpi_x"] and info["dpi_y"]:
            info["width_mm"] = round(info["width_px"] / info["dpi_x"] * 25.4, 2)
            info["height_mm"] = round(info["height_px"] / info["dpi_y"] * 25.4, 2)
        info["valid"] = True
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def _parse_length_to_mm(value: str | None) -> float | None:
    if not value:
        return None
    m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)\s*$", str(value))
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    factors = {
        "mm": 1.0,
        "cm": 10.0,
        "in": 25.4,
        "pt": 25.4 / 72.0,
        "pc": 25.4 / 6.0,
        "px": 25.4 / 96.0,
        "": 25.4 / 96.0,
    }
    factor = factors.get(unit)
    return round(num * factor, 2) if factor is not None else None


def _inspect_svg(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "non_empty": path.stat().st_size > 0,
        "valid": False,
        "error": None,
        "root_tag": None,
        "viewbox": None,
        "viewbox_ok": False,
        "width_attr": None,
        "height_attr": None,
        "width_mm": None,
        "height_mm": None,
        "text_count": 0,
        "path_count": 0,
        "use_count": 0,
        "image_count": 0,
        "has_raster_image": False,
        "text_mode": None,
    }
    if info["bytes"] == 0:
        info["error"] = "file is empty (0 bytes)"
        return info
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
        return info
    tag = root.tag.split("}")[-1].lower() if isinstance(root.tag, str) else ""
    info["root_tag"] = tag
    if tag != "svg":
        info["error"] = f"root element is <{tag}>, expected <svg>"
        return info

    vb = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    info["viewbox"] = vb
    if vb:
        try:
            parts = [float(x) for x in re.split(r"[,\s]+", vb.strip()) if x]
            if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
                info["viewbox_ok"] = True
        except ValueError:
            info["viewbox_ok"] = False
    info["width_attr"] = root.attrib.get("width")
    info["height_attr"] = root.attrib.get("height")
    info["width_mm"] = _parse_length_to_mm(info["width_attr"])
    info["height_mm"] = _parse_length_to_mm(info["height_attr"])

    text_count = path_count = use_count = image_count = 0
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        local = el.tag.split("}")[-1].lower()
        if local == "text":
            text_count += 1
        elif local == "path":
            path_count += 1
        elif local == "use":
            use_count += 1
        elif local == "image":
            image_count += 1
    info["text_count"] = text_count
    info["path_count"] = path_count
    info["use_count"] = use_count
    info["image_count"] = image_count
    info["has_raster_image"] = image_count > 0
    if text_count > 0:
        info["text_mode"] = "editable_text"
    elif path_count > 0 or use_count > 0:
        info["text_mode"] = "outlined_paths"
    else:
        info["text_mode"] = "no_text_or_paths"
    info["valid"] = True
    return info


def _run_pdffonts(path: Path) -> dict[str, Any]:
    exe = shutil.which("pdffonts")
    out: dict[str, Any] = {"available": bool(exe), "path": exe, "ok": False, "type3": None, "fonts": [], "raw": "", "error": None}
    if not exe:
        return out
    try:
        proc = subprocess.run(
            [exe, str(path)],
            capture_output=True,
            text=True,
            timeout=20,
            encoding="utf-8",
            errors="replace",
        )
        raw = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
        out["raw"] = raw.strip()
        out["ok"] = proc.returncode == 0
        out["type3"] = "Type 3" in raw
        fonts = []
        pattern = re.compile(
            r"^\s*(?P<name>.+?)\s+(?P<type>Type 3|Type 1C|Type 1|TrueType|CID TrueType|Type 0|CID Type 0C)\s+"
            r"(?P<emb>yes|no)\s+(?P<sub>yes|no)\s+(?P<uni>yes|no)\s+(?P<obj>\d+)"
        )
        for line in raw.splitlines():
            m = pattern.match(line)
            if m:
                fonts.append(
                    {
                        "name": m.group("name").strip(),
                        "type": m.group("type"),
                        "embedded": m.group("emb") == "yes",
                        "subset": m.group("sub") == "yes",
                        "unicode": m.group("uni") == "yes",
                    }
                )
        out["fonts"] = fonts
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def _inspect_pdf(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "non_empty": path.stat().st_size > 0,
        "valid": False,
        "error": None,
        "pages": 0,
        "page_width_pt": None,
        "page_height_pt": None,
        "width_mm": None,
        "height_mm": None,
        "fonts": [],
        "has_type3": False,
        "type3_fonts": [],
        "all_embedded": True,
        "non_embedded_fonts": [],
        "pdffonts": None,
    }
    if info["bytes"] == 0:
        info["error"] = "file is empty (0 bytes)"
        return info
    try:
        try:
            import pymupdf as fitz  # PyMuPDF >= 1.24 preferred name
        except ImportError:  # pragma: no cover
            import fitz  # type: ignore

        doc = fitz.open(str(path))
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
        return info
    try:
        if doc.page_count < 1:
            info["error"] = "PDF has no pages"
            return info
        info["pages"] = int(doc.page_count)
        page = doc[0]
        rect = page.rect
        info["page_width_pt"] = round(float(rect.width), 3)
        info["page_height_pt"] = round(float(rect.height), 3)
        info["width_mm"] = round(float(rect.width) / 72.0 * 25.4, 2)
        info["height_mm"] = round(float(rect.height) / 72.0 * 25.4, 2)

        fonts: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for pno in range(doc.page_count):
            for f in doc[pno].get_fonts(full=True):
                xref = f[0] if len(f) > 0 else 0
                ext = f[1] if len(f) > 1 else ""
                ftype = f[2] if len(f) > 2 else ""
                basefont = f[3] if len(f) > 3 else ""
                name = f[4] if len(f) > 4 else ""
                encoding = f[5] if len(f) > 5 else ""
                key = (xref, basefont, ftype)
                if key in seen:
                    continue
                seen.add(key)
                type_norm = str(ftype).replace(" ", "").lower()
                is_type3 = type_norm == "type3"
                embedded = (not is_type3) and str(ext).lower() not in ("", "n/a") and xref not in (0, None)
                fonts.append(
                    {
                        "xref": xref,
                        "ext": ext,
                        "type": ftype,
                        "basefont": basefont,
                        "name": name,
                        "encoding": encoding,
                        "embedded": bool(embedded),
                        "is_type3": bool(is_type3),
                    }
                )
        info["fonts"] = fonts
        info["has_type3"] = any(f["is_type3"] for f in fonts)
        info["type3_fonts"] = [f["basefont"] for f in fonts if f["is_type3"]]
        info["non_embedded_fonts"] = [f["basefont"] for f in fonts if not f["embedded"] and not f["is_type3"]]
        info["all_embedded"] = len(info["non_embedded_fonts"]) == 0
        # A quick render ensures the page stream is not corrupted.
        pix = page.get_pixmap(matrix=fitz.Matrix(0.25, 0.25))
        _ = pix.width, pix.height
        info["valid"] = True
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            doc.close()
        except Exception:  # noqa: BLE001
            pass

    if info["valid"]:
        info["pdffonts"] = _run_pdffonts(path)
        if info["pdffonts"] and info["pdffonts"].get("type3"):
            info["has_type3"] = True
    return info


def _inspect_meta(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "exists": path.exists(),
        "valid": False,
        "error": None,
        "bytes": 0,
        "data": {},
        "script": None,
        "script_exists": False,
        "script_resolved": None,
        "sha256": {},
        "output_sha256": {},
        "data_files": [],
        "warnings": [],
        "clipping_warnings": [],
        "dpi": None,
        "width_mm": None,
        "height_mm": None,
        "style": None,
        "template": None,
        "created_at": None,
        "formats": None,
    }
    if not path.exists():
        return info
    info["bytes"] = path.stat().st_size
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("meta.json root is not a JSON object")
        info["valid"] = True
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
        return info
    info["data"] = data

    # --- Script path --------------------------------------------------------
    # Supports both the rich scifig.export metadata schema
    #   {"sha256": {"outputs": {...}, "script": {"path", "sha256"}, "data_files": [...]}}
    # and simple custom meta.json files.
    sha_section = data.get("sha256")
    structured = isinstance(sha_section, dict) and bool({"outputs", "script", "data_files"} & set(sha_section.keys()))

    script = None
    script_sha = None
    if structured:
        srec = sha_section.get("script")
        if isinstance(srec, dict):
            script = srec.get("path") or srec.get("file")
            script_sha = srec.get("sha256")
        elif isinstance(srec, str):
            script = srec
            script_sha = data.get("script_sha256")
    if not script:
        for key in ("script", "source_script", "script_path", "source", "generator_script"):
            val = data.get(key)
            if isinstance(val, str) and val:
                script = val
                break
    if script_sha is None:
        script_sha = data.get("script_sha256")
    if script is not None:
        script = str(script)
    info["script"] = script
    if script:
        candidates = []
        sp = Path(script)
        if sp.is_absolute():
            candidates.append(sp)
        else:
            candidates.extend([path.parent / sp, PROJECT_ROOT / sp])
        for cand in candidates:
            if cand.exists():
                info["script_exists"] = True
                info["script_resolved"] = str(cand.resolve())
                break

    # --- Data files referenced by metadata ---------------------------------
    data_files: list[dict[str, str]] = []
    if structured:
        for rec in sha_section.get("data_files") or []:
            if isinstance(rec, dict):
                p = rec.get("path") or rec.get("file")
                if p:
                    entry = {"path": str(p)}
                    if rec.get("sha256"):
                        entry["sha256"] = str(rec["sha256"]).lower()
                    data_files.append(entry)
            elif isinstance(rec, str):
                data_files.append({"path": rec})
    if not data_files and isinstance(data.get("data_sha256"), dict):
        for p, h in data["data_sha256"].items():
            if p:
                entry = {"path": str(p)}
                if isinstance(h, str) and h:
                    entry["sha256"] = h.lower()
                data_files.append(entry)
    if not data_files:
        raw_data = None
        for key in ("data_files", "inputs", "data", "input_files", "datasets"):
            if data.get(key):
                raw_data = data[key]
                break
        if isinstance(raw_data, str):
            data_files.append({"path": raw_data})
        elif isinstance(raw_data, dict):
            for k, v in raw_data.items():
                if isinstance(v, dict):
                    data_files.append({"path": str(v.get("path") or k), **({"sha256": str(v["sha256"]).lower()} if v.get("sha256") else {})})
                elif isinstance(v, str):
                    data_files.append({"path": k if "/" in k or "\\" in k or "." in k else v, "sha256": v if re.fullmatch(r"[0-9a-fA-F]{64}", v) else ""})
        elif isinstance(raw_data, list):
            for item in raw_data:
                if isinstance(item, str):
                    data_files.append({"path": item})
                elif isinstance(item, dict):
                    entry = {"path": str(item.get("path") or item.get("file") or item.get("name") or "")}
                    if item.get("sha256"):
                        entry["sha256"] = str(item["sha256"]).lower()
                    data_files.append(entry)
    info["data_files"] = [d for d in data_files if d.get("path")]

    # --- SHA256 map for input files (data files + script) -------------------
    sha_map: dict[str, str] = {}
    for entry in info["data_files"]:
        if entry.get("sha256"):
            sha_map[entry["path"]] = entry["sha256"]
    if script and script_sha:
        sha_map.setdefault(str(script), str(script_sha).lower())
    if not structured:
        for key in ("sha256", "hashes", "inputs_sha256", "source_sha256"):
            raw_sha = data.get(key)
            if not raw_sha:
                continue
            if isinstance(raw_sha, dict):
                for k, v in raw_sha.items():
                    if k in ("outputs", "script", "data_files"):
                        continue
                    if isinstance(v, dict):
                        v = v.get("sha256")
                    if isinstance(v, str) and v:
                        sha_map.setdefault(str(k), v.lower())
            elif isinstance(raw_sha, list):
                for item in raw_sha:
                    if isinstance(item, dict) and item.get("sha256"):
                        k = str(item.get("path") or item.get("file") or item.get("name") or f"item{len(sha_map)}")
                        sha_map.setdefault(k, str(item["sha256"]).lower())
            break
    info["sha256"] = sha_map

    # --- Output hashes recorded by scifig.export ----------------------------
    output_hashes: dict[str, str] = {}
    raw_out = data.get("output_sha256")
    if not raw_out and structured and isinstance(sha_section.get("outputs"), dict):
        raw_out = sha_section.get("outputs")
    if isinstance(raw_out, dict):
        for k, v in raw_out.items():
            if isinstance(v, str) and v:
                output_hashes[str(k)] = v.lower()
    info["output_sha256"] = output_hashes

    # Warnings / clipping warnings
    warnings: list[str] = []
    for key in ("warnings", "layout_warnings", "clipping_warnings", "clip_warnings", "clipped_texts", "clipped", "overflow_warnings"):
        val = data.get(key)
        if not val:
            continue
        if isinstance(val, str):
            warnings.append(val)
        elif isinstance(val, (list, tuple)):
            for item in val:
                if isinstance(item, dict):
                    warnings.append(str(item.get("message") or item.get("text") or item))
                else:
                    warnings.append(str(item))
    # de-duplicate preserving order
    seen_w: set[str] = set()
    for w in warnings:
        if w not in seen_w:
            seen_w.add(w)
            info["warnings"].append(w)
    clip_specific: list[str] = []
    for key in ("clipping_warnings", "clip_warnings", "clipped_texts", "clipped", "overflow_warnings"):
        val = data.get(key)
        if isinstance(val, str):
            clip_specific.append(val)
        elif isinstance(val, (list, tuple)):
            clip_specific.extend(str(x.get("message") or x) if isinstance(x, dict) else str(x) for x in val)
    for w in info["warnings"]:
        if re.search(r"clip|overflow|truncat|cut off|cropped", w, re.IGNORECASE):
            clip_specific.append(w)
    seen_c: set[str] = set()
    info["clipping_warnings"] = [c for c in clip_specific if not (c in seen_c or seen_c.add(c))]

    info["dpi"] = data.get("dpi")
    info["width_mm"] = data.get("width_mm")
    info["height_mm"] = data.get("height_mm")
    info["style"] = data.get("style") or data.get("style_name") or data.get("mplstyle")
    info["template"] = data.get("template") or data.get("template_id") or data.get("name")
    info["created_at"] = data.get("created_at") or data.get("timestamp") or data.get("timestamp_utc") or data.get("date")
    info["formats"] = data.get("formats") or data.get("outputs")
    return info


def _resolve_meta_data_path(meta_path: Path, entry_path: str) -> Path:
    p = Path(entry_path)
    if p.is_absolute():
        return p
    for base in (meta_path.parent, PROJECT_ROOT):
        cand = base / p
        if cand.exists():
            return cand
    return meta_path.parent / p


# ---------------------------------------------------------------------------
# Color / contrast / CVD helpers
# ---------------------------------------------------------------------------
def _hex_to_rgb(color: str) -> tuple[int, int, int] | None:
    if not isinstance(color, str):
        return None
    s = color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return None
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        x = c / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    l1, l2 = _relative_luminance(c1), _relative_luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _contrast_analysis(palette_name: str | None = None) -> dict[str, Any]:
    cfg = _load_yaml(CONFIG_DIR / "colors.yaml")
    categorical = (cfg.get("palettes") or {}).get("categorical") or {}
    name = palette_name if palette_name in categorical else ("scifig_v1" if "scifig_v1" in categorical else next(iter(categorical), None))
    result: dict[str, Any] = {
        "palette": name,
        "threshold": 2.0,
        "colors": [],
        "min_ratio": None,
        "low_contrast_colors": [],
        "ok": False,
        "error": None,
    }
    if not name:
        result["error"] = "No categorical palette found in config/colors.yaml"
        return result
    entry = categorical.get(name)
    colors = entry.get("colors") if isinstance(entry, dict) else entry
    if not isinstance(colors, list) or not colors:
        result["error"] = f"Palette '{name}' has no colors"
        return result
    white = (255, 255, 255)
    rows = []
    for c in colors:
        rgb = _hex_to_rgb(str(c))
        if rgb is None:
            continue
        ratio = _contrast_ratio(rgb, white)
        rows.append({"color": str(c), "ratio_on_white": round(ratio, 2)})
        if ratio < result["threshold"]:
            result["low_contrast_colors"].append({"color": str(c), "ratio_on_white": round(ratio, 2)})
    result["colors"] = rows
    if rows:
        result["min_ratio"] = round(min(r["ratio_on_white"] for r in rows), 2)
        result["ok"] = result["min_ratio"] >= result["threshold"]
    return result


def _fallback_cvd_image(img: Image.Image, kind: str) -> Image.Image:
    """Self-contained CVD / grayscale simulation fallback."""
    rgb = img.convert("RGB")
    if kind == "grayscale":
        return rgb.convert("L").convert("RGB")
    try:
        from colorspacious import cspace_convert

        arr = np.asarray(rgb, dtype=float) / 255.0
        cvd_space = {"name": "sRGB1+CVD", "cvd_type": kind, "severity": 100}
        sim = cspace_convert(arr, cvd_space, "sRGB1")
        sim = np.clip(sim, 0.0, 1.0)
        return Image.fromarray((sim * 255.0 + 0.5).astype(np.uint8), mode="RGB")
    except Exception:  # noqa: BLE001
        return rgb.convert("L").convert("RGB")


def _generate_cvd_previews(
    stem: Path,
    raster_img: Image.Image | None,
    warnings: list[str],
) -> dict[str, Any]:
    """Generate ``<stem>_cvd_<kind>.png`` previews using scifig.colors when available."""
    cvd: dict[str, Any] = {"generated": False, "previews": {}, "error": None, "kinds": list(CVD_KINDS)}
    src_path: Path | None = None
    temp_source: Path | None = None
    for ext in ("png", "tif", "tiff"):
        cand = Path(str(stem) + "." + ext)
        if cand.exists() and cand.stat().st_size > 0:
            src_path = cand
            break
    if src_path is None:
        if raster_img is None:
            cvd["error"] = "No raster or PDF output available for CVD simulation"
            warnings.append(cvd["error"])
            return cvd
        temp_source = Path(str(stem) + "._cvd_source_tmp.png")
        raster_img.save(temp_source)
        src_path = temp_source

    tmp_dir = Path(tempfile.mkdtemp(prefix="scifig_cvd_"))
    try:
        # 1) Preferred: scifig.colors.simulate_cvd_image(img_path, out_dir, types=...)
        produced: dict[str, str] = {}
        try:
            from .colors import simulate_cvd_image  # type: ignore

            produced = simulate_cvd_image(str(src_path), str(tmp_dir), types=list(CVD_KINDS))
        except Exception:  # noqa: BLE001
            produced = {}

        for kind in CVD_KINDS:
            dst = Path(str(stem) + f"_cvd_{kind}.png")
            try:
                if isinstance(produced, dict) and produced.get(kind) and Path(produced[kind]).exists():
                    shutil.move(str(produced[kind]), str(dst))
                    cvd["previews"][kind] = str(dst)
                    continue
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"CVD preview move failed for {kind}: {exc}")
            # 2) Fallback: simulate from PIL image
            try:
                if raster_img is not None:
                    base_img = raster_img
                else:
                    with Image.open(src_path) as im:
                        im.load()
                        base_img = im.convert("RGB")
                sim_img = _fallback_cvd_image(base_img, kind)
                sim_img.save(dst, dpi=(200, 200))
                cvd["previews"][kind] = str(dst)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"CVD simulation failed for {kind}: {exc}")
        cvd["generated"] = bool(cvd["previews"])
        if len(cvd["previews"]) < len(CVD_KINDS):
            cvd["error"] = f"Only {len(cvd['previews'])}/{len(CVD_KINDS)} CVD previews generated"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if temp_source is not None:
            try:
                temp_source.unlink()
            except OSError:
                pass
    return cvd


def _raster_stats(img: Image.Image) -> dict[str, Any]:
    try:
        thumb = img.convert("RGB").copy()
        thumb.thumbnail((128, 128))
        arr = np.asarray(thumb, dtype=float)
        gray = arr.mean(axis=2)
        std = float(gray.std())
        # quantize to count distinct colors
        q = (arr // 8).astype(int)
        flat = q.reshape(-1, 3)
        unique = int(np.unique(flat, axis=0).shape[0])
        blank = bool(std < 1.0 or unique <= 1)
        return {
            "grayscale_std": round(std, 3),
            "unique_colors_sampled": unique,
            "blank": blank,
            "mean_luminance": round(float(gray.mean()), 2),
        }
    except Exception as exc:  # noqa: BLE001
        return {"grayscale_std": None, "unique_colors_sampled": None, "blank": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Rubric scoring
# ---------------------------------------------------------------------------
def _build_rubric(
    *,
    data_audits: list[dict[str, Any]],
    png: dict[str, Any] | None,
    tiff: dict[str, Any] | None,
    pdf: dict[str, Any] | None,
    svg: dict[str, Any] | None,
    meta: dict[str, Any],
    hash_checks: list[dict[str, Any]],
    output_hash_checks: list[dict[str, Any]] | None,
    clipping_warnings: list[str],
    contrast: dict[str, Any],
    raster_stats: dict[str, Any] | None,
    cvd: dict[str, Any],
    width_check: dict[str, Any],
    min_dpi: int,
    weights: dict[str, float],
) -> dict[str, Any]:
    categories: list[dict[str, Any]] = []

    def add_category(
        key: str,
        auto_score: float,
        auto_max: float,
        manual_max: float,
        checks: list[dict[str, Any]],
        notes: list[str] | None = None,
    ) -> None:
        auto_score = max(0.0, min(float(auto_score), float(auto_max)))
        failed = [c for c in checks if not c.get("ok", True) and c.get("severity", "error") == "error"]
        if failed:
            status = "fail"
        elif manual_max > 0:
            status = "manual_review_required"
        else:
            status = "pass"
        categories.append(
            {
                "key": key,
                "weight": weights.get(key, 0),
                "auto_score": round(auto_score, 2),
                "auto_max": round(float(auto_max), 2),
                "manual_max": round(float(manual_max), 2),
                "manual_required": manual_max > 0,
                "status": status,
                "checks": checks,
                "notes": notes or [],
            }
        )

    def check(name: str, ok: bool, detail: str, severity: str = "error", points: float = 0.0, max_points: float = 0.0) -> dict[str, Any]:
        return {"name": name, "ok": bool(ok), "detail": detail, "severity": severity, "points": round(points, 2), "max_points": round(max_points, 2)}

    # 1) data_accuracy (25): auto 15 + manual 10
    data_checks: list[dict[str, Any]] = []
    if data_audits:
        all_exist = all(d.get("exists") for d in data_audits)
        schema_ok = all(not d.get("missing_required_cols") for d in data_audits)
        assertions_failed = sum(int(d.get("assertions_failed", 0)) for d in data_audits)
        assertions_defined = sum(len(d.get("assertions", [])) for d in data_audits)
        hashes_ok = all(bool(d.get("sha256")) for d in data_audits)
        vetoed = any(d.get("veto") for d in data_audits)
        p_exists = 5.0 if all_exist else 0.0
        p_schema = 3.0 if schema_ok else 0.0
        p_assert = 4.0 if assertions_failed == 0 else 0.0
        p_hash = 3.0 if hashes_ok else 0.0
        data_checks = [
            check("data_files_present", all_exist, f"{len(data_audits)} data file(s) audited", "error", p_exists, 5.0),
            check("required_columns", schema_ok, "all required columns present" if schema_ok else "missing required columns", "error", p_schema, 3.0),
            check(
                "custom_assertions",
                assertions_failed == 0,
                f"{assertions_defined} assertion(s), {assertions_failed} failed" + ("" if assertions_defined else " (no assertions defined)"),
                "error",
                p_assert,
                4.0,
            ),
            check("data_sha256_recorded", hashes_ok, "SHA256 computed for all data files" if hashes_ok else "SHA256 missing", "error", p_hash, 3.0),
        ]
        data_auto = 0.0 if vetoed else p_exists + p_schema + p_assert + p_hash
        data_notes = [] if not vetoed else ["Data audit vetoed: see data_audits errors"]
    else:
        data_auto = 0.0
        data_checks = [
            check(
                "data_files_linked",
                False,
                "No data CSV linked; automated data verification unavailable — full manual data audit (25 pts) required",
                "manual",
                0.0,
                0.0,
            )
        ]
        data_notes = ["No data file linked: entire data_accuracy category requires manual review"]
        # When no CSV is linked the whole 25 points are manual-only.
        add_category("data_accuracy", 0.0, 0.0, weights.get("data_accuracy", 25.0), data_checks, data_notes)
    if data_audits:
        add_category("data_accuracy", data_auto, 15.0, 10.0, data_checks, data_notes)

    # 2) scientific_expression (20): manual only
    add_category(
        "scientific_expression",
        0.0,
        0.0,
        20.0,
        [check("domain_review", False, "Human/domain review required; automation cannot judge scientific expression", "manual", 0.0, 0.0)],
        ["Not verifiable by automation"],
    )

    # 3) visual_design (15): auto 5 + manual 10
    vis_checks: list[dict[str, Any]] = []
    clip_pts = 0.0
    if meta.get("valid"):
        if clipping_warnings:
            vis_checks.append(check("no_clipping_warnings", False, f"{len(clipping_warnings)} clipping warning(s) in meta.json", "error", 0.0, 2.0))
        else:
            clip_pts = 2.0
            vis_checks.append(check("no_clipping_warnings", True, "no clipping warnings recorded in meta.json", "error", 2.0, 2.0))
    else:
        vis_checks.append(check("no_clipping_warnings", False, "meta.json unavailable; clipping warnings cannot be checked", "warning", 0.0, 2.0))
    blank_pts = 0.0
    if raster_stats is not None:
        if raster_stats.get("blank"):
            vis_checks.append(check("non_blank_raster", False, "raster output appears blank (uniform image)", "error", 0.0, 1.0))
        else:
            blank_pts = 1.0
            vis_checks.append(
                check("non_blank_raster", True, f"grayscale std={raster_stats.get('grayscale_std')}, sampled colors={raster_stats.get('unique_colors_sampled')}", "error", 1.0, 1.0)
            )
    else:
        vis_checks.append(check("non_blank_raster", False, "no raster output available to check blankness", "warning", 0.0, 1.0))
    contrast_pts = 2.0 if contrast.get("ok") else 0.0
    vis_checks.append(
        check(
            "palette_contrast",
            bool(contrast.get("ok")),
            f"palette '{contrast.get('palette')}' min contrast on white = {contrast.get('min_ratio')} (threshold {contrast.get('threshold')})",
            "warning",
            contrast_pts,
            2.0,
        )
    )
    add_category("visual_design", clip_pts + blank_pts + contrast_pts, 5.0, 10.0, vis_checks)

    # 4) typography_layout (10): auto 8 + manual 2
    typo_checks: list[dict[str, Any]] = []
    typo_auto = 0.0
    if pdf and pdf.get("valid"):
        if pdf.get("all_embedded"):
            typo_auto += 3.0
            typo_checks.append(check("pdf_fonts_embedded", True, f"{len(pdf.get('fonts', []))} font(s); all embedded or outlined", "error", 3.0, 3.0))
        else:
            typo_checks.append(
                check("pdf_fonts_embedded", False, f"non-embedded font(s): {pdf.get('non_embedded_fonts')}", "error", 0.0, 3.0)
            )
        if not pdf.get("has_type3"):
            typo_auto += 3.0
            typo_checks.append(check("pdf_no_type3", True, "no Type 3 fonts detected", "error", 3.0, 3.0))
        else:
            typo_checks.append(check("pdf_no_type3", False, f"Type 3 font(s) detected: {pdf.get('type3_fonts')}", "error", 0.0, 3.0))
    else:
        typo_checks.append(check("pdf_fonts_embedded", False, "no valid PDF available to verify font embedding", "error", 0.0, 3.0))
        typo_checks.append(check("pdf_no_type3", False, "no valid PDF available to verify absence of Type 3 fonts", "error", 0.0, 3.0))
    if width_check.get("expected_mm") is None:
        typo_auto += 2.0
        typo_checks.append(check("width_match", True, "no expected width specified; width check skipped", "info", 2.0, 2.0))
    elif width_check.get("ok"):
        typo_auto += 2.0
        typo_checks.append(
            check(
                "width_match",
                True,
                f"measured {width_check.get('measured_mm')} mm vs expected {width_check.get('expected_mm')} mm (tolerance ±{width_check.get('tolerance_mm')} mm)",
                "error",
                2.0,
                2.0,
            )
        )
    else:
        typo_checks.append(
            check(
                "width_match",
                False,
                f"measured {width_check.get('measured_mm')} mm vs expected {width_check.get('expected_mm')} mm (tolerance ±{width_check.get('tolerance_mm')} mm)",
                "error",
                0.0,
                2.0,
            )
        )
    add_category("typography_layout", typo_auto, 8.0, 2.0, typo_checks)

    # 5) statistical_rigor (10): manual only
    add_category(
        "statistical_rigor",
        0.0,
        0.0,
        10.0,
        [check("statistical_review", False, "Human statistical review required (error bars, n, seeds, tests, baselines)", "manual", 0.0, 0.0)],
        ["Not verifiable by automation"],
    )

    # 6) accessibility (5): auto 3 + manual 2
    acc_checks: list[dict[str, Any]] = []
    acc_auto = 0.0
    previews = cvd.get("previews") or {}
    if cvd.get("generated") and previews:
        n_ok = sum(1 for k in CVD_KINDS if k in previews and Path(previews[k]).exists())
        pts = 2.0 * (n_ok / len(CVD_KINDS))
        acc_auto += pts
        acc_checks.append(check("cvd_previews_generated", n_ok == len(CVD_KINDS), f"{n_ok}/{len(CVD_KINDS)} CVD/grayscale preview(s) generated", "error", pts, 2.0))
    else:
        acc_checks.append(
            check("cvd_previews_generated", False, "CVD previews not generated (run audit with generate_cvd=True / --cvd)", "warning", 0.0, 2.0)
        )
    acc_contrast = 1.0 if contrast.get("ok") else 0.0
    acc_auto += acc_contrast
    acc_checks.append(
        check(
            "contrast_on_white",
            bool(contrast.get("ok")),
            f"min contrast ratio on white = {contrast.get('min_ratio')} (threshold {contrast.get('threshold')})",
            "warning",
            acc_contrast,
            1.0,
        )
    )
    add_category("accessibility", acc_auto, 3.0, 2.0, acc_checks)

    # 7) export_quality (5): auto only
    eq_checks: list[dict[str, Any]] = []
    eq_auto = 0.0
    if png and png.get("valid"):
        dpi_ok = png.get("dpi") is not None and png.get("dpi", 0) >= (min_dpi - 0.5)
        if dpi_ok:
            eq_auto += 2.0
            eq_checks.append(check("png_dpi", True, f"PNG {png.get('width_px')}x{png.get('height_px')} px @ {png.get('dpi')} dpi (>= {min_dpi})", "error", 2.0, 2.0))
        else:
            eq_checks.append(check("png_dpi", False, f"PNG dpi={png.get('dpi')} < required {min_dpi}", "error", 0.0, 2.0))
    elif png is not None:
        eq_checks.append(check("png_dpi", False, f"PNG is corrupted: {png.get('error')}", "error", 0.0, 2.0))
    else:
        eq_checks.append(check("png_dpi", False, "PNG output missing", "error", 0.0, 2.0))

    if svg and svg.get("valid"):
        pts = 1.5 if svg.get("viewbox_ok") else 1.0
        eq_auto += pts
        eq_checks.append(
            check("svg_valid", svg.get("viewbox_ok"), f"SVG valid XML; viewBox={svg.get('viewbox')!r}; text={svg.get('text_count')}, path={svg.get('path_count')}", "error", pts, 1.5)
        )
    elif svg is not None:
        eq_checks.append(check("svg_valid", False, f"SVG is corrupted: {svg.get('error')}", "error", 0.0, 1.5))
    else:
        eq_checks.append(check("svg_valid", False, "SVG output missing", "error", 0.0, 1.5))

    if pdf and pdf.get("valid"):
        eq_auto += 1.5
        eq_checks.append(check("pdf_valid", True, f"PDF valid, {pdf.get('pages')} page(s), {pdf.get('width_mm')} mm wide", "error", 1.5, 1.5))
    elif pdf is not None:
        eq_checks.append(check("pdf_valid", False, f"PDF is corrupted: {pdf.get('error')}", "error", 0.0, 1.5))
    else:
        eq_checks.append(check("pdf_valid", False, "PDF output missing", "error", 0.0, 1.5))
    add_category("export_quality", eq_auto, 5.0, 0.0, eq_checks)

    # 8) reproducibility (10): auto only
    repro_checks: list[dict[str, Any]] = []
    repro_auto = 0.0
    if meta.get("valid"):
        repro_auto += 3.0
        repro_checks.append(check("meta_json_present", True, "meta.json exists and parses", "error", 3.0, 3.0))
        if meta.get("sha256"):
            repro_auto += 3.0
            repro_checks.append(check("meta_sha256_recorded", True, f"{len(meta.get('sha256'))} hash entry(ies) recorded", "error", 3.0, 3.0))
        else:
            repro_checks.append(check("meta_sha256_recorded", False, "meta.json contains no SHA256 hashes", "error", 0.0, 3.0))
        if meta.get("script") and meta.get("script_exists"):
            repro_auto += 2.0
            repro_checks.append(check("script_recorded", True, f"script exists: {meta.get('script_resolved')}", "error", 2.0, 2.0))
        elif meta.get("script"):
            repro_checks.append(check("script_recorded", False, f"script path recorded but not found: {meta.get('script')}", "error", 0.0, 2.0))
        else:
            repro_checks.append(check("script_recorded", False, "meta.json does not record the plotting script path", "error", 0.0, 2.0))
        output_checks = output_hash_checks or []
        if hash_checks:
            bad = [h for h in hash_checks if not h.get("match")]
            bad_out = [o for o in output_checks if not o.get("match")]
            if not bad and not bad_out:
                extra = f"; {len(output_checks)} output hash(es) verified" if output_checks else ""
                repro_auto += 2.0
                repro_checks.append(
                    check("data_hash_verified", True, f"{len(hash_checks)} input hash(es) verified against meta.json{extra}", "error", 2.0, 2.0)
                )
            else:
                bad_names = [b.get("file") for b in bad] + [b.get("output") for b in bad_out]
                repro_checks.append(check("data_hash_verified", False, f"hash mismatch for: {bad_names}", "error", 0.0, 2.0))
        else:
            repro_checks.append(check("data_hash_verified", False, "no data hashes available to verify", "error", 0.0, 2.0))
    else:
        detail = "meta.json missing" if not meta.get("exists") else f"meta.json invalid: {meta.get('error')}"
        repro_checks = [
            check("meta_json_present", False, detail, "error", 0.0, 3.0),
            check("meta_sha256_recorded", False, "no meta.json", "error", 0.0, 3.0),
            check("script_recorded", False, "no meta.json", "error", 0.0, 2.0),
            check("data_hash_verified", False, "no meta.json", "error", 0.0, 2.0),
        ]
    add_category("reproducibility", repro_auto, 10.0, 0.0, repro_checks)

    auto_score = round(sum(c["auto_score"] for c in categories), 2)
    auto_max = round(sum(c["auto_max"] for c in categories), 2)
    manual_max = round(sum(c["manual_max"] for c in categories), 2)
    projected = round(auto_score + manual_max, 2)
    return {
        "categories": categories,
        "weights": {k: float(v) for k, v in weights.items()},
        "auto_score": auto_score,
        "auto_max": auto_max,
        "manual_max": manual_max,
        "manual_pending": manual_max,
        "projected_score": projected,
        "max_score": 100.0,
        "score": auto_score,
    }


# ---------------------------------------------------------------------------
# Figure audit
# ---------------------------------------------------------------------------
def audit_figure(
    path_or_stem: str | Path,
    data_files: Sequence[str | Path] | str | Path | None = None,
    expected_width_mm: float | None = None,
    min_dpi: int = 300,
    generate_cvd: bool = False,
    journal: str | None = None,
) -> dict[str, Any]:
    """Audit a figure and all sibling outputs; compute the 100-point rubric.

    Parameters
    ----------
    path_or_stem:
        Any sibling output (``fig.png``, ``fig.svg``, ``fig.pdf``,
        ``fig.meta.json``) or the shared stem (``fig`` / ``fig.v2``).
    data_files:
        CSV file(s) linked to the figure. Audited via :func:`audit_data_csv`
        and cross-checked against hashes recorded in ``*.meta.json``.
    expected_width_mm:
        Expected physical width in millimetres. If omitted and ``journal`` is
        given, the journal's standard/double/single width is used.
    min_dpi:
        Minimum acceptable raster DPI (default 300). A lower DPI is a veto.
    generate_cvd:
        Generate ``*_cvd_<kind>.png`` previews (deuteranomaly, protanomaly,
        tritanomaly, grayscale) next to the figure.
    journal:
        Journal config id under ``config/journals/<journal>.yaml``.
    """
    original = Path(path_or_stem)
    original, stem = _resolve_stem(original)
    weights, thresholds = _audit_settings()
    journal_cfg = _load_journal(journal)

    effective_min_dpi = int(min_dpi)
    if journal_cfg:
        try:
            effective_min_dpi = max(effective_min_dpi, int(journal_cfg.get("min_dpi_raster", 0)))
        except (TypeError, ValueError):
            pass

    # Resolve expected width from journal when not explicitly supplied
    if expected_width_mm is None and journal_cfg:
        widths = journal_cfg.get("widths_mm") if isinstance(journal_cfg.get("widths_mm"), dict) else {}
        for key in ("standard", "double", "single"):
            if key in widths:
                try:
                    expected_width_mm = float(widths[key])
                    break
                except (TypeError, ValueError):
                    continue
        if expected_width_mm is None and widths:
            try:
                expected_width_mm = float(next(iter(widths.values())))
            except (TypeError, ValueError, StopIteration):
                pass

    result: dict[str, Any] = {
        "kind": "figure",
        "input": str(original),
        "stem": str(stem),
        "journal": journal or None,
        "min_dpi": effective_min_dpi,
        "expected_width_mm": expected_width_mm,
        "timestamp": _now_iso(),
        "files": {},
        "missing_outputs": [],
        "raster": {"png": None, "tiff": None},
        "pdf": None,
        "svg": None,
        "meta": None,
        "data_audits": [],
        "hash_checks": [],
        "clipping_warnings": [],
        "cvd": {"generated": False, "previews": {}, "error": None},
        "contrast": {},
        "raster_stats": None,
        "width_check": {},
        "veto": False,
        "veto_reasons": [],
        "errors": [],
        "warnings": [],
        "rubric": {},
        "score": 0.0,
        "projected_score": 0.0,
        "auto_checks_passed": False,
        "ok": False,
        "verdict": "",
        "manual_review_required": True,
        "needs_visual_review": [],
    }

    # -- discover sibling files --------------------------------------------
    found_paths: dict[str, Path] = {}
    for ext in FIGURE_EXTENSIONS:
        cand = Path(str(stem) + "." + ext)
        if cand.exists() and cand.is_file():
            found_paths[ext] = cand
    meta_path = Path(str(stem) + ".meta.json")
    if meta_path.exists() and meta_path.is_file():
        found_paths["meta"] = meta_path
    for ext in FIGURE_EXTENSIONS:
        if ext not in found_paths:
            result["missing_outputs"].append(ext)

    for key, fp in found_paths.items():
        try:
            size = fp.stat().st_size
        except OSError:
            size = 0
        result["files"][key] = {"path": str(fp), "bytes": size, "non_empty": size > 0}

    veto_reasons: list[str] = list(result["veto_reasons"])
    errors: list[str] = list(result["errors"])
    warnings: list[str] = list(result["warnings"])

    if not found_paths:
        veto_reasons.append(f"No figure outputs found for stem: {stem}")
        errors.append(f"No sibling outputs (.png/.svg/.pdf/.meta.json) found for stem: {stem}")
        if original.exists() is False:
            errors.append(f"Requested path does not exist: {original}")

    # -- inspect raster outputs --------------------------------------------
    png_info = None
    tiff_info = None
    if "png" in found_paths:
        png_info = _inspect_raster(found_paths["png"])
        result["raster"]["png"] = png_info
        if not png_info["valid"]:
            veto_reasons.append(f"Corrupted or unreadable PNG: {png_info.get('error')}")
        elif png_info["dpi"] is None:
            veto_reasons.append("PNG DPI metadata missing; cannot verify physical size / print resolution")
        elif png_info["dpi"] < (effective_min_dpi - 0.5):
            veto_reasons.append(f"PNG DPI {png_info['dpi']} is below minimum {effective_min_dpi}")
        if png_info["valid"] and png_info.get("dpi_x") and png_info.get("dpi_y"):
            if abs(png_info["dpi_x"] - png_info["dpi_y"]) > 1.0:
                warnings.append(f"PNG X/Y DPI differ: {png_info['dpi_x']} vs {png_info['dpi_y']}")
    if "tif" in found_paths or "tiff" in found_paths:
        tiff_path = found_paths.get("tiff") or found_paths.get("tif")
        tiff_info = _inspect_raster(tiff_path)
        result["raster"]["tiff"] = tiff_info
        if not tiff_info["valid"]:
            veto_reasons.append(f"Corrupted or unreadable TIFF: {tiff_info.get('error')}")
        elif tiff_info["dpi"] is not None and tiff_info["dpi"] < (effective_min_dpi - 0.5):
            veto_reasons.append(f"TIFF DPI {tiff_info['dpi']} is below minimum {effective_min_dpi}")

    # -- inspect SVG --------------------------------------------------------
    svg_info = None
    if "svg" in found_paths:
        svg_info = _inspect_svg(found_paths["svg"])
        result["svg"] = svg_info
        if not svg_info["valid"]:
            veto_reasons.append(f"Corrupted or invalid SVG: {svg_info.get('error')}")
        elif not svg_info.get("viewbox_ok"):
            warnings.append("SVG has no valid viewBox attribute")
        if svg_info.get("has_raster_image"):
            warnings.append("SVG embeds raster <image> element(s); vector-only output is preferable")

    # -- inspect PDF --------------------------------------------------------
    pdf_info = None
    if "pdf" in found_paths:
        pdf_info = _inspect_pdf(found_paths["pdf"])
        result["pdf"] = pdf_info
        if not pdf_info["valid"]:
            veto_reasons.append(f"Corrupted or invalid PDF: {pdf_info.get('error')}")
        else:
            if pdf_info.get("has_type3"):
                veto_reasons.append(f"PDF contains Type 3 font(s): {pdf_info.get('type3_fonts')}")
            if pdf_info.get("non_embedded_fonts"):
                warnings.append(f"PDF has non-embedded font(s): {pdf_info.get('non_embedded_fonts')}")
            pf = pdf_info.get("pdffonts")
            if pf and pf.get("available") and pf.get("type3") and not pdf_info.get("has_type3"):
                veto_reasons.append("pdffonts reports Type 3 fonts in PDF")

    # -- inspect metadata ---------------------------------------------------
    meta_info = _inspect_meta(meta_path)
    result["meta"] = meta_info
    clipping_warnings = list(meta_info.get("clipping_warnings") or [])
    result["clipping_warnings"] = clipping_warnings
    if clipping_warnings:
        warnings.append(f"{len(clipping_warnings)} clipping warning(s) recorded in meta.json: {clipping_warnings[:3]}")
    if meta_info.get("exists") and not meta_info.get("valid"):
        errors.append(f"Invalid meta.json: {meta_info.get('error')}")

    # -- data files & hash verification ------------------------------------
    requested_data: list[Path] = []
    if data_files is not None:
        if isinstance(data_files, (str, Path)):
            requested_data = [Path(data_files)]
        else:
            requested_data = [Path(p) for p in data_files]
    data_audits: list[dict[str, Any]] = []
    for dp in requested_data:
        da = audit_data_csv(dp)
        data_audits.append(da)
        if da.get("veto"):
            veto_reasons.append(f"Data audit veto for {dp}: {da.get('errors')}")

    # If no explicit data files, audit meta-referenced data files that exist
    meta_data_entries = meta_info.get("data_files") or []
    if not requested_data and meta_data_entries:
        for entry in meta_data_entries:
            cand = _resolve_meta_data_path(meta_path, entry["path"])
            if cand.exists() and cand.is_file():
                da = audit_data_csv(cand)
                data_audits.append(da)
                if da.get("veto"):
                    veto_reasons.append(f"Data audit veto for {cand}: {da.get('errors')}")
            else:
                warnings.append(f"meta.json references missing data file: {entry['path']}")
    result["data_audits"] = data_audits

    # Hash checks against meta sha256 map
    hash_checks: list[dict[str, Any]] = []
    sha_map: dict[str, str] = dict(meta_info.get("sha256") or {})
    for entry in meta_data_entries:
        if entry.get("sha256") and entry.get("path"):
            sha_map.setdefault(entry["path"], entry["sha256"])

    # Build actual file candidates
    candidates: list[Path] = []
    for da in data_audits:
        p = Path(da["path"])
        if p not in candidates:
            candidates.append(p)
    if not candidates and meta_data_entries:
        for entry in meta_data_entries:
            cand = _resolve_meta_data_path(meta_path, entry["path"])
            if cand.exists():
                candidates.append(cand)
    if meta_info.get("script_resolved"):
        candidates.append(Path(meta_info["script_resolved"]))

    for key, expected in sha_map.items():
        key_path = Path(key)
        match_file: Path | None = None
        for cand in candidates:
            if cand.name == key_path.name or str(cand) == key or cand.as_posix().endswith(str(key).replace("\\", "/")):
                match_file = cand
                break
        if match_file is None:
            for base in (meta_path.parent, PROJECT_ROOT):
                cand = base / key
                if cand.exists() and cand.is_file():
                    match_file = cand
                    break
        if match_file is None:
            hash_checks.append({"file": key, "expected": expected, "actual": None, "match": False, "note": "file not found"})
            continue
        actual = _sha256_file(match_file)
        ok = actual.lower() == expected.lower()
        hash_checks.append({"file": str(match_file), "expected": expected, "actual": actual, "match": ok})
        if not ok:
            veto_reasons.append(f"Data/script hash mismatch for {match_file.name}: meta.json records {expected[:12]}… but actual is {actual[:12]}…")
    result["hash_checks"] = hash_checks

    # Output hashes recorded by scifig.export: detect outputs modified after export
    output_hash_checks: list[dict[str, Any]] = []
    for key, expected in (meta_info.get("output_sha256") or {}).items():
        ext = str(key).lower()
        if ext == "tif":
            ext = "tif"
        fp = found_paths.get(ext)
        if fp is None:
            output_hash_checks.append({"output": key, "expected": expected, "actual": None, "match": False, "note": "output missing"})
            errors.append(f"Output '{key}' recorded in meta.json is missing")
            continue
        actual = _sha256_file(fp)
        ok = actual.lower() == expected.lower()
        output_hash_checks.append({"output": key, "file": str(fp), "expected": expected, "actual": actual, "match": ok})
        if not ok:
            errors.append(f"Output hash mismatch for {fp.name}: file differs from the hash recorded in meta.json")
    result["output_hash_checks"] = output_hash_checks

    # -- width check --------------------------------------------------------
    measured: list[tuple[str, float]] = []
    if png_info and png_info.get("valid") and png_info.get("width_mm") is not None:
        measured.append(("png", float(png_info["width_mm"])))
    if tiff_info and tiff_info.get("valid") and tiff_info.get("width_mm") is not None:
        measured.append(("tiff", float(tiff_info["width_mm"])))
    if pdf_info and pdf_info.get("valid") and pdf_info.get("width_mm") is not None:
        measured.append(("pdf", float(pdf_info["width_mm"])))
    if svg_info and svg_info.get("valid") and svg_info.get("width_mm") is not None:
        measured.append(("svg", float(svg_info["width_mm"])))
    width_check: dict[str, Any] = {
        "expected_mm": float(expected_width_mm) if expected_width_mm is not None else None,
        "tolerance_mm": 1.0,
        "measured": {k: v for k, v in measured},
        "measured_mm": measured[0][1] if measured else None,
        "source": measured[0][0] if measured else None,
        "ok": None,
    }
    if expected_width_mm is not None:
        if measured:
            tolerance = max(1.0, 0.015 * float(expected_width_mm))
            width_check["tolerance_mm"] = round(tolerance, 2)
            ok = all(abs(v - float(expected_width_mm)) <= tolerance for _, v in measured)
            width_check["ok"] = ok
            if not ok:
                errors.append(
                    f"Figure width mismatch: measured {width_check['measured']} mm vs expected {expected_width_mm} mm (±{width_check['tolerance_mm']} mm)"
                )
        else:
            width_check["ok"] = False
            errors.append("Cannot verify width: no measurable raster/PDF/SVG output")
    result["width_check"] = width_check

    # -- contrast & raster stats -------------------------------------------
    palette_name = None
    if meta_info.get("style"):
        try:
            styles_data = _load_yaml(REGISTRY_DIR / "styles.yaml")
            styles = styles_data.get("styles") if isinstance(styles_data.get("styles"), dict) else {}
            style_entry = styles.get(str(meta_info["style"])) if isinstance(styles, dict) else None
            if isinstance(style_entry, dict):
                palette_name = style_entry.get("palette")
        except Exception:  # noqa: BLE001
            palette_name = None
    contrast = _contrast_analysis(palette_name)
    result["contrast"] = contrast

    raster_stats = None
    raster_img_for_stats = None
    if png_info and png_info.get("valid"):
        try:
            with Image.open(found_paths["png"]) as im:
                im.load()
                raster_img_for_stats = im.convert("RGB")
        except Exception:  # noqa: BLE001
            raster_img_for_stats = None
    elif tiff_info and tiff_info.get("valid"):
        try:
            with Image.open(found_paths.get("tiff") or found_paths.get("tif")) as im:
                im.load()
                raster_img_for_stats = im.convert("RGB")
        except Exception:  # noqa: BLE001
            raster_img_for_stats = None
    if raster_img_for_stats is not None:
        raster_stats = _raster_stats(raster_img_for_stats)
        if raster_stats.get("blank"):
            errors.append("Raster output appears blank (uniform color)")
    result["raster_stats"] = raster_stats

    # -- CVD simulation -----------------------------------------------------
    if generate_cvd:
        cvd = _generate_cvd_previews(stem, raster_img_for_stats, warnings)
    else:
        # Reuse previously generated previews on disk (e.g. review --cvd then validate)
        existing = {
            kind: str(Path(str(stem) + f"_cvd_{kind}.png"))
            for kind in CVD_KINDS
            if Path(str(stem) + f"_cvd_{kind}.png").is_file()
        }
        cvd = {
            "generated": bool(existing),
            "reused": bool(existing),
            "previews": existing,
            "error": None,
            "kinds": list(CVD_KINDS),
        }
    result["cvd"] = cvd

    # -- rubric -------------------------------------------------------------
    rubric = _build_rubric(
        data_audits=data_audits,
        png=png_info,
        tiff=tiff_info,
        pdf=pdf_info,
        svg=svg_info,
        meta=meta_info,
        hash_checks=hash_checks,
        output_hash_checks=output_hash_checks,
        clipping_warnings=clipping_warnings,
        contrast=contrast,
        raster_stats=raster_stats,
        cvd=cvd,
        width_check=width_check,
        min_dpi=effective_min_dpi,
        weights=weights,
    )

    # Auto check failures become errors (not vetoes unless explicitly vetoed)
    auto_failed_checks: list[dict[str, Any]] = []
    for cat in rubric["categories"]:
        for chk in cat["checks"]:
            if not chk.get("ok") and chk.get("severity", "error") == "error":
                auto_failed_checks.append({"category": cat["key"], **chk})
                msg = f"[{cat['key']}] {chk['name']}: {chk['detail']}"
                if msg not in errors:
                    errors.append(msg)

    # de-duplicate veto reasons and errors
    seen: set[str] = set()
    veto_reasons = [r for r in veto_reasons if not (r in seen or seen.add(r))]
    seen_e: set[str] = set()
    errors = [e for e in errors if not (e in seen_e or seen_e.add(e))]
    seen_w: set[str] = set()
    warnings = [w for w in warnings if not (w in seen_w or seen_w.add(w))]

    veto = bool(veto_reasons)
    auto_checks_passed = (not veto) and (not auto_failed_checks)
    auto_score = rubric["auto_score"]
    projected = rubric["projected_score"]

    if veto:
        verdict = "FAIL (VETO)"
    elif auto_failed_checks:
        verdict = "REVISE (automated checks failed)"
    elif projected < thresholds["revise_below"]:
        verdict = f"REVISE (projected score {projected} below {thresholds['revise_below']} even if manual review passes)"
    elif projected < thresholds["pass_threshold"]:
        verdict = f"PENDING MANUAL REVIEW (projected score {projected} below pass threshold {thresholds['pass_threshold']})"
    else:
        verdict = "AUTO CHECKS PASSED — MANUAL REVIEW REQUIRED (automation cannot certify visual/scientific quality)"

    # Explicit human review checklist (always non-empty)
    needs_review: list[str] = [
        "Open the rendered PNG (and PDF page render) at 100% and at final column width: check Chinese garbling, font consistency, clipping, overlap, legend occlusion, panel alignment and color clashes. Automation has NOT viewed the image.",
    ]
    for key, text in MANUAL_CATEGORIES.items():
        needs_review.append(f"[{key}] {text}")
    if clipping_warnings:
        needs_review.append(f"Resolve {len(clipping_warnings)} clipping warning(s) recorded in meta.json before approving.")
    if generate_cvd and cvd.get("previews"):
        needs_review.append("Inspect the generated CVD/grayscale previews: " + ", ".join(Path(p).name for p in cvd["previews"].values()))
    else:
        needs_review.append("CVD/grayscale previews were not generated; run with --cvd (generate_cvd=True) and inspect them manually.")
    needs_review.append(
        "Verify the caption states object/time, comparison direction, n, units, error-bar definition and statistical method."
    )
    if not data_audits:
        needs_review.append("No raw CSV was linked to this figure; perform a full independent data audit from the source CSV before submission.")
    if expected_width_mm is None:
        needs_review.append("No expected_width_mm / journal was specified; confirm the figure is drawn at the final column width.")

    result.update(
        {
            "veto": veto,
            "veto_reasons": veto_reasons,
            "errors": errors,
            "warnings": warnings,
            "rubric": rubric,
            "score": auto_score,
            "projected_score": projected,
            "auto_checks_passed": auto_checks_passed,
            "ok": auto_checks_passed,
            "verdict": verdict,
            "manual_review_required": True,
            "needs_visual_review": needs_review,
            "thresholds": thresholds,
        }
    )
    return _json_safe(result)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _fmt_num(v: Any, digits: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return str(v)


def format_audit_report(result: Mapping[str, Any], style: str = "markdown", console: Any = None) -> str:
    """Format an audit result as a clean Markdown report.

    Parameters
    ----------
    result:
        Dict returned by :func:`audit_figure`.
    style:
        ``"markdown"`` (default) returns the Markdown string. ``"rich"``
        prints a Rich terminal report to ``console`` (or a default Console)
        and also returns the Markdown string.
    """
    md = _format_markdown(result)
    if style == "rich":
        try:
            from rich.console import Console

            con = console or Console(highlight=False)
            _print_rich_report(result, con)
        except Exception:  # noqa: BLE001
            print(md)
    return md


def _format_markdown(result: Mapping[str, Any]) -> str:
    r = result
    lines: list[str] = []
    lines.append("# SciFig Figure Audit Report")
    lines.append("")
    lines.append(f"- **Input**: `{r.get('input', '')}`")
    lines.append(f"- **Stem**: `{r.get('stem', '')}`")
    lines.append(f"- **Timestamp**: {r.get('timestamp', '')}")
    lines.append(f"- **Verdict**: **{r.get('verdict', '')}**")
    veto = bool(r.get("veto"))
    lines.append(f"- **Hard-fail veto**: {'**YES**' if veto else 'NO'}")
    rubric = r.get("rubric") or {}
    lines.append(
        f"- **Automated score**: {_fmt_num(rubric.get('auto_score'), 1)} / 100 "
        f"(auto-verifiable max {_fmt_num(rubric.get('auto_max'), 1)}; "
        f"manual review pending {_fmt_num(rubric.get('manual_max'), 1)})"
    )
    lines.append(
        f"- **Projected score if all manual review passes**: {_fmt_num(rubric.get('projected_score'), 1)} / 100"
    )
    thresholds = r.get("thresholds") or {}
    if thresholds:
        lines.append(
            f"- **Thresholds**: pass ≥ {thresholds.get('pass_threshold')}, "
            f"key figure ≥ {thresholds.get('target_key_figure')}, "
            f"revise below {thresholds.get('revise_below')}"
        )
    lines.append("- **Manual/visual review required**: YES — automated checks never certify visual quality")
    lines.append("")

    if veto:
        lines.append("## Veto Reasons (hard fail)")
        lines.append("")
        for reason in r.get("veto_reasons") or []:
            lines.append(f"- **{reason}**")
        if not (r.get("veto_reasons") or []):
            lines.append("- (none recorded)")
        lines.append("")

    lines.append("## Rubric Breakdown")
    lines.append("")
    lines.append("| Category | Weight | Auto score | Auto max | Manual pending | Status |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for cat in rubric.get("categories") or []:
        lines.append(
            f"| {cat.get('key')} | {_fmt_num(cat.get('weight'), 0)} | {_fmt_num(cat.get('auto_score'), 1)} | "
            f"{_fmt_num(cat.get('auto_max'), 1)} | {_fmt_num(cat.get('manual_max'), 1)} | {cat.get('status')} |"
        )
    lines.append(
        f"| **Total** | **100** | **{_fmt_num(rubric.get('auto_score'), 1)}** | **{_fmt_num(rubric.get('auto_max'), 1)}** | "
        f"**{_fmt_num(rubric.get('manual_max'), 1)}** | **{r.get('verdict', '')}** |"
    )
    lines.append("")
    lines.append("### Automated check details")
    lines.append("")
    for cat in rubric.get("categories") or []:
        lines.append(f"**{cat.get('key')}** ({_fmt_num(cat.get('weight'), 0)} pts) — {cat.get('status')}")
        for chk in cat.get("checks") or []:
            mark = "PASS" if chk.get("ok") else ("MANUAL" if chk.get("severity") == "manual" else "FAIL")
            lines.append(f"- `{mark}` **{chk.get('name')}**: {chk.get('detail')}")
        for note in cat.get("notes") or []:
            lines.append(f"- note: {note}")
        lines.append("")

    lines.append("## Files Inspected")
    lines.append("")
    files = r.get("files") or {}
    if files:
        lines.append("| Output | Path | Bytes | SHA256 |")
        lines.append("|---|---|---:|---|")
        for key, info in files.items():
            sha = info.get("sha256")
            if not sha and key in ("png", "tiff"):
                ras = (r.get("raster") or {}).get(key) or {}
                sha = ras.get("sha256")
            elif not sha and key == "svg":
                sha = (r.get("svg") or {}).get("sha256")
            elif not sha and key == "pdf":
                sha = (r.get("pdf") or {}).get("sha256")
            lines.append(f"| {key} | `{info.get('path')}` | {info.get('bytes', 0)} | {sha or '—'} |")
    else:
        lines.append("- No output files found.")
    missing = r.get("missing_outputs") or []
    if missing:
        lines.append(f"- Missing sibling outputs: {', '.join(missing)}")
    lines.append("")

    # Raster
    png = (r.get("raster") or {}).get("png")
    tiff = (r.get("raster") or {}).get("tiff")
    if png or tiff:
        lines.append("## Raster Outputs")
        lines.append("")
        lines.append("| Format | Valid | Pixels | DPI | Physical size (mm) | Blank |")
        lines.append("|---|---|---|---:|---|---|")
        stats = r.get("raster_stats") or {}
        for label, info in (("PNG", png), ("TIFF", tiff)):
            if not info:
                continue
            blank = "yes" if (label == "PNG" and stats.get("blank")) else ("no" if stats else "—")
            lines.append(
                f"| {label} | {info.get('valid')} | {info.get('width_px')}×{info.get('height_px')} | {info.get('dpi')} | "
                f"{info.get('width_mm')} × {info.get('height_mm')} | {blank} |"
            )
        lines.append("")

    # PDF
    pdf = r.get("pdf")
    if pdf:
        lines.append("## PDF")
        lines.append("")
        if pdf.get("valid"):
            lines.append(f"- Pages: {pdf.get('pages')}; size: {pdf.get('width_mm')} × {pdf.get('height_mm')} mm")
            lines.append(f"- Type 3 fonts: **{'YES: ' + str(pdf.get('type3_fonts')) if pdf.get('has_type3') else 'none'}**")
            lines.append(f"- All fonts embedded: {pdf.get('all_embedded')}")
            fonts = pdf.get("fonts") or []
            if fonts:
                lines.append("")
                lines.append("| Font | Type | Embedded | Encoding |")
                lines.append("|---|---|---|---|")
                for f in fonts:
                    lines.append(f"| {f.get('basefont')} | {f.get('type')} | {f.get('embedded')} | {f.get('encoding')} |")
            elif pdf.get("all_embedded"):
                lines.append("- No fonts listed (text is outlined as vector paths).")
            pf = pdf.get("pdffonts")
            if pf and pf.get("available"):
                lines.append(f"- pdffonts: available, type3={pf.get('type3')}, parsed {len(pf.get('fonts') or [])} font(s)")
        else:
            lines.append(f"- **Invalid PDF**: {pdf.get('error')}")
        lines.append("")

    # SVG
    svg = r.get("svg")
    if svg:
        lines.append("## SVG")
        lines.append("")
        if svg.get("valid"):
            lines.append(f"- Valid XML: yes; root `<{svg.get('root_tag')}>`; viewBox: `{svg.get('viewbox')}` (ok={svg.get('viewbox_ok')})")
            lines.append(f"- `<text>` elements: {svg.get('text_count')}; `<path>` elements: {svg.get('path_count')}; `<use>`: {svg.get('use_count')}; `<image>`: {svg.get('image_count')}")
            lines.append(f"- Text mode: **{svg.get('text_mode')}**")
        else:
            lines.append(f"- **Invalid SVG**: {svg.get('error')}")
        lines.append("")

    # Metadata
    meta = r.get("meta") or {}
    lines.append("## Metadata & Reproducibility")
    lines.append("")
    if meta.get("valid"):
        lines.append(f"- meta.json: `{meta.get('path')}`")
        lines.append(f"- Style: {meta.get('style')}; template: {meta.get('template')}; created: {meta.get('created_at')}")
        lines.append(f"- Recorded DPI: {meta.get('dpi')}; width_mm: {meta.get('width_mm')}; height_mm: {meta.get('height_mm')}")
        lines.append(f"- Script: {meta.get('script')} (exists={meta.get('script_exists')})")
        sha_map = meta.get("sha256") or {}
        lines.append(f"- Recorded SHA256 entries: {len(sha_map)}")
        for name, h in list(sha_map.items())[:10]:
            lines.append(f"  - `{name}`: `{h}`")
        if meta.get("data_files"):
            lines.append("- Referenced data files: " + ", ".join(f"`{d.get('path')}`" for d in meta["data_files"]))
        if meta.get("warnings"):
            lines.append(f"- Warnings in meta.json: {len(meta['warnings'])}")
            for w in meta["warnings"]:
                lines.append(f"  - {w}")
    elif meta.get("exists"):
        lines.append(f"- **Invalid meta.json**: {meta.get('error')}")
    else:
        lines.append("- meta.json: missing")
    lines.append("")

    if r.get("hash_checks"):
        lines.append("### Hash Verification")
        lines.append("")
        lines.append("| File | Expected | Actual | Match |")
        lines.append("|---|---|---|---|")
        for h in r["hash_checks"]:
            exp = (h.get("expected") or "")[:16]
            act = (h.get("actual") or "—")[:16]
            lines.append(f"| `{h.get('file')}` | `{exp}…` | `{act}…` | {h.get('match')} |")
        lines.append("")
    if r.get("output_hash_checks"):
        lines.append("### Output Hash Verification")
        lines.append("")
        lines.append("| Output | Expected | Actual | Match |")
        lines.append("|---|---|---|---|")
        for h in r["output_hash_checks"]:
            exp = (h.get("expected") or "")[:16]
            act = (h.get("actual") or "—")[:16]
            lines.append(f"| {h.get('output')} | `{exp}…` | `{act}…` | {h.get('match')} |")
        lines.append("")

    if r.get("data_audits"):
        lines.append("## Data Audits")
        lines.append("")
        for da in r["data_audits"]:
            lines.append(
                f"### `{da.get('path')}` — {'VETO' if da.get('veto') else ('OK' if da.get('ok') else 'CHECK')}"
            )
            lines.append("")
            lines.append(f"- Exists: {da.get('exists')}; rows: {da.get('rows')}; cols: {da.get('cols')}; bytes: {da.get('bytes')}")
            lines.append(f"- SHA256: `{da.get('sha256')}`")
            lines.append(
                f"- NaN cells: {da.get('total_nan')}; Inf cells: {da.get('total_inf')}; duplicate rows: {da.get('duplicate_rows')}"
            )
            if da.get("missing_required_cols"):
                lines.append(f"- Missing required columns: {da.get('missing_required_cols')}")
            if da.get("assertions"):
                lines.append(f"- Assertions: {da.get('assertions_passed')} passed, {da.get('assertions_failed')} failed")
                for a in da["assertions"]:
                    lines.append(f"  - {'PASS' if a.get('ok') else 'FAIL'} — {a.get('description')}: {a.get('detail')}")
            if da.get("summary"):
                lines.append("")
                lines.append("| Column | n | Mean | SD | Min | Median | Max |")
                lines.append("|---|---:|---:|---:|---:|---:|---:|")
                for col, s in da["summary"].items():
                    lines.append(
                        f"| {col} | {s.get('count')} | {s.get('mean')} | {s.get('std')} | {s.get('min')} | {s.get('median')} | {s.get('max')} |"
                    )
            lines.append("")

    contrast = r.get("contrast") or {}
    lines.append("## Contrast & Accessibility")
    lines.append("")
    lines.append(
        f"- Palette: `{contrast.get('palette')}`; min contrast on white: {contrast.get('min_ratio')} "
        f"(threshold {contrast.get('threshold')}, ok={contrast.get('ok')})"
    )
    if contrast.get("low_contrast_colors"):
        lines.append(
            "- Low-contrast colors: " + ", ".join(f"{c['color']} ({c['ratio_on_white']})" for c in contrast["low_contrast_colors"])
        )
    cvd = r.get("cvd") or {}
    if cvd.get("generated"):
        lines.append("- CVD previews: " + ", ".join(f"`{Path(p).name}`" for p in (cvd.get("previews") or {}).values()))
    else:
        lines.append(f"- CVD previews: not generated{(' — ' + cvd.get('error')) if cvd.get('error') else ''}")
    lines.append("")

    if r.get("errors"):
        lines.append("## Automated Errors")
        lines.append("")
        for e in r["errors"]:
            lines.append(f"- {e}")
        lines.append("")

    if r.get("warnings"):
        lines.append("## Warnings")
        lines.append("")
        for w in r["warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## Needs Human / Visual Review (NOT verified by automation)")
    lines.append("")
    for item in r.get("needs_visual_review") or []:
        lines.append(f"- [ ] {item}")
    lines.append("")
    lines.append("> Automated checks cannot certify visual, scientific or statistical quality. A human MUST open the rendered image and complete the checklist above before this figure is considered approved.")
    lines.append("")
    return "\n".join(lines)


def _print_rich_report(result: Mapping[str, Any], console: Any) -> None:
    from rich import box
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text

    r = result
    veto = bool(r.get("veto"))
    verdict = str(r.get("verdict", ""))
    if veto:
        style, color = "bold white on red", "red"
    elif r.get("auto_checks_passed"):
        style, color = "bold black on green", "green"
    else:
        style, color = "bold white on dark_orange3", "yellow"

    rubric = r.get("rubric") or {}
    header = Text()
    header.append("SciFig Figure Audit\n", style="bold")
    header.append(f"Input: {r.get('input')}\n", style="dim")
    header.append(f"Verdict: {verdict}\n", style=style)
    header.append(
        f"Automated score: {_fmt_num(rubric.get('auto_score'), 1)} / 100  "
        f"(auto max {_fmt_num(rubric.get('auto_max'), 1)}, manual pending {_fmt_num(rubric.get('manual_max'), 1)})\n"
    )
    header.append(f"Projected if manual review passes: {_fmt_num(rubric.get('projected_score'), 1)} / 100\n")
    header.append(f"Hard-fail veto: {'YES' if veto else 'NO'}", style="bold red" if veto else "green")
    console.print(Panel(header, title="Figure Audit", border_style=color, box=box.ROUNDED))

    if veto:
        lines = "\n".join(f"• {x}" for x in (r.get("veto_reasons") or ["(no reason recorded)"]))
        console.print(Panel(lines, title="VETO REASONS (hard fail)", border_style="red", box=box.ROUNDED))

    table = Table(title="100-point Rubric Breakdown", box=box.SIMPLE_HEAVY, show_lines=False)
    table.add_column("Category", style="bold")
    table.add_column("Weight", justify="right")
    table.add_column("Auto", justify="right")
    table.add_column("Auto max", justify="right")
    table.add_column("Manual pending", justify="right")
    table.add_column("Status")
    status_styles = {"pass": "green", "fail": "red", "manual_review_required": "yellow"}
    for cat in rubric.get("categories") or []:
        st = str(cat.get("status"))
        table.add_row(
            str(cat.get("key")),
            _fmt_num(cat.get("weight"), 0),
            _fmt_num(cat.get("auto_score"), 1),
            _fmt_num(cat.get("auto_max"), 1),
            _fmt_num(cat.get("manual_max"), 1),
            Text(st, style=status_styles.get(st, "")),
        )
    table.add_row(
        Text("TOTAL", style="bold"),
        Text("100", style="bold"),
        Text(_fmt_num(rubric.get("auto_score"), 1), style="bold"),
        Text(_fmt_num(rubric.get("auto_max"), 1), style="bold"),
        Text(_fmt_num(rubric.get("manual_max"), 1), style="bold"),
        Text(verdict[:40], style=style),
    )
    console.print(table)

    checks = Table(title="Automated Checks", box=box.SIMPLE)
    checks.add_column("Category")
    checks.add_column("Check")
    checks.add_column("Result")
    checks.add_column("Detail", overflow="fold")
    for cat in rubric.get("categories") or []:
        for chk in cat.get("checks") or []:
            if chk.get("severity") == "manual":
                res = Text("MANUAL", style="yellow")
            elif chk.get("ok"):
                res = Text("PASS", style="green")
            else:
                res = Text("FAIL", style="red")
            checks.add_row(str(cat.get("key")), str(chk.get("name")), res, str(chk.get("detail")))
    console.print(checks)

    if r.get("errors"):
        console.print(Panel("\n".join(f"• {e}" for e in r["errors"]), title="Automated Errors", border_style="red", box=box.ROUNDED))
    if r.get("warnings"):
        console.print(Panel("\n".join(f"• {w}" for w in r["warnings"]), title="Warnings", border_style="yellow", box=box.ROUNDED))

    review_lines = "\n".join(f"[ ] {item}" for item in (r.get("needs_visual_review") or []))
    console.print(
        Panel(
            review_lines,
            title="NEEDS HUMAN / VISUAL REVIEW — NOT verified by automation",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )


__all__ = [
    "CVD_KINDS",
    "DEFAULT_WEIGHTS",
    "audit_data_csv",
    "audit_figure",
    "format_audit_report",
]
