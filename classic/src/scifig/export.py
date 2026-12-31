"""Publication-grade figure export with provenance metadata for SciFig Classic.

:func:`export_figure` saves a Matplotlib figure to any of PNG/SVG/PDF/EPS/TIFF,
checks for clipped or overlapping text first, optionally converts SVG to PDF
through the Inkscape CLI, and writes a sibling ``<stem>.meta.json`` recording
dimensions, versions, fonts, hashes and diagnostics.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Union

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

from .paths import PROJECT_ROOT, TEMPLATES_DIR
from .layout import check_text_clipping, in_to_mm

__all__ = ["sha256_file", "export_figure", "save_figure"]

_SUPPORTED_FORMATS = ("png", "svg", "pdf", "eps", "tiff")
_FORMAT_ALIASES = {"tif": "tiff"}
_STRIP_SUFFIXES = {".png", ".svg", ".pdf", ".eps", ".tiff", ".tif"}


# ---------------------------------------------------------------------------
# Hashing / JSON helpers
# ---------------------------------------------------------------------------
def sha256_file(path: "str | Path") -> str:
    """Return the hex SHA-256 digest of a file's bytes."""
    p = Path(path)
    digest = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_record(path: "str | Path") -> dict:
    """Best-effort provenance record; never raises for missing files."""
    p = Path(path)
    try:
        label = p.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        label = p.name
    record: dict[str, Any] = {"path": label}
    try:
        record["sha256"] = sha256_file(p)
        record["size_bytes"] = p.stat().st_size
    except OSError as exc:
        record["sha256"] = None
        record["error"] = type(exc).__name__
    return record


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    return str(obj)


# ---------------------------------------------------------------------------
# Format normalisation
# ---------------------------------------------------------------------------
def _normalise_formats(formats: Union[str, Iterable[str]]) -> list[str]:
    if isinstance(formats, str):
        items = [formats]
    else:
        items = list(formats)
    out: list[str] = []
    for item in items:
        key = str(item).strip().lower().lstrip(".")
        key = _FORMAT_ALIASES.get(key, key)
        if key not in _SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported export format {item!r}. Supported: {list(_SUPPORTED_FORMATS)}"
            )
        if key not in out:
            out.append(key)
    if not out:
        raise ValueError("formats must contain at least one format.")
    return out


def _normalise_stem(out_stem: "str | Path") -> Path:
    stem = Path(out_stem)
    if stem.suffix.lower() in _STRIP_SUFFIXES:
        stem = stem.with_suffix("")
    return stem


def _font_family_list() -> list[str]:
    fam = mpl.rcParams.get("font.family", [])
    if isinstance(fam, str):
        return [fam]
    try:
        return [str(f) for f in fam]
    except TypeError:
        return [str(fam)]


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export_figure(
    fig: Any,
    out_stem: "str | Path",
    formats: Union[str, Iterable[str]] = ("png", "svg", "pdf"),
    dpi: int = 600,
    svg_fonttype: Optional[str] = None,
    use_inkscape: bool = False,
    data_files: Optional[Union[str, Path, Iterable[Union[str, Path]]]] = None,
    script_path: Optional[Union[str, Path]] = None,
    style_name: Optional[str] = None,
    extra_meta: Optional[dict] = None,
    close: bool = True,
) -> dict:
    """Export *fig* to ``out_stem`` in the requested formats plus metadata.

    Parameters
    ----------
    fig:
        Matplotlib figure.
    out_stem:
        Output path without extension (a known image suffix is stripped).
    formats:
        Any of ``"png"``, ``"svg"``, ``"pdf"``, ``"eps"``, ``"tiff"``.
    dpi:
        Raster resolution for PNG/TIFF (and embedded rasters / vector previews).
    svg_fonttype:
        ``"path"`` or ``"none"``.  ``None`` keeps the active rcParam.
    use_inkscape:
        When true, Inkscape (if on PATH) converts the SVG to PDF.  Falls back
        to Matplotlib's PDF writer when Inkscape is unavailable or fails.
    data_files / script_path:
        Provenance inputs hashed (SHA-256) into the metadata file.
    style_name:
        Optional style registry name recorded in metadata.
    extra_meta:
        Extra JSON-serialisable metadata merged under ``"extra"``.
    close:
        Close the figure when done (including on error).

    Returns
    -------
    dict
        ``{"stem", "outputs": {fmt: path}, "meta_path", "metadata", "warnings"}``
        plus one top-level string key per saved format (e.g. ``result["png"]``).
    """
    stem = _normalise_stem(out_stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    fmt_list = _normalise_formats(formats)

    dpi_value = int(round(float(dpi)))
    if dpi_value <= 0:
        raise ValueError("dpi must be positive.")

    if svg_fonttype is None:
        resolved_svg_ft = str(mpl.rcParams.get("svg.fonttype", "path")).strip().lower()
    else:
        resolved_svg_ft = str(svg_fonttype).strip().lower()
    if resolved_svg_ft not in ("path", "none"):
        raise ValueError(f"svg_fonttype must be 'path' or 'none', got {resolved_svg_ft!r}.")

    width_in, height_in = (float(v) for v in fig.get_size_inches())
    width_mm = in_to_mm(width_in)
    height_mm = in_to_mm(height_in)
    width_px = int(round(width_in * dpi_value))
    height_px = int(round(height_in * dpi_value))

    # Diagnostics before saving (also triggers a canvas draw).
    clipping_warnings = check_text_clipping(fig)

    outputs: dict[str, Path] = {}
    inkscape_used = False
    inkscape_error: Optional[str] = None
    inkscape_exe = shutil.which("inkscape") if use_inkscape else None
    temp_svg: Optional[Path] = None

    rc_override = {
        "svg.fonttype": resolved_svg_ft,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }

    def _save_svg(path: Path) -> None:
        fig.savefig(str(path), format="svg", dpi=dpi_value)

    def _save_pdf_mpl(path: Path) -> None:
        fig.savefig(str(path), format="pdf", dpi=dpi_value)

    try:
        with mpl.rc_context(rc_override):
            # SVG first so Inkscape can reuse it for the PDF conversion.
            if "svg" in fmt_list:
                svg_path = stem.parent / f"{stem.name}.svg"
                _save_svg(svg_path)
                outputs["svg"] = svg_path

            for fmt in fmt_list:
                if fmt == "svg":
                    continue
                if fmt == "pdf":
                    pdf_path = stem.parent / f"{stem.name}.pdf"
                    if use_inkscape and inkscape_exe:
                        svg_for_pdf: Optional[Path] = outputs.get("svg")
                        try:
                            if svg_for_pdf is None:
                                temp_svg = (
                                    stem.parent
                                    / f".{stem.name}.{uuid.uuid4().hex[:8]}.inkscape-tmp.svg"
                                )
                                _save_svg(temp_svg)
                                svg_for_pdf = temp_svg
                            proc = subprocess.run(
                                [
                                    inkscape_exe,
                                    str(svg_for_pdf),
                                    f"--export-filename={pdf_path}",
                                ],
                                capture_output=True,
                                text=True,
                                timeout=180,
                                check=False,
                            )
                            if proc.returncode == 0 and pdf_path.is_file() and pdf_path.stat().st_size > 0:
                                inkscape_used = True
                            else:
                                inkscape_error = (
                                    f"Inkscape exited with code {proc.returncode}: "
                                    f"{(proc.stderr or proc.stdout or '').strip()[:300]}"
                                )
                        except Exception as exc:
                            inkscape_error = f"{type(exc).__name__}: {exc}"
                        if not inkscape_used:
                            if temp_svg is not None and svg_for_pdf == temp_svg:
                                try:
                                    pdf_path.unlink(missing_ok=True)
                                except OSError:
                                    pass
                            _save_pdf_mpl(pdf_path)
                    else:
                        _save_pdf_mpl(pdf_path)
                    outputs["pdf"] = pdf_path
                elif fmt == "png":
                    png_path = stem.parent / f"{stem.name}.png"
                    fig.savefig(str(png_path), format="png", dpi=dpi_value)
                    outputs["png"] = png_path
                elif fmt == "eps":
                    eps_path = stem.parent / f"{stem.name}.eps"
                    fig.savefig(str(eps_path), format="eps", dpi=dpi_value)
                    outputs["eps"] = eps_path
                elif fmt == "tiff":
                    tiff_path = stem.parent / f"{stem.name}.tiff"
                    try:
                        fig.savefig(
                            str(tiff_path),
                            format="tiff",
                            dpi=dpi_value,
                            pil_kwargs={"compression": "tiff_lzw"},
                        )
                    except (TypeError, ValueError):
                        fig.savefig(str(tiff_path), format="tiff", dpi=dpi_value)
                    outputs["tiff"] = tiff_path
    finally:
        if temp_svg is not None:
            try:
                temp_svg.unlink(missing_ok=True)
            except OSError:
                pass
        if close:
            plt.close(fig)

    # Preserve requested format order in the outputs mapping.
    outputs = {fmt: outputs[fmt] for fmt in fmt_list if fmt in outputs}
    outputs_str = {fmt: str(p.resolve()) for fmt, p in outputs.items()}

    # Provenance -------------------------------------------------------------
    data_paths: list[Union[str, Path]] = []
    if data_files is not None:
        if isinstance(data_files, (str, Path)):
            data_paths = [data_files]
        else:
            data_paths = list(data_files)
    data_records = [_file_record(p) for p in data_paths]
    script_record = _file_record(script_path) if script_path is not None else None
    try:
        import scifig

        scifig_version = getattr(scifig, "__version__", "2.0.0")
    except Exception:  # pragma: no cover
        scifig_version = "2.0.0"

    timestamp_utc = (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    output_hashes = {fmt: sha256_file(p) for fmt, p in outputs.items()}

    # Do not attribute a demo generator or random seed to a caller's CSV.
    if script_path and Path(script_path).resolve().is_relative_to(TEMPLATES_DIR):
        extra_meta = dict(extra_meta or {})
        if any(not Path(p).resolve().is_relative_to(TEMPLATES_DIR) for p in data_paths):
            for key in ("random_seed", "data_seed", "data_note", "note", "simulated_data", "synthetic_data"):
                extra_meta.pop(key, None)
            extra_meta["data_provenance"] = "user-supplied (unverified)"
        elif any(Path(p).suffix.lower() == ".csv" for p in data_paths):
            extra_meta["synthetic_data"] = True
        else:
            extra_meta["data_provenance"] = "illustrative schematic"

    metadata: dict[str, Any] = {
        "schema": "scifig.export_meta/2.0",
        "scifig_version": scifig_version,
        "timestamp_utc": timestamp_utc,
        "stem": stem.name,
        "formats": fmt_list,
        "dpi": dpi_value,
        "width_mm": round(width_mm, 3),
        "height_mm": round(height_mm, 3),
        "width_px": width_px,
        "height_px": height_px,
        "dimensions": {
            "width_mm": round(width_mm, 3),
            "height_mm": round(height_mm, 3),
            "width_in": round(width_in, 4),
            "height_in": round(height_in, 4),
            "width_px": width_px,
            "height_px": height_px,
            "dpi": dpi_value,
        },
        "matplotlib_version": mpl.__version__,
        "numpy_version": np.__version__,
        "python_version": platform.python_version(),
        "versions": {
            "scifig": scifig_version,
            "matplotlib": mpl.__version__,
            "numpy": np.__version__,
            "python": platform.python_version(),
        },
        "font_family": _font_family_list(),
        "mathtext_fontset": mpl.rcParams.get("mathtext.fontset"),
        "svg_fonttype": resolved_svg_ft,
        "style_name": style_name,
        "outputs": {fmt: path.name for fmt, path in outputs.items()},
        "output_sha256": output_hashes,
        "sha256": {
            "outputs": output_hashes,
            "script": script_record,
            "data_files": data_records,
        },
        "script_sha256": script_record["sha256"] if script_record else None,
        "data_sha256": {rec["path"]: rec["sha256"] for rec in data_records},
        "inkscape_pdf": inkscape_used,
        "inkscape_requested": bool(use_inkscape),
        "inkscape_error": inkscape_error,
        "clipping_warnings": clipping_warnings,
        "extra": extra_meta if isinstance(extra_meta, dict) else ({} if extra_meta is None else {"value": extra_meta}),
    }

    meta_path = stem.parent / f"{stem.name}.meta.json"
    with open(meta_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(metadata, fh, indent=2, ensure_ascii=False, default=_json_default)
        fh.write("\n")

    result: dict[str, Any] = {
        "stem": str(stem),
        "outputs": outputs_str,
        "meta_path": str(meta_path.resolve()),
        "metadata": metadata,
        "warnings": clipping_warnings,
    }
    result.update(outputs_str)
    return result


save_figure = export_figure
