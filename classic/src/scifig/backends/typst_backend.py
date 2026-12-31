"""Compile user-supplied Typst source. External fonts and packages are separate dependencies."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import matplotlib

from ..paths import ASSETS_DIR, PROJECT_ROOT
from .svg_backend import (
    _normalise_formats,
    _normalise_stem,
    ensure_svg_physical_size,
    stamp_png_dpi,
    write_diagram_metadata,
)

__all__ = [
    "CETZ_LIB_DIR",
    "locate_typst",
    "get_typst_version",
    "get_typst_font_paths",
    "probe_typst_packages",
    "compile_typst",
]

CETZ_LIB_DIR: Path = ASSETS_DIR / "cetz_lib"


# ---------------------------------------------------------------------------
# Typst CLI & Font / Package Discovery
# ---------------------------------------------------------------------------
def locate_typst() -> Optional[Path]:
    """Auto-locate ``typst.exe`` across PATH, WinGet Links, WinGet Packages, Cargo, and Scoop."""
    env_override = os.environ.get("SCIFIG_TYPST", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override).resolve()

    which_exe = shutil.which("typst")
    if which_exe:
        return Path(which_exe).resolve()

    candidates: list[Path] = []
    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        prog = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        user_home = Path.home()
        candidates.append(local_app / "Microsoft" / "WinGet" / "Links" / "typst.exe")
        pkgs_dir = local_app / "Microsoft" / "WinGet" / "Packages"
        if pkgs_dir.is_dir():
            candidates.extend(sorted(pkgs_dir.glob("Typst.Typst*/**/typst.exe"), reverse=True))
        candidates.extend(
            [
                prog / "Typst" / "typst.exe",
                user_home / ".cargo" / "bin" / "typst.exe",
                user_home / "scoop" / "shims" / "typst.exe",
            ]
        )

    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def get_typst_version(executable: Optional[Union[str, Path]] = None) -> Optional[str]:
    """Return the version string reported by ``typst --version``."""
    exe = Path(executable) if executable else locate_typst()
    if exe is None or not exe.is_file():
        return None
    try:
        proc = subprocess.run(
            [str(exe), "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        return out.splitlines()[0].strip() if out else None
    except Exception:
        return None


def get_typst_font_paths(extra_font_paths: Optional[Sequence[Union[str, Path]]] = None) -> list[Path]:
    """Collect extra scientific font directories (including Matplotlib's ``DejaVu Sans`` TTFs)."""
    dirs: list[Path] = []
    try:
        mpl_ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        if mpl_ttf.is_dir():
            dirs.append(mpl_ttf.resolve())
    except Exception:
        pass
    assets_fonts = ASSETS_DIR / "fonts"
    if assets_fonts.is_dir():
        dirs.append(assets_fonts.resolve())
    for p in extra_font_paths or ():
        pp = Path(p).expanduser()
        if pp.is_dir() and pp.resolve() not in dirs:
            dirs.append(pp.resolve())
    return dirs


def probe_typst_packages() -> dict[str, Any]:
    """Inspect local Typst ``@preview`` package cache and offline ``scifig_diagrams.typ``."""
    cache_roots: list[Path] = []
    if os.name == "nt":
        for env_key in ("LOCALAPPDATA", "APPDATA"):
            val = os.environ.get(env_key, "")
            if val:
                cache_roots.append(Path(val) / "typst" / "packages" / "preview")
    else:
        xdg = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
        cache_roots.append(Path(xdg) / "typst" / "packages" / "preview")
        cache_roots.append(Path.home() / "Library" / "Caches" / "typst" / "packages" / "preview")

    def _has_pkg(pkg: str, ver: str) -> Optional[str]:
        for root in cache_roots:
            cand = root / pkg / ver / "typst.toml"
            if cand.is_file():
                return str(cand.parent.resolve())
        return None

    offline_lib = CETZ_LIB_DIR / "scifig_diagrams.typ"
    cetz_wrapper = CETZ_LIB_DIR / "cetz_scifig.typ"
    return {
        "cetz_0_5_3_cached": _has_pkg("cetz", "0.5.3"),
        "lilaq_0_7_0_cached": _has_pkg("lilaq", "0.7.0"),
        "offline_scifig_diagrams": str(offline_lib.resolve()) if offline_lib.is_file() else None,
        "cetz_scifig_wrapper": str(cetz_wrapper.resolve()) if cetz_wrapper.is_file() else None,
    }


def _resolve_typst_root(input_file: Path, explicit_root: Optional[Union[str, Path]]) -> Optional[Path]:
    if explicit_root is not None:
        return Path(explicit_root).expanduser().resolve()
    try:
        input_file.resolve().relative_to(PROJECT_ROOT.resolve())
        return PROJECT_ROOT.resolve()
    except ValueError:
        return input_file.resolve().parent


def _export_editable_svg_from_pdf(pdf_path: Path, editable_svg_path: Path) -> tuple[float, float]:
    """Generate an editable ``<text>`` SVG from Typst's vector PDF via PyMuPDF."""
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    try:
        page = doc[0]
        w_mm = float(page.rect.width) * 25.4 / 72.0
        h_mm = float(page.rect.height) * 25.4 / 72.0
        svg_xml = page.get_svg_image(text_as_path=False)
        editable_svg_path.write_text(svg_xml, encoding="utf-8")
    finally:
        doc.close()
    return ensure_svg_physical_size(editable_svg_path, target_width_mm=w_mm)


# ---------------------------------------------------------------------------
# Public Route B Compiler
# ---------------------------------------------------------------------------
def compile_typst(
    source: Union[str, Path],
    out_stem: Optional[Union[str, Path]] = None,
    *,
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    svg_fonttype: str = "path",
    target_width_mm: Optional[float] = None,
    root_dir: Optional[Union[str, Path]] = None,
    font_paths: Optional[Sequence[Union[str, Path]]] = None,
    inputs: Optional[Mapping[str, str]] = None,
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compile a ``.typ`` schematic (or inline Typst source) to SVG, PDF, PNG & ``.meta.json``."""
    typst_exe = locate_typst()
    if typst_exe is None:
        raise RuntimeError(
            "Typst executable not found. Install Typst 0.15+ (winget install Typst.Typst) or set SCIFIG_TYPST."
        )
    typst_ver = get_typst_version(typst_exe)
    fmt_list = _normalise_formats(formats)
    resolved_ft = str(svg_fonttype).strip().lower()
    if resolved_ft not in ("path", "none"):
        raise ValueError(f"svg_fonttype must be 'path' or 'none', got {svg_fonttype!r}.")
    dpi_val = int(round(float(dpi)))
    if dpi_val <= 0:
        raise ValueError("dpi must be positive.")

    temp_dir = Path(tempfile.mkdtemp(prefix="scifig_typst_"))
    warnings_list: list[str] = []
    try:
        src_str = str(source)
        maybe_path = Path(src_str).expanduser() if "\n" not in src_str and len(src_str) < 400 else None
        origin_path: Optional[Path] = None

        if maybe_path is not None and maybe_path.is_file():
            typ_input = maybe_path.resolve()
            origin_path = typ_input
            if out_stem is None:
                out_stem = typ_input.with_suffix("")
            effective_root = _resolve_typst_root(typ_input, root_dir)
        else:
            if out_stem is None:
                raise ValueError("out_stem is required when compiling inline Typst code.")
            # Stage inline code next to a copy of cetz_lib so local imports always work offline
            if CETZ_LIB_DIR.is_dir():
                shutil.copytree(CETZ_LIB_DIR, temp_dir / "cetz_lib", dirs_exist_ok=True)
                for f in CETZ_LIB_DIR.glob("*.typ"):
                    shutil.copy2(f, temp_dir / f.name)
            typ_input = temp_dir / "inline_schematic.typ"
            typ_input.write_text(src_str, encoding="utf-8")
            effective_root = Path(root_dir).resolve() if root_dir else temp_dir

        stem = _normalise_stem(out_stem)  # type: ignore[arg-type]
        stem.parent.mkdir(parents=True, exist_ok=True)

        resolved_fonts = get_typst_font_paths(font_paths)
        font_path_arg = os.pathsep.join(str(p) for p in resolved_fonts) if resolved_fonts else None

        def _run_typst(out_file: Path, extra_flags: Sequence[str] = ()) -> None:
            cmd = [str(typst_exe), "compile"]
            if effective_root is not None:
                cmd.extend(["--root", str(effective_root)])
            if font_path_arg:
                cmd.extend(["--font-path", font_path_arg])
            for k, v in (inputs or {}).items():
                cmd.append(f"--input={k}={v}")
            cmd.extend(["--pages", "1"])
            cmd.extend(extra_flags)
            cmd.extend([str(typ_input), str(out_file)])

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=180,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            stderr_msg = (proc.stderr or "").strip()
            if proc.returncode != 0 or not out_file.is_file() or out_file.stat().st_size == 0:
                hint = ""
                if "@preview/" in stderr_msg and "download" in stderr_msg.lower():
                    hint = (
                        f" (Offline tip: import '{CETZ_LIB_DIR / 'scifig_diagrams.typ'}' "
                        "for 100% air-gapped pure-Typst scientific schematics.)"
                    )
                raise RuntimeError(
                    f"Typst compile failed (exit {proc.returncode}): {stderr_msg[:500]}{hint}"
                )
            for line in stderr_msg.splitlines():
                if "warning:" in line.lower() and line.strip() not in warnings_list:
                    warnings_list.append(line.strip())

        outputs: dict[str, Path] = {}
        staged_pdf = temp_dir / "compiled.pdf"
        _run_typst(staged_pdf)

        # Inspect physical dimensions from Typst's vector PDF
        try:
            import pymupdf as fitz
        except ImportError:  # pragma: no cover
            import fitz  # type: ignore
        doc = fitz.open(str(staged_pdf))
        try:
            rect = doc[0].rect
            natural_w_mm = float(rect.width) * 25.4 / 72.0
            natural_h_mm = float(rect.height) * 25.4 / 72.0
        finally:
            doc.close()

        w_mm = float(target_width_mm) if target_width_mm and target_width_mm > 0 else natural_w_mm
        h_mm = w_mm * (natural_h_mm / natural_w_mm) if natural_w_mm > 0 else natural_h_mm
        w_px = int(round((w_mm / 25.4) * dpi_val))
        h_px = int(round((h_mm / 25.4) * dpi_val))

        if "pdf" in fmt_list:
            pdf_out = stem.with_suffix(".pdf")
            shutil.copy2(staged_pdf, pdf_out)
            outputs["pdf"] = pdf_out

        if "svg" in fmt_list:
            svg_primary = stem.with_suffix(".svg")
            staged_outlined_svg = temp_dir / "compiled_outlined.svg"
            _run_typst(staged_outlined_svg)
            ensure_svg_physical_size(staged_outlined_svg, target_width_mm=w_mm)

            if dual_track:
                outlined_out = stem.parent / f"{stem.name}.outlined.svg"
                editable_out = stem.parent / f"{stem.name}.editable.svg"
                shutil.copy2(staged_outlined_svg, outlined_out)
                _export_editable_svg_from_pdf(staged_pdf, editable_out)
                if target_width_mm and target_width_mm > 0:
                    ensure_svg_physical_size(editable_out, target_width_mm=w_mm)
                shutil.copy2(outlined_out if resolved_ft == "path" else editable_out, svg_primary)
                outputs["svg"] = svg_primary
                outputs["svg_editable"] = editable_out
                outputs["svg_outlined"] = outlined_out
            else:
                if resolved_ft == "path":
                    shutil.copy2(staged_outlined_svg, svg_primary)
                else:
                    _export_editable_svg_from_pdf(staged_pdf, svg_primary)
                    if target_width_mm and target_width_mm > 0:
                        ensure_svg_physical_size(svg_primary, target_width_mm=w_mm)
                outputs["svg"] = svg_primary

        if "png" in fmt_list:
            png_out = stem.with_suffix(".png")
            # Scale PPI if caller requested target_width_mm differing from natural Typst page width
            scale_ratio = (w_mm / natural_w_mm) if natural_w_mm > 0 else 1.0
            render_ppi = max(72, int(round(dpi_val * scale_ratio)))
            _run_typst(png_out, extra_flags=["--ppi", str(render_ppi)])
            w_px, h_px = stamp_png_dpi(png_out, dpi_val)
            outputs["png"] = png_out

        pkg_status = probe_typst_packages()
        toolchain_info: dict[str, Any] = {
            "typst": str(typst_exe),
            "font_paths": [str(p) for p in resolved_fonts],
            "packages": pkg_status,
            "versions": {"typst": typst_ver},
        }

        meta_path, metadata = write_diagram_metadata(
            stem=stem,
            backend="typst",
            venue=venue,
            formats=fmt_list,
            dpi=dpi_val,
            dual_track=dual_track,
            svg_fonttype=resolved_ft,
            width_mm=w_mm,
            height_mm=h_mm,
            width_px=w_px,
            height_px=h_px,
            outputs=outputs,
            source_path=origin_path,
            toolchain=toolchain_info,
            extra_meta=extra_meta,
            warnings=warnings_list,
        )

        outputs_str = {k: str(v.resolve()) for k, v in outputs.items()}
        result: dict[str, Any] = {
            "stem": str(stem),
            "backend": "typst",
            "outputs": outputs_str,
            "meta_path": str(meta_path.resolve()),
            "metadata": metadata,
            "warnings": warnings_list,
        }
        result.update(outputs_str)
        return result
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
