"""Deterministic SVG DOM & Inkscape bounding-box geometry preflight.

Parses SVG XML (``viewBox``, physical mm/pt dimensions, ``transform``,
``clipPath``, embedded ``<image>`` rasters, broken ``href``/``xlink:href``
references, ``<text>`` vs ``<path>`` counts, font families, and stroke widths).

When Inkscape CLI (``inkscape.com`` / ``inkscape``) is available, executes
``--query-all`` to obtain true rendered bounding boxes for every SVG element
and detects exact text/element overlaps and ``viewBox``/canvas overflows.
Falls back cleanly to pure XML geometry estimation if Inkscape is absent.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Optional

__all__ = ["find_inkscape", "preflight_svg"]

SEVERITIES = ("ERROR", "WARNING", "REVIEW")
_DEFAULT_INKSCAPE_CANDIDATES = (
    r"C:\Program Files\Inkscape\bin\inkscape.com",
    r"C:\Program Files\Inkscape\bin\inkscape.exe",
)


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
        "source": "svg_geometry",
        "message": message,
        "location": location or {},
        "metrics": metrics or {},
    }


def find_inkscape() -> Optional[str]:
    """Locate Inkscape CLI executable, preferring ``inkscape.com`` on Windows."""
    for name in ("inkscape.com", "inkscape"):
        found = shutil.which(name)
        if found:
            return found
    for cand in _DEFAULT_INKSCAPE_CANDIDATES:
        if Path(cand).is_file():
            return cand
    return None


def _local_tag(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.split("}")[-1].lower()


def _parse_length(value: Optional[str]) -> tuple[Optional[float], str]:
    if not value:
        return None, ""
    m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)\s*$", str(value))
    if not m:
        return None, ""
    return float(m.group(1)), (m.group(2) or "px").lower()


def _length_to_mm(value: Optional[str]) -> Optional[float]:
    num, unit = _parse_length(value)
    if num is None:
        return None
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
    return round(num * f, 3) if f is not None else None


def _length_to_pt(value: Optional[str]) -> Optional[float]:
    num, unit = _parse_length(value)
    if num is None:
        return None
    factors = {
        "pt": 1.0,
        "px": 72.0 / 96.0,
        "": 72.0 / 96.0,
        "mm": 72.0 / 25.4,
        "cm": 72.0 / 2.54,
        "in": 72.0,
        "pc": 12.0,
    }
    f = factors.get(unit)
    return num * f if f is not None else None


def _length_to_px96(value: Optional[str]) -> Optional[float]:
    num, unit = _parse_length(value)
    if num is None:
        return None
    factors = {
        "px": 1.0,
        "": 1.0,
        "pt": 96.0 / 72.0,
        "in": 96.0,
        "mm": 96.0 / 25.4,
        "cm": 96.0 / 2.54,
        "pc": 16.0,
    }
    f = factors.get(unit)
    return num * f if f is not None else None


def _parse_style_dict(style_str: Optional[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    if not style_str:
        return out
    for part in style_str.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _get_attr_or_style(el: ET.Element, name: str) -> Optional[str]:
    if name in el.attrib:
        return el.attrib[name]
    style = _parse_style_dict(el.attrib.get("style"))
    return style.get(name.lower())


def _get_href(el: ET.Element) -> Optional[str]:
    for k, v in el.attrib.items():
        if k == "href" or k.endswith("}href"):
            return v
    return None


def _parse_transform_translate(transform: Optional[str]) -> tuple[float, float, float, float]:
    """Return (tx, ty, sx, sy) from simple SVG translate/scale transforms."""
    if not transform:
        return 0.0, 0.0, 1.0, 1.0
    tx = ty = 0.0
    sx = sy = 1.0
    for m in re.finditer(r"(translate|scale|matrix)\s*\(([^)]+)\)", transform):
        kind = m.group(1)
        nums = [float(x) for x in re.split(r"[,\s]+", m.group(2).strip()) if x]
        if kind == "translate" and nums:
            tx += nums[0]
            ty += nums[1] if len(nums) > 1 else 0.0
        elif kind == "scale" and nums:
            sx *= nums[0]
            sy *= nums[1] if len(nums) > 1 else nums[0]
        elif kind == "matrix" and len(nums) == 6:
            sx *= nums[0]
            sy *= nums[3]
            tx += nums[4]
            ty += nums[5]
    return tx, ty, sx, sy


def _run_inkscape_query_all(inkscape_exe: str, svg_path: Path) -> tuple[bool, dict[str, tuple[float, float, float, float]], Optional[str]]:
    try:
        proc = subprocess.run(
            [inkscape_exe, "--query-all", str(svg_path)],
            capture_output=True,
            text=True,
            timeout=45,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except Exception as exc:
        return False, {}, f"{type(exc).__name__}: {exc}"

    boxes: dict[str, tuple[float, float, float, float]] = {}
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        parts = line.split(",")
        if len(parts) != 5:
            continue
        eid = parts[0].strip()
        try:
            x, y, w, h = (float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
            if w > 0 and h > 0:
                boxes[eid] = (x, y, w, h)
        except ValueError:
            continue
    if not boxes:
        err = (proc.stderr or proc.stdout or "").strip()[:300]
        return False, {}, err or f"Inkscape exited {proc.returncode} with no bounding boxes"
    return True, boxes, None


def _box_intersection(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ox = min(ax + aw, bx + bw) - max(ax, bx)
    oy = min(ay + ah, by + bh) - max(ay, by)
    if ox <= 0 or oy <= 0:
        return 0.0, 0.0, 0.0, 0.0
    inter = ox * oy
    area_a = aw * ah
    area_b = bw * bh
    smaller = min(area_a, area_b)
    union = area_a + area_b - inter
    iou = inter / union if union > 0 else 0.0
    ratio_small = inter / smaller if smaller > 0 else 0.0
    return ox, oy, iou, ratio_small


def _xml_fallback_boxes(root: ET.Element, vb_w: float, vb_h: float) -> list[dict[str, Any]]:
    """Estimate bounding boxes directly from SVG XML when Inkscape is unavailable."""
    items: list[dict[str, Any]] = []

    def walk(el: ET.Element, tx: float, ty: float, sx: float, sy: float, in_defs: bool, clipped: bool) -> None:
        tag = _local_tag(el.tag)
        if tag in ("defs", "clippath", "mask", "style", "metadata", "title", "desc"):
            in_defs = True
        if in_defs:
            return
        if _get_attr_or_style(el, "display") == "none" or _get_attr_or_style(el, "visibility") == "hidden":
            return
        el_clip = clipped or bool(el.attrib.get("clip-path") or _get_attr_or_style(el, "clip-path"))
        ltx, lty, lsx, lsy = _parse_transform_translate(el.attrib.get("transform"))
        ntx, nty = tx + ltx * sx, ty + lty * sy
        nsx, nsy = sx * lsx, sy * lsy

        eid = el.attrib.get("id") or ""
        if tag == "text":
            full_text = "".join(el.itertext()).strip()
            if full_text:
                x_val, _ = _parse_length(el.attrib.get("x") or "0")
                y_val, _ = _parse_length(el.attrib.get("y") or "0")
                fs_pt = _length_to_pt(_get_attr_or_style(el, "font-size")) or 10.0
                fs_px = fs_pt * (96.0 / 72.0) * max(abs(nsy), 0.1)
                # Approximate CJK wide glyphs vs ASCII
                w_est = sum(1.0 if ord(ch) > 127 else 0.58 for ch in full_text) * fs_px
                h_est = fs_px * 1.15
                px = ntx + (x_val or 0.0) * nsx
                py = nty + (y_val or 0.0) * nsy - h_est * 0.85
                anchor = (_get_attr_or_style(el, "text-anchor") or "start").lower()
                if anchor == "middle":
                    px -= w_est * 0.5
                elif anchor == "end":
                    px -= w_est
                items.append(
                    {
                        "id": eid or f"xml_text_{len(items)}",
                        "kind": "text",
                        "label": full_text[:40],
                        "bbox": (px, py, max(w_est, 1.0), max(h_est, 1.0)),
                        "clipped": el_clip,
                    }
                )
        elif tag == "rect":
            x_val, _ = _parse_length(el.attrib.get("x") or "0")
            y_val, _ = _parse_length(el.attrib.get("y") or "0")
            w_val, _ = _parse_length(el.attrib.get("width") or "0")
            h_val, _ = _parse_length(el.attrib.get("height") or "0")
            if w_val and h_val:
                bx = ntx + (x_val or 0.0) * nsx
                by = nty + (y_val or 0.0) * nsy
                bw = abs(w_val * nsx)
                bh = abs(h_val * nsy)
                if not (bw >= 0.92 * vb_w and bh >= 0.92 * vb_h):
                    items.append(
                        {
                            "id": eid or f"xml_rect_{len(items)}",
                            "kind": "shape",
                            "label": eid or "rect",
                            "bbox": (bx, by, bw, bh),
                            "clipped": el_clip,
                        }
                    )
        elif tag == "image":
            x_val, _ = _parse_length(el.attrib.get("x") or "0")
            y_val, _ = _parse_length(el.attrib.get("y") or "0")
            w_val, _ = _parse_length(el.attrib.get("width") or "0")
            h_val, _ = _parse_length(el.attrib.get("height") or "0")
            if w_val and h_val:
                items.append(
                    {
                        "id": eid or f"xml_img_{len(items)}",
                        "kind": "image",
                        "label": eid or "image",
                        "bbox": (ntx + (x_val or 0.0) * nsx, nty + (y_val or 0.0) * nsy, abs(w_val * nsx), abs(h_val * nsy)),
                        "clipped": el_clip,
                    }
                )
        for child in el:
            walk(child, ntx, nty, nsx, nsy, in_defs, el_clip)

    walk(root, 0.0, 0.0, 1.0, 1.0, False, False)
    return items


def preflight_svg(
    svg_path: str | Path,
    *,
    check_overlaps: bool = True,
    use_inkscape: bool = True,
    overlap_iou_threshold: float = 0.02,
    min_stroke_pt: float = 0.25,
) -> dict[str, Any]:
    """Audit an SVG file's DOM metadata, resources, and element bounding boxes."""
    path = Path(svg_path)
    findings: list[dict[str, Any]] = []

    if not path.is_file():
        findings.append(_finding("svg.not_found", "ERROR", f"SVG file not found: {path}"))
        return _summarize(path, findings)

    size_bytes = path.stat().st_size
    if size_bytes == 0:
        findings.append(_finding("svg.empty", "ERROR", f"SVG file is empty (0 bytes): {path}"))
        return _summarize(path, findings)

    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception as exc:
        findings.append(_finding("svg.invalid_xml", "ERROR", f"Failed to parse SVG XML: {type(exc).__name__}: {exc}"))
        return _summarize(path, findings)

    if _local_tag(root.tag) != "svg":
        findings.append(_finding("svg.bad_root", "ERROR", f"Root XML tag is <{_local_tag(root.tag)}>, expected <svg>"))
        return _summarize(path, findings)

    vb_raw = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    vb_parts: Optional[tuple[float, float, float, float]] = None
    if vb_raw:
        try:
            nums = [float(x) for x in re.split(r"[,\s]+", vb_raw.strip()) if x]
            if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
                vb_parts = (nums[0], nums[1], nums[2], nums[3])
        except ValueError:
            vb_parts = None
    if vb_parts is None:
        findings.append(_finding("svg.missing_viewbox", "WARNING", "SVG lacks a valid positive viewBox attribute"))

    width_attr = root.attrib.get("width")
    height_attr = root.attrib.get("height")
    width_mm = _length_to_mm(width_attr)
    height_mm = _length_to_mm(height_attr)
    canvas_w_px = _length_to_px96(width_attr) or (vb_parts[2] if vb_parts else None)
    canvas_h_px = _length_to_px96(height_attr) or (vb_parts[3] if vb_parts else None)

    # Walk DOM for structural audit
    counts_dom = {"text": 0, "tspan": 0, "path": 0, "use": 0, "image": 0, "clipPath": 0, "transform": 0}
    font_families: set[str] = set()
    broken_refs: list[str] = []
    embedded_rasters: list[dict[str, Any]] = []
    hairline_strokes: list[dict[str, Any]] = []
    id_map: dict[str, ET.Element] = {}
    parent_map: dict[int, ET.Element] = {}

    for parent in root.iter():
        for child in parent:
            parent_map[id(child)] = parent

    def _has_ancestor_tag(el: ET.Element, tags: set[str]) -> bool:
        cur = el
        while id(cur) in parent_map:
            cur = parent_map[id(cur)]
            if _local_tag(cur.tag) in tags:
                return True
        return False

    def _has_clip_ancestor(el: ET.Element) -> bool:
        cur: Optional[ET.Element] = el
        while cur is not None:
            if cur.attrib.get("clip-path") or _get_attr_or_style(cur, "clip-path"):
                return True
            cur = parent_map.get(id(cur))
        return False

    for el in root.iter():
        tag = _local_tag(el.tag)
        eid = el.attrib.get("id")
        if eid:
            id_map[eid] = el
        if tag in counts_dom:
            counts_dom[tag] += 1
        elif tag == "clippath":
            counts_dom["clipPath"] += 1
        if el.attrib.get("transform"):
            counts_dom["transform"] += 1

        if tag in ("text", "tspan"):
            ff = _get_attr_or_style(el, "font-family")
            if ff:
                for fam in ff.split(","):
                    cleaned = fam.strip().strip("'\"")
                    if cleaned:
                        font_families.add(cleaned)

        # Stroke width check (ignore defs/clipPath and none strokes)
        if tag in ("path", "line", "polyline", "polygon", "rect", "circle", "ellipse") and not _has_ancestor_tag(el, {"defs", "clippath", "mask"}):
            stroke = (_get_attr_or_style(el, "stroke") or "").lower()
            sw_raw = _get_attr_or_style(el, "stroke-width")
            if stroke and stroke != "none" and sw_raw:
                sw_pt = _length_to_pt(sw_raw)
                if sw_pt is not None and 0.0 < sw_pt < min_stroke_pt:
                    hairline_strokes.append({"id": eid or tag, "stroke_width_pt": round(sw_pt, 3)})

        # External / embedded refs
        href = _get_href(el)
        if tag == "image":
            if not href:
                broken_refs.append(f"<image id={eid!r}> missing href")
                findings.append(_finding("svg.image_missing_href", "ERROR", f"<image> element {eid or ''} has no href/xlink:href"))
            elif href.startswith("data:"):
                embedded_rasters.append({"id": eid or "image", "kind": "data_uri", "bytes_approx": len(href) * 3 // 4})
            else:
                ref_path = (path.parent / href) if not Path(href).is_absolute() else Path(href)
                if not ref_path.exists():
                    broken_refs.append(href)
                    findings.append(
                        _finding(
                            "svg.broken_ref",
                            "ERROR",
                            f"External SVG image reference not found: {href}",
                            location={"id": eid, "href": href},
                        )
                    )
                else:
                    embedded_rasters.append({"id": eid or "image", "kind": "external", "href": href})
        elif tag == "use" and href and not href.startswith("#"):
            ref_path = (path.parent / href.split("#")[0]) if not Path(href.split("#")[0]).is_absolute() else Path(href.split("#")[0])
            if not ref_path.exists():
                broken_refs.append(href)
                findings.append(
                    _finding(
                        "svg.broken_ref",
                        "ERROR",
                        f"External <use> reference not found: {href}",
                        location={"id": eid, "href": href},
                    )
                )

    # Check internal <use href="#missing">
    for el in root.iter():
        if _local_tag(el.tag) == "use":
            href = _get_href(el)
            if href and href.startswith("#") and href[1:] not in id_map:
                broken_refs.append(href)
                findings.append(
                    _finding(
                        "svg.broken_internal_ref",
                        "ERROR",
                        f"<use> references missing internal id '{href}'",
                        location={"id": el.attrib.get("id"), "href": href},
                    )
                )

    # Unexpected rasterization check
    if embedded_rasters:
        if counts_dom["path"] <= 2 and counts_dom["text"] == 0 and counts_dom["use"] == 0:
            findings.append(
                _finding(
                    "svg.raster_only",
                    "ERROR",
                    f"SVG wraps {len(embedded_rasters)} raster <image>(s) with virtually no vector paths/text",
                    metrics={"image_count": len(embedded_rasters), "path_count": counts_dom["path"]},
                )
            )
        else:
            findings.append(
                _finding(
                    "svg.embedded_raster",
                    "WARNING",
                    f"SVG contains {len(embedded_rasters)} embedded raster <image>(s); verify intentionality (e.g. imshow/photo vs unintended rasterization)",
                    metrics={"image_count": len(embedded_rasters)},
                )
            )

    if hairline_strokes:
        findings.append(
            _finding(
                "svg.hairline_stroke",
                "WARNING",
                f"{len(hairline_strokes)} element(s) have hairline stroke width < {min_stroke_pt} pt (min={min(x['stroke_width_pt'] for x in hairline_strokes):.3f} pt)",
                location={"examples": hairline_strokes[:5]},
                metrics={"count": len(hairline_strokes), "min_stroke_pt": min(x["stroke_width_pt"] for x in hairline_strokes)},
            )
        )

    # Bounding-box geometry check (Inkscape CLI -> pure XML fallback)
    inkscape_exe = find_inkscape() if use_inkscape else None
    bbox_backend = "xml_fallback"
    inkscape_error: Optional[str] = None
    queried_boxes: dict[str, tuple[float, float, float, float]] = {}

    if inkscape_exe:
        ok, boxes, err = _run_inkscape_query_all(inkscape_exe, path)
        if ok:
            bbox_backend = "inkscape"
            queried_boxes = boxes
        else:
            inkscape_error = err

    if check_overlaps and canvas_w_px and canvas_h_px:
        if bbox_backend == "inkscape":
            _audit_inkscape_boxes(
                root, id_map, parent_map, _has_ancestor_tag, _has_clip_ancestor,
                queried_boxes, canvas_w_px, canvas_h_px, overlap_iou_threshold, findings
            )
        else:
            vb_w = vb_parts[2] if vb_parts else canvas_w_px
            vb_h = vb_parts[3] if vb_parts else canvas_h_px
            xml_items = _xml_fallback_boxes(root, vb_w, vb_h)
            _audit_xml_fallback_boxes(xml_items, vb_w, vb_h, overlap_iou_threshold, findings)

    text_mode = (
        "editable_text"
        if counts_dom["text"] > 0
        else ("outlined_paths" if (counts_dom["path"] > 0 or counts_dom["use"] > 0) else "empty")
    )

    return _summarize(
        path,
        findings,
        extra={
            "bytes": size_bytes,
            "width_mm": width_mm,
            "height_mm": height_mm,
            "viewBox": vb_parts,
            "dom_counts": counts_dom,
            "text_mode": text_mode,
            "font_families": sorted(font_families),
            "broken_refs": broken_refs,
            "embedded_raster_count": len(embedded_rasters),
            "bbox_backend": bbox_backend,
            "inkscape_exe": inkscape_exe,
            "inkscape_error": inkscape_error,
        },
    )


def _audit_inkscape_boxes(
    root: ET.Element,
    id_map: dict[str, ET.Element],
    parent_map: dict[int, ET.Element],
    has_ancestor_tag: Any,
    has_clip_ancestor: Any,
    boxes: dict[str, tuple[float, float, float, float]],
    canvas_w_px: float,
    canvas_h_px: float,
    overlap_iou_threshold: float,
    findings: list[dict[str, Any]],
) -> None:
    # Build text-block candidates:
    # 1) Direct <text> elements that have an id in boxes
    # 2) Matplotlib outlined text groups <g id="text_123"> (when svg.fonttype='path')
    text_boxes: list[dict[str, Any]] = []
    seen_text_box_ids: set[str] = set()

    # Check if SVG contains <g id="text_..."> groups (Matplotlib convention)
    for eid, bbox in boxes.items():
        el = id_map.get(eid)
        if el is None:
            continue
        if has_ancestor_tag(el, {"defs", "clippath", "mask"}):
            continue
        if _get_attr_or_style(el, "display") == "none" or _get_attr_or_style(el, "visibility") == "hidden":
            continue
        tag = _local_tag(el.tag)
        if tag == "text":
            txt = "".join(el.itertext()).strip()
            if txt:
                text_boxes.append({"id": eid, "label": txt[:40], "bbox": bbox, "clipped": has_clip_ancestor(el)})
                seen_text_box_ids.add(eid)
        elif tag == "g" and re.match(r"^text_\d+$", eid):
            # Only treat as outlined text block if it doesn't already wrap a counted <text> child
            has_child_text = any(_local_tag(c.tag) == "text" and (c.attrib.get("id") in seen_text_box_ids) for c in el.iter())
            if not has_child_text:
                # Extract comment snippet if any, else id
                label = eid
                text_boxes.append({"id": eid, "label": label, "bbox": bbox, "clipped": has_clip_ancestor(el)})
                seen_text_box_ids.add(eid)

    # Also catch <text> nodes that lacked an XML id by checking Inkscape synthetic ids?
    # Inkscape assigns synthetic ids in document order only if needed, so if user SVG has <text> without id,
    # fall back to xml_fallback for overflow/overlap on un-id'd <text> nodes.
    unidd_texts = [
        el for el in root.iter()
        if _local_tag(el.tag) == "text" and not el.attrib.get("id") and "".join(el.itertext()).strip() and not has_ancestor_tag(el, {"defs", "clippath", "mask"})
    ]
    if unidd_texts and not text_boxes:
        vb_raw = root.attrib.get("viewBox") or root.attrib.get("viewbox")
        vb_w, vb_h = canvas_w_px, canvas_h_px
        if vb_raw:
            try:
                p = [float(x) for x in re.split(r"[,\s]+", vb_raw.strip()) if x]
                if len(p) == 4:
                    vb_w, vb_h = p[2], p[3]
            except ValueError:
                pass
        _audit_xml_fallback_boxes(_xml_fallback_boxes(root, vb_w, vb_h), vb_w, vb_h, overlap_iou_threshold, findings)
        return

    # 1. Canvas / viewBox overflow check for text boxes and unclipped visible primitives
    tol = 2.0  # px at 96 dpi (~0.5 mm)
    for tb in text_boxes:
        x, y, w, h = tb["bbox"]
        over = max(0.0, -x, -y, (x + w) - canvas_w_px, (y + h) - canvas_h_px)
        if over > tol:
            findings.append(
                _finding(
                    "svg.text_viewbox_overflow",
                    "ERROR" if over > 4.0 else "WARNING",
                    f"SVG text '{tb['label']}' overflows canvas bounds by {over:.1f} px",
                    location={"id": tb["id"], "bbox_px": [round(v, 2) for v in tb["bbox"]]},
                    metrics={"overflow_px": round(over, 2)},
                )
            )

    # Check unclipped non-text primitives (excluding full-canvas background rects & root containers)
    for eid, bbox in boxes.items():
        if eid in seen_text_box_ids:
            continue
        el = id_map.get(eid)
        if el is None:
            continue
        tag = _local_tag(el.tag)
        if tag in ("svg", "g", "defs", "clippath", "mask"):
            continue
        if has_ancestor_tag(el, {"defs", "clippath", "mask"}) or has_clip_ancestor(el):
            continue
        x, y, w, h = bbox
        if w >= 0.95 * canvas_w_px and h >= 0.95 * canvas_h_px:
            continue
        over = max(0.0, -x, -y, (x + w) - canvas_w_px, (y + h) - canvas_h_px)
        if over > 4.0:
            findings.append(
                _finding(
                    "svg.element_viewbox_overflow",
                    "WARNING",
                    f"Unclipped SVG <{tag}> ({eid}) overflows canvas bounds by {over:.1f} px",
                    location={"id": eid, "tag": tag, "bbox_px": [round(v, 2) for v in bbox]},
                    metrics={"overflow_px": round(over, 2)},
                )
            )

    # 2. Exact pairwise text-to-text overlap using Inkscape rendered bboxes
    for i in range(len(text_boxes)):
        a = text_boxes[i]
        for j in range(i + 1, len(text_boxes)):
            b = text_boxes[j]
            ox, oy, iou, ratio_small = _box_intersection(a["bbox"], b["bbox"])
            if ox <= 1.5 or oy <= 1.5:
                continue
            if iou >= overlap_iou_threshold or ratio_small >= 0.08:
                sev = "ERROR" if (ratio_small >= 0.15 or iou >= 0.10) else "WARNING"
                findings.append(
                    _finding(
                        "svg.text_overlap",
                        sev,
                        f"SVG text elements overlap (IoU={iou:.2f}, {ratio_small * 100:.0f}% of smaller): '{a['label']}' vs '{b['label']}'",
                        location={"ids": [a["id"], b["id"]], "labels": [a["label"], b["label"]]},
                        metrics={"iou": round(iou, 3), "overlap_ratio": round(ratio_small, 3), "overlap_px": [round(ox, 2), round(oy, 2)]},
                    )
                )


def _audit_xml_fallback_boxes(
    xml_items: list[dict[str, Any]],
    vb_w: float,
    vb_h: float,
    overlap_iou_threshold: float,
    findings: list[dict[str, Any]],
) -> None:
    tol = 2.0
    texts = [it for it in xml_items if it["kind"] == "text"]
    for it in texts:
        x, y, w, h = it["bbox"]
        over = max(0.0, -x, -y, (x + w) - vb_w, (y + h) - vb_h)
        if over > tol:
            findings.append(
                _finding(
                    "svg.text_viewbox_overflow",
                    "ERROR" if over > 4.0 else "WARNING",
                    f"SVG text '{it['label']}' overflows viewBox by {over:.1f} units (XML estimate)",
                    location={"id": it["id"], "bbox": [round(v, 2) for v in it["bbox"]]},
                    metrics={"overflow": round(over, 2)},
                )
            )

    for i in range(len(texts)):
        a = texts[i]
        for j in range(i + 1, len(texts)):
            b = texts[j]
            ox, oy, iou, ratio_small = _box_intersection(a["bbox"], b["bbox"])
            if ox <= 1.5 or oy <= 1.5:
                continue
            if iou >= overlap_iou_threshold or ratio_small >= 0.08:
                sev = "ERROR" if (ratio_small >= 0.15 or iou >= 0.10) else "WARNING"
                findings.append(
                    _finding(
                        "svg.text_overlap",
                        sev,
                        f"SVG text overlap (XML estimate, IoU={iou:.2f}): '{a['label']}' vs '{b['label']}'",
                        location={"ids": [a["id"], b["id"]], "labels": [a["label"], b["label"]]},
                        metrics={"iou": round(iou, 3), "overlap_ratio": round(ratio_small, 3)},
                    )
                )


def _summarize(path: Path, findings: list[dict[str, Any]], *, extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    counts = {"ERROR": 0, "WARNING": 0, "REVIEW": 0}
    for f in findings:
        counts[f["severity"]] += 1
    out: dict[str, Any] = {
        "check": "svg_geometry",
        "path": str(path),
        "passed": counts["ERROR"] == 0,
        "counts": counts,
        "findings": findings,
    }
    if extra:
        out.update(extra)
    return out
