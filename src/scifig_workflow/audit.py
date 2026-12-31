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
from matplotlib.collections import QuadMesh
from matplotlib.colors import Normalize, to_rgba
from matplotlib.legend import Legend
from matplotlib.path import Path as MplPath
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Affine2D, Bbox
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import ContentStream


def _issue(code, severity, obj, message):
    return dict(code=code, severity=severity, object=obj, message=message)


def _labels(container, name):
    for i, text in enumerate(container.texts):
        yield f"{name}.text[{i}]", text
    for i, legend in enumerate(c for c in container.get_children() if isinstance(c, Legend)):
        if legend.get_visible():
            yield f"{name}.legend[{i}].title", legend.get_title()
            for j, text in enumerate(legend.get_texts()):
                yield f"{name}.legend[{i}].label[{j}]", text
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


def _visible_axes(container, prefix="axes"):
    for i, ax in enumerate(container):
        if ax.get_visible():
            name = f"{prefix}[{i}]"
            yield name, ax
            yield from _visible_axes(ax.child_axes, name + ".child_axes")


def audit_figure(fig):
    """Draw *fig* with Agg and return localized findings at its current size."""
    renderer = RendererAgg(*fig.bbox.size, fig.dpi)
    fig.draw(renderer)
    buffer = np.asarray(renderer.buffer_rgba())
    labels = list(_labels(fig, "figure"))
    axes = list(_visible_axes(fig.axes))
    bars = [ax._colorbar for _, ax in axes if getattr(ax, "_colorbar", None) is not None]
    issues = []
    for name, ax in axes:
        labels.extend(_axes_labels(ax, name))
        issues.extend(_scale_issues(ax, name, buffer, bars))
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
    ppi = None
    if pixels and inches and all(isfinite(d) and d > 0 for d in (*pixels, *inches)):
        ppi = min(px / length for px, length in zip(pixels, inches))
    if ppi is None:
        report["issues"].append(_issue("ppi_unknown", "manual", obj,
                                      "Check pixel dimensions and placed print size."))
    elif ppi < 299.5:  # leave room for integer pixel and PNG resolution rounding
        report["issues"].append(_issue("low_ppi", "warning", obj,
                                      f"Effective resolution is {ppi:.1f} ppi. Check fine detail."))
    report["images"].append(dict(object=obj, pixels=pixels, effective_ppi=ppi))


def _png(path, report):
    with Image.open(path, formats=["PNG"]) as image:
        pixels = image.size
        dpi = image.info.get("dpi")
        image.verify()
    width, height = (None, None)
    if dpi and min(dpi) > 0:
        width, height = (25.4 * n / d for n, d in zip(pixels, dpi))
    _dimensions(report, width, height)
    inches = None
    if report["target_width_mm"]:
        w = report["target_width_mm"] / 25.4
        inches = (w, w * (height / width if width else pixels[1] / pixels[0]))
        report["target_height_mm"] = inches[1] * 25.4
    _image(report, "png", pixels, inches)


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


def _pdf_content(reader, report, stream, resources, prefix, matrix, seen, font=None, size=0):
    """Follow painted PDF objects, including scaled and reused Form XObjects."""
    resources = _resolve(resources) or {}
    objects = _resolve(resources.get("/XObject")) or {}
    fonts = _resolve(resources.get("/Font")) or {}
    stack = []
    text_matrix = np.eye(2)
    for index, (args, op) in enumerate(ContentStream(stream, reader).operations):
        if op == b"q":
            stack.append((matrix, font, size))
        elif op == b"Q" and stack:
            matrix, font, size = stack.pop()
        elif op == b"cm":
            matrix = matrix @ _linear(args)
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
                report["min_text_pt"] = min(report["min_text_pt"] or points, points)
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
                             matrix @ local, seen, font, size)
            else:
                report["issues"].append(_issue("object_unknown", "manual", name,
                                               "Inspect this unresolved PDF object manually."))


def _pdf(path, report):
    reader = PdfReader(path)
    report["pages"] = []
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
                                    target_height_mm=target * (height / width)))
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
        if "font-size" in style:
            font_size = _px(style["font-size"])
        elif "font" in style:
            match = re.search(r"(\d*\.?\d+(?:px|pt|mm|cm|in|pc))\b", style["font"])
            font_size = _px(match[1]) if match else None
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
    """Inspect a local PDF, SVG or PNG at the specified print width, if supplied."""
    path = Path(path)
    kind = path.suffix[1:].lower()
    handlers = {"pdf": _pdf, "svg": _svg, "png": _png}
    if kind not in handlers:
        raise ValueError("Expected a PDF, SVG or PNG file")
    if width_mm is not None:
        width_mm = float(width_mm)
        if not isfinite(width_mm) or width_mm <= 0:
            raise ValueError("width_mm must be finite and positive")
    issues = []
    report = dict(format=kind, target_width_mm=width_mm, editable_text=False, min_text_pt=None,
                  images=[], fonts=[], issues=issues)
    try:
        handlers[kind](path, report)
    except (PyPdfError, ElementTree.ParseError, Image.UnidentifiedImageError) as exc:
        raise ValueError(f"Cannot read {kind.upper()}. Re-export a complete, unencrypted file.") from exc
    ppis = [item["effective_ppi"] for item in report["images"]]
    report["effective_ppi"] = min((p for p in ppis if p is not None), default=None)
    if not report["editable_text"]:
        issues.append(_issue("no_live_text", "manual", kind,
                             "No live text detected. Check outlines or raster labels at print size."))
    if report["min_text_pt"] is not None and report["min_text_pt"] < 5.99:
        issues.append(_issue("small_text", "warning", kind,
                             f"Smallest measured text is {report['min_text_pt']:.1f} pt at print size."))
    issues.append(_issue("visual_review", "manual", kind,
                         "Review the export at print size for clipping, overlap and legibility."))
    return report
