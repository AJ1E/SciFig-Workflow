# Check figures at publication size

[Home](../README.md) · [File checks](checks.md) · [简体中文](journals.zh-CN.md)

Measure the **placed width** in the author template. An 8 pt label placed at 75% prints at 6 pt. Test the export at two widths to see which placement preserves labels and line weights.

```sh
scifig-workflow gallery --case paired --out figures
scifig-workflow check figures/paired/figure.pdf --width-mm 88.9 --profile ieee --art line
scifig-workflow check figures/paired/figure.pdf --width-mm 182 --profile ieee --art line
```

Use profiles on individual figure files. In a multipage PDF, the requested width applies to **each page**. To inspect a complete manuscript at its actual page size, omit both the figure profile and the width override.

## Reading the findings

The offline [profile data](../src/scifig_workflow/profiles.json) record scope, sources and review date. The checks add `profile_*` findings to the base audit. **Error** flags a measured conflict with a requirement under the stated assumptions. **Warning** signals a recommendation, a publisher-level target or a possible mismatch. **Manual** identifies evidence to inspect yourself. Generic warnings such as text below 6 pt can coexist with venue guidance. No result certifies acceptance.

Use `--art` with `--profile` to describe **raster content**. A vector line has no ppi. For a PDF with editable axes and a photograph, select `photo` for the embedded bitmap. If text or lines are baked into the same bitmap as the photograph, select `combination`. Select `line` for black-and-white line art. The default `auto` uses the lowest common raster threshold and flags uncertain types where they matter. A declaration applies to every measured image. For unlike bitmaps, compare each object with its own requirement.

Effective ppi depends on pixels and final placement. A 1,200 px image spans 4 inches at 300 ppi. IEEE's strict photo threshold requires a smaller placement or more original pixels. Near a cutoff, confirm the placement because PNG resolution metadata is rounded. Changing the tag cannot recover lost detail.

## Scope and sources

Reviewed **2026-12-31**. Check the current instructions for your article and submission stage.

### `ieee` · Journal graphics

[IEEE Author Center](https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/) gives typical widths of 88.9 and 182 mm. Prefer vector PS, EPS or PDF. Non-vector color and grayscale require **over 300 dpi** and black-and-white line art **over 600 dpi**. Equality fails. Check the individual journal's template.

### `nature` · Final print artwork

Use [Nature's final submission instructions](https://www.nature.com/nature/for-authors/final-submission) when an editor requests production files. Standard widths are 89 and 183 mm, with 120–136 mm when needed. The full page depth is 247 mm. Allow room for the legend. Check 5–7 pt sans-serif text, 8 pt bold upright lowercase panel letters and 0.25–1 pt strokes at print size. Keep labels, line work and overlays editable. Supply photos at **at least 300 dpi** at their largest intended size. Extended Data follows separate rules.

For `--art line`, this profile asks for editable vectors. No raster density can meet that criterion. A PNG or TIFF declared as line or combination art triggers an error. Embedded bitmaps need a manual check of the line work. PNG and SVG also prompt a review of print formats.

The [illustrated guide](https://www.nature.com/documents/Final_guide_to_authors.pdf) shows layout examples. The [broader Nature journals artwork PDF](https://www.nature.com/documents/NRJs-guide-to-preparing-final-artwork.pdf) lists 88 and 180 mm for original research. This profile follows the journal page where the guides differ. Its linked Research Figure Guide site returned HTTP 404 during review.

### `signal-processing` · Elsevier guidance only

The [Signal Processing Guide for Authors](https://www.sciencedirect.com/journal/signal-processing/publish/guide-for-authors) returned HTTP 403 during review. **All numerical checks here are publisher-level warnings.** Verify journal-specific dimensions, formats, exceptions and AI policies before submission.

The [sizing table](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing) gives 90, 140 and 190 mm column targets and suggests 7 pt body labels and at least 6 pt scripts. [Artwork types](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-types) give 300 dpi for photos, 500 for combination bitmaps and 1000 for bitmap line art, rising to 1200 for very fine lines. Keep a vector master. Check [accepted formats](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-formats-checklist), embedded fonts and separate captions.

### `plos-one` · Main figures after provisional Editorial Accept

[PLOS ONE](https://journals.plos.org/plosone/s/figures) requires **TIFF or EPS** at this stage. PDF, SVG and PNG are intermediate files here and trigger a format error. Supporting Information has its own rules.

For a final TIFF, substitute your filename and intended width below. Check both values in `images[].axes_ppi` against the range. The tool flags multiple frames and alpha channels, and warns about compression, color mode, bit depth or size. Inspect layers, margins and labels separately. Use another tool to inspect EPS.

```sh
scifig-workflow check figure.tif --width-mm 101.6 --profile plos-one
```

Check 66.8–190.5 mm width and up to 222.3 mm height **excluding white space**, 300–600 dpi, 8–12 pt Arial, Times or Symbol, RGB (8 bits/channel) or grayscale. Keep each figure on one page and below 10 MB. Flatten TIFF, remove alpha and use LZW compression. Embed or outline EPS fonts. Keep captions in the manuscript.

### `chi-2026` · Publication-ready materials

[CHI 2026](https://chi2026.acm.org/publication-ready-author-instructions/) recommends vectors where possible. The profile adds no numeric dpi limit. Check meaningful alt text in **both TAPS source and PCS**, caption placement, panel grouping, file names and HTML5 output.

**Example alt text for synthetic data** — Ten of twelve participants responded faster at the second measurement. The two upward lines indicate slower responses.

## Limits of inspection

Suggested column widths allow 0.5 mm for rounding in this tool. Canvas dimensions include margins. Oversized PLOS canvases need a content measurement. Only measured minima can be compared with the type and stroke ranges. A small minimum cannot reveal oversized labels elsewhere. Inspect the final layout at actual size for clipping, legend order, color and grayscale legibility. Verify captions, sampling units, uncertainty, permissions and accessibility separately.

[Compare single and double columns on a LaTeX page](placement.md)
