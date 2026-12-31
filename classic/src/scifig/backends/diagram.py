"""Unified Scientific Schematic Dispatcher (:func:`build_diagram`).

Seamlessly compiles ``.d2``, ``.typ``, ``.svg``, ``.dot`` / ``.gv``, and
``.drawio`` / ``.dio`` schematic sources to publication-grade SVG (with
dual-track editable vs text-to-path outlined outputs), vector PDF (zero Type 3
fonts), 600 DPI PNG (with stamped ``pHYs`` DPI metadata), and SHA-256
provenance ``<stem>.meta.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

from .d2_backend import compile_d2, get_d2_version, locate_d2
from .svg_backend import (
    compile_svg,
    get_inkscape_version,
    locate_inkscape,
    resolve_venue_width_mm,
)
from .typst_backend import (
    compile_typst,
    get_typst_version,
    locate_typst,
    probe_typst_packages,
)

__all__ = [
    "locate_graphviz_dot",
    "get_graphviz_version",
    "locate_drawio",
    "get_drawio_version",
    "detect_schematic_toolchains",
    "build_diagram",
    "main",
]


# ---------------------------------------------------------------------------
# Graphviz & Draw.io CLI discovery (for .dot and .drawio routes)
# ---------------------------------------------------------------------------
def locate_graphviz_dot() -> Optional[Path]:
    """Locate Graphviz ``dot`` executable."""
    env_override = os.environ.get("SCIFIG_DOT", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override).resolve()

    which_exe = shutil.which("dot")
    if which_exe:
        return Path(which_exe).resolve()

    if os.name == "nt":
        for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
            base = Path(os.environ.get(env_key, r"C:\Program Files"))
            cand = base / "Graphviz" / "bin" / "dot.exe"
            if cand.is_file():
                return cand.resolve()
    return None


def get_graphviz_version(executable: Optional[Union[str, Path]] = None) -> Optional[str]:
    exe = Path(executable) if executable else locate_graphviz_dot()
    if exe is None or not exe.is_file():
        return None
    try:
        proc = subprocess.run(
            [str(exe), "-V"],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        out = (proc.stderr or proc.stdout or "").strip()
        return out.splitlines()[0].strip() if out else None
    except Exception:
        return None


def locate_drawio() -> Optional[Path]:
    """Locate Draw.io desktop CLI executable."""
    env_override = os.environ.get("SCIFIG_DRAWIO", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override).resolve()

    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        prog = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        prog_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        for cand in (
            local_app / "Programs" / "draw.io" / "draw.io.exe",
            prog / "draw.io" / "draw.io.exe",
            prog_x86 / "draw.io" / "draw.io.exe",
        ):
            if cand.is_file():
                return cand.resolve()

    for cmd in ("drawio", "draw.io"):
        found = shutil.which(cmd)
        if found:
            return Path(found).resolve()
    return None


def get_drawio_version(executable: Optional[Union[str, Path]] = None) -> Optional[str]:
    exe = Path(executable) if executable else locate_drawio()
    if exe is None or not exe.is_file():
        return None
    if os.name == "nt":
        # Inspect PE FileVersion via PowerShell without launching Electron GUI window
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"(Get-Item -LiteralPath '{exe}').VersionInfo.ProductVersion",
                ],
                capture_output=True,
                text=True,
                timeout=10,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            ver = (proc.stdout or "").strip()
            if ver:
                return f"draw.io {ver}"
        except Exception:
            pass
    return "installed"


def detect_schematic_toolchains() -> dict[str, dict[str, Any]]:
    """Probe all 5 vector schematic toolchains on the current host."""
    d2_p = locate_d2()
    typ_p = locate_typst()
    ink_p = locate_inkscape()
    dot_p = locate_graphviz_dot()
    dio_p = locate_drawio()
    return {
        "d2": {
            "available": d2_p is not None,
            "path": str(d2_p) if d2_p else None,
            "version": get_d2_version(d2_p) if d2_p else None,
        },
        "typst": {
            "available": typ_p is not None,
            "path": str(typ_p) if typ_p else None,
            "version": get_typst_version(typ_p) if typ_p else None,
            "packages": probe_typst_packages(),
        },
        "inkscape": {
            "available": ink_p is not None,
            "path": str(ink_p) if ink_p else None,
            "version": get_inkscape_version(ink_p) if ink_p else None,
        },
        "graphviz_dot": {
            "available": dot_p is not None,
            "path": str(dot_p) if dot_p else None,
            "version": get_graphviz_version(dot_p) if dot_p else None,
        },
        "drawio": {
            "available": dio_p is not None,
            "path": str(dio_p) if dio_p else None,
            "version": get_drawio_version(dio_p) if dio_p else None,
        },
    }


# ---------------------------------------------------------------------------
# Graphviz (.dot) & Draw.io (.drawio) bridges into shared dual-track SVG pipeline
# ---------------------------------------------------------------------------
def _compile_graphviz(
    source_path: Path,
    out_stem: Union[str, Path],
    *,
    layout: str = "dot",
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    svg_fonttype: str = "path",
    target_width_mm: Optional[float] = None,
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    dot_exe = locate_graphviz_dot()
    if dot_exe is None:
        raise RuntimeError("Graphviz 'dot' executable not found on this host.")
    dot_ver = get_graphviz_version(dot_exe)
    gv_engine = layout if layout in ("dot", "neato", "fdp", "sfdp", "twopi", "circo") else "dot"

    temp_dir = Path(tempfile.mkdtemp(prefix="scifig_dot_"))
    try:
        staged_svg = temp_dir / "graphviz.svg"
        proc = subprocess.run(
            [
                str(dot_exe),
                f"-K{gv_engine}",
                "-Tsvg",
                '-Nfontname=Arial, Microsoft YaHei',
                '-Efontname=Arial, Microsoft YaHei',
                '-Gfontname=Arial, Microsoft YaHei',
                str(source_path),
                "-o",
                str(staged_svg),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0 or not staged_svg.is_file() or staged_svg.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:400]
            raise RuntimeError(f"Graphviz compilation failed (exit {proc.returncode}): {detail}")

        resolved_w = resolve_venue_width_mm(venue, target_width_mm=target_width_mm)
        return compile_svg(
            staged_svg,
            out_stem=out_stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_w,
            source_origin_path=source_path,
            backend_name="graphviz",
            toolchain_extra={
                "graphviz_dot": str(dot_exe),
                "graphviz_engine": gv_engine,
                "versions": {"graphviz": dot_ver},
            },
            extra_meta=extra_meta,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _compile_drawio(
    source_path: Path,
    out_stem: Union[str, Path],
    *,
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    svg_fonttype: str = "path",
    target_width_mm: Optional[float] = None,
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    drawio_exe = locate_drawio()
    if drawio_exe is None:
        raise RuntimeError("Draw.io desktop CLI not found on this host.")
    drawio_ver = get_drawio_version(drawio_exe)

    temp_dir = Path(tempfile.mkdtemp(prefix="scifig_drawio_"))
    try:
        staged_svg = temp_dir / "drawio_export.svg"
        proc = subprocess.run(
            [
                str(drawio_exe),
                "--export",
                "--format",
                "svg",
                "--crop",
                "--output",
                str(staged_svg),
                str(source_path),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0 or not staged_svg.is_file() or staged_svg.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:400]
            raise RuntimeError(f"Draw.io CLI SVG export failed (exit {proc.returncode}): {detail}")

        resolved_w = resolve_venue_width_mm(venue, target_width_mm=target_width_mm)
        return compile_svg(
            staged_svg,
            out_stem=out_stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_w,
            source_origin_path=source_path,
            backend_name="drawio",
            toolchain_extra={
                "drawio": str(drawio_exe),
                "versions": {"drawio": drawio_ver},
            },
            extra_meta=extra_meta,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Unified Dispatcher
# ---------------------------------------------------------------------------
def build_diagram(
    source_path: Union[str, Path],
    out_stem: Optional[Union[str, Path]] = None,
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    layout: str = "elk",
    *,
    svg_fonttype: str = "path",
    column: Optional[Union[str, float]] = None,
    target_width_mm: Optional[float] = None,
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compile any scientific schematic source (``.d2``, ``.typ``, ``.drawio``, ``.dot``, ``.svg``).

    Parameters
    ----------
    source_path:
        Path to the schematic source file (``.d2``, ``.typ``, ``.drawio``,
        ``.dio``, ``.dot``, ``.gv``, or ``.svg``).
    out_stem:
        Destination file stem (without extension). Defaults to ``source_path``
        without extension.
    venue:
        Target journal/venue profile (``"chinese_academic"``, ``"nature"``,
        ``"ieee"``, ``"neurips"``, ``"acm"``, ``"science"``).
    formats:
        Iterable of output formats among ``("svg", "pdf", "png")``.
    dpi:
        Rasterization DPI for PNG output (default ``600``).
    dual_track:
        When ``True``, saves both ``<stem>.editable.svg`` (editable ``<text>``)
        and ``<stem>.outlined.svg`` (text-to-path contours) alongside ``<stem>.svg``.
    layout:
        Layout engine for ``.d2`` (``"elk"`` or ``"dagre"``) or ``.dot``
        (``"dot"``, ``"neato"``, ``"fdp"``).

    Returns
    -------
    dict
        ``{"stem", "backend", "outputs", "meta_path", "metadata", "warnings", ...}``
    """
    src = Path(source_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Schematic source file not found: {src}")

    stem = Path(out_stem).expanduser() if out_stem is not None else src.with_suffix("")
    ext = src.suffix.lower()

    resolved_width = (
        resolve_venue_width_mm(venue, column=column, target_width_mm=target_width_mm)
        if (target_width_mm is not None or column is not None)
        else None
    )

    if ext == ".d2":
        return compile_d2(
            src,
            out_stem=stem,
            layout=layout,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width,
            extra_meta=extra_meta,
        )
    if ext == ".typ":
        return compile_typst(
            src,
            out_stem=stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width,
            extra_meta=extra_meta,
        )
    if ext == ".svg":
        return compile_svg(
            src,
            out_stem=stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width,
            extra_meta=extra_meta,
        )
    if ext in (".dot", ".gv"):
        return _compile_graphviz(
            src,
            out_stem=stem,
            layout=layout,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width,
            extra_meta=extra_meta,
        )
    if ext in (".drawio", ".dio"):
        return _compile_drawio(
            src,
            out_stem=stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width,
            extra_meta=extra_meta,
        )

    raise ValueError(
        f"Unsupported schematic source extension {ext!r} for {src}. "
        "Supported: .d2, .typ, .svg, .dot, .gv, .drawio, .dio"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Standalone CLI entrypoint: ``python -m scifig.backends.diagram <source> -o <out_stem>``."""
    parser = argparse.ArgumentParser(
        prog="scifig-diagram",
        description="Compile scientific schematics (.d2, .typ, .svg, .dot, .drawio) to SVG/PDF/PNG.",
    )
    parser.add_argument("source", nargs="?", help="Input schematic file (.d2, .typ, .svg, .dot, .drawio)")
    parser.add_argument("-o", "--out", dest="out_stem", default=None, help="Output path stem")
    parser.add_argument("--venue", default="chinese_academic", help="Venue profile (default: chinese_academic)")
    parser.add_argument("--formats", default="svg,pdf,png", help="Comma-separated formats (default: svg,pdf,png)")
    parser.add_argument("--dpi", type=int, default=600, help="PNG DPI (default: 600)")
    parser.add_argument("--layout", default="elk", help="D2/Graphviz layout engine (default: elk)")
    parser.add_argument("--no-dual-track", action="store_true", help="Disable dual-track editable+outlined SVG")
    parser.add_argument("--doctor", action="store_true", help="Print detected schematic toolchains as JSON")
    args = parser.parse_args(argv)

    if args.doctor:
        print(json.dumps(detect_schematic_toolchains(), indent=2, ensure_ascii=False))
        return 0
    if not args.source:
        parser.error("source path is required unless --doctor is set.")

    fmts = [f.strip() for f in str(args.formats).split(",") if f.strip()]
    res = build_diagram(
        args.source,
        out_stem=args.out_stem,
        venue=args.venue,
        formats=fmts,
        dpi=args.dpi,
        dual_track=not args.no_dual_track,
        layout=args.layout,
    )
    print(json.dumps({"stem": res["stem"], "backend": res["backend"], "outputs": res["outputs"], "meta_path": res["meta_path"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
