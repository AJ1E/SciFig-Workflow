"""Offline venue guidance for measurements returned by audit.inspect_file."""

from __future__ import annotations

from copy import deepcopy
from importlib.resources import files
import json
from math import isclose, isfinite


PROFILES = json.loads(files(__package__).joinpath("profiles.json").read_text(encoding="utf-8"))
ART_TYPES = ("auto", "photo", "line", "combination")


def _measured(value):
    return value is not None and isfinite(value) and value > 0


def _size_checks(page, obj, rules, add):
    width = page.get("target_width_mm")
    height = page.get("target_height_mm")
    bands = rules.get("suggested_widths_mm")
    if not _measured(width):
        add("width_unknown", "manual", obj, "Supply the final placement width in mm.")
    elif bands:
        # Allow 0.5 mm for rounding of nominal column widths.
        if not any(lo - 0.5 <= width <= hi + 0.5 for lo, hi in bands):
            sizes = ", ".join(str(lo) if lo == hi else f"{lo}-{hi}" for lo, hi in bands)
            add("width", "warning", obj,
                f"Placed width {width:.2f} mm. Typical widths are {sizes} mm.")
    elif "width_range_mm" in rules:
        lo, hi = rules["width_range_mm"]
        if width < lo - 1e-8 or width > hi + 1e-8:
            # The content can be smaller than the canvas due to white margins.
            add("width", "error" if width < lo else "warning", obj,
                f"Canvas width {width:.2f} mm. Check content width against {lo}-{hi} mm.")
    if "max_height_mm" in rules:
        limit = rules["max_height_mm"]
        if not _measured(height):
            add("height_unknown", "manual", obj, "Verify the final figure height.")
        elif height > limit + 1e-8:
            add("height", "warning", obj,
                f"Canvas height {height:.2f} mm exceeds {limit} mm. Check margins and legend.")


def _detail_checks(page, obj, rules, add):
    for detail in ("text", "stroke"):
        rule = rules.get(f"{detail}_pt")
        if not rule:
            continue
        value = page.get(f"min_{detail}_pt")
        target = page.get(f"min_{detail}_object") or obj
        if detail == "stroke" and value == 0:
            add(detail, rule["severity"], target,
                "A zero-width PDF stroke is device dependent. Check this hairline at print size.")
        elif not _measured(value):
            add(f"{detail}_unknown", "manual", obj,
                f"Check {detail} at final size if present. No reliable minimum was measured.")
        elif value < rule["min"] - 1e-8:
            add(detail, rule["severity"], target,
                f"Smallest measured {detail} is {value:.3g} pt, below {rule['min']} pt.")
        elif "max" in rule and value > rule["max"] + 1e-8:
            # A minimum above the upper limit is evidence. A minimum within
            # the range cannot establish that every label or stroke fits.
            add(detail, rule["severity"], target,
                f"Even the smallest measured {detail} ({value:.3g} pt) exceeds "
                f"{rule['max']} pt. Review applicable exceptions.")


def _raster_checks(report, rules, art, add):
    kind = report["format"]
    images = report.get("images", [])
    if not images:
        if kind in ("png", "tiff") or art in ("photo", "combination"):
            add("image_unknown", "manual", kind,
                "No raster measurements found. Confirm the declared artwork type and placement.")
        return

    rule = rules["ppi"]
    minima = rule["minimum"]
    if art == "auto" and (len(set(minima.values())) > 1 or "line" not in minima):
        add("art_unknown", "manual", kind,
            "Only the common raster floor was checked. Specify --art for known content "
            "and review each embedded bitmap if types differ.")
    if art != "auto" and art not in minima:
        add("ppi_inapplicable", "manual", kind,
            "No raster ppi threshold applies to this artwork. Inspect line work as editable vectors.")
        return
    limit = min(minima.values()) if art == "auto" else minima[art]
    op = rule["operator"]
    for image in images:
        ppi = image.get("effective_ppi")
        obj = image["object"]
        if not _measured(ppi):
            add("ppi_unknown", "manual", obj, "Determine effective ppi at final placement.")
            continue
        # A nominal PNG dpi tag is quantized to whole pixels per metre.
        # A value near a cutoff from metadata alone needs a placement check.
        inferred = (kind == "png" and _measured(report.get("width_mm"))
                    and report["width_mm"] == report.get("target_width_mm"))
        if inferred and any(abs(ppi - n) <= 0.0127 for n in (limit, rule.get("maximum", limit))):
            add("ppi_boundary", "manual", obj,
                f"PNG resolution metadata rounds near {ppi:.0f} ppi. Verify actual print width.")
            continue
        equal = isclose(ppi, limit, rel_tol=1e-10)
        if (equal and op == ">") or (not equal and ppi < limit):
            add("ppi", rule["severity"], obj,
                f"Measured {ppi:.5g} ppi at placement. Target {op} {limit} ppi.")
        highest = max(image.get("axes_ppi") or [ppi])
        if "maximum" in rule and highest > rule["maximum"] + 1e-8:
            add("ppi", rule["severity"], obj,
                f"Highest axis resolution {highest:.5g} ppi. Target <= {rule['maximum']} ppi.")


def apply_profile(report, profile, art="auto"):
    """Return a new inspection report with sourced, scoped venue findings.

    The artwork declaration describes raster content, including embedded images.
    It never gives pure vectors a pixel resolution. Mixed raster types need
    per-object review. Generic audit issues remain independent of venue checks.
    """
    if profile not in PROFILES:
        raise ValueError(f"Unknown profile {profile!r}. Choose from {', '.join(PROFILES)}.")
    if art not in ART_TYPES:
        raise ValueError(f"Unknown art {art!r}. Choose from {', '.join(ART_TYPES)}.")
    rules = PROFILES[profile]
    kind = report["format"]
    issues = list(report["issues"])

    def add(code, severity, obj, message):
        issues.append(dict(code=f"profile_{code}", severity=severity, object=obj,
                           message=f"[{profile}] {message}"))

    if "required_formats" in rules and kind not in rules["required_formats"]:
        formats = " or ".join(rules["required_formats"]).upper()
        add("format", "error", kind, f"Final main figure requires {formats}. Recheck after conversion.")
    if profile == "plos-one" and kind == "tiff":
        info = report["tiff"]
        if info["frames"] != 1:
            add("frames", "error", kind, "Submit one flattened page per figure.")
        if info["alpha"]:
            add("alpha", "error", kind, "Flatten transparency on the intended background.")
        if info["compression"] != 5:
            add("compression", "warning", kind, "Save a copy with lossless LZW compression.")
        if info["mode"] not in ("RGB", "L", "RGBA", "LA") or set(info["bits"] or ()) != {8}:
            add("color", "warning", kind, "Check RGB or grayscale and bit depth before submission.")
        if info["bytes"] >= 10_000_000:
            add("size", "warning", kind, "Check the 10 MB file size limit.")
    if profile == "nature":
        if art in ("line", "combination") and kind in ("png", "tiff"):
            add("vector", "error", kind, "Export line work and text as editable vectors.")
        elif art in ("line", "combination") and report["images"]:
            add("vector", "manual", kind, "Check whether any line work was rasterized.")
        if kind in ("png", "svg"):
            add("format", "warning", kind, "Check the listed print formats before submission.")
    if profile == "chi-2026" and kind in ("png", "tiff") and art != "photo":
        add("vector", "warning", kind, "CHI recommends vector graphics wherever possible.")

    if "ppi" in rules:
        _raster_checks(report, rules, art, add)
    pages = report.get("pages")
    for index, page in enumerate(pages or [report], 1):
        obj = f"page[{index}]" if pages else kind
        if "suggested_widths_mm" in rules or "width_range_mm" in rules:
            _size_checks(page, obj, rules, add)
        _detail_checks(page, obj, rules, add)
    for item in rules["manual"]:
        add("review", "manual", kind, item)
    return dict(report, issues=issues, profile=dict(deepcopy(rules), id=profile, art=art))
