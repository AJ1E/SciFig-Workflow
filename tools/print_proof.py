"""Draw the signed heatmap and measure the published color PNG under four simulations."""
import argparse
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import matplotlib as mpl
import numpy as np
from colorspacious import cspace_convert
from PIL import Image, ImageDraw, ImageFont, ImageOps

CASE = Path(__file__).resolve().parents[1] / "gallery" / "heatmaps"
SIZE = (2160, 1320)
DPI = 300
SITES = ("Inlet", "Basin")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DEPTHS = range(0, 26, 5)
FONTS = Path(mpl.get_data_path()) / "fonts" / "ttf"
WEIGHTS = [0.2126, 0.7152, 0.0722]
# Regression checks for the gallery example. Regenerate the measurements if
# the source artwork changes. Columns follow the table in docs/accessibility.md.
EXPECTED = {
    "original": (1.68, 35.58, 26, 0),
    "grayscale": (0.00, 10.87, 1276, 49),
    "protanomaly": (1.20, 28.60, 48, 0),
    "deuteranomaly": (1.28, 32.29, 29, 0),
    "tritanomaly": (2.36, 38.88, 17, 0),
    "signed print": (34.27, 50.40, 0, 0),
}


def inputs():
    manifest = json.loads((CASE / "manifest.json").read_text(encoding="utf8"))
    for file in ("data.csv", "figure.png"):
        if hashlib.sha256((CASE / file).read_bytes()).hexdigest() != manifest["files"][file]:
            raise ValueError(f"Gallery manifest mismatch for {file}")
    with Image.open(CASE / "figure.png") as im:
        if im.mode != "RGBA" or im.size != SIZE or im.getextrema()[-1] != (255, 255):
            raise ValueError("Expected the opaque RGBA heatmap at gallery resolution.")
        np.testing.assert_allclose(im.info["dpi"], DPI, atol=.01)
        original = im.convert("RGB")
    values = np.full((2, 6, 12), np.nan)
    with (CASE / "data.csv").open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (SITES.index(row["site"]), DEPTHS.index(int(row["depth_m"])),
                   range(1, 13).index(int(row["month"])))
            v = Decimal(row["anomaly_C"])
            if not np.isnan(values[key]) or not v.is_finite() or abs(v) > 3 or v * 100 != int(v * 100):
                raise ValueError(f"Invalid or repeated cell at {key}")
            values[key] = float(v)
    if np.isnan(values).any():
        raise ValueError("Missing cell in the 2 x 6 x 12 grid.")
    np.testing.assert_equal([np.sum(values < 0), np.sum(values > 0)], [73, 70])
    np.testing.assert_equal(values[1, 2, [5, 11]], [-.01, 0.])
    np.testing.assert_equal(values[1, 0, [2, 7]], [-1.82, 1.97])
    return original, values


def shade(v):
    # Deliberate jumps either side of zero. Nearby values can share an 8-bit shade.
    if v < 0:
        return round(175 - 23 * v)
    if v > 0:
        return round(90 - 22 * v)
    return 140


def draw(values):
    page = Image.new("L", SIZE, 255)
    pen = ImageDraw.Draw(page)
    regular = ImageFont.truetype(FONTS / "DejaVuSans.ttf", 36)
    bold = ImageFont.truetype(FONTS / "DejaVuSans-Bold.ttf", 46)
    boxes = []

    def text(x, y, label, font=regular, ink=28, anchor="mm"):
        l, t, r, b = pen.textbbox((x, y), label, font=font, anchor=anchor)
        if not (10 < l < r < SIZE[0]-10 and 10 < t < b < SIZE[1]-10):
            raise ValueError(f"Text outside margin: {label}")
        if any(l < right and r > left and t < bottom and b > top for left, top, right, bottom in boxes):
            raise ValueError(f"Text collision: {label}")
        boxes.append((l, t, r, b))
        pen.text((x, y), label, font=font, fill=ink, anchor=anchor)

    text(36, 69, "Temperature anomaly (°C)", bold, anchor="lm")
    for x in range(-540, 541):
        pen.line((1510+x, 26, 1510+x, 57), fill=shade(x / 180))
    for v in range(-3, 4):
        x = 1510 + 180*v
        pen.line((x, 58, x, 68), fill=28, width=3)
        text(x, 94, f"{v:+d}".replace("-", "−") if v else "0")

    for i, site in enumerate(SITES):
        y = 230 + i*565
        text(35, y-39, site, bold, anchor="lm")
        for k, month in enumerate(MONTHS):
            text(280 + k*160, y-39, month)
        axis = Image.new("L", (250, 54), 255)
        ImageDraw.Draw(axis).text((125, 27), "Depth (m)", fill=28, anchor="mm", font=regular)
        left, top, right, bottom = ImageOps.invert(axis).getbbox()
        if min(left, top, axis.width-right, axis.height-bottom) < 3:
            raise ValueError("Depth label too close to the crop boundary.")
        page.paste(axis.transpose(Image.Transpose.ROTATE_90), (26, y+115))
        for j, depth in enumerate(DEPTHS):
            cy = y + 40 + 80*j
            text(169, cy, str(depth), anchor="rm")
            for k, v in enumerate(values[i, j]):
                cx = 280 + k*160
                pen.rectangle((cx-78, cy-38, cx+78, cy+38), fill=shade(v))
                label = f"{v:+.2f}".replace("-", "−") if v else "0.00"
                text(cx, cy, label, ink=255 if v > 0 else 0)
    return page


def proof(page, values):
    """Measure actual ink and fills in the decoded grayscale PNG."""
    if page.mode != "L" or page.size != SIZE:
        raise ValueError("Wrong print mode or dimensions.")
    np.testing.assert_allclose(page.info["dpi"], DPI, atol=.01)
    l, t, r, b = ImageOps.invert(page).getbbox()
    if min(l, t, page.width-r, page.height-b) < 10:
        raise ValueError("Ink at the edge of the page.")
    gray = np.asarray(page)
    ramp = gray[40, 970:2051]
    if np.any(ramp[1:] > ramp[:-1]) or tuple(ramp[::540]) != (244, 140, 24):
        raise ValueError("Incorrect grayscale ramp.")
    cells = np.empty(values.shape, dtype=np.uint8)
    contrast = []
    regular = ImageFont.truetype(FONTS / "DejaVuSans.ttf", 36)
    for i, j, k in np.ndindex(values.shape):
        top, left = 232 + i*565 + j*80, 202 + k*160
        tile = gray[top:top+77, left:left+157]
        bg = cells[i, j, k] = tile[0, 0]
        v = values[i, j, k]
        ink = 255 if v > 0 else 0
        # Reconstruct each tile independently, including the sign and decimal places.
        prefix = "+" if v > 0 else "−" if v < 0 else ""
        expected = Image.new("L", (157, 77), shade(v))
        ImageDraw.Draw(expected).text((78, 38), prefix + f"{abs(v):.2f}",
                                      fill=ink, anchor="mm", font=regular)
        if not np.array_equal(tile, np.asarray(expected)) or np.count_nonzero(tile == ink) < 100:
            raise ValueError(f"Unexpected tile at {(i, j, k)} for {v}")
        yy, xx = np.nonzero(tile != bg)
        if min(xx.min(), 156-xx.max(), yy.min(), 76-yy.max()) < 8:
            raise ValueError(f"Insufficient text clearance for {v}")
        luminance = cspace_convert(np.repeat([[ink], [bg]], 3, axis=1) / 255,
                                   "sRGB1", "sRGB1-linear") @ WEIGHTS
        contrast.append((max(luminance)+.05) / (min(luminance)+.05))
    np.testing.assert_equal(round(float(min(contrast)), 2), 6.25)
    np.testing.assert_equal(cells[1, 0, [2, 7]], [217, 47])
    print(f"Lowest cell text contrast: {min(contrast):.2f}:1")
    return np.repeat(cells[..., None], 3, axis=-1)


def simulations(original):
    # Map each distinct RGB triplet once, then reconstruct every pixel.
    colors, indices = np.unique(np.asarray(original).reshape(-1, 3), axis=0, return_inverse=True)
    rgb = colors / 255
    luminance = cspace_convert(rgb, "sRGB1", "sRGB1-linear") @ WEIGHTS
    gray = np.repeat(luminance[:, None], 3, axis=1)

    def mapped(palette):
        lut = np.rint(np.clip(palette, 0, 1) * 255).astype(np.uint8)
        return Image.fromarray(lut[indices].reshape(SIZE[1], SIZE[0], 3))

    yield "grayscale", mapped(cspace_convert(gray, "sRGB1-linear", "sRGB1")).convert("L")
    for kind in ("protanomaly", "deuteranomaly", "tritanomaly"):
        cvd = {"name": "sRGB1+CVD", "cvd_type": kind, "severity": 100}
        yield kind, mapped(cspace_convert(rgb, cvd, "sRGB1"))


def measure(name, colors, values):
    jab = cspace_convert(colors / 255, "sRGB1", "CAM02-UCS")
    distances = np.linalg.norm(jab[values < 0][:, None] - jab[values > 0], axis=-1)
    same = np.all(colors[values < 0][:, None] == colors[values > 0], axis=-1)
    row = (round(float(distances.min()), 2), round(float(np.median(distances)), 2),
           np.count_nonzero(distances < 5), np.count_nonzero(same))
    print(f"{name:14} {row[0]:6.2f}  {row[1]:6.2f}  {row[2]:4} / {distances.size}  {row[3]:4}")
    np.testing.assert_equal(row, EXPECTED[name])


def main(folder):
    original, values = inputs()
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "heatmaps-print.png"
    draw(values).save(path, dpi=(DPI, DPI))
    with Image.open(path) as page:
        printed = proof(page, values)
    print("View               min  median   pairs < 5    ties")
    # Centers of the two 6-by-12 meshes in the gallery PNG, in CSV key order.
    y = np.array([136, 768])[:, None, None] + np.arange(6)[:, None]*88
    x = 212 + np.arange(12)*144
    for name, view in [("original", original), *simulations(original)]:
        if name != "original":
            view.save(folder / f"{name}.png", dpi=(DPI, DPI))
        colors = np.asarray(view.convert("RGB"))[y, x]
        np.testing.assert_equal(colors[1, 2, 5], colors[1, 2, 11])
        if name == "original":
            np.testing.assert_equal(colors[1, 2, 5], [248, 248, 245])
        if name == "grayscale":
            np.testing.assert_equal(colors[1, 0, [2, 7]], np.full((2, 3), 144))
        measure(name, colors, values)
    measure("signed print", printed, values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="A new directory")
    main(parser.parse_args().out)
