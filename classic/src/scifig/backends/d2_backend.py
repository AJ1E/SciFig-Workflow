"""Route A — D2 Declarative Architecture & Distributed Pipeline Backend.

Compiles ``.d2`` specifications (system architectures, Spark/distributed DAGs,
federated topologies, module interaction graphs) via ``d2.exe`` (`elk` or
`dagre` layout), normalizes typography & physical venue dimensions so Chinese
(`Microsoft YaHei`) and Latin (`Arial` / `DejaVu Sans`) render without fallback
artifacts, and exports dual-track editable + outlined SVG, vector PDF, 600 DPI
PNG, and ``<stem>.meta.json``.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

from .svg_backend import compile_svg, resolve_venue_width_mm

__all__ = [
    "locate_d2",
    "get_d2_version",
    "compile_d2",
]

_VALID_LAYOUTS = ("elk", "dagre", "tala")


# ---------------------------------------------------------------------------
# D2 CLI auto-discovery
# ---------------------------------------------------------------------------
def locate_d2() -> Optional[Path]:
    """Auto-locate ``d2.exe`` even when the active shell ``PATH`` has not refreshed."""
    env_override = os.environ.get("SCIFIG_D2", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override).resolve()

    candidates: list[Path] = []
    if os.name == "nt":
        prog = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        prog_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        user_home = Path.home()
        candidates.extend(
            [
                prog / "D2" / "d2.exe",
                prog / "D2" / "bin" / "d2.exe",
                prog_x86 / "D2" / "d2.exe",
                local_app / "Programs" / "D2" / "d2.exe",
                local_app / "Microsoft" / "WinGet" / "Links" / "d2.exe",
                user_home / "scoop" / "shims" / "d2.exe",
            ]
        )
        if (local_app / "Microsoft" / "WinGet" / "Packages").is_dir():
            candidates.extend(
                sorted((local_app / "Microsoft" / "WinGet" / "Packages").glob("Terrastruct.D2*/**/d2.exe"))
            )

    for cand in candidates:
        if cand.is_file():
            return cand.resolve()

    which_exe = shutil.which("d2")
    if which_exe:
        return Path(which_exe).resolve()
    return None


def get_d2_version(executable: Optional[Union[str, Path]] = None) -> Optional[str]:
    """Return the version string reported by ``d2 --version`` (e.g. ``v0.12.1``)."""
    exe = Path(executable) if executable else locate_d2()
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


# ---------------------------------------------------------------------------
# D2 SVG Typography & Outer Geometry Normalization
# ---------------------------------------------------------------------------
def _font_stack_for_venue(venue: str) -> str:
    v = str(venue).strip().lower()
    if v in ("ieee", "ieee_inspired", "acm", "acm_inspired"):
        return '"Times New Roman", "DejaVu Serif", "Microsoft YaHei", "SimSun", serif'
    return '"Arial", "DejaVu Sans", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'


def _normalize_d2_svg(raw_svg_text: str, venue: str, target_width_mm: float) -> str:
    """Normalize D2 SVG font-family CSS and outer physical width/height attributes.

    D2 embeds subsetted WOFF2 ``@font-face`` data URIs without a CJK fallback
    family, which causes desktop renderers like Inkscape to fall back to
    ``MS-Gothic`` on Chinese text. Injecting the explicit SciFig Latin + CJK
    font stack guarantees crisp ``Arial`` / ``Microsoft YaHei`` rendering in
    both editable SVG, outlined path SVG, and vector PDF.
    """
    font_stack = _font_stack_for_venue(venue)
    mono_stack = '"Consolas", "DejaVu Sans Mono", "Microsoft YaHei", monospace'

    # Strip embedded WOFF2 @font-face blocks that Inkscape ignores anyway and replace
    # D2's synthetic font-family tokens with explicit publication font stacks.
    cleaned = re.sub(r"@font-face\s*\{[^}]*\}", "", raw_svg_text)
    cleaned = re.sub(
        r"font-family\s*:\s*d2-[0-9]+-font-bold",
        f"font-family:{font_stack};font-weight:bold",
        cleaned,
    )
    cleaned = re.sub(
        r"font-family\s*:\s*d2-[0-9]+-font-italic",
        f"font-family:{font_stack};font-style:italic",
        cleaned,
    )
    cleaned = re.sub(
        r"font-family\s*:\s*d2-[0-9]+-font-semibold",
        f"font-family:{font_stack};font-weight:600",
        cleaned,
    )
    cleaned = re.sub(
        r"font-family\s*:\s*d2-[0-9]+-font-mono",
        f"font-family:{mono_stack}",
        cleaned,
    )
    cleaned = re.sub(
        r"font-family\s*:\s*d2-[0-9]+-font-[a-zA-Z0-9_-]+",
        f"font-family:{font_stack}",
        cleaned,
    )

    # Extract outer viewBox dimensions so we can attach explicit physical mm size
    m = re.search(r'<svg\b[^>]*\bviewBox="([^"]+)"', cleaned)
    if m:
        parts = [float(x) for x in re.split(r"[,\s]+", m.group(1).strip()) if x]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            vb_w, vb_h = parts[2], parts[3]
            h_mm = target_width_mm * (vb_h / vb_w)
            # Inject width/height into the outer <svg ...> opening tag if absent
            first_tag_end = cleaned.find(">", m.start())
            outer_tag = cleaned[m.start() : first_tag_end + 1]
            if 'width="' not in outer_tag:
                patched_tag = outer_tag[:-1] + f' width="{target_width_mm:.3f}mm" height="{h_mm:.3f}mm">'
                cleaned = cleaned[: m.start()] + patched_tag + cleaned[first_tag_end + 1 :]
    return cleaned


# ---------------------------------------------------------------------------
# Public Route A Compiler
# ---------------------------------------------------------------------------
def compile_d2(
    source: Union[str, Path],
    out_stem: Optional[Union[str, Path]] = None,
    *,
    layout: str = "elk",
    theme: int = 0,
    pad: int = 24,
    sketch: bool = False,
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    svg_fonttype: str = "path",
    target_width_mm: Optional[float] = None,
    extra_args: Sequence[str] = (),
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compile a ``.d2`` file (or inline D2 string) into SVG, PDF, PNG & ``.meta.json``."""
    d2_exe = locate_d2()
    if d2_exe is None:
        raise RuntimeError(
            "D2 executable not found. Install D2 on PATH or set SCIFIG_D2."
        )
    d2_ver = get_d2_version(d2_exe)

    layout_key = str(layout or "elk").strip().lower()
    if layout_key not in _VALID_LAYOUTS:
        raise ValueError(f"Unsupported D2 layout {layout!r}; expected one of {_VALID_LAYOUTS}.")

    temp_dir = Path(tempfile.mkdtemp(prefix="scifig_d2_"))
    try:
        src_str = str(source)
        maybe_path = Path(src_str).expanduser() if "\n" not in src_str and len(src_str) < 400 else None
        origin_path: Optional[Path] = None

        if maybe_path is not None and maybe_path.is_file():
            d2_input = maybe_path.resolve()
            origin_path = d2_input
            if out_stem is None:
                out_stem = d2_input.with_suffix("")
        else:
            if out_stem is None:
                raise ValueError("out_stem is required when compiling inline D2 code.")
            d2_input = temp_dir / "inline_diagram.d2"
            d2_input.write_text(src_str, encoding="utf-8")

        raw_svg = temp_dir / "d2_raw.svg"
        cmd = [
            str(d2_exe),
            f"--layout={layout_key}",
            f"--theme={int(theme)}",
            f"--pad={int(pad)}",
        ]
        if sketch:
            cmd.append("--sketch")
        cmd.extend(str(a) for a in extra_args)
        cmd.extend([str(d2_input), str(raw_svg)])

        env = os.environ.copy()
        env.setdefault("D2_LAYOUT", layout_key)

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
        )
        if proc.returncode != 0 or not raw_svg.is_file() or raw_svg.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:500]
            raise RuntimeError(f"d2 compilation failed (exit {proc.returncode}): {detail}")

        resolved_width_mm = resolve_venue_width_mm(venue, target_width_mm=target_width_mm)
        normalized_svg_text = _normalize_d2_svg(
            raw_svg.read_text(encoding="utf-8"),
            venue=venue,
            target_width_mm=resolved_width_mm,
        )
        normalized_svg_path = temp_dir / "d2_normalized.svg"
        normalized_svg_path.write_text(normalized_svg_text, encoding="utf-8")

        merged_extra = {"d2_layout": layout_key, "d2_theme": int(theme), "d2_pad": int(pad)}
        if isinstance(extra_meta, dict):
            merged_extra.update(extra_meta)

        return compile_svg(
            normalized_svg_path,
            out_stem=out_stem,
            venue=venue,
            formats=formats,
            dpi=dpi,
            dual_track=dual_track,
            svg_fonttype=svg_fonttype,
            target_width_mm=resolved_width_mm,
            source_origin_path=origin_path,
            backend_name="d2",
            toolchain_extra={
                "d2": str(d2_exe),
                "d2_layout": layout_key,
                "versions": {"d2": d2_ver},
            },
            extra_meta=merged_extra,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
