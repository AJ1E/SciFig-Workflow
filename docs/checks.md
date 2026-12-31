# Check a figure at print size

[Home](../README.md) · [Gallery](gallery.md) · [简体中文](checks.zh-CN.md)

Run `audit_figure` while you still have the Matplotlib objects. After export, use `check` on the actual file at the width it will occupy in the manuscript. You can also check an existing export from another plotting application without recreating the plot.

## Try it

This example creates a four-inch (101.6 mm) figure and measures it at half width. The 10 pt label becomes 5 pt. The PDF still contains vector text, so increasing raster resolution alone will leave the printed label just as small.

```python
import matplotlib as mpl
from matplotlib.figure import Figure
from scifig_workflow import audit_figure, inspect_file

fig = Figure(figsize=(4, 2), layout="constrained")
ax = fig.subplots()
ax.plot([0, 1, 2], [2, 3, 6])
ax.set_xlabel("Elapsed time (s)", fontsize=10)
ax.set_ylabel("Distance (m)", fontsize=10)
for issue in audit_figure(fig):
    print(issue["object"], issue["message"])

with mpl.rc_context({"pdf.fonttype": 42}):
    fig.savefig("distance.pdf")
report = inspect_file("distance.pdf", width_mm=50.8)
print(report["min_text_pt"], report["issues"])
```

Compare the same file at two widths from the command line.

```sh
scifig-workflow check distance.pdf --width-mm 50.8
scifig-workflow check distance.pdf --width-mm 101.6
```

## Read the findings

Each finding has a stable `code`, a `severity`, an `object` locator and a `message`. An `error` identifies a measured defect such as text bounds beyond the frame. A `warning` indicates a risk worth inspecting. A `manual` item asks for context or visual judgment. A clean export still carries `visual_review`. Compare the final rendering with the source, including the signs, units, labels and mappings between colors and values.

### Live Matplotlib figure

| Finding | What to check |
| --- | --- |
| `text_clipped`, `text_near_edge` | Agg measures titles, annotations, tick labels, axis labels, legends and figure text. More than 0.5 pt past the frame or rectangular clip box is an error. Less than 1 pt of clearance triggers a warning. Leave room for subtitles or shorten the text. |
| `text_overlap` | Two oriented text rectangles intersect after a 0.6 pt inset per side. Check the two named labels. Try fewer ticks, more space or shorter wording. |
| `low_contrast` | Estimated text contrast against a dominant local background falls below 3∶1. Check transparency, texture and the actual print background. |
| `empty_colorbar`, `missing_colorbar` | A blank or uniformly filled bar triggers an error. Review intentional exceptions. A scalar image or mesh without a recognized key gets a manual reminder. A shared scale, caption or calibrated grayscale image may explain it. |
| `flat_scale`, `empty_scale`, `log_domain` | Check equal color limits, a layer with no finite unmasked scalar values, or nonpositive line coordinates on a log axis. Verify the data before changing the scale. |

The audit draws with Agg at the figure's current size. This can run Matplotlib's layout engine. Text rectangles approximate glyphs. Multiline text, custom artists, arrows, nonrectangular clipping, intentionally uniform bars and nonlinear scales need visual review. An inset colorbar can cover data even if every label is clear. A tight save, another backend or font substitution can change the final bounds.

### Exported file

`width_mm` and `height_mm` describe the source. `target_width_mm` and `target_height_mm` describe proportional placement. Without an override, the check uses the file's own size when known. `min_text_pt` and `effective_ppi` are the smallest measurable text size and raster resolution at that placement. Inspect individual entries in `images` and `fonts`. A null minimum can mean that no such object exists or that it could not be measured. Check the findings for uncertainty.

| Format | How to interpret the evidence |
| --- | --- |
| PDF | Uses each page's CropBox, rotation and user unit. Top-level dimensions describe page one. The minima span all pages. Text-showing operations identify used font resources. The check follows descendant font descriptors and embedded program streams. Type 3 glyph programs get a separate reminder. Raster measurements follow placement transforms, including reused Form XObjects. |
| SVG | Absolute lengths use 96 CSS pixels per inch. Estimates use the viewBox, inline styles, simple uniform scaling and embedded PNG/JPEG dimensions. External images are never fetched. CSS rules, nested viewports including `<use>` of `<symbol>` (scale unknown), unsupported transforms and font substitution can change the result. |
| TIFF | Accepts .tif and .tiff. Measures the first frame only and warns on additional frames. Reads orientation, units and both resolution axes. Unitless ratios still determine pixel aspect at a supplied width. Check rasterized text by eye. |
| PNG | Uses the pixel dimensions and optional resolution metadata. With no metadata, supply the intended width. For example, 1200 pixels at 101.6 mm gives 300 ppi. A PNG carries no live text. |

`editable_text` records detection of PDF text-showing operations or SVG text elements. Test editing and copy/paste in the destination application. Embedded subsets can lack characters needed for a change. Outlined text, scanned labels and text inside a raster image cannot be measured as live type. A vector-only drawing has no raster PPI. Upsampling can raise reported PPI without restoring missing detail.

The generic `small_text` and `low_ppi` warnings use 6 pt and 300 ppi, with small rounding tolerances. A publisher may specify different minima for labels, photographs and line art. Verify current requirements independently. The file check reads structure and metadata. It cannot certify visible clipping, contrast, scientific accuracy or journal compliance. Open the final document at actual size and inspect a printed proof when practical.

## Look for obscured observations

`mark_outside` checks marker centres beyond rectangular axes. `mark_overlap` checks scatter and line-marker centres against legends and annotations. `line_overlap` flags unmarked solid lines crossing a filled text box or key. Each data locator starts at an axis such as `axes[0]`. The other object may be a shared key such as `figure.legend[0]`. Transparency, dashes, marker edges, complex clipping and selectively drawn markers can cause false positives or misses. See [measured counterexamples](validation.md), the [grayscale edition](accessibility.md) and a [manuscript page](placement.md) with PDF stroke, object and page measurements.
