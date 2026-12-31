# Check at the published size

[Home](../README.md) · [File checks](checks.md) · [简体中文](journals.zh-CN.md)

First choose the target journal, year, article type and submission stage. Measure the **placed** figure in the author template. An 8 pt label placed at 75% prints at 6 pt. Regenerate at the intended width before adjusting type. A pure vector line has no pixel resolution. Check each raster inside a PDF at its placed width.

| Scope | What to verify | Evidence checked 2026-12-31 |
| --- | --- | --- |
| IEEE journals, graphics preparation | Typical single and double columns are 88.9 and 182 mm. Prefer vector PS, EPS or PDF. For non-vector color and grayscale the guide says **over** 300 dpi, and for black-and-white line art **over** 600 dpi. | [IEEE Author Center](https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/) |
| Elsevier, artwork sizing | At final size use 300 dpi for halftones, 500 for combination art and 1000 for raster line art. Verify local exceptions, fonts and AI policy for [Signal Processing](https://www.sciencedirect.com/journal/signal-processing/publish/guide-for-authors). Its live journal page could not be independently checked. | [Publisher sizing table](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing) |
| Nature, final submission | Confirm current widths, lettering, panel labels and stroke limits with the editors. The live page could not be verified. Treat 89 and 183 mm only as trial layouts here. | [Nature final submission](https://www.nature.com/nature/for-authors/final-submission) |
| PLOS ONE figure files | Check required format, fonts and size separately. The guide lists 300–600 dpi and a 6.68–19.05 cm width range. The default exports may require conversion. | [PLOS ONE](https://journals.plos.org/plosone/s/figures) |
| CHI 2026, publication-ready materials | Provide meaningful alternative text in TAPS source and PCS. State the relationship and exceptions that a reader should learn. | [CHI 2026](https://chi2026.acm.org/publication-ready-author-instructions/) |

## A placement test

```sh
scifig-workflow gallery --case paired --out figures
scifig-workflow check figures/paired/figure.pdf --width-mm 88.9
scifig-workflow check figures/paired/figure.pdf --width-mm 182
```

Read the smallest text size, font embedding and review items. Open both placements at actual size. Examine gaps, clipping, legend order, line thickness and gray printing. Inspect the exported manuscript PDF again after embedding. For a complete manuscript, omit the width override so it is read at page size. Confirm figure captions, sampling unit, sample size, uncertainty and permissions separately.

**Example alt text** — Ten of twelve participants responded faster at the second measurement. The two upward lines indicate slower responses. The example uses synthetic observations.

Changing a DPI tag cannot recover absent detail. If a venue asks for a raster above this tool's ceiling of 600 dpi, keep a vector master and follow its production workflow. The automated checks are diagnostic aids. Confirm final acceptance with the venue.
