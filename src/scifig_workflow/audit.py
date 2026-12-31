"""Reproducible checks for a live Matplotlib figure and its exported files."""

from __future__ import annotations

import base64
from copy import copy
from io import BytesIO
from math import hypot, isfinite
from pathlib import Path
import re
from xml.etree import ElementTree

import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.collections import PathCollection, QuadMesh
from matplotlib.colors import Normalize, to_rgba
from matplotlib.container import BarContainer
from matplotlib.legend import Legend
from matplotlib.patches import Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Affine2D, Bbox
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import ContentStream


def _issue(code, severity, obj, message):
    return dict(code=code, severity=severity, object=obj, message=message)


def _legends(container, name):
    for i, legend in enumerate(c for c in container.get_children() if isinstance(c, Legend)):
        if legend.get_visible():
            yield f"{name}.legend[{i}]", legend


def _labels(container, name):
    for i, text in enumerate(container.texts):
        yield f"{name}.text[{i}]", text
    for key, legend in _legends(container, name):
        yield f"{key}.title", legend.get_title()
        for j, text in enumerate(legend.get_texts()):
            yield f"{key}.label[{j}]", text
    for i, subfig in enumerate(getattr(container, "subfigs", ())):
        if subfig.get_visible():
            yield from _labels(subfig, f"{name}.subfigure[{i}]")


def _axes_labels(ax, name):
    yield from _labels(ax, name)
    for attr in ("title", "_left_title", "_right_title"):
        if hasattr(ax, attr):
            yield f"{name}.{attr.lstrip('_')}", getattr(ax, attr)
    if not ax.axison:
        return
    for dimension in ("x", "y", "z"):
        axis = getattr(ax, dimension + "axis", None)
        if axis is None or not axis.get_visible():
            continue
        prefix = f"{name}.{dimension}axis"
        yield f"{prefix}.label", axis.label
        yield f"{prefix}.offset", axis.get_offset_text()
        # Locators often include ticks beyond both ends of the view interval.
        lo, hi = sorted(axis.get_view_interval())
        epsilon = (hi - lo) * 1e-10
        for i, tick in enumerate(axis.get_major_ticks() + axis.get_minor_ticks()):
            if tick.get_visible() and lo - epsilon <= tick.get_loc() <= hi + epsilon:
                yield f"{prefix}.tick[{i}].label1", tick.label1
                yield f"{prefix}.tick[{i}].label2", tick.label2


def _footprint(text, box, renderer):
    # Recover the oriented rectangle. Axis-aligned bounds can overlap even
    # when two rotated tick labels have a comfortable gap between them.
    angle = text.get_rotation()
    size = box.size
    if angle:
        plain = copy(text)
        plain.set_rotation(0)
        size = Text.get_window_extent(plain, renderer).size
    width, height = np.maximum(size - renderer.points_to_pixels(1.2), 0.1)
    transform = (Affine2D().translate(-0.5, -0.5).scale(width, height)
                 .rotate_deg(angle).translate(*box.get_points().mean(axis=0)))
    return MplPath.unit_rectangle().transformed(transform)


def _pixels(buffer, box):
    height = buffer.shape[0]
    x0, y0, x1, y1 = np.rint(box.extents).astype(int)
    return buffer[max(0, height - y1):max(0, height - y0), max(0, x0):max(0, x1)]


def _contrast(text, pixels):
    if not pixels.size:
        return None
    sample = pixels.reshape(-1, 4)
    sample = sample[::max(1, len(sample) // 1000)]
    bg = np.median(sample, axis=0)
    # Skip transparent or textured backgrounds without a clear dominant tone.
    if bg[3] < 255 or np.mean(np.max(abs(sample - bg), axis=1) <= 4) < 0.55:
        return None
    rgb = bg[:3] / 255
    r, g, b, opacity = to_rgba(text.get_color(), text.get_alpha())
    colors = np.array([rgb, rgb * (1 - opacity) + np.array([r, g, b]) * opacity])
    linear = np.where(colors <= 0.04045, colors / 12.92, ((colors + 0.055) / 1.055) ** 2.4)
    levels = linear @ [0.2126, 0.7152, 0.0722] + 0.05
    return levels.max() / levels.min()


def _text_issues(labels, renderer, buffer, frame):
    placed = []
    for obj, text in labels:
        value = text.get_text().strip()
        if not value or not text.get_visible() or text.get_alpha() == 0:
            continue
        if isinstance(text, Annotation) and not text._check_xy(renderer):
            continue
        # Annotation.get_window_extent also includes the arrow.
        box = Text.get_window_extent(text, renderer)
        if not np.isfinite(box.extents).all():
            continue
        obj += f" {value[:42]!r}"
        region = frame
        if text.get_clip_on() and text.get_clip_box() is not None:
            region = Bbox.intersection(frame, text.get_clip_box())
            if region is None:
                yield _issue("text_clipped", "error", obj, "Text clip box lies outside the canvas.")
                continue
        margins = dict(left=box.x0 - region.x0, bottom=box.y0 - region.y0,
                       right=region.x1 - box.x1, top=region.y1 - box.y1)
        edge = min(margins, key=margins.get)
        pt = margins[edge] / renderer.points_to_pixels(1)
        if pt < -0.5:
            yield _issue("text_clipped", "error", obj,
                         f"Text bounds extend {-pt:.1f} pt past the {edge} edge.")
        elif pt < 1:
            yield _issue("text_near_edge", "warning", obj,
                         f"Less than 1 pt of clearance at the {edge} edge.")
        if not box.overlaps(frame):
            continue
        contrast = _contrast(text, _pixels(buffer, box))
        if contrast is not None and contrast < 3:
            yield _issue("low_contrast", "warning", obj,
                         f"Estimated contrast against the local background is {contrast:.1f}:1.")
        placed.append((box, obj, _footprint(text, box, renderer)))

    active = []
    for box, obj, shape in sorted(placed, key=lambda item: item[0].x0):
        active = [prior for prior in active if prior[0].x1 > box.x0]
        for other_box, other, other_shape in active:
            if box.overlaps(other_box) and shape.intersects_path(other_shape):
                yield _issue("text_overlap", "warning", f"{other} / {obj}",
                             "Text bounds intersect. Check label spacing at final size.")
        active.append((box, obj, shape))


def _matches(bar, layer):
    if bar.mappable is layer:
        return True
    # Nonlinear normalizations may have additional parameters, e.g. vcenter.
    same_linear = (type(bar.norm) is type(layer.norm) is Normalize and
                   bar.mappable.get_clim() == layer.get_clim() and
                   bar.norm.clip == layer.norm.clip)
    return (bar.norm is layer.norm or same_linear) and bar.cmap == layer.cmap


def _scale_issues(ax, name, buffer, bars):
    bar = getattr(ax, "_colorbar", None)
    if bar is not None or ax.get_label() == "<colorbar>":
        # Sample the interior so that spines and ticks cannot disguise a blank strip.
        pixels = _pixels(buffer, ax.bbox)
        h, w = pixels.shape[:2]
        interior = pixels[h // 8:h - h // 8, w // 8:w - w // 8]
        if interior.size > 40000:
            step = max(1, min(interior.shape[0], interior.shape[1]) // 64)
            interior = interior[::step, ::step]
        solids = getattr(bar, "solids", None)
        hidden = solids is not None and (
            solids not in ax.collections or not solids.get_visible() or
            (solids.get_alpha() is not None and np.all(np.asarray(solids.get_alpha()) == 0))
        )
        flat = not interior.size or not np.ptp(interior, axis=(0, 1)).any()
        if (hidden or flat) and not getattr(bar, "lines", []):
            yield _issue("empty_colorbar", "error", name,
                         "Colorbar fill is hidden or uniform. Inspect its fill and limits.")
        return
    for i, layer in enumerate([*ax.images, *ax.collections]):
        if not layer.get_visible() or layer.get_array() is None:
            continue
        data = np.asanyarray(layer.get_array())
        if data.ndim > 2:
            continue  # RGB(A) image
        obj = f"{name}.{type(layer).__name__}[{i}]"
        if not np.ma.masked_invalid(data).count():
            yield _issue("empty_scale", "error", obj, "No finite, unmasked scalar values.")
        elif layer.norm.vmin is not None and layer.norm.vmin == layer.norm.vmax:
            yield _issue("flat_scale", "warning", obj, "Both color limits are equal.")
        if layer in ax.images or isinstance(layer, QuadMesh):
            if not any(_matches(b, layer) for b in bars):
                if not bars:
                    yield _issue("missing_colorbar", "warning", obj,
                                 "Scalar image or mesh has no visible colorbar in the figure.")
                else:
                    yield _issue("missing_colorbar", "manual", obj,
                                 "Confirm that a shared key or caption explains the scalar colors.")
    for i, line in enumerate(ax.lines):
        if not line.get_visible() or line.get_transform() != ax.transData:
            continue
        for axis, scale, values in (("x", ax.get_xscale(), line.get_xdata(orig=False)),
                                    ("y", ax.get_yscale(), line.get_ydata(orig=False))):
            if scale == "log":
                invalid = np.isfinite(values) & (values <= 0)
                if invalid.any():
                    yield _issue("log_domain", "warning", f"{name}.lines[{i}].{axis}",
                                 f"{invalid.sum()} nonpositive values on a log axis.")


def _point_to_oriented_rect_dist(px, py, cx, cy, width, height, angle_deg):
    """Exact Euclidean distance in pixels from points (px, py) to an oriented rectangle."""
    if angle_deg:
        rad = np.deg2rad(-angle_deg)
        cos_a, sin_a = np.cos(rad), np.sin(rad)
        dx = px - cx
        dy = py - cy
        lx = cos_a * dx - sin_a * dy
        ly = sin_a * dx + cos_a * dy
    else:
        lx = px - cx
        ly = py - cy
    rx = np.maximum(np.abs(lx) - width * 0.5, 0.0)
    ry = np.maximum(np.abs(ly) - height * 0.5, 0.0)
    return np.hypot(rx, ry)


def _mark_issues(ax, name, renderer, figure_legends):
    """Check observed centres and rendered marker rims on rectangular axes."""
    if ax.name != "rectilinear" or getattr(ax, "_colorbar", None) is not None:
        return
    covers = []
    annotations = [(f"{name}.text[{i}]", text) for i, text in enumerate(ax.texts)]
    for key, item in [*_legends(ax, name), *figure_legends, *annotations]:
        if not item.get_visible() or item.get_alpha() == 0:
            continue
        if isinstance(item, Legend):
            bounds = item.get_window_extent(renderer)
            shape = MplPath.unit_rectangle().transformed(
                Affine2D().scale(bounds.width, bounds.height).translate(bounds.x0, bounds.y0))
            rect = ((bounds.x0 + bounds.x1) * 0.5, (bounds.y0 + bounds.y1) * 0.5,
                    bounds.width, bounds.height, 0.0)
            covers.append((key, shape, item.get_zorder(),
                           item.get_frame_on() and item.get_frame().get_facecolor()[3] > 0, rect))
        elif item.get_text().strip():
            if isinstance(item, Annotation) and not item._check_xy(renderer):
                continue
            box = Text.get_window_extent(item, renderer)
            angle = item.get_rotation()
            bp = item.get_bbox_patch()
            has_visible_box = (
                bp is not None and bp.get_visible()
                and (bp.get_facecolor()[3] > 0 or bp.get_edgecolor()[3] > 0)
            )
            if has_visible_box and not angle:
                pb = bp.get_window_extent(renderer)
                rect = (
                    float((pb.x0 + pb.x1) * 0.5),
                    float((pb.y0 + pb.y1) * 0.5),
                    float(pb.width),
                    float(pb.height),
                    0.0,
                )
            else:
                size = box.size
                if angle:
                    plain = copy(item)
                    plain.set_rotation(0)
                    size = Text.get_window_extent(plain, renderer).size
                w, h = np.maximum(size - renderer.points_to_pixels(1.2), 0.1)
                cx, cy = box.get_points().mean(axis=0)
                rect = (float(cx), float(cy), float(w), float(h), float(angle))
            covers.append((key, _footprint(item, box, renderer),
                           item.get_zorder(), bp is not None
                           and bp.get_facecolor()[3] > 0, rect))
    series = []
    for i, line in enumerate(ax.lines):
        if (line.get_transform() == ax.transData and line.get_marker() not in (None, "", " ", "None")
                and (line.get_markevery() is None or
                     (isinstance(line.get_markevery(), int) and line.get_markevery() == 1))
                and line.get_markersize() > 0):
            r_px = float(renderer.points_to_pixels(line.get_markersize() / 2.0))
            series.append((f"lines[{i}]", line, line.get_xydata(), r_px))
    for i, points in enumerate(ax.collections):
        if isinstance(points, PathCollection) and points.get_offset_transform() == ax.transData:
            sizes = np.asarray(points.get_sizes(), dtype=float)
            if sizes.size:
                r_px = renderer.points_to_pixels(np.sqrt(np.maximum(sizes, 0.0) / np.pi))
            else:
                r_px = 0.0
            series.append((f"collections[{i}]", points, points.get_offsets(), r_px))

    for key, artist, xy, r_px in series:
        if not artist.get_visible() or not len(xy):
            continue
        points = np.ma.asarray(xy, dtype=float).filled(np.nan)
        px, py = ax.transData.transform(points).T
        finite = np.isfinite(points).all(axis=1)
        r_arr = np.asarray(r_px, dtype=float)
        if r_arr.ndim == 0:
            r_arr = np.full(px.shape, float(r_arr))
        elif len(r_arr) != len(px):
            r_arr = np.resize(r_arr, len(px))

        def inside(box, pad=0):
            return ((px >= box.x0 - pad) & (px <= box.x1 + pad)
                    & (py >= box.y0 - pad) & (py <= box.y1 + pad))
        if artist.get_alpha() is not None:
            finite &= np.broadcast_to(np.asarray(artist.get_alpha()) != 0, finite.shape)
        visible = inside(ax.bbox, .01)
        outside = finite & ~visible
        if outside.any():
            yield _issue("mark_outside", "warning", f"{name}.{key}",
                         f"{outside.sum()} marker centres outside axes. Check limits and intended zoom.")
        if artist.get_clip_on() and np.any(r_arr > 0):
            rim_margin = np.minimum.reduce([
                px - r_arr - ax.bbox.x0,
                ax.bbox.x1 - (px + r_arr),
                py - r_arr - ax.bbox.y0,
                ax.bbox.y1 - (py + r_arr),
            ])
            clipped_rim = visible & finite & (rim_margin < -0.5)
            if clipped_rim.any():
                yield _issue("rim_clip", "warning", f"{name}.{key}",
                             f"{int(clipped_rim.sum())} marker rim(s) extend past the axes edge. Adjust limits or marker size.")
        for obj, shape, level, _, rect in covers:
            if level < artist.get_zorder():
                continue
            hits = visible & finite & shape.contains_points(np.column_stack((px, py)))
            if hits.any():
                yield _issue("mark_overlap", "warning", f"{name}.{key} / {obj}",
                             f"{hits.sum()} marker centres under label bounds. Move the label or key.")
            elif np.any(r_arr > 0):
                dist = _point_to_oriented_rect_dist(px, py, *rect)
                rim_hits = visible & finite & (dist < r_arr - 0.5)
                if rim_hits.any():
                    yield _issue("mark_rim", "warning", f"{name}.{key} / {obj}",
                                 f"{int(rim_hits.sum())} marker rim(s) intersect label bounds. Increase spacing.")

    # A solid line can pass behind a filled label even without a marker.
    # Do not treat gaps in a dashed line or a frameless key as solid ink.
    for i, line in enumerate(ax.lines):
        if (not line.get_visible() or line.get_alpha() == 0 or line.get_linewidth() <= 0
                or line.get_linestyle() != "-" or line.get_transform() != ax.transData
                or line.get_marker() not in (None, "", " ", "None")):
            continue
        for obj, shape, level, filled, _ in covers:
            if not filled or level < line.get_zorder() or not ax.bbox.overlaps(shape.get_extents()):
                continue
            path = line.get_transform().transform_path(line.get_path())
            if path.intersects_path(shape):
                yield _issue("line_overlap", "warning", f"{name}.lines[{i}] / {obj}",
                             "A solid line intersects label bounds. Check the visible segment.")


def _axes_overlap_issues(fig):
    """Detect overlapping sibling visible top-level axes, excluding insets, colorbars and twins."""
    siblings = [
        (f"axes[{i}]", ax)
        for i, ax in enumerate(fig.axes)
        if ax.get_visible() and getattr(ax, "_colorbar", None) is None and ax.get_label() != "<colorbar>"
    ]
    for idx, (name_a, ax_a) in enumerate(siblings):
        box_a = ax_a.bbox
        for name_b, ax_b in siblings[idx + 1:]:
            box_b = ax_b.bbox
            inter = Bbox.intersection(box_a, box_b)
            if inter is None or inter.width <= 2.0 or inter.height <= 2.0:
                continue
            # Twin axes share an axis and intentionally occupy the exact same frame.
            if np.allclose(box_a.extents, box_b.extents, atol=1.5):
                shared_x = ax_a.get_shared_x_axes().joined(ax_a, ax_b)
                shared_y = ax_a.get_shared_y_axes().joined(ax_a, ax_b)
                if shared_x or shared_y:
                    continue
            yield _issue(
                "axes_overlap",
                "warning",
                f"{name_a} / {name_b}",
                f"Sibling axes frames overlap ({inter.width:.0f}x{inter.height:.0f} px). Adjust subplot layout.",
            )


def _bar_baseline_issues(ax, name):
    """Detect linear-scale bar charts whose value axis excludes 0."""
    if ax.name != "rectilinear" or getattr(ax, "_colorbar", None) is not None:
        return
    for container in ax.containers:
        if not isinstance(container, BarContainer):
            continue
        rects = [
            patch for patch in container.patches
            if isinstance(patch, Rectangle) and patch.get_visible() and patch.get_alpha() != 0
        ]
        if not rects:
            continue
        orientation = getattr(container, "orientation", "vertical")
        if orientation == "horizontal":
            if ax.get_xscale() != "linear":
                continue
            lo, hi = sorted(ax.get_xlim())
            bases = [p.get_x() for p in rects]
            spans = [p.get_width() for p in rects]
        else:
            if ax.get_yscale() != "linear":
                continue
            lo, hi = sorted(ax.get_ylim())
            bases = [p.get_y() for p in rects]
            spans = [p.get_height() for p in rects]
        if not any(abs(s) > 0 for s in spans):
            continue
        # Range/Gantt bars have varying bases across items; do not flag them.
        if np.ptp(bases) > 1e-6 * max(abs(hi - lo), 1.0):
            continue
        eps = 1e-9 * max(abs(lo), abs(hi), 1.0)
        if lo > eps or hi < -eps:
            yield _issue(
                "bar_nonzero_baseline",
                "warning",
                f"{name}.BarContainer",
                f"Linear bar value axis [{lo:.4g}, {hi:.4g}] excludes 0. Start bar charts at zero.",
            )
            return



def _visible_axes(container, prefix="axes"):
    for i, ax in enumerate(container):
        if ax.get_visible():
            name = f"{prefix}[{i}]"
            yield name, ax
            yield from _visible_axes(ax.child_axes, name + ".child_axes")


def _figure_legends(fig, prefix="figure"):
    yield from _legends(fig, prefix)
    for i, child in enumerate(fig.subfigs):
        if child.get_visible():
            yield from _figure_legends(child, f"{prefix}.subfigure[{i}]")


def audit_figure(fig, *, _renderer=None, _buffer=None):
    """Draw *fig* with Agg (unless pre-rendered) and return localized findings at its current size."""
    if _renderer is not None and _buffer is not None:
        renderer = _renderer
        buffer = _buffer
    else:
        renderer = RendererAgg(*fig.bbox.size, fig.dpi)
        fig.draw(renderer)
        buffer = np.asarray(renderer.buffer_rgba())
    labels = list(_labels(fig, "figure"))
    legends = list(_figure_legends(fig))
    axes = list(_visible_axes(fig.axes))
    bars = [ax._colorbar for _, ax in axes if getattr(ax, "_colorbar", None) is not None]
    issues = list(_axes_overlap_issues(fig))
    for name, ax in axes:
        labels.extend(_axes_labels(ax, name))
        issues.extend(_mark_issues(ax, name, renderer, legends))
        issues.extend(_scale_issues(ax, name, buffer, bars))
        issues.extend(_bar_baseline_issues(ax, name))
    issues.extend(_text_issues(labels, renderer, buffer, fig.bbox))
    return issues


def _dimensions(report, width, height):
    report["width_mm"] = width
    report["height_mm"] = height
    report["target_width_mm"] = report["target_width_mm"] or width
    report["target_height_mm"] = report["target_width_mm"] * (height / width) if width and height else None
    if not report["target_width_mm"]:
        report["issues"].append(_issue("width_unknown", "manual", report["format"],
                                      "Specify the intended print width in millimetres."))


def _image(report, obj, pixels=None, inches=None):
    ppi = axes_ppi = None
    if pixels and inches and all(isfinite(d) and d > 0 for d in (*pixels, *inches)):
        axes_ppi = tuple(px / length for px, length in zip(pixels, inches))
        ppi = min(axes_ppi)
    if ppi is None:
        report["issues"].append(_issue("ppi_unknown", "manual", obj,
                                      "Check pixel dimensions and placed print size."))
    elif ppi < 299.5:  # leave room for integer pixel and PNG resolution rounding
        report["issues"].append(_issue("low_ppi", "warning", obj,
                                      f"Effective resolution is {ppi:.1f} ppi. Check fine detail."))
        if report.get("format") == "pdf":
            if 92.0 <= ppi <= 100.0:
                report["issues"].append(_issue(
                    "word_svg_rasterized", "warning", obj,
                    f"Embedded raster at {ppi:.1f} ppi matches Word 2024 semi-transparent SVG rasterization (~96 ppi). "
                    "Re-export as opaque outlined SVG (framealpha=1.0) or EMF.",
                ))
            elif 190.0 <= ppi <= 210.0:
                report["issues"].append(_issue(
                    "word_png_downsampled", "warning", obj,
                    f"Embedded raster at {ppi:.1f} ppi matches Word 2024 PNG downsampling (~200 ppi). "
                    "Re-export as opaque outlined SVG or EMF, or disable Word image compression.",
                ))
    report["images"].append(dict(object=obj, pixels=pixels, effective_ppi=ppi, axes_ppi=axes_ppi))


def _png(path, report):
    # Pillow verifies data chunks but may accept a missing final IEND checksum.
    with path.open("rb") as data:
        if data.seek(0, 2) < 12:
            raise ValueError("Truncated PNG. Re-export a complete file.")
        data.seek(-12, 2)
        if data.read() != b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
            raise ValueError("Invalid PNG ending. Re-export a complete file.")
    with Image.open(path, formats=["PNG"]) as image:
        pixels = image.size
        dpi = image.info.get("dpi")
        image.verify()
    _bitmap(report, pixels, dpi)


def _tiff(path, report):
    with Image.open(path, formats=["TIFF"]) as image:
        # Do not assume Pillow's default 1 or 72 dpi is a physical measurement.
        tags = image.tag_v2
        unit = tags.get(296, 2)  # TIFF 6.0 defaults ResolutionUnit to inches.
        pixels = (tags[256], tags[257])
        dpi = None
        if 282 in tags and 283 in tags:
            dpi = tuple(float(tags[t]) * (2.54 if unit == 3 else 1) for t in (282, 283))
            if not all(isfinite(v) and v > 0 for v in dpi):
                dpi = None
        orientation = tags.get(274, 1)
        if orientation in (5, 6, 7, 8):
            pixels = pixels[::-1]
            dpi = dpi[::-1] if dpi else None
        report["tiff"] = dict(frames=image.n_frames, mode=image.mode,
                              bits=tags.get(258), compression=tags.get(259, 1),
                              alpha="A" in image.getbands() or "a" in image.getbands(),
                              bytes=path.stat().st_size)
        if image.n_frames != 1:
            report["issues"].append(_issue("multiple_frames", "warning", "tiff",
                                          "Only the first TIFF frame was measured. Check every page."))
        image.load()
        # The size reported after decoding a rotated strip varies by decoder.
        # Unitless resolutions still specify the shape of a pixel.
        _bitmap(report, pixels, dpi, physical=unit in (2, 3))


def _bitmap(report, pixels, dpi, physical=True):
    width, height = (None, None)
    aspect = pixels[1] / pixels[0]
    if dpi and min(dpi) > 0:
        aspect *= dpi[0] / dpi[1]
        if physical:
            width, height = (25.4 * n / d for n, d in zip(pixels, dpi))
    _dimensions(report, width, height)
    inches = None
    if report["target_width_mm"]:
        w = report["target_width_mm"] / 25.4
        inches = (w, w * aspect)
        report["target_height_mm"] = inches[1] * 25.4
    _image(report, report["format"], pixels, inches)


def _resolve(value):
    return value.get_object() if hasattr(value, "get_object") else value


def _embedded(font):
    subtype = font.get("/Subtype")
    if subtype == "/Type0":
        descendants = _resolve(font.get("/DescendantFonts"))
        return bool(descendants) and all(_embedded(_resolve(f)) for f in descendants)
    if subtype == "/Type3":
        glyphs = _resolve(font.get("/CharProcs")) or {}
        return bool(glyphs) and all(hasattr(_resolve(g), "get_data") and _resolve(g).get_data()
                                    for g in glyphs.values())
    descriptor = _resolve(font.get("/FontDescriptor")) or {}
    for key in ("/FontFile", "/FontFile2", "/FontFile3"):
        stream = _resolve(descriptor.get(key))
        if stream is not None and hasattr(stream, "get_data") and stream.get_data():
            return True
    return False


def _font(report, name, font):
    if not font:
        report["issues"].append(_issue("font_unknown", "manual", name,
                                       "No matching PDF font resource was found."))
        return
    subtype = str(font.get("/Subtype", "")).lstrip("/")
    embedded = _embedded(font)
    report["fonts"].append(dict(object=name, name=str(font.get("/BaseFont", "")).lstrip("/"),
                                subtype=subtype, embedded=embedded))
    if not embedded:
        report["issues"].append(_issue("font_unembedded", "warning", name,
                                       "No embedded font program found. Check substitution."))
    if subtype == "Type3":
        report["issues"].append(_issue("type3_font", "manual", name,
                                       "Check Type 3 glyphs and text editing in the destination app."))


def _linear(matrix):
    # Only the two transformed basis vectors are needed for length measurements.
    a, b, c, d = map(float, matrix[:4])
    return np.array([[a, c], [b, d]])


def _lengths(matrix):
    return tuple(hypot(*v) for v in matrix.T)


def _pdf_content(reader, report, stream, resources, prefix, matrix, seen, font=None, size=0, stroke=1.):
    """Follow painted PDF objects, including scaled and reused Form XObjects."""
    resources = _resolve(resources) or {}
    objects = _resolve(resources.get("/XObject")) or {}
    fonts = _resolve(resources.get("/Font")) or {}
    stack = []
    text_matrix = np.eye(2)
    for index, (args, op) in enumerate(ContentStream(stream, reader).operations):
        if op == b"q":
            stack.append((matrix, font, size, stroke))
        elif op == b"Q" and stack:
            matrix, font, size, stroke = stack.pop()
        elif op == b"cm":
            matrix = matrix @ _linear(args)
        elif op == b"w":
            stroke = float(args[0])
        elif op == b"gs":
            states = _resolve(resources.get("/ExtGState")) or {}
            state = _resolve(states.get(args[0])) or {}
            stroke = float(state.get("/LW", stroke))
        elif op in (b"S", b"s", b"B", b"B*", b"b", b"b*"):
            # Lower bound over stroke directions under nonuniform transforms.
            points = stroke * np.linalg.svd(matrix, compute_uv=False)[-1]
            for item in (report, report["pages"][-1]):
                if item.get("min_stroke_pt") is None or points < item["min_stroke_pt"]:
                    item.update(min_stroke_pt=float(points), min_stroke_object=f"{prefix}/stroke@{index}")
        elif op == b"Tf":
            font = (prefix + str(args[0]), _resolve(fonts.get(args[0])))
            size = abs(float(args[1]))
        elif op == b"BT":
            text_matrix = np.eye(2)
        elif op == b"Tm":
            text_matrix = _linear(args)
        elif op in (b"Tj", b"TJ", b"'", b'"'):
            strings = args[-1] if op == b"TJ" else [args[-1]]
            if not any(isinstance(s, (str, bytes)) and s.strip() for s in strings):
                continue
            report["editable_text"] = True
            name, resource = font or (prefix + "/unknown", None)
            if name not in seen:
                seen.add(name)
                _font(report, name, resource)
            points = size * _lengths(matrix @ text_matrix)[1]
            if points > 0:
                for item in (report, report["pages"][-1]):
                    if item.get("min_text_pt") is None or points < item["min_text_pt"]:
                        item.update(min_text_pt=points, min_text_object=f"{name}@{index}")
        elif op in (b"Do", b"INLINE IMAGE"):
            inline = op == b"INLINE IMAGE"
            obj = args["settings"] if inline else _resolve(objects.get(args[0]))
            name = prefix + ("/inline" if inline else str(args[0])) + f"@{index}"
            if inline or (obj and obj.get("/Subtype") == "/Image"):
                pixels = (int(obj.get("/Width", obj.get("/W", 0))),
                          int(obj.get("/Height", obj.get("/H", 0))))
                _image(report, name, pixels, _lengths(matrix / 72))
            elif obj and obj.get("/Subtype") == "/Form" and prefix.count("@") < 20:
                local = _linear(obj.get("/Matrix", [1, 0, 0, 1, 0, 0]))
                _pdf_content(reader, report, obj, obj.get("/Resources", resources), name,
                             matrix @ local, seen, font, size, stroke)
            else:
                report["issues"].append(_issue("object_unknown", "manual", name,
                                               "Inspect this unresolved PDF object manually."))


def _pdf(path, report):
    reader = PdfReader(path)
    report.update(pages=[], min_stroke_pt=None, min_stroke_object=None, min_text_object=None)
    requested = report["target_width_mm"]
    if not len(reader.pages):
        raise ValueError("PDF has no pages")
    for i, page in enumerate(reader.pages):
        box = page.cropbox
        w, h = float(box.width), float(box.height)
        if page.rotation % 180:
            w, h = h, w
        unit = float(page.user_unit)
        width, height = (d * unit * 25.4 / 72 for d in (w, h))
        if not all(isfinite(d) and d > 0 for d in (width, height)):
            raise ValueError("Invalid PDF page size")
        if i == 0:
            _dimensions(report, width, height)
        target = requested or width
        report["pages"].append(dict(width_mm=width, height_mm=height, target_width_mm=target,
                                    target_height_mm=target * (height / width), min_text_pt=None,
                                    min_text_object=None, min_stroke_pt=None, min_stroke_object=None))
        _pdf_content(reader, report, page.get_contents(), page.get("/Resources"),
                     f"page[{i + 1}]", np.eye(2) * (unit * target / width), set())


_UNITS = {"": 1, "px": 1, "in": 96, "mm": 96 / 25.4, "cm": 96 / 2.54,
          "pt": 96 / 72, "pc": 16}


def _px(value):
    match = re.fullmatch(r"\s*(\d*\.?\d+(?:[eE][+-]?\d+)?)\s*([a-z]*)\s*", value or "")
    if match and match[2] in _UNITS:
        length = float(match[1]) * _UNITS[match[2]]
        if isfinite(length) and length > 0:
            return length
    return None


def _numbers(value):
    return [float(v) for v in re.split(r"[\s,]+", value.strip()) if v]


def _svg_scale(transform):
    """Return a uniform scale, or None when distances need a full SVG renderer."""
    scale = 1
    while transform.strip():
        part = re.match(r"[\s,]*(\w+)\(([^)]*)\)", transform)
        if not part:
            return None
        function, values = part.groups()
        transform = transform[part.end():]
        if function in ("translate", "rotate"):
            continue
        if function == "scale":
            factors = _numbers(values)
            if len(factors) in (1, 2) and abs(factors[0]) == abs(factors[-1]):
                scale *= abs(factors[0])
                continue
        return None
    return scale if isfinite(scale) and scale else None


def _svg_image(node, scale, report, obj):
    href = node.get("href") or node.get("{http://www.w3.org/1999/xlink}href", "")
    width, height = _px(node.get("width")), _px(node.get("height"))
    if (scale and width and height and
            href.startswith(("data:image/png;base64,", "data:image/jpeg;base64,"))):
        data = base64.b64decode(href.split(",", 1)[1])
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as image:
            w, h = image.size
        aspect = node.get("preserveAspectRatio", "xMidYMid meet")
        if aspect != "none":
            ratio = (max if "slice" in aspect else min)(width / w, height / h)
            width, height = ratio * w, ratio * h
        _image(report, obj, (w, h), (scale * width, scale * height))
    else:
        _image(report, obj)


def _svg(path, report):
    root = ElementTree.parse(path).getroot()
    if root.tag.split("}")[-1] != "svg":
        raise ValueError("Expected an SVG root element")
    w, h = _px(root.get("width")), _px(root.get("height"))
    _dimensions(report, w * 25.4 / 96 if w else None, h * 25.4 / 96 if h else None)
    view = _numbers(root.get("viewBox", ""))
    units = w
    if view:
        if len(view) != 4 or not all(isfinite(d) and d > 0 for d in view[2:]):
            raise ValueError("Invalid SVG viewBox")
        units = view[2]
        if w and h and not np.isclose(w / h, view[2] / view[3], rtol=0.001):
            units = None
    target = report["target_width_mm"]
    inches = target / 25.4 / units if units and target else None
    if not report["target_height_mm"] and view and target:
        report["target_height_mm"] = target * (view[3] / view[2])
    incomplete_text = False
    references = {f"#{n.get('id')}": n for n in root.iter() if n.get("id")}
    active = set()

    def walk(node, scale, font_size):
        nonlocal incomplete_text
        tag = node.tag.split("}")[-1]
        if tag in {"defs", "metadata", "clipPath", "mask", "pattern"}:
            return
        if tag == "symbol" and not active:
            return
        style = dict(node.attrib)
        for rule in node.get("style", "").split(";"):
            name, _, value = rule.partition(":")
            style[name.strip()] = value.strip()
        if style.get("display") == "none" or style.get("visibility") == "hidden":
            return
        factor = _svg_scale(style.get("transform", ""))
        scale = scale * factor if factor and scale else None
        if node is not root and tag in ("svg", "symbol"):
            scale = None
        if "font-size" in style:
            font_size = _px(style["font-size"])
        elif "font" in style:
            match = re.search(r"(\d*\.?\d+(?:px|pt|mm|cm|in|pc))\b", style["font"])
            font_size = _px(match[1]) if match else None
        if tag == "use":
            href = node.get("href") or node.get("{http://www.w3.org/1999/xlink}href")
            ref = references.get(href)
            if ref is None or href in active or len(active) >= 20:
                report["issues"].append(_issue("object_unknown", "manual", node.get("id", "use"),
                                               "Inspect this unresolved SVG reference manually."))
            else:
                active.add(href)
                walk(ref, scale, font_size)
                active.remove(href)
            return
        if tag in ("text", "tspan", "textPath") and (
                (node.text or "").strip() or any((child.tail or "").strip() for child in node)):
            report["editable_text"] = True
            if font_size and scale:
                pt = font_size * scale * 72
                report["min_text_pt"] = min(report["min_text_pt"] or pt, pt)
            else:
                incomplete_text = True
        if tag == "image":
            obj = node.get("id") or f"image[{len(report['images'])}]"
            _svg_image(node, scale, report, obj)
        for child in node:
            walk(child, scale, font_size)

    walk(root, inches, None)
    if incomplete_text:
        report["issues"].append(_issue("text_size_unknown", "manual", "svg",
                                       "Some text sizes depend on viewport, CSS or transforms."))
    if report["editable_text"]:
        report["issues"].append(_issue("svg_fonts", "manual", "svg",
                                       "Check font availability and substitutions in the destination app."))


def inspect_file(path, width_mm=None):
    """Inspect a local PDF, SVG, PNG or TIFF at the specified print width, if supplied."""
    path = Path(path)
    kind = path.suffix[1:].lower()
    if kind == "tif":
        kind = "tiff"
    handlers = {"pdf": _pdf, "svg": _svg, "png": _png, "tiff": _tiff}
    if kind not in handlers:
        raise ValueError("Expected a PDF, SVG, PNG or TIFF file")
    if width_mm is not None:
        width_mm = float(width_mm)
        if not isfinite(width_mm) or width_mm <= 0:
            raise ValueError("width_mm must be finite and positive")
    issues = []
    report = dict(format=kind, target_width_mm=width_mm, editable_text=False, min_text_pt=None,
                  images=[], fonts=[], issues=issues)
    try:
        handlers[kind](path, report)
    except (PyPdfError, SyntaxError, Image.UnidentifiedImageError) as exc:
        raise ValueError(f"Cannot read {kind.upper()}. Re-export a complete, unencrypted file.") from exc
    ppis = [item["effective_ppi"] for item in report["images"]]
    report["effective_ppi"] = min((p for p in ppis if p is not None), default=None)
    if not report["editable_text"]:
        issues.append(_issue("no_live_text", "manual", kind,
                             "No live text detected. Check outlines or raster labels at print size."))
    for number, page in enumerate(report.get("pages", []), 1):
        width = page["min_stroke_pt"]
        if width is not None and width < .249:
            issues.append(_issue("thin_stroke", "warning", page["min_stroke_object"],
                                 f"Page {number}: {width:.2f} pt minimum stroke. Check hairlines at final size."))
    if report["min_text_pt"] is not None and report["min_text_pt"] < 5.99:
        issues.append(_issue("small_text", "warning", report.get("min_text_object") or kind,
                             f"Smallest measured text is {report['min_text_pt']:.1f} pt at print size."))
    issues.append(_issue("visual_review", "manual", kind,
                         "Review the export at print size for clipping, overlap and legibility."))
    return report
