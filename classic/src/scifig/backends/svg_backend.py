"""Compose SVG diagrams. Inkscape and any custom SVG primitives are supplied by the user."""

from __future__ import annotations

import copy
import os
import platform
import re
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Tuple, Union

from PIL import Image
import svgwrite

from ..export import sha256_file
from ..layout import get_journal_spec
from ..paths import ASSETS_DIR, PROJECT_ROOT, load_yaml_file

__all__ = [
    "PRIMITIVES_DIR",
    "locate_inkscape",
    "get_inkscape_version",
    "list_svg_primitives",
    "get_svg_primitive",
    "SchematicCanvas",
    "compile_svg",
    "resolve_venue_width_mm",
    "write_diagram_metadata",
    "render_pdf_to_png",
]

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

PRIMITIVES_DIR: Path = ASSETS_DIR / "svg_primitives"
_SUPPORTED_FORMATS = ("svg", "pdf", "png")
_STRIP_SUFFIXES = {".svg", ".pdf", ".png", ".d2", ".typ", ".dot", ".gv", ".drawio", ".dio"}


# ---------------------------------------------------------------------------
# Inkscape CLI auto-discovery
# ---------------------------------------------------------------------------
def locate_inkscape() -> Optional[Path]:
    """Locate the Inkscape CLI executable on Windows, macOS, or Linux."""
    env_override = os.environ.get("SCIFIG_INKSCAPE", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override).resolve()

    # Prefer inkscape.com on Windows for synchronous console stdout/stderr
    candidates: list[Path] = []
    if os.name == "nt":
        prog = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        prog_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        for base in (prog, prog_x86, local_app / "Programs"):
            candidates.append(base / "Inkscape" / "bin" / "inkscape.com")
            candidates.append(base / "Inkscape" / "bin" / "inkscape.exe")
            candidates.append(base / "Inkscape" / "inkscape.exe")

    for cand in candidates:
        if cand.is_file():
            return cand.resolve()

    which_com = shutil.which("inkscape.com") if os.name == "nt" else None
    if which_com:
        return Path(which_com).resolve()
    which_exe = shutil.which("inkscape")
    if which_exe:
        return Path(which_exe).resolve()
    return None


def get_inkscape_version(executable: Optional[Union[str, Path]] = None) -> Optional[str]:
    """Return the version string reported by ``inkscape --version``."""
    exe = Path(executable) if executable else locate_inkscape()
    if exe is None or not exe.is_file():
        return None
    try:
        proc = subprocess.run(
            [str(exe), "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        return out.splitlines()[0].strip() if out else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Venue width & physical dimension helpers
# ---------------------------------------------------------------------------
def resolve_venue_width_mm(
    venue: str = "chinese_academic",
    column: Optional[Union[str, float]] = None,
    target_width_mm: Optional[float] = None,
) -> float:
    """Resolve target schematic width in millimetres from venue specification."""
    if target_width_mm is not None and float(target_width_mm) > 0:
        return float(target_width_mm)
    if isinstance(column, (int, float)) and not isinstance(column, bool) and float(column) > 0:
        return float(column)

    venue_map_aliases = {
        "chinese": "chinese_academic",
        "zh": "chinese_academic",
        "nature_inspired": "nature",
        "ieee_inspired": "ieee",
        "neurips_inspired": "neurips",
        "acm_inspired": "acm",
        "science_inspired": "science",
    }
    key = venue_map_aliases.get(str(venue).strip().lower(), str(venue).strip().lower())
    try:
        spec = get_journal_spec(key)
    except Exception:
        spec = {}

    widths = spec.get("widths_mm") if isinstance(spec.get("widths_mm"), dict) else {}
    col_key = str(column or "").strip().lower()
    if col_key in ("single", "col1", "one_column") and isinstance(widths.get("single"), (int, float)):
        return float(widths["single"])
    if col_key in ("double", "wide", "full", "col2") and isinstance(widths.get("double"), (int, float)):
        return float(widths["double"])

    # Schematics typically span full standard/double column width unless specified
    for pref in ("standard", "double", "wide", "one_half", "single"):
        val = widths.get(pref)
        if isinstance(val, (int, float)) and float(val) > 0:
            return float(val)
    return 140.0


def _parse_svg_length_mm(val: Optional[str]) -> Optional[float]:
    if not val:
        return None
    m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)\s*$", str(val))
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
    f = factors.get(unit)
    return (num * f) if f is not None and num > 0 else None


def _parse_viewbox(vb: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    if not vb:
        return None
    try:
        parts = [float(x) for x in re.split(r"[,\s]+", vb.strip()) if x]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return parts[0], parts[1], parts[2], parts[3]
    except ValueError:
        return None
    return None


def ensure_svg_physical_size(
    svg_path: Path,
    target_width_mm: Optional[float] = None,
) -> Tuple[float, float]:
    """Ensure ``svg_path`` has a valid ``viewBox`` and physical ``width``/``height`` in mm.

    Returns ``(width_mm, height_mm)``.
    """
    tree = ET.parse(svg_path)
    root = tree.getroot()
    vb = _parse_viewbox(root.attrib.get("viewBox") or root.attrib.get("viewbox"))
    w_mm = _parse_svg_length_mm(root.attrib.get("width"))
    h_mm = _parse_svg_length_mm(root.attrib.get("height"))

    if vb is not None:
        _, _, vb_w, vb_h = vb
        aspect = vb_h / vb_w if vb_w > 0 else 0.62
        if target_width_mm is not None and target_width_mm > 0:
            w_mm = float(target_width_mm)
            h_mm = w_mm * aspect
        elif w_mm is None or h_mm is None:
            w_mm = vb_w * (25.4 / 96.0)
            h_mm = vb_h * (25.4 / 96.0)
    else:
        w_mm = float(target_width_mm or w_mm or 140.0)
        h_mm = float(h_mm or (w_mm * 0.62))
        vb_w = round(w_mm * 96.0 / 25.4, 3)
        vb_h = round(h_mm * 96.0 / 25.4, 3)
        root.set("viewBox", f"0 0 {vb_w} {vb_h}")

    root.set("width", f"{w_mm:.3f}mm")
    root.set("height", f"{h_mm:.3f}mm")
    tree.write(svg_path, encoding="utf-8", xml_declaration=True)
    return round(w_mm, 3), round(h_mm, 3)


# ---------------------------------------------------------------------------
# Reusable SVG Primitive Catalog
# ---------------------------------------------------------------------------
def list_svg_primitives() -> list[dict[str, Any]]:
    """Return the list of all reusable scientific SVG components from ``index.yaml``."""
    index_path = PRIMITIVES_DIR / "index.yaml"
    data = load_yaml_file(index_path, default={})
    if isinstance(data, dict) and isinstance(data.get("components"), list):
        out = []
        for item in data["components"]:
            if isinstance(item, dict):
                entry = copy.deepcopy(item)
                entry["path"] = str((PRIMITIVES_DIR / str(entry.get("file", ""))).resolve())
                out.append(entry)
        return out

    # Fallback directory scan if index.yaml is missing
    fallback = []
    if PRIMITIVES_DIR.is_dir():
        for p in sorted(PRIMITIVES_DIR.glob("*.svg")):
            vb = None
            try:
                vb = ET.parse(p).getroot().attrib.get("viewBox")
            except Exception:
                pass
            fallback.append(
                {
                    "id": p.stem,
                    "name_zh": p.stem,
                    "name_en": p.stem.replace("_", " ").title(),
                    "category": "general",
                    "file": p.name,
                    "viewBox": vb or "0 0 100 60",
                    "path": str(p.resolve()),
                }
            )
    return fallback


def get_svg_primitive(component_id: str) -> dict[str, Any]:
    """Look up one reusable SVG component by ``id`` or filename stem."""
    key = str(component_id).strip()
    if key.lower().endswith(".svg"):
        key = key[:-4]
    catalog = list_svg_primitives()
    for entry in catalog:
        if entry.get("id") == key or Path(str(entry.get("file", ""))).stem == key:
            svg_path = PRIMITIVES_DIR / str(entry["file"])
            if not svg_path.is_file():
                raise FileNotFoundError(f"Primitive SVG file missing on disk: {svg_path}")
            entry["path"] = str(svg_path.resolve())
            return entry
    available = [c.get("id") for c in catalog]
    raise KeyError(f"Unknown SVG primitive {component_id!r}. Available ({len(available)}): {available}")


# ---------------------------------------------------------------------------
# Programmatic SVG Composer
# ---------------------------------------------------------------------------
def _namespace_element_ids(elem: ET.Element, prefix: str) -> None:
    """Namespace internal ``id`` and ``url(#...)`` references to prevent SVG collisions."""
    id_map: dict[str, str] = {}
    for node in elem.iter():
        old_id = node.attrib.get("id")
        if old_id:
            new_id = f"{prefix}_{old_id}"
            id_map[old_id] = new_id
            node.set("id", new_id)
    if not id_map:
        return
    url_pattern = re.compile(r"url\(#([^)]+)\)")
    for node in elem.iter():
        for attr_key, attr_val in list(node.attrib.items()):
            if "url(#" in attr_val:
                replaced = url_pattern.sub(
                    lambda m: f"url(#{id_map.get(m.group(1), m.group(1))})",
                    attr_val,
                )
                node.set(attr_key, replaced)
            elif attr_key.endswith("href") and attr_val.startswith("#"):
                ref = attr_val[1:]
                if ref in id_map:
                    node.set(attr_key, f"#{id_map[ref]}")


class SchematicCanvas:
    """Programmatic scientific schematic builder assembling ``assets/svg_primitives/``.

    Coordinates operate in clean SVG user units (`1 mm = 3.7795 px` at 96 CSS PPI,
    or arbitrary canvas units mapped to physical ``width_mm`` × ``height_mm``).
    """

    FONT_SANS = "Arial, DejaVu Sans, Microsoft YaHei, sans-serif"

    def __init__(
        self,
        width: float = 680.0,
        height: float = 340.0,
        *,
        width_mm: Optional[float] = None,
        venue: str = "chinese_academic",
        background: Optional[str] = "#FFFFFF",
    ) -> None:
        self.width = float(width)
        self.height = float(height)
        self.venue = venue
        resolved_w_mm = resolve_venue_width_mm(venue, target_width_mm=width_mm)
        self.width_mm = round(resolved_w_mm, 3)
        self.height_mm = round(resolved_w_mm * (self.height / self.width), 3)

        self._dwg = svgwrite.Drawing(
            size=(f"{self.width_mm}mm", f"{self.height_mm}mm"),
            viewBox=f"0 0 {self.width:g} {self.height:g}",
            profile="full",
        )
        self._dwg.attribs["stroke-linecap"] = "round"
        self._dwg.attribs["stroke-linejoin"] = "round"
        if background:
            self._dwg.add(
                self._dwg.rect(
                    insert=(0, 0),
                    size=(self.width, self.height),
                    fill=background,
                    stroke="none",
                )
            )
        self._embedded_fragments: list[ET.Element] = []
        self._marker_cache: dict[str, str] = {}
        self._instance_counter = 0

    def _ensure_arrow_marker(self, color: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9]+", "", color) or "default"
        if slug in self._marker_cache:
            return self._marker_cache[slug]
        marker_id = f"scifig_arr_{slug}"
        marker = self._dwg.marker(
            id=marker_id,
            insert=(7.5, 4),
            size=(8, 8),
            orient="auto",
            markerUnits="userSpaceOnUse",
        )
        marker.add(
            self._dwg.path(
                d="M 0.5,1 L 7.5,4 L 0.5,7 L 2.2,4 Z",
                fill=color,
                stroke="none",
            )
        )
        self._dwg.defs.add(marker)
        ref = f"url(#{marker_id})"
        self._marker_cache[slug] = ref
        return ref

    def add_stage(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        title: str,
        *,
        badge: Optional[str] = None,
        accent: str = "#09699E",
        fill: str = "#F8FAFC",
        dashed: bool = False,
        rx: float = 7.0,
    ) -> None:
        """Add an architectural stage container / swimlane / N× repeat frame."""
        rect_kw: dict[str, Any] = {
            "insert": (x, y),
            "size": (width, height),
            "rx": rx,
            "ry": rx,
            "fill": fill,
            "stroke": accent,
            "stroke_width": 1.5,
        }
        if dashed:
            rect_kw["stroke_dasharray"] = "6,3.5"
        self._dwg.add(self._dwg.rect(**rect_kw))
        self._dwg.add(
            self._dwg.text(
                title,
                insert=(x + 12, y + 18),
                font_size="11.5px",
                font_weight="bold",
                font_family=self.FONT_SANS,
                fill=accent,
            )
        )
        self._dwg.add(
            self._dwg.line(
                start=(x + 10, y + 25),
                end=(x + width - 10, y + 25),
                stroke="#CBD5E1",
                stroke_width=0.9,
            )
        )
        if badge:
            bw = max(44.0, len(badge) * 7.8 + 14.0)
            bx = x + width - bw - 10
            by = y + 6
            self._dwg.add(
                self._dwg.rect(
                    insert=(bx, by),
                    size=(bw, 16),
                    rx=8,
                    ry=8,
                    fill="#FFFFFF",
                    stroke=accent,
                    stroke_width=1.1,
                )
            )
            self._dwg.add(
                self._dwg.text(
                    badge,
                    insert=(bx + bw / 2, by + 11.5),
                    text_anchor="middle",
                    font_size="9.5px",
                    font_weight="bold",
                    font_family=self.FONT_SANS,
                    fill=accent,
                )
            )

    def add_text(
        self,
        text: str,
        x: float,
        y: float,
        *,
        size: float = 11.0,
        color: str = "#1E293B",
        weight: str = "normal",
        anchor: str = "middle",
    ) -> None:
        """Add a crisp bilingual Chinese/English/Math label."""
        self._dwg.add(
            self._dwg.text(
                text,
                insert=(x, y),
                text_anchor=anchor,
                font_size=f"{size}px",
                font_weight=weight,
                font_family=self.FONT_SANS,
                fill=color,
            )
        )

    def place_primitive(
        self,
        component_id: str,
        x: float,
        y: float,
        *,
        scale: float = 1.0,
        caption: Optional[str] = None,
        caption_offset: float = 13.0,
        caption_color: str = "#1E293B",
    ) -> dict[str, Tuple[float, float]]:
        """Embed a reusable primitive from ``assets/svg_primitives/`` at ``(x, y)``.

        Returns a dictionary of absolute port coordinates ``{port_name: (px, py)}``
        plus ``center``, ``left``, ``right``, ``top``, ``bottom`` anchors.
        """
        meta = get_svg_primitive(component_id)
        svg_file = Path(meta["path"])
        src_root = ET.parse(svg_file).getroot()

        self._instance_counter += 1
        prefix = f"p{self._instance_counter}_{meta['id']}"
        src_copy = copy.deepcopy(src_root)
        _namespace_element_ids(src_copy, prefix)

        vb = _parse_viewbox(src_copy.attrib.get("viewBox")) or (
            0.0,
            0.0,
            float(meta.get("width", 100)),
            float(meta.get("height", 60)),
        )
        _, _, pw, ph = vb
        sw, sh = pw * scale, ph * scale

        group = ET.Element(f"{{{SVG_NS}}}g")
        group.set("id", prefix)
        group.set("data-primitive", str(meta["id"]))
        if abs(scale - 1.0) < 1e-6:
            group.set("transform", f"translate({x:g}, {y:g})")
        else:
            group.set("transform", f"translate({x:g}, {y:g}) scale({scale:g})")

        for child in list(src_copy):
            group.append(child)
        self._embedded_fragments.append(group)

        if caption:
            self.add_text(
                caption,
                x + sw / 2.0,
                y + sh + caption_offset,
                size=10.0,
                color=caption_color,
                weight="bold",
            )

        anchors: dict[str, Tuple[float, float]] = {
            "center": (x + sw / 2.0, y + sh / 2.0),
            "left": (x, y + sh / 2.0),
            "right": (x + sw, y + sh / 2.0),
            "top": (x + sw / 2.0, y),
            "bottom": (x + sw / 2.0, y + sh),
        }
        raw_ports = meta.get("ports") if isinstance(meta.get("ports"), dict) else {}
        for port_name, coords in raw_ports.items():
            if isinstance(coords, (list, tuple)) and len(coords) == 2:
                anchors[str(port_name)] = (
                    x + float(coords[0]) * scale,
                    y + float(coords[1]) * scale,
                )
        return anchors

    def connect(
        self,
        start: Tuple[float, float],
        end: Tuple[float, float],
        *,
        orthogonal: bool = True,
        elbow: str = "hvh",
        color: str = "#09699E",
        dashed: bool = False,
        stroke_width: float = 1.65,
        label: Optional[str] = None,
        label_dy: float = -6.0,
    ) -> None:
        """Draw a directed connector (straight or rounded-orthogonal Manhattan)."""
        sx, sy = float(start[0]), float(start[1])
        ex, ey = float(end[0]), float(end[1])
        marker_ref = self._ensure_arrow_marker(color)

        if (not orthogonal) or abs(sy - ey) < 1.5 or abs(sx - ex) < 1.5:
            d = f"M {sx:g},{sy:g} L {ex:g},{ey:g}"
        elif elbow == "vhv":
            my = (sy + ey) / 2.0
            d = f"M {sx:g},{sy:g} L {sx:g},{my:g} L {ex:g},{my:g} L {ex:g},{ey:g}"
        else:
            mx = (sx + ex) / 2.0
            r = min(5.0, abs(mx - sx) * 0.45, abs(ey - sy) * 0.45)
            if r >= 1.5:
                sgn_x = 1.0 if ex >= sx else -1.0
                sgn_y = 1.0 if ey >= sy else -1.0
                d = (
                    f"M {sx:g},{sy:g} "
                    f"L {mx - sgn_x * r:g},{sy:g} "
                    f"Q {mx:g},{sy:g} {mx:g},{sy + sgn_y * r:g} "
                    f"L {mx:g},{ey - sgn_y * r:g} "
                    f"Q {mx:g},{ey:g} {mx + sgn_x * r:g},{ey:g} "
                    f"L {ex:g},{ey:g}"
                )
            else:
                d = f"M {sx:g},{sy:g} L {mx:g},{sy:g} L {mx:g},{ey:g} L {ex:g},{ey:g}"

        path_kw: dict[str, Any] = {
            "d": d,
            "fill": "none",
            "stroke": color,
            "stroke_width": stroke_width,
            "marker_end": marker_ref,
        }
        if dashed:
            path_kw["stroke_dasharray"] = "5,3"
        self._dwg.add(self._dwg.path(**path_kw))

        if label:
            self.add_text(
                label,
                (sx + ex) / 2.0,
                (sy + ey) / 2.0 + label_dy,
                size=9.5,
                color=color,
                weight="bold",
            )

    def to_xml_tree(self) -> ET.ElementTree:
        """Merge ``svgwrite`` base elements and embedded vector primitive ``<g>`` nodes."""
        raw_xml = self._dwg.tostring()
        root = ET.fromstring(raw_xml)
        for frag in self._embedded_fragments:
            root.append(copy.deepcopy(frag))
        return ET.ElementTree(root)

    def save_svg(self, path: Union[str, Path]) -> Path:
        """Write the assembled editable SVG to ``path``."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        tree = self.to_xml_tree()
        tree.write(out, encoding="utf-8", xml_declaration=True)
        return out


# ---------------------------------------------------------------------------
# Shared vector conversion & metadata helpers (used across Route A/B/C/Dispatcher)
# ---------------------------------------------------------------------------
def _normalise_formats(formats: Union[str, Iterable[str]]) -> list[str]:
    items = [formats] if isinstance(formats, str) else list(formats)
    out: list[str] = []
    for item in items:
        k = str(item).strip().lower().lstrip(".")
        if k not in _SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported schematic format {item!r}; supported: {_SUPPORTED_FORMATS}")
        if k not in out:
            out.append(k)
    if not out:
        raise ValueError("formats must contain at least one format.")
    return out


def _normalise_stem(out_stem: Union[str, Path]) -> Path:
    p = Path(out_stem)
    if p.suffix.lower() in _STRIP_SUFFIXES:
        p = p.with_suffix("")
    return p


def stamp_png_dpi(png_path: Path, dpi: int) -> Tuple[int, int]:
    """Ensure ``png_path`` carries an exact ``pHYs`` DPI chunk ``(dpi, dpi)``."""
    with Image.open(png_path) as im:
        im.load()
        w_px, h_px = im.size
        tmp = png_path.with_name(f".{png_path.name}.{uuid.uuid4().hex[:6]}.dpi.png")
        im.save(tmp, format="PNG", dpi=(int(dpi), int(dpi)))
    shutil.move(str(tmp), str(png_path))
    return int(w_px), int(h_px)


def render_pdf_to_png(pdf_path: Path, png_path: Path, dpi: int = 600) -> Tuple[int, int]:
    """Render page 0 of ``pdf_path`` to ``png_path`` at exact ``dpi`` with ``pHYs`` metadata."""
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    try:
        page = doc[0]
        scale = float(dpi) / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        png_path.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(png_path))
    finally:
        doc.close()
    return stamp_png_dpi(png_path, int(dpi))


def _inkscape_svg_to_outlined_svg(
    inkscape_exe: Path,
    editable_svg: Path,
    outlined_svg: Path,
    width_mm: float,
    height_mm: float,
) -> None:
    proc = subprocess.run(
        [
            str(inkscape_exe),
            str(editable_svg),
            "--export-text-to-path",
            "--export-plain-svg",
            f"--export-filename={outlined_svg}",
        ],
        capture_output=True,
        text=True,
        timeout=180,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0 or not outlined_svg.is_file() or outlined_svg.stat().st_size == 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:400]
        raise RuntimeError(f"Inkscape text-to-path SVG export failed (code {proc.returncode}): {detail}")
    ensure_svg_physical_size(outlined_svg, target_width_mm=width_mm)


def _inkscape_svg_to_pdf(
    inkscape_exe: Path,
    source_svg: Path,
    pdf_path: Path,
) -> None:
    proc = subprocess.run(
        [
            str(inkscape_exe),
            str(source_svg),
            f"--export-filename={pdf_path}",
        ],
        capture_output=True,
        text=True,
        timeout=180,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0 or not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:400]
        raise RuntimeError(f"Inkscape PDF export failed (code {proc.returncode}): {detail}")


def write_diagram_metadata(
    *,
    stem: Path,
    backend: str,
    venue: str,
    formats: Sequence[str],
    dpi: int,
    dual_track: bool,
    svg_fonttype: str,
    width_mm: float,
    height_mm: float,
    width_px: int,
    height_px: int,
    outputs: dict[str, Path],
    source_path: Optional[Path],
    toolchain: dict[str, Any],
    extra_meta: Optional[dict[str, Any]] = None,
    warnings: Optional[list[str]] = None,
) -> Tuple[Path, dict[str, Any]]:
    """Write ``<stem>.meta.json`` compatible with ``scifig.export`` and ``scifig.audit``."""
    outputs_str = {k: str(v.resolve()) for k, v in outputs.items() if v.is_file()}
    output_hashes = {k: sha256_file(v) for k, v in outputs.items() if v.is_file()}

    source_record: Optional[dict[str, Any]] = None
    source_sha: Optional[str] = None
    if source_path is not None and source_path.is_file():
        source_sha = sha256_file(source_path)
        source_record = {
            "path": str(source_path.resolve()),
            "sha256": source_sha,
            "size_bytes": source_path.stat().st_size,
        }

    timestamp_utc = (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    width_in = width_mm / 25.4
    height_in = height_mm / 25.4

    metadata: dict[str, Any] = {
        "schema": "scifig.diagram_meta/3.0",
        "scifig_version": "3.0.0",
        "timestamp_utc": timestamp_utc,
        "backend": backend,
        "venue": venue,
        "style_name": venue,
        "stem": str(stem),
        "formats": list(formats),
        "dpi": int(dpi),
        "dual_track": bool(dual_track),
        "svg_fonttype": svg_fonttype,
        "width_mm": round(width_mm, 3),
        "height_mm": round(height_mm, 3),
        "width_px": int(width_px),
        "height_px": int(height_px),
        "dimensions": {
            "width_mm": round(width_mm, 3),
            "height_mm": round(height_mm, 3),
            "width_in": round(width_in, 4),
            "height_in": round(height_in, 4),
            "width_px": int(width_px),
            "height_px": int(height_px),
            "dpi": int(dpi),
        },
        "versions": {
            "scifig": "3.0.0",
            "python": platform.python_version(),
            **{k: v for k, v in (toolchain.get("versions") or {}).items() if v},
        },
        "toolchain": toolchain,
        "source": str(source_path.resolve()) if source_path and source_path.is_file() else None,
        "source_sha256": source_sha,
        "script": str(source_path.resolve()) if source_path and source_path.is_file() else None,
        "script_sha256": source_sha,
        "outputs": outputs_str,
        "output_sha256": output_hashes,
        "sha256": {
            "outputs": output_hashes,
            "source": source_record,
            "script": source_record,
            "data_files": [],
        },
        "clipping_warnings": [],
        "warnings": list(warnings or []),
        "extra": extra_meta if isinstance(extra_meta, dict) else {},
    }

    meta_path = stem.parent / f"{stem.name}.meta.json"
    import json

    with open(meta_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(metadata, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return meta_path, metadata


# ---------------------------------------------------------------------------
# Route C public compiler
# ---------------------------------------------------------------------------
def compile_svg(
    source: Union[str, Path, SchematicCanvas],
    out_stem: Optional[Union[str, Path]] = None,
    *,
    venue: str = "chinese_academic",
    formats: Union[str, Iterable[str]] = ("svg", "pdf", "png"),
    dpi: int = 600,
    dual_track: bool = True,
    svg_fonttype: str = "path",
    target_width_mm: Optional[float] = None,
    source_origin_path: Optional[Path] = None,
    backend_name: str = "svg",
    toolchain_extra: Optional[dict[str, Any]] = None,
    extra_meta: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Export an SVG file, SVG XML string, or :class:`SchematicCanvas` to SVG/PDF/PNG.

    When ``dual_track=True``, emits both ``<stem>.editable.svg`` (retaining
    ``<text>`` nodes for Illustrator/Inkscape editing) and ``<stem>.outlined.svg``
    (text converted to vector paths via Inkscape ``--export-text-to-path`` for
    immutable camera-ready rendering), plus ``<stem>.svg`` reflecting
    ``svg_fonttype`` (``"path"`` default or ``"none"``).
    """
    fmt_list = _normalise_formats(formats)
    resolved_ft = str(svg_fonttype).strip().lower()
    if resolved_ft not in ("path", "none"):
        raise ValueError(f"svg_fonttype must be 'path' or 'none', got {svg_fonttype!r}.")
    dpi_val = int(round(float(dpi)))
    if dpi_val <= 0:
        raise ValueError("dpi must be positive.")

    temp_dir = Path(tempfile.mkdtemp(prefix="scifig_svg_"))
    warnings_list: list[str] = []
    try:
        origin_path: Optional[Path] = source_origin_path
        staged_editable = temp_dir / "source_editable.svg"

        if isinstance(source, SchematicCanvas):
            if out_stem is None:
                raise ValueError("out_stem is required when compiling a SchematicCanvas.")
            source.save_svg(staged_editable)
            default_w_mm = target_width_mm or source.width_mm
        else:
            src_str = str(source)
            is_inline_xml = "<svg" in src_str and ("\n" in src_str or src_str.lstrip().startswith("<"))
            if is_inline_xml:
                if out_stem is None:
                    raise ValueError("out_stem is required when compiling inline SVG XML.")
                staged_editable.write_text(src_str, encoding="utf-8")
                default_w_mm = resolve_venue_width_mm(venue, target_width_mm=target_width_mm)
            else:
                src_path = Path(source).expanduser().resolve()
                if not src_path.is_file():
                    raise FileNotFoundError(f"SVG source file not found: {src_path}")
                if origin_path is None:
                    origin_path = src_path
                if out_stem is None:
                    out_stem = src_path.with_suffix("")
                shutil.copy2(src_path, staged_editable)
                default_w_mm = target_width_mm

        stem = _normalise_stem(out_stem)  # type: ignore[arg-type]
        stem.parent.mkdir(parents=True, exist_ok=True)

        w_mm, h_mm = ensure_svg_physical_size(staged_editable, target_width_mm=default_w_mm)
        w_px = int(round((w_mm / 25.4) * dpi_val))
        h_px = int(round((h_mm / 25.4) * dpi_val))

        inkscape_exe = locate_inkscape()
        inkscape_ver = get_inkscape_version(inkscape_exe) if inkscape_exe else None
        if inkscape_exe is None:
            raise RuntimeError(
                "Inkscape CLI was not found on this host; required for vector SVG->PDF and text-to-path export."
            )

        outputs: dict[str, Path] = {}
        staged_pdf = temp_dir / "rendered.pdf"
        _inkscape_svg_to_pdf(inkscape_exe, staged_editable, staged_pdf)

        if "svg" in fmt_list:
            svg_primary = stem.with_suffix(".svg")
            if dual_track:
                editable_out = stem.parent / f"{stem.name}.editable.svg"
                outlined_out = stem.parent / f"{stem.name}.outlined.svg"
                shutil.copy2(staged_editable, editable_out)
                _inkscape_svg_to_outlined_svg(inkscape_exe, staged_editable, outlined_out, w_mm, h_mm)
                shutil.copy2(outlined_out if resolved_ft == "path" else editable_out, svg_primary)
                outputs["svg"] = svg_primary
                outputs["svg_editable"] = editable_out
                outputs["svg_outlined"] = outlined_out
            else:
                if resolved_ft == "path":
                    _inkscape_svg_to_outlined_svg(inkscape_exe, staged_editable, svg_primary, w_mm, h_mm)
                else:
                    shutil.copy2(staged_editable, svg_primary)
                outputs["svg"] = svg_primary

        if "pdf" in fmt_list:
            pdf_out = stem.with_suffix(".pdf")
            shutil.copy2(staged_pdf, pdf_out)
            outputs["pdf"] = pdf_out

        if "png" in fmt_list:
            png_out = stem.with_suffix(".png")
            w_px, h_px = render_pdf_to_png(staged_pdf, png_out, dpi=dpi_val)
            outputs["png"] = png_out

        toolchain_info: dict[str, Any] = {
            "inkscape": str(inkscape_exe),
            "versions": {"inkscape": inkscape_ver},
        }
        if toolchain_extra:
            extra_vers = toolchain_extra.pop("versions", None)
            toolchain_info.update(toolchain_extra)
            if isinstance(extra_vers, dict):
                toolchain_info["versions"].update(extra_vers)

        meta_path, metadata = write_diagram_metadata(
            stem=stem,
            backend=backend_name,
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
            "backend": backend_name,
            "outputs": outputs_str,
            "meta_path": str(meta_path.resolve()),
            "metadata": metadata,
            "warnings": warnings_list,
        }
        result.update(outputs_str)
        return result
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
