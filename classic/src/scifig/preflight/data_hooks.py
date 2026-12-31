"""Non-invasive Matplotlib plotting data hooks & CSV verification.

Provides :class:`capture_plotted_data` (a context manager that hooks
``Axes.plot``, ``Axes.scatter``, ``Axes.bar``, ``Axes.barh``, and
``Axes.errorbar`` during figure construction and restores the exact original
methods on exit) and :func:`verify_plotted_against_csv` to detect data
mismatches or tampered CSV files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import matplotlib.axes as maxes
import numpy as np
import pandas as pd

__all__ = ["PreflightDataError", "capture_plotted_data", "verify_plotted_against_csv"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")


class PreflightDataError(ValueError):
    """Raised when plotted arrays fail verification against source CSV data."""


def _finding(
    fid: str,
    severity: str,
    message: str,
    *,
    location: Optional[dict[str, Any]] = None,
    metrics: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    sev = str(severity).upper()
    if sev not in SEVERITIES:
        raise ValueError(f"Invalid severity {severity!r}")
    return {
        "id": fid,
        "severity": sev,
        "source": "data_hooks",
        "message": message,
        "location": location or {},
        "metrics": metrics or {},
    }


def _to_1d_float(arr: Any) -> np.ndarray:
    try:
        return np.asarray(arr, dtype=float).ravel()
    except Exception:
        return np.array([], dtype=float)


class capture_plotted_data:
    """Context manager capturing exact numeric arrays passed to Matplotlib Axes."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self._originals: dict[str, Any] = {}
        self._active = False

    def __enter__(self) -> "capture_plotted_data":
        if self._active:
            return self
        self._active = True
        tracker = self

        orig_plot = maxes.Axes.plot
        orig_scatter = maxes.Axes.scatter
        orig_bar = maxes.Axes.bar
        orig_barh = maxes.Axes.barh
        orig_errorbar = maxes.Axes.errorbar

        self._originals = {
            "plot": orig_plot,
            "scatter": orig_scatter,
            "bar": orig_bar,
            "barh": orig_barh,
            "errorbar": orig_errorbar,
        }

        def wrapped_plot(ax_self: Any, *args: Any, **kwargs: Any) -> Any:
            lines = orig_plot(ax_self, *args, **kwargs)
            for line in lines:
                xdata = _to_1d_float(line.get_xdata())
                ydata = _to_1d_float(line.get_ydata())
                tracker.records.append(
                    {
                        "kind": "plot",
                        "label": str(line.get_label() or ""),
                        "x": xdata,
                        "y": ydata,
                        "axes_id": id(ax_self),
                    }
                )
            return lines

        def wrapped_scatter(ax_self: Any, x: Any, y: Any, *args: Any, **kwargs: Any) -> Any:
            col = orig_scatter(ax_self, x, y, *args, **kwargs)
            offsets = np.asarray(col.get_offsets(), dtype=float)
            x_arr = offsets[:, 0].copy() if offsets.ndim == 2 and len(offsets) else _to_1d_float(x)
            y_arr = offsets[:, 1].copy() if offsets.ndim == 2 and len(offsets) else _to_1d_float(y)
            tracker.records.append(
                {
                    "kind": "scatter",
                    "label": str(kwargs.get("label") or col.get_label() or ""),
                    "x": x_arr,
                    "y": y_arr,
                    "axes_id": id(ax_self),
                }
            )
            return col

        def wrapped_bar(ax_self: Any, x: Any, height: Any, *args: Any, **kwargs: Any) -> Any:
            container = orig_bar(ax_self, x, height, *args, **kwargs)
            heights = np.asarray([rect.get_height() for rect in container], dtype=float)
            xs = np.asarray([rect.get_x() + rect.get_width() * 0.5 for rect in container], dtype=float)
            tracker.records.append(
                {
                    "kind": "bar",
                    "label": str(kwargs.get("label") or container.get_label() or ""),
                    "x": xs,
                    "y": heights,
                    "heights": heights,
                    "x_raw": np.asarray(x) if not isinstance(x, str) else np.array([x]),
                    "axes_id": id(ax_self),
                }
            )
            return container

        def wrapped_barh(ax_self: Any, y: Any, width: Any, *args: Any, **kwargs: Any) -> Any:
            container = orig_barh(ax_self, y, width, *args, **kwargs)
            widths = np.asarray([rect.get_width() for rect in container], dtype=float)
            ys = np.asarray([rect.get_y() + rect.get_height() * 0.5 for rect in container], dtype=float)
            tracker.records.append(
                {
                    "kind": "barh",
                    "label": str(kwargs.get("label") or container.get_label() or ""),
                    "x": widths,
                    "y": ys,
                    "widths": widths,
                    "axes_id": id(ax_self),
                }
            )
            return container

        def wrapped_errorbar(ax_self: Any, x: Any, y: Any, yerr: Any = None, xerr: Any = None, *args: Any, **kwargs: Any) -> Any:
            container = orig_errorbar(ax_self, x, y, yerr=yerr, xerr=xerr, *args, **kwargs)
            data_line = container.lines[0] if getattr(container, "lines", None) else None
            x_arr = _to_1d_float(data_line.get_xdata()) if data_line is not None else _to_1d_float(x)
            y_arr = _to_1d_float(data_line.get_ydata()) if data_line is not None else _to_1d_float(y)
            rec: dict[str, Any] = {
                "kind": "errorbar",
                "label": str(kwargs.get("label") or container.get_label() or ""),
                "x": x_arr,
                "y": y_arr,
                "axes_id": id(ax_self),
            }
            if yerr is not None:
                rec["yerr"] = _to_1d_float(yerr)
            if xerr is not None:
                rec["xerr"] = _to_1d_float(xerr)
            tracker.records.append(rec)
            return container

        maxes.Axes.plot = wrapped_plot  # type: ignore[method-assign]
        maxes.Axes.scatter = wrapped_scatter  # type: ignore[method-assign]
        maxes.Axes.bar = wrapped_bar  # type: ignore[method-assign]
        maxes.Axes.barh = wrapped_barh  # type: ignore[method-assign]
        maxes.Axes.errorbar = wrapped_errorbar  # type: ignore[method-assign]
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._originals:
            maxes.Axes.plot = self._originals["plot"]  # type: ignore[method-assign]
            maxes.Axes.scatter = self._originals["scatter"]  # type: ignore[method-assign]
            maxes.Axes.bar = self._originals["bar"]  # type: ignore[method-assign]
            maxes.Axes.barh = self._originals["barh"]  # type: ignore[method-assign]
            maxes.Axes.errorbar = self._originals["errorbar"]  # type: ignore[method-assign]
        self._active = False


def _compare_arrays(
    plotted: np.ndarray,
    expected: np.ndarray,
    *,
    field: str,
    series_desc: str,
    col_name: str,
    rtol: float,
    atol: float,
) -> Optional[dict[str, Any]]:
    if len(plotted) != len(expected):
        return _finding(
            "data.length_mismatch",
            "ERROR",
            f"Series '{series_desc}' {field} length ({len(plotted)}) != CSV column '{col_name}' length ({len(expected)})",
            location={"series": series_desc, "field": field, "csv_column": col_name},
            metrics={"plotted_len": int(len(plotted)), "csv_len": int(len(expected))},
        )
    if len(plotted) == 0:
        return None
    if not np.allclose(plotted, expected, rtol=rtol, atol=atol, equal_nan=True):
        diff = np.abs(plotted - expected)
        finite_diff = diff[np.isfinite(diff)]
        max_abs = float(np.max(finite_diff)) if len(finite_diff) else float("inf")
        bad_idx = int(np.argmax(np.where(np.isfinite(diff), diff, np.inf)))
        return _finding(
            "data.value_mismatch",
            "ERROR",
            f"Series '{series_desc}' {field} mismatches CSV column '{col_name}' at index {bad_idx} (plotted={plotted[bad_idx]!r}, csv={expected[bad_idx]!r}, max_abs_diff={max_abs:.6g})",
            location={"series": series_desc, "field": field, "csv_column": col_name, "index": bad_idx},
            metrics={
                "max_abs_diff": max_abs if np.isfinite(max_abs) else None,
                "plotted_val": float(plotted[bad_idx]) if np.isfinite(plotted[bad_idx]) else None,
                "csv_val": float(expected[bad_idx]) if np.isfinite(expected[bad_idx]) else None,
                "rtol": rtol,
                "atol": atol,
            },
        )
    return None


def verify_plotted_against_csv(
    captured: capture_plotted_data | Sequence[dict[str, Any]],
    csv_path: str | Path,
    *,
    mapping: Optional[Mapping[Any, Mapping[str, str]]] = None,
    x_col: Optional[str] = None,
    y_cols: Optional[Sequence[str]] = None,
    rtol: float = 1e-5,
    atol: float = 1e-8,
    raise_on_error: bool = False,
) -> dict[str, Any]:
    """Verify captured plotted arrays against read-only CSV columns.

    Parameters
    ----------
    captured:
        A :class:`capture_plotted_data` instance or its ``records`` list.
    csv_path:
        Path to the source CSV file (read-only).
    mapping:
        Optional mapping keyed by series index (int) or series label (str) to
        ``{"x": col_x, "y": col_y, "yerr": col_err}``.
    x_col / y_cols:
        Optional positional column list matching captured series in order.
    raise_on_error:
        If True, raises :class:`PreflightDataError` when any ``ERROR`` occurs.
    """
    path = Path(csv_path)
    records = list(captured.records) if isinstance(captured, capture_plotted_data) else list(captured)
    findings: list[dict[str, Any]] = []
    verified_series: list[dict[str, Any]] = []

    if not path.is_file():
        findings.append(_finding("data.csv_not_found", "ERROR", f"CSV file not found: {path}"))
        res = _summarize(path, findings, verified_series)
        if raise_on_error:
            raise PreflightDataError(findings[0]["message"])
        return res

    try:
        df = pd.read_csv(path)
    except Exception as exc:
        findings.append(_finding("data.csv_read_failed", "ERROR", f"Failed to read CSV {path}: {type(exc).__name__}: {exc}"))
        res = _summarize(path, findings, verified_series)
        if raise_on_error:
            raise PreflightDataError(findings[0]["message"])
        return res

    if not records:
        findings.append(_finding("data.no_captured_series", "WARNING", "No plotted data series were captured to verify against CSV"))
        return _summarize(path, findings, verified_series)

    for idx, rec in enumerate(records):
        label = str(rec.get("label") or "").strip()
        series_desc = label if (label and not label.startswith("_")) else f"series_{idx}({rec.get('kind')})"

        spec: dict[str, str] = {}
        if mapping is not None:
            if idx in mapping:
                spec = dict(mapping[idx])
            elif label and label in mapping:
                spec = dict(mapping[label])
        else:
            if x_col:
                spec["x"] = x_col
            if y_cols is not None and idx < len(y_cols):
                spec["y"] = y_cols[idx]
            elif label and label in df.columns:
                spec["y"] = label

        if not spec:
            # Auto-detect unambiguous 2-column CSV with single series
            numeric_cols = [str(c) for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
            if len(records) == 1 and len(numeric_cols) == 2:
                spec = {"x": numeric_cols[0], "y": numeric_cols[1]}
            else:
                findings.append(
                    _finding(
                        "data.unmapped_series",
                        "REVIEW",
                        f"Captured series '{series_desc}' could not be automatically mapped to a CSV column; pass explicit mapping/y_cols",
                        location={"series_index": idx, "series": series_desc, "csv_columns": list(map(str, df.columns))},
                    )
                )
                continue

        series_ok = True
        for field, col_name in spec.items():
            if col_name not in df.columns:
                findings.append(
                    _finding(
                        "data.missing_csv_column",
                        "ERROR",
                        f"Mapped CSV column '{col_name}' for '{series_desc}.{field}' not found in {path.name}",
                        location={"series": series_desc, "field": field, "csv_column": col_name},
                    )
                )
                series_ok = False
                continue
            if field not in rec:
                findings.append(
                    _finding(
                        "data.missing_plotted_field",
                        "ERROR",
                        f"Captured series '{series_desc}' has no '{field}' array",
                        location={"series": series_desc, "field": field},
                    )
                )
                series_ok = False
                continue

            csv_arr = pd.to_numeric(df[col_name], errors="coerce").to_numpy(dtype=float)
            plotted_arr = _to_1d_float(rec[field])
            err = _compare_arrays(
                plotted_arr,
                csv_arr,
                field=field,
                series_desc=series_desc,
                col_name=col_name,
                rtol=rtol,
                atol=atol,
            )
            if err is not None:
                findings.append(err)
                series_ok = False

        verified_series.append({"series_index": idx, "series": series_desc, "mapping": spec, "ok": series_ok})

    res = _summarize(path, findings, verified_series)
    if raise_on_error and not res["passed"]:
        errs = [f["message"] for f in findings if f["severity"] == "ERROR"]
        raise PreflightDataError("; ".join(errs))
    return res


def _summarize(path: Path, findings: list[dict[str, Any]], verified_series: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    return {
        "check": "data_hooks",
        "csv_path": str(path),
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "verified_series": verified_series,
        "findings": findings,
    }
